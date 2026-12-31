#!/usr/bin/env python3
"""Local LLM pulser on this computer; the user's Terminal finds it by Bonjour and uses it at once.

Two ways to answer `llm_chat`:
- a model on this computer: any model server running here that speaks the OpenAI-compatible API. Ollama, LM Studio,
  vLLM, llama.cpp, Jan, GPT4All, Text Generation WebUI, KoboldCpp, Xinference, Docker Model Runner, SGLang and exo
  are found on their usual ports, and others can be added by URL (`--server`, loopback only). A call goes to the
  server that has the requested model; with none named, to the preferred model (`--model`) or the first one found.
  No key and no vendor: the prompt stays on this computer. Models are downloaded or loaded in the server itself.
- a cloud vendor on the owner's own key (release 0.3.5, Alvin, 2026-12-29, the exception in AGENTS.md): Anthropic,
  OpenAI, xAI, Amazon Bedrock and OpenRouter, each key typed on the Cloud tab of Retis MAS Manager's settings for Local
  LLM. It is read from the component's settings file into memory at start, never into llm.json, and goes only to its
  vendor's own host. A question to a cloud model goes to that company, and the owner's account with it pays.
- the user's own vendor key: the pulser publishes each vendor's API description (Anthropic, OpenAI), and the
  user's Terminal calls the vendor itself with the key kept in Terminal settings → LLM keys. That key never
  reaches this pulser.

It also serves Local Chat (本機對話, phemacast/llm_chat): each person's own conversations with the models here, from
this computer or a paired phone, answered in turn and kept in the state folder, and its administrators' page
(phemacast/pulsers/local_chat.py). Every device Local LLM is switched on for may use it the same way; the admin page's
operations go under Retis MAS Manager's `Manager: Configure`.

    python3 scripts/run_local_llm.py --state <folder> [--port N] [--model qwen3:8b]
        [--server http://127.0.0.1:9000/v1 ...] [--health-port N]

`--server` replaces the added servers kept in the state folder, and `--model` the preferred model. Without them, the
servers, the default model and whether the usual ports are asked come from the settings chosen in Retis MAS Manager,
whose form lists only the model servers found on this computer and the models they have (release 0.3.5).
"""
import argparse
import asyncio
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prompits.components.logs import configure_logging  # noqa: E402  every start's log format, set before it serves
NAME = 'Local LLM'
SITE_CONFIG = ROOT / 'phemacast/configs/llm.pulser'
OLD_DEFAULT_SERVER = 'http://127.0.0.1:11434/v1'  # the one server this pulser used before it looked for several
# What AI apps on this computer are told about the two pulses they may call at /mcp (phemacast.network.mcp).
MCP_PULSES = {
    'llm_models': 'The models the model servers on this computer (Ollama, LM Studio, vLLM, llama.cpp and others) can '
                  'answer with now, then those of the cloud vendors on the owner\'s keys (marked `cloud`), and the one a '
                  'chat without a model uses.',
    'llm_chat': 'Ask a model from llm_models: give `prompt` or `messages`, and optionally a `model` and `max_tokens`. '
                'With a model on this computer the prompt and the answer stay on this computer; with a cloud model '
                '(marked `cloud`) they go to that company.',
}


