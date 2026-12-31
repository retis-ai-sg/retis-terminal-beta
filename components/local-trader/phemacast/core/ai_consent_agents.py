"""For an agent that calls a model: which outside company its model settings send requests to (`provider_of`), and
what it answers until the person agrees to send them there (`ask_first`). The consent records themselves are
`phemacast.core.ai_consent`'s.
"""
from __future__ import annotations

from typing import Any, Optional, Mapping

from .ai_consent import company, provider_name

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


def ask_first(provider: Any) -> str:
    return 'Agree to send this to ' + provider_name(provider) + ' first: nothing was sent.'
