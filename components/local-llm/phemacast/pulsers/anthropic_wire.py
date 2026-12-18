"""How an `llm_chat` request reads and how the Claude Messages API writes it.

A request's system text and turns (`chat_messages`), the one page it asks the model to read (`page_to_read`), and the
Claude Messages API's templates: how it writes vendor-neutral message parts (phemacast.core.llm_content), the tool
that reads a page, and where the answer is. The LLM pulsers (llm_providers.py, and Local LLM's) read requests and
publish these templates for a Terminal that calls Claude with a viewer's own key; the site's Claude call
(claude_pulser.py `ClaudeChat`) sends them.
"""

from typing import Any, Dict, List, Mapping, Optional, Tuple


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


# How the Claude Messages API writes vendor-neutral message parts (phemacast.core.llm_content), and the tool that
# reads one web page. The LLM pulser publishes the same templates for a Terminal that calls Claude with a viewer's key.
ANTHROPIC_PARTS = {
    "text": {"type": "text", "text": "$text"},
    "imageData": {"type": "image", "source": {"type": "base64", "media_type": "$mediaType", "data": "$data"}},
    "imageUrl": {"type": "image", "source": {"type": "url", "url": "$url"}},
}
WEB_FETCH_MAX_CONTENT_TOKENS = 20000
# Reading the page first. Many sites draw their pages with scripts, so a read returns only a header or settings; the
# model may then search once for pages that show or describe that layout and read two of them. Claude's servers
# search and fetch, never this agent, and a read only reaches addresses already in the conversation.
WEB_FETCH_TOOL = [{"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 3,
                   "max_content_tokens": WEB_FETCH_MAX_CONTENT_TOKENS},
                  {"type": "web_search_20260209", "name": "web_search", "max_uses": 1}]
# Models that take the web fetch tool above (dynamic filtering); others are not offered page reading.
WEB_FETCH_PREFIXES = ("claude-fable-5", "claude-mythos-5", "claude-opus-5", "claude-sonnet-5",
                      "claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8", "claude-sonnet-4-6")
ANSWER_BLOCKS = {"list": "content", "match": {"type": "text"}, "field": "text", "after": {"type": "web_fetch_tool_result"}}


def reads_pages(model: str) -> bool:
    return isinstance(model, str) and model.startswith(WEB_FETCH_PREFIXES)


def web_fetch_variants(models: List[str]) -> List[Dict[str, Any]]:
    readers = [m for m in models if reads_pages(m)]
    return [{"models": readers, "field": "tools", "value": WEB_FETCH_TOOL}] if readers else []


def chat_messages(input_data: Mapping[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """The system text and the user/assistant turns of an `llm_chat` request.

    A request carries either `messages` (system turns are joined into the system text) or a single `prompt`;
    a separate `system` comes first. A user or assistant turn's content is text, or a list of text and picture
    parts (phemacast.core.llm_content), checked here: at most two pictures. ValueError for a malformed part."""
    from phemacast.core.llm_content import MAX_IMAGES, checked_part
    system = [_text(input_data.get("system"))] if _text(input_data.get("system")) else []
    turns: List[Dict[str, Any]] = []
    images = 0
    messages = input_data.get("messages")
    if isinstance(messages, list) and messages:
        for message in messages:
            if not isinstance(message, Mapping):
                continue
            role, raw = _text(message.get("role")).lower(), message.get("content")
            if isinstance(raw, list) and role != "system":
                if not raw:
                    continue
                images += sum(checked_part(part) == "image" for part in raw)
                turns.append({"role": "assistant" if role == "assistant" else "user", "content": [dict(part) for part in raw]})
                continue
            content = _text(raw)
            if not content:
                continue
            if role == "system":
                system.append(content)
            else:
                turns.append({"role": "assistant" if role == "assistant" else "user", "content": content})
    elif _text(input_data.get("prompt")):
        turns.append({"role": "user", "content": input_data["prompt"]})
    if images > MAX_IMAGES:
        raise ValueError(f"Send at most {MAX_IMAGES} pictures.")
    return "\n\n".join(system), turns


def page_to_read(input_data: Mapping[str, Any]) -> Optional[str]:
    """The one web page an `llm_chat` request asks the model to read (`web_fetch`: {"url"}), checked."""
    from phemacast.core.llm_content import https_url
    asked = input_data.get("web_fetch")
    if asked is None:
        return None
    if not isinstance(asked, Mapping) or set(asked) != {"url"}:
        raise ValueError('web_fetch names one page: {"url": "https://..."}.')
    return https_url(asked["url"])