def prepare(state, port, *, model=None, servers=None):
    from phemacast.network.configure import configure, upgrade, write, use_port
    from phemacast.pulsers.local_models import MODELS, loopback_url
    from prompits.components import settings as component_settings
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / 'llm.json'
    if not path.exists():
        configure(path, port=port, name=NAME, kind='llm', execute=True, pulses=['llm_chat', MODELS])
    document = json.loads(path.read_text())
    use_port(document['local_network'], port)  # the port given, else its last while free, else any
    upgrade(document['local_network'])
    if MODELS not in document['local_network'].setdefault('pulses', []):  # shared since the pulser lists its models
        document['local_network']['pulses'].append(MODELS)
    local = document.setdefault('local_models', {'servers': [], 'model': '', 'scan': True})
    old = document.pop('local_model', None)
    if isinstance(old, dict):  # one server and one model before: an added server unless it was Ollama's default
        server = loopback_url(old.get('server'))
        if server and server != OLD_DEFAULT_SERVER and server not in [s['url'] for s in local['servers']]:
            local['servers'].append({'url': server})
        local['model'] = local.get('model') or str(old.get('model') or '')
    # What the user set in Retis MAS Manager (prompits.components.settings), unless the command line names it. A
    # server there that is not on this computer is left out rather than stopping the component.
    chosen = component_settings.read(state)
    if servers is None and isinstance(chosen.get('servers'), list):
        local['servers'] = [{'url': url} for url in dict.fromkeys(filter(None, map(loopback_url, chosen['servers'])))]
    if model is None and isinstance(chosen.get('model'), str):
        model = chosen['model']
    if isinstance(chosen.get('scan'), bool):
        local['scan'] = chosen['scan']
    local['known'] = known_servers(local.get('known'), chosen)
    off = cloud_off(local.get('cloud_off'), chosen)  # the cloud vendors switched off, kept only when there are any
    if off:
        local['cloud_off'] = off
    else:
        local.pop('cloud_off', None)
    if servers is not None:
        urls = [loopback_url(url) for url in servers]
        if not all(urls):
            raise ValueError('A model server must be an http address on this computer, such as http://127.0.0.1:8000/v1.')
        local['servers'] = [{'url': url} for url in dict.fromkeys(urls)]
    if model is not None:
        local['model'] = model.strip()
    write(path, document)
    return path


def known_servers(kept, chosen):
    """What the owner chose for each usual server, kept here: {id: {"enabled": false, "url": another address}}, only
    what differs from its usual (release 0.3.5). The Manager's Model servers list lists only the servers found and saves
    only the rows the owner changed (`model_servers`), applied over what was kept; the settings from before, one row per
    usual server (`<id>_on`, `<id>_url`), are applied first while they are still saved (until the form is next saved).
    A server that isn't usual, or an address not on this computer, is left out rather than stopping the component."""
    from phemacast.pulsers.local_models import KNOWN_SERVERS, loopback_url
    from phemacast.pulsers.local_servers import default_url
    usual = {server['id']: server for server in KNOWN_SERVERS}
    known = {key: dict(value) for key, value in (kept or {}).items() if key in usual and isinstance(value, dict)}
    rows = [{'server': key, **({'on': chosen[key + '_on']} if isinstance(chosen.get(key + '_on'), bool) else {}),
             **({'url': chosen[key + '_url']} if key + '_url' in chosen else {})} for key in usual]
    rows += [row for row in chosen.get('model_servers') or [] if isinstance(row, dict)]
    for row in rows:
        key = row.get('server')
        if key not in usual:
            continue
        entry = known.setdefault(key, {})
        if isinstance(row.get('on'), bool):
            entry['enabled'] = row['on']
        url = loopback_url(row.get('url'))
        if url:
            entry['url'] = url
    for key, entry in list(known.items()):  # only what differs from the usual
        if entry.get('enabled') is not False:
            entry.pop('enabled', None)
        if loopback_url(entry.get('url')) in ('', default_url(usual[key])):
            entry.pop('url', None)
        if not entry:
            known.pop(key)
    return known


def cloud_off(kept, chosen):
    """The cloud vendors the owner switched off, kept here (no key: those stay in the component's settings file). The
    Cloud vendors list saves only the rows the owner changed (`cloud_vendors`), applied over what was kept."""
    from phemacast.pulsers.local_servers import CLOUD_VENDORS
    vendors = [vendor['id'] for vendor in CLOUD_VENDORS]
    off = {item for item in kept or [] if item in vendors}
    for row in chosen.get('cloud_vendors') or []:
        if isinstance(row, dict) and row.get('vendor') in vendors and isinstance(row.get('on'), bool):
            (off.discard if row['on'] else off.add)(row['vendor'])
    return [vendor for vendor in vendors if vendor in off]


