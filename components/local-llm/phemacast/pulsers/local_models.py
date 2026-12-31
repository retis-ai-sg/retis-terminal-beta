"""Model servers on this computer: which ones run now, the models each can answer with, and a pulser that uses them.

Local model servers speak the OpenAI-compatible Chat Completions API on loopback, each on its own default port:
Ollama, LM Studio, vLLM, llama.cpp (and llamafile, LocalAI or mlx_lm.server on the same port), Jan, GPT4All,
Text Generation WebUI, KoboldCpp, Xinference, Docker Model Runner, SGLang and exo. `LocalModels` asks each known port,
plus any server the user added by URL, for its model list (`GET <base>/models`) and keeps the answer for a few
seconds. Products that share a default port are told apart by what their list says (`owned_by`).

Only loopback is ever asked: a prompt never leaves this computer. A server that asks for a key is reported, not used.

`context_window` says how many tokens a model reads at once, its question and its answer together, so Local Chat sends
only as much of a conversation as fits: a loaded model's own window from Ollama (`/api/ps`) and LM Studio
(`/api/v1/models`), and vLLM's from its model list (`max_model_len`). A model that isn't loaded yet, or a server that
doesn't say, gets 4,096 tokens, the window Ollama and LM Studio load a model with unless their settings say more.

`abilities` says whether a model reads pictures and calls tools (Local Chat phase 4), as Ollama (`/api/show`) and LM
Studio (`/api/v1/models`) say; the other servers don't, so Local Chat tries and `learn` keeps what a refusal showed.

`CloudVendors` are the cloud model vendors whose key the owner typed in Local LLM's settings (release 0.3.5, Alvin,
2026-12-29, the exception in AGENTS.md): Anthropic, OpenAI, xAI, Amazon Bedrock and OpenRouter, each asked for the models
it lists for that key. A key is held in memory only and goes only to its vendor's own host, over HTTPS, with no redirects
or proxies; what a vendor says back is shown without the key. A question to one of their models goes to that company.

`LocalLLMPulser` is an `LLMProvidersPulser` (llm_providers.py) whose local providers are the servers that answer now,
one provider per server, and whose cloud providers are the vendors found on the owner's keys. A call goes to the server
or vendor that lists the requested model; with no model named, to the preferred model or the first one found, on this
computer first. Vendor providers in its configuration are published for the viewer's own key only and never called here.
"""
from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Any, Dict, Iterable, List, Mapping, Optional

import httpx
from fastapi import HTTPException

from phemacast.pulsers.llm_providers import LOOPBACK, LLMProvidersPulser, hide_key
from phemacast.pulsers.local_servers import CLOUD_VENDORS, DEFAULT_REGION, KNOWN_SERVERS, REGION, default_url

# What a model list's `owned_by` says about the product that serves it.
OWNED_BY = {'vllm': ('vllm', 'vLLM'), 'llamacpp': ('llamacpp', 'llama.cpp'), 'sglang': ('sglang', 'SGLang'),
            'organization_owner': ('lmstudio', 'LM Studio')}
# The product a model list's `owned_by` names, for reading its models' context windows (Ollama says `library`).
PRODUCT_OF = {**{owner: product for owner, (product, _) in OWNED_BY.items()}, 'library': 'ollama'}
# Embedding models are listed too, but can't chat: those named so, and the usual families that aren't (bge-m3,
# all-minilm, e5, gte). Local Chat also leaves out the embedding model chosen in its settings, whatever its name.
EMBEDDING = re.compile(r'embed|(^|[/:_-])(bge|gte|e5|minilm|all-minilm)([/:_.-]|$)', re.IGNORECASE)
SERVER_ID = re.compile(r'[^a-z0-9]+')
MAX_MODELS = 200
CACHE_SECONDS = 10.0
PROBE_SECONDS = 0.5
LOOKUP_SECONDS = 2.0
# A model's context window, in tokens: asked again after this many seconds (a model is loaded again with another one).
WINDOW_SECONDS = 30.0
# The window a model gets when its server doesn't say, or it isn't loaded yet: what Ollama and LM Studio load with
# unless their settings say more (docs.ollama.com/context-length; LM Studio's default load setting).
UNSTATED_WINDOW = 4096
NUM_CTX = re.compile(r'^\s*num_ctx\s+(\d+)\s*$', re.MULTILINE)
# What a model can do does not change while it is installed: asked again after this many seconds.
ABILITY_SECONDS = 600.0


def loopback_url(url: Any) -> str:
    """`url` without a trailing slash when it is an http(s) address on this computer's loopback, else ''."""
    if not isinstance(url, str) or not url.strip():
        return ''
    try:
        parsed = httpx.URL(url.strip())
    except Exception:
        return ''
    if parsed.scheme not in ('http', 'https') or parsed.host.lower() not in LOOPBACK or parsed.userinfo or parsed.query:
        return ''
    return str(parsed).rstrip('/')


def _plural(count: int, word: str) -> str:
    return f'{count} {word}' + ('' if count == 1 else 's')


# What status() says, in each language a manager page or a view reads (prompits.components.health `reasons`). English
# is also the one `reason`.
LANGUAGES = ('en', 'zh-Hant')
JIT = {'en': 'turn on Just-in-Time model loading in its server settings.',
       'zh-Hant': '在其伺服器設定中開啟「Just-in-Time」模型載入。'}


def _name(server: Mapping[str, Any], language: str) -> str:
    """A server's name; one the user added without a name is called after its address."""
    if language == 'zh-Hant' and server.get('unnamed'):
        return f"{server['unnamed']} 的模型伺服器"
    if server.get('cloud'):
        return CLOUD_MARK.get(language, CLOUD_MARK['en']).format(server['name'])
    return server['name']


