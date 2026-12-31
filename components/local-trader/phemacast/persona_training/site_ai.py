"""A site's own AI, free to the people who ask it.

Alvin, 2026-12-08 (points pricing): "the site AI should always 0 and indicate it is AI and not a recommendation. A
licensed analyst can charge it." A Persona is the site's AI when its settings say so::

    "site_ai": {"daily": 30, "pulses": ["..."]}

The site renders that for each Persona it runs. Then:

- What it writes costs 0 points, the model's tokens included: its AI pulses (PULSES, and the settings' own `pulses`)
  are published free, and its model is asked as the Persona itself, so the site pays for it (`own_call`).
- Each account may ask it `daily` questions a day (UTC). An answer in steps uses many model calls and counts as STEPS.
  The site's owner and the Persona's own work are not limited, and a question that gets no answer is given back. The
  count is kept in memory only: an agent keeps no durable record of who asked what, so a restart starts it again.
- Every answer says it was written by AI and is not a recommendation (NOTE). Under an answer on the Persona Ask page,
  the Persona's own `answer_disclaimer` says it in its owner's words when it has one.
- Its card says so (META), so a page can show Free and the daily limit before a question is asked.

A Persona without the setting, such as a licensed analyst's or another person's, keeps its own prices.
"""
from __future__ import annotations

import contextlib
import contextvars
import threading
import time
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, NamedTuple, Optional

from phemacast.core import ai_consent

KEY = 'site_ai'
META = 'persona_site_ai'
DAILY, MOST_DAILY, STEPS = 30, 1000, 3
DAY_SECONDS = 86400

# What a Persona writes with its model in one call, each counted as one question.
TEXT_PULSES = frozenset({'conversation', 'reaction', 'articles_summary', 'articles_comment', 'content_research'})
# Free too: the pages' questions and jobs, counted where they are asked (PersonaTraining.pulse), and a comment's two
# steps, in which no model runs.
PULSES = TEXT_PULSES | {'persona_ask', 'persona_job_answer', 'comment_summary_prompt', 'comment_rag'}

NOTE = {
    'en': 'Written by AI. Not a recommendation.',
    'zh-Hant': '由 AI 撰寫，並非建議。',
    'zh-Hans': '由 AI 撰写，并非建议。',
    'ja': 'AI が作成したもので、推奨ではありません。',
    'es': 'Escrito por IA. No es una recomendación.',
    'fr': 'Rédigé par une IA. Ce n’est pas une recommandation.',
}
# The Persona Ask page shows these in the viewer's language (view/messages.mjs).
REACHED = "The site's AI answers each account {0} questions a day. Ask again tomorrow."
STEPS_LEFT = 'An answer in steps counts as {0} questions, and you have {1} left today. Ask it as a quick question.'

_PRICE_KEYS = ('plaza_point_cost', 'plaza_points', 'point_cost', 'price_points', 'points')


class Settings(NamedTuple):
    daily: int
    pulses: FrozenSet[str]   # the Persona's own AI pulses, beside PULSES


def settings(config: Any) -> Optional[Settings]:
    """What a Persona's settings say of it as the site's AI, or None when it is not."""
    config = config if isinstance(config, Mapping) else {}
    value = config.get(KEY)
    if not isinstance(value, Mapping):
        return None
    daily = value.get('daily', DAILY)
    daily = daily if type(daily) is int and 1 <= daily <= MOST_DAILY else DAILY
    own = value.get('pulses')
    return Settings(daily, frozenset(name for name in own if isinstance(name, str) and name) if isinstance(own, (list, tuple)) else frozenset())


def of(persona: Any) -> Optional[Settings]:
    return settings(getattr(persona, 'raw_config', None))


def _named(pulse: Mapping[str, Any]) -> str:
    return str(pulse.get('pulse_name') or pulse.get('name') or '')


def _priced(pulse: Mapping[str, Any]) -> bool:
    pricing = pulse.get('pricing') if isinstance(pulse.get('pricing'), Mapping) else {}
    prices = [pulse.get(key) for key in ('cost', 'cost_points', *_PRICE_KEYS)] + [pricing.get('plaza_points')]
    return any(isinstance(price, (int, float)) and price > 0 for price in prices)


