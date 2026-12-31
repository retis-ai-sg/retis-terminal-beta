"""Which LLM writes for a person: the site's model, the person's own key, or a model on the person's own computer.

A processor that writes text for a person lets the person choose the model and never holds a key (data_requests.py):
- `site`: an LLM agent's `llm_chat` pulse with the site's key, as a `model-data` item the person's Terminal pays for
  (or one the processor asks itself, when that agent shares its owner and costs it nothing);
- `own`: an `llm-generation` item the person's Terminal runs with the key it keeps; the key never reaches the processor;
- `local`: `llm_chat` on a program on the person's computer (Local LLM), free, through the Terminal.

`listing(supplied)` asks the person's Terminal what there is, in at most two rounds: every agent offering `llm_chat`
(with the providers it publishes and, for each, whether this window holds a key), and the programs on the computer that
run `llm_chat` and `llm_models`, then each one's models. `item` makes the call for one choice.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .data_requests import AGENTS, LLM_GENERATION, LOCAL_RESOURCES, MAX_GENERATION_TOKENS, MODEL_DATA

LLM_CHAT, LLM_MODELS = 'llm_chat', 'llm_models'
SOURCES = ('site', 'own', 'local')
AGENTS_ITEM, LOCAL_ITEM = 'llm-agents', 'llm-local'
MAX_LOCAL = 4
NAME = re.compile(r'[A-Za-z0-9_.:/@+-]{1,200}')
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['source', 'agent', 'model'], 'properties': {
    'source': {'enum': list(SOURCES)}, 'agent': {'type': 'string', 'minLength': 1, 'maxLength': 128},
    'provider': {'type': 'string', 'maxLength': 64}, 'model': {'type': 'string', 'minLength': 1, 'maxLength': 200}}}


def checked(choice: Any) -> Dict[str, str]:
    """A well-formed choice, or ValueError."""
    if not isinstance(choice, Mapping) or choice.get('source') not in SOURCES:
        raise ValueError('Choose the model that writes the answer.')
    values = {key: str(choice.get(key) or '').strip() for key in ('agent', 'provider', 'model')}
    if not values['agent'] or not NAME.fullmatch(values['model']) or (values['provider'] and not NAME.fullmatch(values['provider'])):
        raise ValueError('Choose the model that writes the answer.')
    if choice['source'] != 'local' and not values['provider']:
        raise ValueError('Choose the model that writes the answer.')
    return {'source': choice['source'], **values}


def item(item_id: str, choice: Mapping[str, str], messages: List[Dict[str, Any]], max_tokens: int = 2048) -> Dict[str, Any]:
    """One call on the chosen model, as a data-request item the person's Terminal answers."""
    tokens = max(1, min(int(max_tokens), MAX_GENERATION_TOKENS))
    if choice['source'] == 'own':
        return {'id': item_id, 'kind': LLM_GENERATION, 'agentId': choice['agent'], 'provider': choice['provider'],
                'model': choice['model'], 'messages': messages, 'maxTokens': tokens}
    parameters: Dict[str, Any] = {'messages': messages, 'model': choice['model'], 'max_tokens': tokens}
    if choice['source'] == 'site':
        parameters['provider'] = choice['provider']
    return {'id': item_id, 'kind': MODEL_DATA, 'agentId': choice['agent'], 'pulse': LLM_CHAT, 'parameters': parameters}


def text_of(entry: Any) -> Tuple[Optional[str], str]:
    """(the generated text, '') from a supplied answer, or (None, why it has none)."""
    if not isinstance(entry, Mapping):
        return None, 'no answer was returned'
    payload = entry.get('payload') if isinstance(entry.get('payload'), Mapping) else {}
    if entry.get('status') != 'completed' or payload.get('error'):
        return None, str(entry.get('error') or payload.get('error') or 'the model gave no answer')[:300]
    for key in ('text', 'response', 'content'):
        if isinstance(payload.get(key), str) and payload[key].strip():
            return payload[key], ''
    return None, 'the model gave no answer'