def _note(server: Mapping[str, Any], language: str) -> str:
    """What else a server said: the models LM Studio has downloaded, or the status it answered without a model list."""
    downloaded, answered = server.get('downloaded'), server.get('answered')
    if downloaded:
        return f'已下載 {downloaded} 個模型' if language == 'zh-Hant' else _plural(downloaded, 'model') + ' downloaded'
    if answered:
        return f'回應 {answered}，但沒有模型清單' if language == 'zh-Hant' else f'answered {answered} without a model list'
    return ''


def _said(language: str, ready, empty, keyed, failed) -> str:
    """The health line in `language`, for the servers found: some with models, running with none, asking for a key,
    failing, or none at all."""
    zh = language == 'zh-Hant'
    if ready:
        return ' · '.join(f"{_name(s, language)}：{len(s['models'])} 個模型" if zh else
                          f"{_name(s, language)}: {_plural(len(s['models']), 'model')}" for s in ready)
    if empty:
        notes = [(_name(s, language), _note(s, language)) for s in empty]
        lmstudio = [s['id'] == 'lmstudio' for s in empty]
        if zh:
            parts = '、'.join(f'{name}（{note}）' if note else name for name, note in notes)
            hint = ('請在 LM Studio 載入一個模型，或' + JIT['zh-Hant']) if all(lmstudio) else \
                '請在那裡下載或載入一個模型。' + ('使用 LM Studio 時，請載入一個模型，或' + JIT['zh-Hant'] if any(lmstudio) else '')
            return f'{parts} 尚無可用的模型。{hint}'
        parts = ', '.join(f'{name} ({note})' if note else name for name, note in notes)
        hint = ('Load one in LM Studio, or ' + JIT['en']) if all(lmstudio) else \
            'Download or load one there.' + (' In LM Studio, load one or ' + JIT['en'] if any(lmstudio) else '')
        return f'No model is ready in {parts}. {hint}'
    if keyed:
        names = ('、' if zh else ', ').join(_name(s, language) for s in keyed)
        return f'{names} 需要 API 金鑰；本機 LLM 只使用不需金鑰的伺服器。' if zh else \
            f'{names} asks for an API key; Local LLM uses only servers without one.'
    if failed:
        return ('；' if zh else '; ').join(f'{_name(s, language)} {_note(s, language)}' for s in failed)[:300]
    return ('這台電腦上沒有執行中的模型伺服器。請在這台電腦啟動 Ollama、LM Studio、vLLM 或其他與 OpenAI 相容的伺服器。' if zh else
            'No local model server is running. Start Ollama, LM Studio, vLLM or another OpenAI-compatible server on this computer.')


def _tokens(value: Any) -> Optional[int]:
    """A context window a server states, in tokens, when it is a sensible whole number."""
    return value if isinstance(value, int) and not isinstance(value, bool) and 256 <= value <= 100_000_000 else None


# A row of the settings form's Model servers list (release 0.3.5): what Local LLM found at its address, in each language.
ROW_STATES = {
    'ready': ({'en': 'Found · {0} model', 'zh-Hant': '已找到 · {0} 個模型'}, {'en': 'Found · {0} models', 'zh-Hant': '已找到 · {0} 個模型'}),
    'empty': {'en': 'Found · no model ready', 'zh-Hant': '已找到 · 尚無可用的模型'},
    'key': {'en': 'Found · asks for a key', 'zh-Hant': '已找到 · 需要金鑰'},
    'off': {'en': 'Off · not asked', 'zh-Hant': '已關閉 · 不詢問'},
    'missing': {'en': 'Not found now', 'zh-Hant': '目前找不到'},
}
NOT_FOUND = {'en': '{0} · not found', 'zh-Hant': '{0} · 找不到'}


def _row_state(server: Optional[Mapping[str, Any]], on: bool) -> Dict[str, str]:
    """A Model servers row's state: off (never asked), found with its models, or not found now (a choice kept)."""
    if not on:
        return dict(ROW_STATES['off'])
    if server is None:
        return dict(ROW_STATES['missing'])
    if server['state'] == 'ready':
        count = len(server['models'])
        return {language: text.format(count) for language, text in ROW_STATES['ready'][count != 1].items()}
    return dict(ROW_STATES.get(server['state']) or ROW_STATES['empty'])


def _menu(servers: Iterable[Mapping[str, Any]], kind: str, saved: Any) -> List[Dict[str, Any]]:
    """A settings menu of the models (`models` or `embeddings`) the servers found have, each once, under its server's
    name. The `saved` value comes first: under the server that has it (with or without Ollama's `:latest`, and an
    embedding model whose name doesn't say so among its chat models), or, when no server has it now, as not found: kept
    chosen, but not offered again once another is chosen."""
    servers = list(servers)
    options, seen = [], set()
    for server in servers:
        for model in server.get(kind) or []:
            if model not in seen:
                seen.add(model)
                options.append({'value': model, 'name': model, 'group': server['name']})
    saved = saved.strip() if isinstance(saved, str) else ''
    if not saved:
        return options
    names = {saved, saved + ':latest', saved.removesuffix(':latest')}
    options = [option for option in options if option['value'] not in names]
    holder = next((server for server in servers
                   if names & {*(server.get('models') or ()), *(server.get('embeddings') or ())}), None)
    if holder is not None:
        return [{'value': saved, 'name': saved, 'group': holder['name']}, *options]
    return [{'value': saved, 'names': {language: text.format(saved) for language, text in NOT_FOUND.items()},
             'disabled': True}, *options]


