"""Consent before a person's request reaches an outside AI provider.

App Review Guideline 5.1.2(i) (2025-11): an app must say clearly when it shares personal data with a third-party AI,
and get the person's explicit permission before it does. The agent that turns a person's request into a model call owns
that step, not the container that shows its view:

- its view asks once, naming the provider and what is sent, before the first call, and keeps the answer where the
  person's other choices for that view live (the Phema parameter ``ai_consent``, kept by the Terminal);
- every call carries the answer (``ai_consent``), as every call carries its full inputs;
- the agent makes, or asks the Terminal to make, a call to an outside provider only when the call carries consent for
  that provider at the current ``VERSION``; otherwise it answers ``required(...)`` and sends nothing.

A model on the person's own computer shares nothing with anyone, and needs no consent. Raising ``VERSION`` (when what
is sent or who receives it changes) asks everyone again.
"""
from __future__ import annotations

import copy
import re
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Mapping, Optional

VERSION = 1
PARAMETER = 'ai_consent'
STATUS = 'consent-required'
MAX_RECORDS = 8
PROVIDER_PATTERN = '^[A-Za-z0-9_-]{1,64}$'
# The names a person knows the providers by. A provider not listed here is named by its id.
PROVIDER_NAMES = {'anthropic': 'Anthropic', 'claude': 'Anthropic', 'openai': 'OpenAI', 'gemini': 'Google',
                  'google': 'Google', 'bedrock': 'Amazon Bedrock', 'mistral': 'Mistral AI', 'deepseek': 'DeepSeek',
                  'xai': 'xAI', 'groq': 'Groq', 'openrouter': 'OpenRouter'}
# Providers that are one company under two ids: consent given for one holds for the other.
SAME_COMPANY = {'claude': 'anthropic', 'gemini': 'google'}

RECORD = {'type': 'object', 'additionalProperties': False, 'required': ['provider', 'version'],
          'properties': {'provider': {'type': 'string', 'pattern': PROVIDER_PATTERN},
                         'version': {'type': 'integer', 'minimum': 1, 'maximum': 1000},
                         'at': {'type': 'string', 'maxLength': 40}}}
# The parameter, in a Phema's parameter schema and in an operation's input schema alike.
SCHEMA = {'type': 'array', 'title': 'AI consent', 'maxItems': MAX_RECORDS, 'items': RECORD}
# The agent card's meta field naming the outside company that writes an agent's answers: a provider id, or null for a
# model on a local server (phemacast/persona_training marks it on a Persona's card). A caller can then ask the person
# before its first call instead of learning the provider from a refused one.
CARD_META = 'persona_ai_provider'


def schema() -> Dict[str, Any]:
    return copy.deepcopy(SCHEMA)


def company(provider: Any) -> str:
    value = str(provider or '').strip().lower()
    return SAME_COMPANY.get(value, value)


def provider_name(provider: Any) -> str:
    value = str(provider or '').strip()
    return PROVIDER_NAMES.get(value.lower(), value)


def granted(consents: Any, provider: Any) -> bool:
    """Whether `consents` (the ``ai_consent`` records a call carries) hold the current consent for `provider`."""
    wanted = company(provider)
    if not wanted or not isinstance(consents, list):
        return False
    return any(isinstance(row, Mapping) and company(row.get('provider')) == wanted
               and type(row.get('version')) is int and row['version'] >= VERSION for row in consents[:MAX_RECORDS])


def needed(source: Any, provider: Any, consents: Any) -> bool:
    """Whether a call would reach an outside provider without consent. ``local`` models (on the person's own
    computer) never need it."""
    return str(source or '') != 'local' and not granted(consents, provider)


def required(provider: Any, **base: Any) -> Dict[str, Any]:
    """The answer instead of a model call: what the view needs to ask the person, with nothing sent."""
    return {**base, 'status': STATUS,
            'consent': {'provider': company(provider), 'providerName': provider_name(provider), 'version': VERSION}}


def record(provider: Any, at: Optional[str] = None) -> Dict[str, Any]:
    """One consent record, as a view keeps it after the person agrees."""
    return {'provider': company(provider), 'version': VERSION,
            'at': at or datetime.now(timezone.utc).isoformat(timespec='seconds')}


def grant(consents: Any, provider: Any, at: Optional[str] = None) -> list:
    """`consents` with the current consent for `provider` (an earlier one for it replaced)."""
    rows = [dict(row) for row in (consents if isinstance(consents, list) else [])
            if isinstance(row, Mapping) and company(row.get('provider')) != company(provider)]
    return [*rows, record(provider, at)][-MAX_RECORDS:]


def withdraw(consents: Any, provider: Any) -> list:
    return [dict(row) for row in (consents if isinstance(consents, list) else [])
            if isinstance(row, Mapping) and company(row.get('provider')) != company(provider)]


# Model servers on the person's or the operator's own machine: nothing reaches an outside company.
LOCAL_PROVIDERS = {'ollama', 'lmstudio', 'lm_studio', 'vllm', 'llamacpp', 'llama_cpp', 'local'}
# Whose models a model id names, for an agent that calls a model through an LLM pulser and names only the model.
MODEL_COMPANIES = (('claude', 'anthropic'), ('gpt', 'openai'), ('o1', 'openai'), ('o3', 'openai'), ('o4', 'openai'),
                   ('gemini', 'google'), ('mistral', 'mistral'), ('deepseek', 'deepseek'), ('grok', 'xai'))
DIRECT = {'claude': 'anthropic', 'anthropic': 'anthropic', 'openai': 'openai', 'codex_cli': 'openai', 'gemini': 'google',
          'google': 'google', 'bedrock': 'bedrock'}


def provider_of(llm: Any) -> Optional[str]:
    """The outside company an agent's model settings send requests to, or None for a model on a local server.

    ``ai_provider`` in the settings names it outright (the honest choice when a pulser's model id says nothing);
    otherwise the provider, then the model id, tells it. A pulser whose model is unknown is named by its id."""
    if not isinstance(llm, Mapping):
        return None
    if llm.get('ai_provider'):
        named = company(llm['ai_provider'])
        return None if named in LOCAL_PROVIDERS else named
    provider = str(llm.get('provider') or '').strip().lower()
    if provider in LOCAL_PROVIDERS or 'ollama' in provider:
        return None
    if provider in DIRECT:
        return DIRECT[provider]
    model = str(llm.get('model') or '').strip().lower().rsplit('/', 1)[-1]
    found = next((name for prefix, name in MODEL_COMPANIES if model.startswith(prefix)), None)
    if found:
        return found
    base = str(llm.get('base_url') or llm.get('endpoint') or '')
    if provider != 'llm_pulser' and any(host in base for host in ('://127.0.0.1', '://localhost', '://[::1]')):
        return None
    return provider or None


def card_provider(meta: Any) -> Optional[str]:
    """The outside company an agent's card meta names in CARD_META, or None when it names none, names a local model or
    holds anything but a provider id. The card is the agent's own word: it may only make a caller ask the person
    sooner, never stand in for the agent's own check before a call."""
    value = meta.get(CARD_META) if isinstance(meta, Mapping) else None
    if not isinstance(value, str) or not re.fullmatch(PROVIDER_PATTERN, value):
        return None
    return company(value)


def ask_first(provider: Any) -> str:
    return 'Agree to send this to ' + provider_name(provider) + ' first: nothing was sent.'


def providers(consents: Any) -> Iterable[str]:
    return [company(row.get('provider')) for row in (consents if isinstance(consents, list) else [])
            if isinstance(row, Mapping) and type(row.get('version')) is int and row['version'] >= VERSION]
