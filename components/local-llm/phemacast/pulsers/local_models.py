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

`LocalLLMPulser` is an `LLMProvidersPulser` (llm_providers.py) whose local providers are the servers that answer now,
one provider per server. A call goes to the server that lists the requested model; with no model named, to the
preferred model or the first one found. Vendor providers in its configuration are published for the viewer's own key only and never called here.
"""
from __future__ import annotations

import re
import threading
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterable, List, Mapping, Optional

import httpx
from fastapi import HTTPException

from phemacast.pulsers.llm_providers import LOOPBACK, LLMProvidersPulser
from phemacast.pulsers.local_servers import KNOWN_SERVERS, default_url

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


class LocalModels:
    """The model servers that answer on this computer, asked again at most every `cache_seconds`."""

    def __init__(self, servers: Iterable[Mapping[str, Any]] = (), *, scan: bool = True, client: Optional[httpx.Client] = None,
                 cache_seconds: float = CACHE_SECONDS, probe_seconds: float = PROBE_SECONDS,
                 known: Optional[Mapping[str, Mapping[str, Any]]] = None):
        """`servers`: addresses the user added. `known`: per known server id, `enabled` (false: never asked) and its
        `url` when it runs on another address than its usual one (loopback only; anything else keeps the usual)."""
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

    def provider_entries(self, refresh: bool = False) -> List[Dict[str, Any]]:
        """One `LLMProvidersPulser` provider per server that has models: OpenAI-compatible, on loopback, free."""
        return [{'id': server['id'], 'name': server['name'], 'adapter': 'openai-chat', 'local': True,
                 'base_url': server['url'], 'max_tokens_field': 'max_tokens', 'points': 0,
                 'models': [{'id': model, 'name': model, 'points': 0} for model in server['models']]}
                for server in self.servers(refresh) if server['models']]

    def details(self) -> Dict[str, Any]:
        """What the settings form shows beside each server (prompits.components.health `details`): each usual server's
        state by its own id, each added server's by its address, and the models found, to suggest as the default."""
        servers = self.servers()
        groups = {candidate['slot']: {'state': 'off', 'count': 0} for candidate in self.candidates() if candidate['slot']}
        items = {entry['url']: {'state': 'off', 'count': 0} for entry in self.added}
        for server in servers:
            state = {'state': server['state'], 'count': len(server['models'])}
            if server['slot']:
                groups[server['slot']] = {**state, 'name': server['name']}
            else:
                items[server['url']] = state
        models = list(dict.fromkeys(model for server in servers for model in server['models']))[:MAX_MODELS]
        return {'groups': groups, 'items': {'servers': items}, 'suggestions': {'model': models}}

    def has_model(self, model: str) -> bool:
        return any(model in server['models'] for server in self.servers())

    def status(self) -> Dict[str, Any]:
        """For the component health check: ready when some server has a model; `needs` data when servers run with
        none, and a server when none runs or none it may use answers (Retis MAS Manager then says so rather than
        Starting, then Unhealthy); a short line naming what was found, in English (`reason`) and in each of LANGUAGES
        (`reasons`)."""
        servers = self.servers()
        ready = [s for s in servers if s['models']]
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
    'description': 'The models the servers on this computer can answer with now, and the one a call without a model uses.',
    'input_schema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
    'output_schema': {'type': 'object', 'properties': {
        'models': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'provider': {'type': 'string'}, 'server': {'type': 'string'}, 'model': {'type': 'string'}}}},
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
    """`llm_chat` on the model servers running on this computer, one provider per server, and `llm_models` listing them."""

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

    def site_choice(self) -> Dict[str, str]:
        """The preferred model where a server has it, else the first model of the first server found."""
        local = self.local_providers()
        wanted = self.preferred_model
        for provider in local:
            for model in provider['models']:
                if wanted and model['id'] in (wanted, wanted + ':latest'):
                    return {'provider': provider['id'], 'model': model['id']}
        return {'provider': local[0]['id'], 'model': local[0]['default_model']} if local else {}

    def models(self) -> Dict[str, Any]:
        """`llm_models`: looked up afresh, since a person asks it when they are about to choose."""
        self.local_models.servers(refresh=True)
        rows = [{'provider': p['id'], 'server': p['name'], 'model': m['id']} for p in self.local_providers() for m in p['models']]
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
        if not self.local_providers():
            raise HTTPException(status_code=503, detail=self.local_models.status()['reason'])
        provider, chosen = super().resolve(data)
        if provider.get('local') is not True:
            raise HTTPException(status_code=404, detail=f"{provider['name']} is called from your Terminal with your own key, not through Local LLM.")
        return provider, chosen