# The cloud vendors (release 0.3.5): a vendor's list is asked again after CLOUD_CACHE_SECONDS, or at a Refresh once it is
# CLOUD_REFRESH_SECONDS old, each for at most CLOUD_SECONDS.
CLOUD_CACHE_SECONDS = 300.0
CLOUD_REFRESH_SECONDS = 30.0
CLOUD_SECONDS = 8.0
CLOUD_MAX_MODELS = 500
ANTHROPIC_VERSION = '2023-06-01'
# What a vendor lists that can't answer a chat: pictures, sound, video, embeddings, moderation and old completions.
NOT_CHAT = re.compile(r'embed|image|imagine|video|sora|dall-e|tts|whisper|transcribe|audio|realtime|moderation|'
                      r'(^|[/.])(davinci|babbage)', re.IGNORECASE)
CLOUD_STATES = {
    'ready': ({'en': 'Found · {0} model', 'zh-Hant': '已找到 · {0} 個模型'}, {'en': 'Found · {0} models', 'zh-Hant': '已找到 · {0} 個模型'}),
    'empty': {'en': 'Found · no model listed', 'zh-Hant': '已找到 · 沒有列出模型'},
    'refused': {'en': 'Key refused', 'zh-Hant': '金鑰遭拒'},
    'unreached': {'en': 'Not reached', 'zh-Hant': '無法連線'},
    'off': {'en': 'Off · not asked', 'zh-Hant': '已關閉 · 不詢問'},
    'nokey': {'en': 'No key', 'zh-Hant': '沒有金鑰'},
}
CLOUD_MARK = {'en': '{0} (cloud)', 'zh-Hant': '{0}（雲端）'}
class CloudVendors:
    """The cloud vendors whose key the owner typed in Local LLM's settings, and the models each lists for that key.

    `keys`: {vendor id: key}, held here only; `region`: Amazon Bedrock's; `off`: the vendors the owner switched off,
    never asked. A vendor is listed (`servers`) once its key is set: ready with its models, refused, or not reached."""

    def __init__(self, keys: Optional[Mapping[str, Any]] = None, *, region: str = '', off: Iterable[str] = (),
                 client: Optional[httpx.Client] = None, cache_seconds: float = CLOUD_CACHE_SECONDS,
                 refresh_seconds: float = CLOUD_REFRESH_SECONDS):
        keys = keys or {}
        region = region.strip() if isinstance(region, str) and re.fullmatch(REGION, region.strip()) else DEFAULT_REGION
        self.vendors = [{**vendor, 'url': vendor['base'].format(region=region)} for vendor in CLOUD_VENDORS
                        if isinstance(keys.get(vendor['id']), str) and keys[vendor['id']].strip()]
        self._keys = {vendor['id']: keys[vendor['id']].strip() for vendor in self.vendors}
        self.off = {str(item) for item in off}
        # No redirects, no proxies from the environment: a key goes only to its vendor's own host.
        self.client = client or httpx.Client(follow_redirects=False, trust_env=False)  # tls: third-party (cloud model vendors)
        self.cache_seconds, self.refresh_seconds = cache_seconds, refresh_seconds
        self._lock = threading.Lock()
        self._found: Optional[List[Dict[str, Any]]] = None
        self._at = 0.0
        self._renewing = False

    def __repr__(self) -> str:  # never the keys
        return f'CloudVendors({[vendor["id"] for vendor in self.vendors]})'

    def vendor_at(self, url: str) -> Optional[Dict[str, Any]]:
        return next((vendor for vendor in self.vendors if vendor['url'] == url), None)

    def key(self, vendor_id: str) -> str:
        return self._keys.get(vendor_id, '')

    def headers(self, url: str) -> Dict[str, str]:
        """The key for a call to the vendor at `url` (its own base address), and no key for any other address."""
        vendor = self.vendor_at(url)
        return {'Authorization': 'Bearer ' + self._keys[vendor['id']]} if vendor else {}

    def hide(self, url: str, text: Any) -> str:
        vendor = self.vendor_at(url)
        return hide_key(text, self._keys[vendor['id']] if vendor else '')

    def ask(self, vendor: Mapping[str, Any]) -> Dict[str, Any]:
        """What one vendor lists for its key: its chat models, or that it refused the key or wasn't reached."""
        server = {'id': vendor['id'], 'slot': '', 'name': vendor['name'], 'url': vendor['url'], 'added': False,
                  'cloud': True, 'models': [], 'embeddings': [], 'windows': {}, 'state': 'unreached', 'note': ''}
        key = self._keys[vendor['id']]
        if vendor['id'] == 'anthropic':
            headers, address = {'x-api-key': key, 'anthropic-version': ANTHROPIC_VERSION}, vendor['url'] + '/models?limit=1000'
        else:
            headers, address = {'Authorization': 'Bearer ' + key}, vendor['url'] + '/models'
        try:
            if vendor['id'] == 'openrouter':  # its model list is public: the key is checked on its own
                checked = self.client.get(vendor['url'] + '/key', headers=headers, timeout=CLOUD_SECONDS)
                if checked.status_code in (401, 403):
                    return {**server, 'state': 'refused'}
            reply = self.client.get(address, headers=headers, timeout=CLOUD_SECONDS)
        except httpx.HTTPError:
            return server
        if reply.status_code in (401, 403):
            return {**server, 'state': 'refused'}
        try:
            body = reply.json()
        except ValueError:
            body = None
        rows = body.get('data') if isinstance(body, dict) and reply.status_code == 200 else None
        if not isinstance(rows, list):
            return {**server, 'note': f'answered {reply.status_code}'}
        rows = [row for row in rows if isinstance(row, dict)]
        if vendor['id'] == 'openai':  # its list isn't in order: the newest first
            rows.sort(key=lambda row: row.get('created') if isinstance(row.get('created'), int) else 0, reverse=True)
        models, windows = [], {}
        for row in rows[:CLOUD_MAX_MODELS * 2]:
            model = row.get('id')
            if not isinstance(model, str) or not model.strip() or len(model) > 200 or NOT_CHAT.search(model):
                continue
            outputs = (row.get('architecture') or {}).get('output_modalities') if isinstance(row.get('architecture'), dict) else None
            if isinstance(outputs, list) and 'text' not in outputs:
                continue
            models.append(model.strip())
            window = _tokens(row.get('context_length')) or _tokens(row.get('context_window')) or _tokens(row.get('max_input_tokens'))
            if window:
                windows[model.strip()] = window
        server['models'] = list(dict.fromkeys(models))[:CLOUD_MAX_MODELS]
        server['windows'] = windows
        server['state'] = 'ready' if server['models'] else 'empty'
        return server

    def _ask_all(self) -> List[Dict[str, Any]]:
        asked = [vendor for vendor in self.vendors if vendor['id'] not in self.off]
        if not asked:
            return []
        with ThreadPoolExecutor(max_workers=len(asked)) as pool:
            return list(pool.map(self.ask, asked))

    def _renew(self):
        try:
            found = self._ask_all()
            with self._lock:
                self._found, self._at = found, time.monotonic()
        finally:
            self._renewing = False

    def servers(self, refresh: bool = False) -> List[Dict[str, Any]]:
        """The vendors switched on whose key is set, all asked at once: the first time, and at a Refresh once the last
        answer is `refresh_seconds` old. After `cache_seconds` the last answer is still given while they are asked again
        in the background, so no question waits on a vendor's list."""
        with self._lock:
            age = time.monotonic() - self._at
            if self._found is None or (refresh and age > self.refresh_seconds):
                self._found, self._at = self._ask_all(), time.monotonic()
            elif age > self.cache_seconds and not self._renewing:
                self._renewing = True
                threading.Thread(target=self._renew, name='local-llm-cloud', daemon=True).start()
            return [dict(server, models=list(server['models'])) for server in self._found]

    def window(self, url: str, model: str) -> int:
        """A cloud model's context window: as its vendor's list says, else the vendor's usual."""
        vendor = self.vendor_at(url) or {}
        found = next((server for server in (self._found or []) if server['url'] == url), {})
        return (found.get('windows') or {}).get(model) or int(vendor.get('window') or UNSTATED_WINDOW)

    def rows(self) -> List[Dict[str, Any]]:
        """The Cloud vendors list of the settings form: every vendor, with its state (No key until one is set), so the
        owner chooses one to type its key in its fields."""
        found = {server['id']: server for server in self.servers()}
        keyed = {vendor['id'] for vendor in self.vendors}
        rows = []
        for vendor in CLOUD_VENDORS:
            on = vendor['id'] not in self.off
            server = found.get(vendor['id'])
            if vendor['id'] not in keyed:
                states = dict(CLOUD_STATES['nokey'])
            elif not on:
                states = dict(CLOUD_STATES['off'])
            elif server is not None and server['state'] == 'ready':
                count = len(server['models'])
                states = {language: text.format(count) for language, text in CLOUD_STATES['ready'][count != 1].items()}
            else:
                states = dict(CLOUD_STATES[server['state'] if server is not None else 'unreached'])
            rows.append({'values': {'vendor': vendor['id'], 'on': on}, 'name': vendor['name'], 'state': states['en'],
                         'states': states, 'locked': ['vendor']})
        return rows