def cloud_vendors(state, document, client=None):
    """The cloud vendors on the owner's keys, as typed on Local LLM's Cloud tab (release 0.3.5): each key read from the
    component's settings file into memory only, never into llm.json, a log or a reply."""
    from phemacast.pulsers.local_models import CloudVendors
    from phemacast.pulsers.local_servers import CLOUD_VENDORS
    from prompits.components import settings as component_settings
    chosen = component_settings.read(state)
    return CloudVendors({vendor['id']: chosen.get(vendor['id'] + '_key') for vendor in CLOUD_VENDORS},
                        region=str(chosen.get('bedrock_region') or ''), client=client,
                        off=(document.get('local_models') or {}).get('cloud_off') or [])


def pulser_config(document):
    """The pulser's configuration: each vendor for own-key calls only. The local servers are found while it runs."""
    site = json.loads(SITE_CONFIG.read_text())
    providers = []
    for vendor in site['providers']:
        vendor = copy.deepcopy(vendor)
        vendor.pop('key_env', None)  # this pulser has no vendor key; the Terminal calls with the user's own
        providers.append(vendor)
    from phemacast.pulsers.local_models import MODELS_PULSE
    pulses = copy.deepcopy(site['supported_pulses']) + [copy.deepcopy(MODELS_PULSE)]
    for pulse in pulses:
        # Free: the models run on this computer. The site's price, by tokens too, stays the site's.
        pulse.pop('cost_calculation', None)
        pulse.update(cost=0, cost_points=0)
    from phemacast.llm_chat.contracts import ADMIN_OPERATIONS, PULSE_DEFINITION, STREAM
    pulses.append(copy.deepcopy(PULSE_DEFINITION))
    # Every device Local LLM is switched on for uses all of it, as every shared component is used in the open version
    # (Retis MAS Manager, Alvin, 2026-12-06): no permission groups. Local Chat's owner-only operations go under the
    # Manager's `Manager: Configure`: this computer and the owner's own account through Plaza. A `devices` key a
    # configuration kept from before is dropped. Its stream asks a question, so it is a write (`write_streams`).
    network = {key: value for key, value in document['local_network'].items() if key not in ('permission_groups', 'devices')}
    network['admin_operations'] = list(ADMIN_OPERATIONS)
    network['write_streams'] = [STREAM]
    # A model on this computer may take minutes to answer; it is stopped a little sooner, with the reason.
    from phemacast.pulsers.local_models import CALL_SECONDS
    network['operation_seconds'] = {'llm_chat': CALL_SECONDS}
    return {'name': NAME, 'host': '127.0.0.1', 'port': network['port'], 'plaza_url': '', 'role': 'pulser',
            'description': 'LLM chat with the models on this computer (Ollama, LM Studio, vLLM, llama.cpp and others), '
                           'with cloud vendors on its owner\'s keys, or with your own vendor key from your Terminal.',
            'default_points': 0, 'max_tokens': site.get('max_tokens', 8192),
            'providers': providers, 'supported_pulses': pulses, 'local_network': network}


def local_models(document, client=None, cloud=None):
    from phemacast.pulsers.local_models import LocalModels
    local = document.get('local_models') or {}
    return LocalModels(local.get('servers') or [], scan=local.get('scan', True) is not False, client=client,
                       known=local.get('known') or {}, cloud=cloud)


# The canonical models Local Chat's news and web search ask the person's Terminal for (phemacast/llm_chat/tools.py): a
# stock's news, the person's news feeds, and web results.
CHAT_MODELS = {'news': 'research.news.v1', 'feed': 'research.news_feed.v1', 'web': 'research.web_results.v1'}
# The kinds of fact Local Chat's memory keeps about a person (release 0.3 #5): an investor's, shipped as data beside this
# launcher. Without the file, memory keeps notes only.
MEMORY_KINDS = ROOT / 'attas/configs/local_chat/memory_kinds.json'


def memory_kinds(path=MEMORY_KINDS):
    from phemacast.llm_chat.memory import kinds_from
    return kinds_from(json.loads(Path(path).read_text()) if Path(path).is_file() else None)