def _free(pulse: Mapping[str, Any]) -> Dict[str, Any]:
    """The pulse at no points, as open as it was: a price is what let any account ask it, so one that had a price is now
    `public` (prompits.core.plaza_approved_access.published_practice), and one that was free and closed stays closed.
    Also in a definition it carries, which Plaza reads."""
    result = {key: value for key, value in pulse.items() if key not in ('billing', 'price')}
    result.update({key: 0 for key in _PRICE_KEYS if key in result})
    if _priced(pulse):
        result['public'] = True
    result.update(cost=0, cost_points=0, pricing={'plaza_points': 0, 'unit': 'call'},
                  cost_calculation={'type': 'fixed', 'points': 0, 'currency': 'plaza_point', 'unit': 'call'})
    if isinstance(pulse.get('pulse_definition'), Mapping):
        result['pulse_definition'] = _free({key: value for key, value in pulse['pulse_definition'].items() if key != 'pulse_definition'})
    return result


def free_pulses(pulses: List[Dict[str, Any]], config: Any) -> List[Dict[str, Any]]:
    """The Persona's pulse list with its AI pulses free, when it is the site's AI; else the list as it is."""
    chosen = settings(config)
    if chosen is None:
        return pulses
    covered = PULSES | chosen.pulses
    return [_free(pulse) if isinstance(pulse, Mapping) and _named(pulse) in covered else pulse for pulse in pulses]


class Reached(RuntimeError):
    """This account has asked the site's AI all it may today."""