class LocalModels:
    """The model servers that answer on this computer, asked again at most every `cache_seconds`, and the cloud vendors
    on the owner's keys (`cloud`)."""

    def __init__(self, servers: Iterable[Mapping[str, Any]] = (), *, scan: bool = True, client: Optional[httpx.Client] = None,
                 cache_seconds: float = CACHE_SECONDS, probe_seconds: float = PROBE_SECONDS,
                 known: Optional[Mapping[str, Mapping[str, Any]]] = None, cloud: Optional[CloudVendors] = None):
        """`servers`: addresses the user added. `known`: per known server id, `enabled` (false: never asked) and its
        `url` when it runs on another address than its usual one (loopback only; anything else keeps the usual).
        `cloud`: the cloud vendors on the owner's keys (none without)."""
        self.cloud = cloud if cloud is not None else CloudVendors()
        self.added = []
        for entry in servers:
            url = loopback_url(entry.get('url') if isinstance(entry, Mapping) else entry)
            if not url:
                raise ValueError('A model server must be an http address on this computer, such as http://127.0.0.1:8000/v1.')
            name = entry.get('name') if isinstance(entry, Mapping) and isinstance(entry.get('name'), str) else ''
            address = httpx.URL(url).netloc.decode()
            self.added.append({'url': url, 'name': name.strip()[:80] or 'Model server at ' + address,
                               **({} if name.strip() else {'unnamed': address})})
        self.scan = bool(scan)
        self.known = {key: dict(value) for key, value in (known or {}).items() if isinstance(value, Mapping)}
        self.client = client or httpx.Client(follow_redirects=False, trust_env=False)  # tls: third-party (model servers)
        self._given = client is not None
        self.cache_seconds, self.probe_seconds = cache_seconds, probe_seconds
        self._lock = threading.Lock()
        self._found: Optional[List[Dict[str, Any]]] = None
        self._at = 0.0
        self._windows: Dict[tuple, tuple] = {}
        # The window each model was last seen loaded with, the best guess for when its server loads it again (O5).
        self._loaded: Dict[tuple, int] = {}
        # What each model can do (pictures, tools), as its server says, and what a refusal showed (phase 4).
        self._abilities: Dict[tuple, tuple] = {}
        self._learned: Dict[tuple, Dict[str, bool]] = {}

    # --- asking the servers --------------------------------------------------------------------------------

    def candidates(self) -> List[Dict[str, Any]]:
        """Every address to ask: the servers the user added first, then each known server's default."""
        rows = [{'id': '', 'slot': '', 'name': entry['name'], 'url': entry['url'], 'added': True,
                 **({'unnamed': entry['unnamed']} if entry.get('unnamed') else {})} for entry in self.added]
        seen = {row['url'] for row in rows}
        if self.scan:
            for known in KNOWN_SERVERS:
                chosen = self.known.get(known['id'], {})
                if chosen.get('enabled') is False:
                    continue
                url = loopback_url(chosen.get('url')) or default_url(known)
                if url not in seen:
                    seen.add(url)
                    rows.append({'id': known['id'], 'slot': known['id'], 'name': known['name'], 'url': url, 'added': False})
        return rows

    def ask(self, candidate: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        """What one address answers: a server with its models, a server that wants a key or failed, or None when
        nothing that looks like a model server is there."""
        server = {'id': candidate['id'], 'slot': candidate.get('slot', ''), 'name': candidate['name'], 'url': candidate['url'],
                  'added': candidate['added'], 'models': [], 'state': 'off', 'note': '',
                  **({'unnamed': candidate['unnamed']} if candidate.get('unnamed') else {})}
        try:
            reply = self.client.get(candidate['url'] + '/models', timeout=self.probe_seconds if not candidate['added'] else LOOKUP_SECONDS)
        except httpx.HTTPError:
            return server if candidate['added'] else None
        try:
            body = reply.json()
        except ValueError:
            body = None
        if reply.status_code == 401 and isinstance(body, dict):
            return {**server, 'state': 'key'}
        rows = body.get('data') if isinstance(body, dict) and reply.status_code == 200 else None
        if not isinstance(rows, list):
            if not candidate['added']:
                return None  # another program on a known port (AirPlay on 5000, a web app on 8000)
            return {**server, 'state': 'error', 'answered': reply.status_code, 'note': f'answered {reply.status_code} without a model list'}
        owners = {row.get('owned_by') for row in rows if isinstance(row, dict)}
        for owner, (product, name) in OWNED_BY.items():
            if owner in owners and not candidate['added']:
                server['id'], server['name'] = product, name
        server['product'] = next((PRODUCT_OF[owner] for owner in PRODUCT_OF if owner in owners), candidate.get('slot', ''))
        models, windows, embeddings = [], {}, []
        for row in rows[:MAX_MODELS]:
            model = row.get('id') if isinstance(row, dict) else None
            if isinstance(model, str) and model.strip() and len(model) <= 200 and EMBEDDING.search(model):
                embeddings.append(model.strip())  # for Local Chat's documents (phemacast/llm_chat/documents.py)
            elif isinstance(model, str) and model.strip() and len(model) <= 200:
                models.append(model.strip())
                if _tokens(row.get('max_model_len')):  # vLLM says each model's window in its list
                    windows[model.strip()] = _tokens(row['max_model_len'])
        server['models'] = list(dict.fromkeys(models))
        server['embeddings'] = list(dict.fromkeys(embeddings))
        server['windows'] = windows
        server['state'] = 'ready' if server['models'] else 'empty'
        if not server['models'] and server['id'] == 'lmstudio':
            server['downloaded'] = self.lmstudio_downloaded(candidate['url'])
            server['note'] = _note(server, 'en')
        return server

    def lmstudio_downloaded(self, url: str) -> int:
        """LM Studio lists only loaded models, unless its Just-in-Time loading is on: how many it has downloaded."""
        root = url[:-len('/v1')] if url.endswith('/v1') else url
        try:
            body = self.client.get(root + '/api/v1/models', timeout=self.probe_seconds).json()
        except (httpx.HTTPError, ValueError):
            return 0
        rows = body.get('models') if isinstance(body, dict) else None
        return sum(1 for row in rows or [] if isinstance(row, dict) and row.get('type') == 'llm')

    @contextmanager
    def answering(self):
        """A client for one streamed answer, with a connection of its own: Stop shuts it, and no other call shares it."""
        if self._given:
            yield self.client
            return
        with httpx.Client(follow_redirects=False, trust_env=False) as client:  # tls: third-party (model servers)
            yield client

    def servers(self, refresh: bool = False) -> List[Dict[str, Any]]:
        """The servers found now, each with a unique id: those with models first, in the order they were asked."""
        with self._lock:
            if refresh or self._found is None or time.monotonic() - self._at > self.cache_seconds:
                found, used = [], set()
                for candidate in self.candidates():
                    server = self.ask(candidate)
                    if server is None:
                        continue
                    base = server['id'] or SERVER_ID.sub('-', server['name'].lower()).strip('-') or 'server'
                    server['id'] = base if base not in used else f"{base}-{httpx.URL(server['url']).port}"
                    used.add(server['id'])
                    found.append(server)
                self._found, self._at = found, time.monotonic()
            return [dict(server, models=list(server['models'])) for server in self._found]

    # --- context windows -----------------------------------------------------------------------------------

    def context_window(self, url: str, model: str) -> int:
        """How many tokens `model` on the server at `url` reads at once, its question and its answer together: the
        loaded model's own window where its server says it, else UNSTATED_WINDOW. Asked again after WINDOW_SECONDS."""
        if self.cloud.vendor_at(url):
            return self.cloud.window(url, model)
        key = (url, model)
        with self._lock:
            kept = self._windows.get(key)
        if kept and time.monotonic() - kept[1] < WINDOW_SECONDS:
            return kept[0]
        server = next((s for s in self.servers() if s['url'] == url), {})
        root = url[:-len('/v1')] if url.endswith('/v1') else url
        try:
            if server.get('product') == 'ollama':
                window = self._ollama_window(root, model)
            elif server.get('product') == 'lmstudio':
                window = self._lmstudio_window(root, model)
            else:
                window = None
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            window = None
        window = window or (server.get('windows') or {}).get(model) or UNSTATED_WINDOW
        with self._lock:
            self._windows[key] = (window, time.monotonic())
        return window

    def _seen_loaded(self, root: str, model: str, window: Optional[int] = None) -> Optional[int]:
        """Keep the window `model` is loaded with now; without one, the window it was last seen loaded with."""
        with self._lock:
            if window:
                self._loaded[(root, model)] = window
            return self._loaded.get((root, model))

    def _ollama_window(self, root: str, model: str) -> Optional[int]:
        """Ollama: a loaded model's window (`/api/ps`); else the window it was last seen loaded with (the server's own
        default can be larger than 4,096, O5); else the one its Modelfile sets (`num_ctx`), within the most the model
        reads (`/api/show`); else the default it loads with."""
        names = {model, model + ':latest', model.removesuffix(':latest')}
        running = self.client.get(root + '/api/ps', timeout=LOOKUP_SECONDS).json()
        for row in running.get('models') or []:
            if isinstance(row, dict) and names & {row.get('name'), row.get('model')} and _tokens(row.get('context_length')):
                return self._seen_loaded(root, model, _tokens(row['context_length']))
        if self._seen_loaded(root, model):
            return self._seen_loaded(root, model)
        shown = self.client.post(root + '/api/show', json={'model': model}, timeout=LOOKUP_SECONDS).json()
        info = shown.get('model_info') if isinstance(shown.get('model_info'), dict) else {}
        most = max((_tokens(value) or 0 for key, value in info.items() if str(key).endswith('.context_length')), default=0)
        found = NUM_CTX.search(shown.get('parameters') or '') if isinstance(shown.get('parameters'), str) else None
        window = _tokens(int(found.group(1))) if found else None
        window = window or UNSTATED_WINDOW
        return min(window, most) if most else window

    def _lmstudio_window(self, root: str, model: str) -> Optional[int]:
        """LM Studio: the window a loaded instance of the model has (`loaded_instances[].config.context_length`); a model
        it loads when asked gets the window it was last seen loaded with, else its default."""
        body = self.client.get(root + '/api/v1/models', timeout=LOOKUP_SECONDS).json()
        for row in body.get('models') or []:
            if not isinstance(row, dict):
                continue
            instances = [item for item in row.get('loaded_instances') or [] if isinstance(item, dict)]
            chosen = [item for item in instances if item.get('id') == model] or (instances if row.get('key') == model else [])
            for item in chosen:
                window = _tokens((item.get('config') or {}).get('context_length'))
                if window:
                    return self._seen_loaded(root, model, window)
            if row.get('key') == model and not instances:
                most = _tokens(row.get('max_context_length'))
                return self._seen_loaded(root, model) or (min(UNSTATED_WINDOW, most) if most else UNSTATED_WINDOW)
        return None

    # --- what a model can do -------------------------------------------------------------------------------

    def abilities(self, url: str, model: str) -> Dict[str, Optional[bool]]:
        """Whether `model` reads pictures (`vision`) and calls tools (`tools`), as its server says: Ollama in
        `/api/show` (`capabilities`), LM Studio in `/api/v1/models` (`capabilities.vision`, `trained_for_tool_use`; an
        older one's `type: vlm`). None where the server doesn't say (vLLM, llama.cpp and the rest): Local Chat then tries,
        and what a refusal teaches (`learned`) is kept for as long as Local LLM runs. Asked again after ABILITY_SECONDS."""
        key = (url, model)
        with self._lock:
            kept = self._abilities.get(key)
            learned = dict(self._learned.get(key) or {})
        if kept and time.monotonic() - kept[1] < ABILITY_SECONDS:
            return {**kept[0], **learned}
        if self.cloud.vendor_at(url):  # a vendor's list doesn't say: Local Chat tries, and learns from a refusal
            return {'vision': None, 'tools': None, **learned}
        server = next((s for s in self.servers() if s['url'] == url), {})
        root = url[:-len('/v1')] if url.endswith('/v1') else url
        found: Dict[str, Optional[bool]] = {'vision': None, 'tools': None}
        try:
            if server.get('product') == 'ollama':
                shown = self.client.post(root + '/api/show', json={'model': model}, timeout=self.probe_seconds * 2).json()
                capabilities = shown.get('capabilities') if isinstance(shown, dict) else None
                if isinstance(capabilities, list):
                    found = {'vision': 'vision' in capabilities, 'tools': 'tools' in capabilities}
            elif server.get('product') == 'lmstudio':
                body = self.client.get(root + '/api/v1/models', timeout=self.probe_seconds * 2).json()
                for row in body.get('models') or [] if isinstance(body, dict) else []:
                    instances = [item.get('id') for item in row.get('loaded_instances') or [] if isinstance(item, dict)]
                    if not isinstance(row, dict) or model not in (row.get('key'), *instances):
                        continue
                    capabilities = row.get('capabilities')
                    if isinstance(capabilities, dict):
                        found = {'vision': capabilities.get('vision') if isinstance(capabilities.get('vision'), bool) else None,
                                 'tools': capabilities.get('trained_for_tool_use')
                                 if isinstance(capabilities.get('trained_for_tool_use'), bool) else None}
                    elif isinstance(capabilities, list):
                        found = {'vision': None, 'tools': 'tool_use' in capabilities}
                    if row.get('type') == 'vlm':
                        found['vision'] = True
                    break
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            pass
        with self._lock:
            self._abilities[key] = (found, time.monotonic())
        return {**found, **learned}

    def learn(self, url: str, model: str, **abilities: bool):
        """What a server's refusal showed a model can't do (it said it can't read pictures, or can't call tools)."""
        with self._lock:
            self._learned.setdefault((url, model), {}).update(abilities)

    # --- what a pulser and the manager use ----------------------------------------------------------------

    def cloud_servers(self, refresh: bool = False) -> List[Dict[str, Any]]:
        """The cloud vendors on the owner's keys, as `servers` lists the ones on this computer."""
        return self.cloud.servers(refresh)

    def headers(self, url: str) -> Dict[str, str]:
        """What a call to `url` carries: the owner's key for a cloud vendor at its own address, nothing for a server here."""
        return self.cloud.headers(url)

    def provider_entries(self, refresh: bool = False) -> List[Dict[str, Any]]:
        """One `LLMProvidersPulser` provider per server that has models: OpenAI-compatible, on loopback, free; then one
        per cloud vendor found on the owner's key, free here too (the owner's account with it pays), and never published
        for a viewer's own key."""
        local = [{'id': server['id'], 'name': server['name'], 'adapter': 'openai-chat', 'local': True,
                  'base_url': server['url'], 'max_tokens_field': 'max_tokens', 'points': 0,
                  'models': [{'id': model, 'name': model, 'points': 0} for model in server['models']]}
                 for server in self.servers(refresh) if server['models']]
        vendors = {vendor['id']: vendor for vendor in CLOUD_VENDORS}
        cloud = [{'id': server['id'], 'name': server['name'], 'adapter': 'openai-chat', 'cloud': True, 'published': False,
                  'base_url': server['url'], 'max_tokens_field': vendors[server['id']]['tokens'], 'points': 0,
                  'models': [{'id': model, 'name': model, 'points': 0} for model in server['models']]}
                 for server in self.cloud_servers(refresh) if server['models']]
        return [*local, *cloud]

    def details(self, chosen: Optional[Mapping[str, Any]] = None, refresh: bool = False) -> Dict[str, Any]:
        """What the settings form shows (prompits.components.health `details`), only what is on this computer (release
        0.3.5): the rows of its Model servers list (`records`), each usual server that answers at its address and each
        the owner saved a choice for; each added server's state by its address (`items`); and the menus of the default
        model and the embedding model (`options`), the models the servers found have under each server's name. A value
        saved in `chosen` that no server has now stays first in its menu, as not found, so nothing changes by itself."""
        servers = self.servers(refresh)
        found = {server['slot']: server for server in servers if server['slot']}
        rows = []
        for known in KNOWN_SERVERS:
            saved = self.known.get(known['id'], {})
            url = loopback_url(saved.get('url')) or default_url(known)
            on = saved.get('enabled') is not False
            server = found.get(known['id'])
            if server is None and on and url == default_url(known):
                continue  # not on this computer, and the owner chose nothing for it
            name = known['name']
            if server is not None and server['name'] != known['name']:  # another product at its address (owned_by)
                name = f"{server['name']} · {httpx.URL(url).netloc.decode()}"
            states = _row_state(server, on)
            rows.append({'values': {'server': known['id'], 'on': on, 'url': url}, 'name': name, 'state': states['en'],
                         'states': states, 'locked': ['server']})
        items = {entry['url']: {'state': 'off', 'count': 0} for entry in self.added}
        for server in servers:
            if not server['slot']:
                items[server['url']] = {'state': server['state'], 'count': len(server['models'])}
        chosen = chosen or {}
        # The default model's menu: this computer's models first, then each cloud vendor's under its name. Documents'
        # embeddings stay on this computer.
        everything = [*servers, *self.cloud_servers(refresh)]
        return {'records': {'model_servers': rows, 'cloud_vendors': self.cloud.rows()}, 'items': {'servers': items},
                'options': {'model': _menu(everything, 'models', chosen.get('model')),
                            'embedding_model': _menu(servers, 'embeddings', chosen.get('embedding_model'))}}

    def has_model(self, model: str) -> bool:
        return any(model in server['models'] for server in [*self.servers(), *self.cloud_servers()])

    def status(self) -> Dict[str, Any]:
        """For the component health check: ready when some server has a model; `needs` data when servers run with
        none, and a server when none runs or none it may use answers (Retis MAS Manager then says so rather than
        Starting, then Unhealthy); a short line naming what was found, in English (`reason`) and in each of LANGUAGES
        (`reasons`)."""
        servers = self.servers()
        # A cloud vendor found on the owner's key counts too, marked as cloud.
        ready = [s for s in servers if s['models']] + [s for s in self.cloud_servers() if s['models']]
        empty = [] if ready else [s for s in servers if s['state'] == 'empty']
        keyed = [] if ready or empty else [s for s in servers if s['state'] == 'key']
        failed = [] if ready or empty or keyed else [s for s in servers if s['state'] == 'error']
        reasons = {language: _said(language, ready, empty, keyed, failed) for language in LANGUAGES}
        needs = ['data'] if empty else [] if ready else ['server']
        return {'ready': bool(ready), 'needs': needs, 'reason': reasons['en'], 'reasons': reasons}


MODELS = 'llm_models'
# What a caller asks before it offers the models here: each one with the server that has it, and the one used when a
# call names none. Free, and only on this computer (a local resource's operation).
MODELS_PULSE = {
    'party': 'System', 'name': MODELS, 'pulse_address': 'local://' + MODELS, 'tags': ['llm'], 'cost': 0,
    'description': 'The models the servers on this computer can answer with now, then those of the cloud vendors on the '
                   'owner\'s keys (marked cloud: a question to one goes to that company), and the one a call without a '
                   'model uses.',
    'input_schema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
    'output_schema': {'type': 'object', 'properties': {
        'models': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'provider': {'type': 'string'}, 'server': {'type': 'string'}, 'model': {'type': 'string'},
            'cloud': {'type': 'boolean'}}}},
        'default': {'type': 'object', 'properties': {'provider': {'type': 'string'}, 'model': {'type': 'string'}}},
        'reason': {'type': 'string'},
        'reasons': {'type': 'object', 'description': 'The reason in other languages: {language: text}.',
                    'additionalProperties': {'type': 'string'}}}},
    'mapping': {'models': 'models', 'default': 'default', 'reason': 'reason', 'reasons': 'reasons'},
}