def build(path, *, client=None, computer=None, clients=None):
    from phemacast.llm_chat.contracts import STREAM
    from phemacast.llm_chat.release import local_publication
    from phemacast.network.client import LocalClients
    from phemacast.network.pulser import install_pulser_local
    from phemacast.pulsers.local_chat import LocalChat
    from phemacast.pulsers.local_models import LocalLLMPulser
    document = json.loads(Path(path).read_text())
    models = local_models(document, client, cloud_vendors(Path(path).parent, document, client))
    config = pulser_config(document)
    pulser = LocalLLMPulser(config=config, auto_register=False, local_models=models,
                            preferred_model=(document.get('local_models') or {}).get('model') or '')
    state = Path(path).parent
    chat = LocalChat(pulser, state, computer=computer, models=CHAT_MODELS, kinds=memory_kinds())
    pulser.local_chat = chat
    # Local Chat keeps long documents' passages in Local AssetStorage on this computer, found by Bonjour once serve()
    # starts looking (phemacast/llm_chat/documents.py AssetLink); nothing assumes it runs.
    pulser.local_clients = clients if clients is not None else LocalClients()
    # The Local Chat view and Phema, captured in the state folder (outside the checkout).
    views, phemas = local_publication(pulser, config['local_network'], state / 'view-releases')
    resource = install_pulser_local(pulser, views=views, phemas=phemas, handlers=chat.handlers(),
                                    streams={STREAM: chat.stream})
    from phemacast.network.mcp import install_mcp, pulse_tools
    install_mcp(resource, pulse_tools(pulser, MCP_PULSES))  # AI apps on this computer, at /mcp
    return pulser, resource, models


def health(models, chosen=None, refresh=False):
    from prompits.components.health import health_payload
    # `refresh`: the owner pressed Refresh on the settings form, so the servers are asked again now.
    details = models.details(chosen, refresh=refresh)
    status = models.status()
    # The servers found and the models they have, as Retis MAS Manager's settings form lists them (release 0.3.5);
    # `chosen`: the default and embedding models saved, shown as not found when no server has them now.
    return health_payload(ready=status['ready'], version='', reason=status['reason'], needs=status['needs'],
                          reasons=status['reasons'], details=details)


def chosen_models(pulser):
    """The default model and the embedding model chosen now (Local Chat's admin page may have changed them)."""
    chat = getattr(pulser, 'local_chat', None)
    return {'model': pulser.preferred_model, 'embedding_model': str(chat.setting('embedding_model') or '') if chat else ''}


async def serve(path, health_port=None):
    from phemacast.llm_chat.documents import AssetLink
    from prompits.components.health import serve_health
    pulser, resource, models = build(path)
    await resource.start()
    clients = pulser.local_clients
    try:
        await clients.start()
    except Exception:  # noqa: BLE001  no Bonjour here: documents are read only when they fit whole
        clients = None
    if clients is not None:
        pulser.local_chat.use_link(AssetLink(clients, asyncio.get_running_loop()))
    checker = await serve_health(health_port, lambda refresh=False: health(models, chosen_models(pulser), refresh=refresh)) \
        if health_port else None
    try:
        await resource.task
    finally:
        if checker:
            checker.close()
        await resource.close()
        pulser.local_chat.close()
        if clients is not None:
            await clients.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--port', type=int, help='The port to listen on (127.0.0.1); default: its last port while free, else any free port.')
    parser.add_argument('--model', help='The model to use when a call names none, if a server has it.')
    parser.add_argument('--server', action='append', metavar='URL',
                        help='An OpenAI-compatible model server on this computer beyond the usual ports (repeatable).')
    parser.add_argument('--health-port', type=int, help='Answer the component health check on 127.0.0.1 at this port.')
    args = parser.parse_args()
    configure_logging()  # a time and a level on every record (Retis MAS Manager → Logs, Last error)
    asyncio.run(serve(prepare(args.state, args.port, model=args.model, servers=args.server), args.health_port))