def _local_models_id(agent_id: str) -> str:
    return 'llm-models-' + hashlib.sha256(agent_id.encode()).hexdigest()[:20]


def listing(supplied: Mapping[str, Any]) -> Tuple[str, Any]:
    """('request', items) while the Terminal still has to say, else ('ready', {'site': [...], 'own': [...], 'local': [...]}),
    each choice {source, agent, provider, model, name, agentName} (site ones with `points`, own ones with `key`)."""
    needed = [entry for key, entry in ((AGENTS_ITEM, {'id': AGENTS_ITEM, 'kind': AGENTS, 'pulses': [LLM_CHAT]}),
                                       (LOCAL_ITEM, {'id': LOCAL_ITEM, 'kind': LOCAL_RESOURCES, 'pulses': [LLM_CHAT, LLM_MODELS]}))
              if key not in supplied]
    if needed:
        return 'request', needed
    local_found = supplied.get(LOCAL_ITEM) if isinstance(supplied.get(LOCAL_ITEM), Mapping) else {}
    resources = [row for row in local_found.get('resources') or [] if isinstance(row, Mapping)
                 and isinstance(row.get('agentId'), str)][:MAX_LOCAL] if local_found.get('status') == 'completed' else []
    model_items = [{'id': _local_models_id(row['agentId']), 'kind': MODEL_DATA, 'agentId': row['agentId'],
                    'pulse': LLM_MODELS, 'parameters': {}} for row in resources]
    missing = [entry for entry in model_items if entry['id'] not in supplied]
    if missing:
        return 'request', missing
    groups: Dict[str, List[Dict[str, Any]]] = {'site': [], 'own': [], 'local': []}
    found = supplied.get(AGENTS_ITEM) if isinstance(supplied.get(AGENTS_ITEM), Mapping) else {}
    for row in found.get('agents') or [] if found.get('status') == 'completed' else []:
        llm = row.get('llm') if isinstance(row, Mapping) and isinstance(row.get('llm'), Mapping) else None
        if not llm or row.get('local') or not isinstance(row.get('agentId'), str):
            continue
        agent_name = str(row.get('name') or 'LLM')[:80]
        site = llm.get('site') if isinstance(llm.get('site'), Mapping) else {}
        for provider in llm.get('providers') or []:
            if not isinstance(provider, Mapping) or not isinstance(provider.get('id'), str):
                continue
            for model in provider.get('models') or []:
                if not isinstance(model, Mapping) or not isinstance(model.get('id'), str) or not NAME.fullmatch(model['id']):
                    continue
                base = {'agent': row['agentId'], 'agentName': agent_name, 'provider': provider['id'],
                        'providerName': str(provider.get('name') or provider['id'])[:80], 'model': model['id'],
                        'name': str(model.get('name') or model['id'])[:80]}
                if provider['id'] == site.get('provider'):
                    groups['site'].append({'source': 'site', **base, 'default': model['id'] == site.get('model'),
                                           **({'points': model['points']} if isinstance(model.get('points'), (int, float)) else {})})
                groups['own'].append({'source': 'own', **base, 'key': provider.get('ownKey') is not False})
    for row, entry in zip(resources, model_items):
        answer = supplied.get(entry['id']) if isinstance(supplied.get(entry['id']), Mapping) else {}
        payload = answer.get('payload') if answer.get('status') == 'completed' and isinstance(answer.get('payload'), Mapping) else {}
        for model in (payload.get('models') or [])[:40]:
            if isinstance(model, Mapping) and isinstance(model.get('model'), str) and NAME.fullmatch(model['model']):
                groups['local'].append({'source': 'local', 'agent': row['agentId'], 'agentName': str(row.get('name') or 'Local LLM')[:80],
                                        'provider': str(model.get('provider') or '')[:64], 'model': model['model'],
                                        'name': model['model'][:80], 'server': str(model.get('server') or '')[:80]})
    groups['site'].sort(key=lambda c: (not c['default'], c['name']))
    return 'ready', groups


__all__ = ['LLM_CHAT', 'LLM_MODELS', 'SCHEMA', 'SOURCES', 'checked', 'item', 'listing', 'text_of']