# The longest one `llm_chat` call runs: a page's question waits 240 s at most, so a model still writing is stopped a
# little before that and the page can say why.
CALL_SECONDS = 240
ANSWER_BEFORE = 10


class LocalLLMPulser(LLMProvidersPulser):
    """`llm_chat` on the model servers running on this computer, one provider per server, and on the cloud vendors
    found on the owner's keys, one provider per vendor; `llm_models` lists them."""

    def __init__(self, *args, local_models: LocalModels, preferred_model: str = '', **kwargs):
        # Set before LLMProvidersPulser's own start-up, which already lists the providers to publish them.
        self.local_models = local_models
        self.preferred_model = preferred_model.strip() if isinstance(preferred_model, str) else ''
        super().__init__(*args, **kwargs)

    def provider_entries(self) -> List[Dict[str, Any]]:
        return [*self.local_models.provider_entries(), *super().provider_entries()]

    def http(self) -> httpx.Client:
        return self.local_models.client  # the one client that lists the servers also calls them

    def timeout_seconds(self, provider: Mapping[str, Any]) -> float:
        """A model on this computer has the owner's `longest_answer`, within what a call may take."""
        chat = getattr(self, 'local_chat', None)
        if provider.get('local') is not True or chat is None:
            return super().timeout_seconds(provider)
        return float(min(int(chat.setting('longest_answer')), CALL_SECONDS - ANSWER_BEFORE))

    def local_providers(self) -> List[Dict[str, Any]]:
        return [p for p in self.providers() if p.get('local') is True]

    def answering_providers(self) -> List[Dict[str, Any]]:
        """The providers a call may go to: the servers on this computer, then the cloud vendors on the owner's keys."""
        providers = self.providers()
        return [p for p in providers if p.get('local') is True] + [p for p in providers if p.get('cloud') is True]

    def site_key(self, provider: Mapping[str, Any]) -> str:
        """A cloud vendor's key, as the owner typed it in Local LLM's settings; a server here has none."""
        return self.local_models.cloud.key(provider['id']) if provider.get('cloud') is True else ''

    def site_choice(self) -> Dict[str, str]:
        """The preferred model where a server or vendor has it, else the first model of the first server found, else of
        the first cloud vendor."""
        providers = self.answering_providers()
        wanted = self.preferred_model
        for provider in providers:
            for model in provider['models']:
                if wanted and model['id'] in (wanted, wanted + ':latest'):
                    return {'provider': provider['id'], 'model': model['id']}
        return {'provider': providers[0]['id'], 'model': providers[0]['default_model']} if providers else {}

    def models(self) -> Dict[str, Any]:
        """`llm_models`: looked up afresh, since a person asks it when they are about to choose. A cloud model is marked
        so: a question to it goes to that company."""
        self.local_models.servers(refresh=True)
        self.local_models.cloud_servers(refresh=True)
        rows = [{'provider': p['id'], 'server': p['name'], 'model': m['id'], **({'cloud': True} if p.get('cloud') else {})}
                for p in self.answering_providers() for m in p['models']]
        status = {} if rows else self.local_models.status()
        return {'models': rows, 'default': self.site_choice(), 'reason': status.get('reason', ''),
                **({'reasons': status['reasons']} if status else {})}

    def fetch_pulse_payload(self, pulse_name: str, input_data: Dict[str, Any], pulse_definition: Dict[str, Any]) -> Dict[str, Any]:
        if pulse_name == MODELS:
            return self.models()
        return super().fetch_pulse_payload(pulse_name, input_data, pulse_definition)

    def resolve(self, input_data: Mapping[str, Any]):
        data = dict(input_data)
        if data.get('provider') == 'local':  # the one provider this pulser had before it served several servers
            data.pop('provider')
        model = data.get('model')
        if isinstance(model, str) and model.strip() and not self.local_models.has_model(model.strip()):
            self.local_models.servers(refresh=True)  # a model loaded or downloaded since the last look
        if not self.answering_providers():
            raise HTTPException(status_code=503, detail=self.local_models.status()['reason'])
        provider, chosen = super().resolve(data)
        if provider.get('local') is not True and provider.get('cloud') is not True:
            raise HTTPException(status_code=404, detail=f"{provider['name']} is called from your Terminal with your own key, "
                                                        "or through Local LLM once its owner adds a key on its Cloud tab.")
        return provider, chosen