class Daily:
    """How many questions each account asked today (UTC), in memory."""

    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock, self._lock, self._day, self._asked = clock, threading.Lock(), -1, {}

    def take(self, who: str, count: int, most: int) -> 'Hold':
        with self._lock:
            day = int(self.clock() // DAY_SECONDS)
            if day != self._day:
                self._day, self._asked = day, {}
            asked = self._asked.get(who, 0)
            if asked + count > most:
                left = most - asked
                raise Reached(STEPS_LEFT.format(count, left) if left > 0 else REACHED.format(most))
            self._asked[who] = asked + count
        return Hold(self, day, who, count)

    def give_back(self, day: int, who: str, count: int) -> None:
        with self._lock:
            if day == self._day and who in self._asked:
                self._asked[who] = max(0, self._asked[who] - count)


class Hold:
    """The questions one call counted; `release` gives them back once, when no answer was written."""

    def __init__(self, daily: Optional[Daily] = None, day: int = 0, who: str = '', count: int = 0):
        self._given = (daily, day, who, count) if daily is not None else None

    def release(self) -> None:
        given, self._given = self._given, None
        if given is not None:
            given[0].give_back(*given[1:])


def _asker(persona: Any, payload: Any) -> Optional[str]:
    """Who a call counts for: the account it is made for, else the calling agent. None for the Persona's owner, its
    owner's agents and its own work inside its own process, which are not limited. An account counts also when one of
    the owner's agents (the site's Terminal, say) makes the call for it. prompits writes `_caller` on every call from
    outside, so a caller cannot leave it out."""
    from .owner import is_owner
    caller = payload.get('_caller') if isinstance(payload, Mapping) else None
    if not isinstance(caller, Mapping):
        return None
    user = caller.get('user') if isinstance(caller.get('user'), Mapping) else {}
    account = str(user.get('id') or user.get('user_id') or '').strip()
    if account:
        return None if is_owner(persona, user) else 'account:' + account
    return None if caller.get('own_owner') is True else 'agent:' + str(caller.get('agent_id') or '').strip()


def take(persona: Any, payload: Any, count: int = 1) -> Hold:
    """Count one call against its account's day, or raise Reached. Nothing is counted for a Persona that is not the
    site's AI, nor for a caller who is not limited."""
    chosen = of(persona)
    who = _asker(persona, payload) if chosen is not None else None
    if chosen is None or who is None:
        return Hold()
    return persona.__dict__.setdefault('_site_ai_asked', Daily()).take(who, count, chosen.daily)


def refused(error: Reached) -> Dict[str, Any]:
    """A refusal, not delivered work: `status: failed` makes the Terminal end the run with nothing charged."""
    return {'status': 'failed', 'error': str(error)}


# Whether the call being answered now is the site AI's own free answer, whose model the site pays for.
_ANSWERING: contextvars.ContextVar = contextvars.ContextVar('persona_site_ai_answering', default=False)


def own_call():
    """Around a Persona's model call: the Persona's own (as_self) while it writes a free answer, so the site pays for
    the tokens; else as the call came, on the asker's points."""
    if not _ANSWERING.get():
        return contextlib.nullcontext()
    from prompits.core.agent_calls import as_self
    return as_self()


def _written(result: Any) -> bool:
    """Whether the Persona answered, as far as its result says."""
    if not isinstance(result, Mapping):
        return bool(result)
    generation = result.get('generation') if isinstance(result.get('generation'), Mapping) else {}
    model = result.get('llm') if isinstance(result.get('llm'), Mapping) else {}
    return not (result.get('error') or result.get('status') in ('failed', 'unavailable', 'error')
                or generation.get('status') == 'fallback' or model.get('call_count') == 0)


def _noted(name: str, result: Any) -> Any:
    """The answer, saying that AI wrote it and that it is no recommendation: in a Persona's own `disclaimer`, else in a
    list of remarks its published output has. An answer its model did not write (from rules, say) is not marked."""
    if not isinstance(result, dict):
        return result
    model = result.get('llm') if isinstance(result.get('llm'), Mapping) else {}
    if name in ('conversation', 'reaction', 'articles_summary', 'articles_comment'):
        own = str(result.get('disclaimer') or '').strip()
        return result if NOTE['en'] in own else {**result, 'disclaimer': (own + ' ' + NOTE['en']).strip()}
    remarks = next((key for key in ('warnings', 'limitations') if isinstance(result.get(key), list)), None)
    if remarks is None or model.get('used') is False or NOTE['en'] in result[remarks]:
        return result
    return {**result, remarks: [*result[remarks], NOTE['en']]}


def answer(persona: Any, pulse_name: Any, pulse_address: Any, payload: Any, write: Callable[[], Any]) -> Any:
    """`write()`, the Persona's answer to one of its pulses. For one the site's AI writes, it is counted against the
    account's day, its model is asked at the site's cost, and it says who wrote it. Any other is answered as it was."""
    chosen = of(persona)
    if chosen is None:
        return write()
    address = str(pulse_address or '')
    name = str(pulse_name or '') or next((_named(p) for p in getattr(persona, 'supported_pulses', None) or [] if isinstance(p, Mapping)
                                          and address and address == p.get('pulse_address')), '')
    if name not in TEXT_PULSES | chosen.pulses:
        return write()
    try:
        hold = take(persona, payload)
    except Reached as error:
        return refused(error)
    mark = _ANSWERING.set(True)
    try:
        result = write()
    except BaseException:
        hold.release()
        raise
    finally:
        _ANSWERING.reset(mark)
    if not _written(result):
        hold.release()
        return result
    return _noted(name, result)


def mark(persona: Any, provider: Any = None) -> None:
    """Say on the card that this Persona is the site's AI: free, how many questions a day, what an answer in steps
    counts as, and the outside company its model belongs to (None: a local model, or not known)."""
    card = getattr(persona, 'agent_card', None)
    if not isinstance(card, dict):
        return
    chosen = of(persona)
    if chosen is not None:
        card.setdefault('meta', {})[META] = {'daily': chosen.daily, 'steps': STEPS, 'provider': provider or None}
    elif isinstance(card.get('meta'), dict):
        card['meta'].pop(META, None)


def card_row(meta: Any) -> Optional[Dict[str, Any]]:
    """What a card's META says, checked: {'daily', 'steps', 'provider'}, or None when the Persona is not the site's AI."""
    value = meta.get(META) if isinstance(meta, Mapping) else None
    if not isinstance(value, Mapping) or type(value.get('daily')) is not int or not 1 <= value['daily'] <= MOST_DAILY:
        return None
    steps = value.get('steps')
    return {'daily': value['daily'], 'steps': steps if type(steps) is int and 1 <= steps <= 100 else STEPS,
            'provider': ai_consent.card_provider({ai_consent.CARD_META: value.get('provider')})}
