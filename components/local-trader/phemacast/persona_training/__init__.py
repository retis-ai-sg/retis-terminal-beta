"""Persona Ask and Training: ask any Persona that opts in, and train it.

Every Persona offers it (Alvin, 2026-11-26: "make all the persona including Analyst can be trained by its owner or
admin"), unless its settings say ``"ask_and_train": {"enabled": false}`` or its class answers only its own pulses
(``PERSONA_TRAINING = False``). Its settings may give ``ask_points`` (the price of one question; else the price of its
conversation, else 1), ``steps_points`` (the price of an answer in steps; else 3 times the question's, at most 10),
``subagents`` (how many helpers a job in steps may use, 0 to 4, default 3), ``subagent_parallel`` (how many run at
once, default 2), ``state_dir``, ``view_dependencies`` and ``answer_disclaimer`` (a short note in its owner's words that
the page shows under each of its answers, by language: ``{"en": ..., "zh-Hant": ...}``, its card's
``persona_answer_disclaimer``) and ``names`` (its name by language, which the page's picker and its answers show in the
viewer's language, its card's ``persona_names``). A site's own AI, whose settings hold ``site_ai``, is free up to so many questions a day
for each account and says it was written by AI (site_ai.py). It offers these pulses and serves the page:

- ``persona_console`` (free): the page's channel. It lists the Personas that share this Persona's owner and have opted
  in, and has the Terminal call the chosen one (console.py).
- ``persona_ask`` (``ask_points``): one question, answered from what the Persona holds (ask.py); with ``job``, the
  answer of a quick job (a Persona that answers every question as a job). With ``forum``, a question someone asked it in
  a forum's channel: the Persona answers with the channel's messages as context and posts its answer there itself, as
  itself (`post_to_forum`). Its card says it answers in forums (``persona_forums``) unless its settings say
  ``"forums": false``, it answers only its owner, or it answers every question as a job. A question its own owner's
  Forum confirms (the site's own AI) it quotes at 0 and answers unpaid (forum_free.py); any other keeps its price.
- ``persona_job_start``, ``persona_job_status`` and ``persona_job_cancel`` (free) and ``persona_job_answer``
  (``steps_points``): a question answered in steps, with helpers for a complex one (agentic.py), as a job that runs in
  the Persona while the page follows it (jobs.py). Only the caller who started a job follows, collects or cancels it.
- ``persona_train`` (free): lessons, suggestions, ratings, corrections and reviews (train.py).

A Persona adds its own field through optional hooks: ``persona_ask_grounding``, ``persona_ask_complete``,
``persona_answer_recorded``, ``persona_viewer_rating``, ``persona_lesson_scopes``, ``persona_reviewables``,
``persona_review_item``, ``persona_training_state_dir``, ``persona_agent_tools`` (read-only tools for answers in steps)
and ``persona_answer_job`` (its own way to answer a job, with ``PERSONA_ANSWERS_AS_JOBS`` when every question is one).
While a question is answered, ``asker()`` names the signed-in account asking it, so a hook can answer from that
account's own records only.
"""
from __future__ import annotations

import contextlib
import contextvars
import copy
import logging
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from phemacast.core import ai_consent
from phemacast.core import ai_consent_agents

from . import site_ai
from .console import (ASK, CONSOLE, CONVERSATION, DISCLAIMER, JOB_ANSWER, JOB_CANCEL, JOB_PULSES, JOB_START, JOB_STATUS,
                      NAMES, OWNER_ASKS, PULSE_INPUT, TRAIN, Console, disclaimer_of, names_of)

PULSES = (CONSOLE, ASK, TRAIN, *JOB_PULSES)

# The readable name of each operation a person pays for, in every Terminal language: the definition's `title`, which
# its own phemacast:ui catalog translates, so the points pages name what was paid for in the window's language. Without
# one, Plaza made "Persona Ask" and "Persona Job Answer" from the pulse names, in English. Plaza's ledger names a charge
# by its pulse when the quote gives no label (a Persona's gives none), so older charges take these names too. This is
# the one place for the wording: English, then TITLE_LOCALES' order. Plaza keeps one of an agent's pulses whose names or
# titles come down to the same words (prompits PlazaState pulse_identity_tokens), so each title stays clear of the
# Persona's other pulse names.
TITLE_LOCALES = ('zh-Hant', 'zh-Hans', 'ja', 'es', 'fr')
TITLES = {
    ASK: ('Ask a Persona', '詢問 Persona', '询问 Persona', 'Persona に質問', 'Preguntar a una Persona', 'Interroger une Persona'),
    JOB_ANSWER: ('Ask a Persona · Steps', '詢問 Persona · 分步', '询问 Persona · 分步', 'Persona に質問 · ステップ',
                 'Preguntar a una Persona · Por pasos', 'Interroger une Persona · Par étapes'),
}


def ui_catalog(name: str) -> Optional[Dict[str, Any]]:
    """The pulse's own catalog: its title in each Terminal language (phemacast:ui), or None for a pulse with no title."""
    if name not in TITLES:
        return None
    english, *translated = TITLES[name]
    return {'version': 1, 'defaultLocale': 'en', 'messages': {english: dict(zip(TITLE_LOCALES, translated))}}


def _titled(pulse: Mapping[str, Any]) -> Dict[str, Any]:
    """The pulse with its readable name and its translations (TITLES), its price and everything else as it was; also
    in a definition it carries, which Plaza reads."""
    name = str(pulse.get('pulse_name') or pulse.get('name') or '')
    if name not in TITLES:
        return dict(pulse)

    def named(item: Mapping[str, Any]) -> Dict[str, Any]:
        extensions = dict(item['extensions']) if isinstance(item.get('extensions'), Mapping) else {}
        return {**item, 'title': TITLES[name][0], 'extensions': {**extensions, 'phemacast:ui': ui_catalog(name)}}
    result = named(pulse)
    if isinstance(pulse.get('pulse_definition'), Mapping):
        result['pulse_definition'] = named(pulse['pulse_definition'])
    return result

# The verified account whose question is being answered: its user id, or '' outside an answer.
_ASKER: contextvars.ContextVar = contextvars.ContextVar('persona_asker', default='')


def asker() -> str:
    """The signed-in account asking the question being answered now ('' when none), for a Persona whose grounding
    answers from that account's own records (persona_ask_grounding, persona_ask_material)."""
    return _ASKER.get()


@contextlib.contextmanager
def _asking(user_id: Any):
    token = _ASKER.set(str(user_id or ''))
    try:
        yield
    finally:
        _ASKER.reset(token)
DEFAULT_ASK_POINTS = 1
STEPS_FACTOR, MAX_STEPS_POINTS = 3, 10
OUTPUT = {'type': 'object'}
JOB_ID = {'type': 'string', 'pattern': '^[0-9a-f]{16}$'}
JOB_INPUT = {'type': 'object', 'additionalProperties': False, 'required': ['job'], 'properties': {'job': JOB_ID}}
ALREADY_COLLECTED = 'This answer was already collected; it is in the conversation.'
NOT_FINISHED = 'This question is still being answered.'
WAS_CANCELLED = 'This question was cancelled, so its answer is not charged.'


def ask_and_train_settings(config: Any, default: bool = False) -> Optional[Dict[str, Any]]:
    """The Persona's Ask and Training settings when it offers them, else None. `default` is whether a Persona whose
    settings say nothing offers them (every Persona does; a class that answers only its own pulses does not)."""
    config = config if isinstance(config, Mapping) else {}
    value = config.get('ask_and_train')
    if not isinstance(value, Mapping):
        persona = config.get('persona') if isinstance(config.get('persona'), Mapping) else {}
        value = persona.get('ask_and_train')
    value = value if isinstance(value, Mapping) else {}
    if value.get('enabled', default) is not True:
        return None
    result = copy.deepcopy(dict(value))
    points = result.get('ask_points')
    if type(points) is int and 0 <= points <= 100:
        result['ask_points'] = points
    else:
        result.pop('ask_points', None)  # the price of its conversation, else DEFAULT_ASK_POINTS (ensure_pulses)
    steps = result.get('steps_points')
    if not (type(steps) is int and 0 <= steps <= MAX_STEPS_POINTS):
        result.pop('steps_points', None)  # STEPS_FACTOR times the question's price, at most MAX_STEPS_POINTS
    if site_ai.settings(config) is not None and not disclaimer_of(result.get('answer_disclaimer')):
        result['answer_disclaimer'] = dict(site_ai.NOTE)  # every answer of the site's AI says who wrote it
    return result


def steps_points(chosen: Mapping[str, Any], ask_points: int) -> int:
    value = chosen.get('steps_points')
    return value if type(value) is int else min(MAX_STEPS_POINTS, STEPS_FACTOR * max(1, ask_points))


def _conversation_points(pulses: List[Dict[str, Any]]) -> Optional[int]:
    for pulse in pulses:
        if str(pulse.get('pulse_name') or pulse.get('name') or '') == CONVERSATION:
            points = pulse.get('cost_points', pulse.get('cost'))
            if type(points) is int and 0 <= points <= 100:
                return points
    return None


def pulse_definitions(ask_points: int = DEFAULT_ASK_POINTS, steps: Optional[int] = None) -> List[Dict[str, Any]]:
    from .ask import INPUT as ASK_INPUT, START_INPUT
    from .train import INPUT as TRAIN_INPUT
    tags = ['persona', 'ask-and-train']
    steps = min(MAX_STEPS_POINTS, STEPS_FACTOR * max(1, ask_points)) if steps is None else steps

    def job_pulse(name: str, points: int, schema: Mapping[str, Any], description: str) -> Dict[str, Any]:
        return {'name': name, 'pulse_name': name, 'pulse_address': 'plaza://pulse/' + name, 'cost': points, 'cost_points': points,
                'public': True, 'tags': list(tags), 'input_schema': copy.deepcopy(dict(schema)),
                'output_schema': copy.deepcopy(OUTPUT), 'description': description}
    return [_titled(pulse) for pulse in (
        {'name': CONSOLE, 'pulse_name': CONSOLE, 'pulse_address': 'plaza://pulse/' + CONSOLE, 'cost': 0, 'cost_points': 0,
         'public': True, 'tags': tags, 'input_schema': copy.deepcopy(PULSE_INPUT), 'output_schema': copy.deepcopy(OUTPUT),
         'description': "The Persona Ask and Training page's channel: the Personas sharing this Persona's owner, and the "
                        "calls the Terminal makes to the one chosen. Free."},
        {'name': ASK, 'pulse_name': ASK, 'pulse_address': 'plaza://pulse/' + ASK, 'cost': ask_points, 'cost_points': ask_points,
         'tags': tags, 'input_schema': copy.deepcopy(ASK_INPUT), 'output_schema': copy.deepcopy(OUTPUT),
         'description': 'Ask this Persona a question. It answers from what it holds and was taught, with one call to its '
                        'LLM, and says what it used.'},
        {'name': TRAIN, 'pulse_name': TRAIN, 'pulse_address': 'plaza://pulse/' + TRAIN, 'cost': 0, 'cost_points': 0,
         'public': True, 'tags': tags, 'input_schema': copy.deepcopy(TRAIN_INPUT), 'output_schema': copy.deepcopy(OUTPUT),
         'description': "Train this Persona: rate answers and suggest lessons or corrected answers; its owner approves, "
                        "teaches, corrects and reviews. Free."},
        job_pulse(JOB_START, 0, START_INPUT, 'Start a question this Persona answers in steps, searching and reading what it '
                                             'holds and handing parts of a complex one to helpers. Free; returns a job to follow.'),
        job_pulse(JOB_STATUS, 0, JOB_INPUT, "A job's state, seconds and steps, with its helpers'. Free."),
        job_pulse(JOB_ANSWER, steps, JOB_INPUT, "A finished job's answer, with what it used and its steps. Charged only when "
                                                'there is an answer.'),
        job_pulse(JOB_CANCEL, 0, JOB_INPUT, 'Cancel a job and its helpers. Free.'),
    )]


def ensure_pulses(pulses: List[Dict[str, Any]], config: Any, *, settings: bool = True,
                  training: bool = False) -> List[Dict[str, Any]]:
    """The Persona's pulse list with its settings (for its owner, unless `settings` is False: a Persona that answers
    only its own pulses), and Ask and Training's three when it offers them (`training` is the default for settings
    that say nothing); a listed one keeps its own price, and a question costs what its conversation costs unless its
    settings give `ask_points`. A listed one also takes its readable name and its translations (TITLES). What the
    site's AI writes is free, whatever price it lists (site_ai.py)."""
    from .settings import SETTINGS, ensure_pulse
    chosen = ask_and_train_settings(config, default=training)
    result = ensure_pulse([dict(p) for p in pulses]) if settings else [
        dict(p) for p in pulses if str(p.get('pulse_name') or p.get('name') or '') != SETTINGS]
    if chosen is None:
        return site_ai.free_pulses(result, config)
    result = [_titled(p) for p in result]
    names = {str(p.get('pulse_name') or p.get('name') or '') for p in result}
    points = chosen.get('ask_points')
    if points is None:
        points = _conversation_points(result)
    points = DEFAULT_ASK_POINTS if points is None else points
    return site_ai.free_pulses(result + [p for p in pulse_definitions(points, steps_points(chosen, points)) if p['name'] not in names],
                               config)


class PersonaTraining:
    """Ask and Training on one Persona: its pulses, its knowledge and its page."""

    def __init__(self, persona: Any, chosen: Mapping[str, Any]):
        self.persona, self.settings = persona, dict(chosen)
        self._knowledge = None
        self._signer = None
        self._jobs = None
        self.console = Console(persona)
        self.view_manifest = None
        from .forum_free import FreeForumAsks
        self.free = FreeForumAsks(persona)

    def state_dir(self) -> Path:
        hook = getattr(self.persona, 'persona_training_state_dir', None)
        if callable(hook):
            found = hook()
            if found:
                return Path(found)
        configured = str(self.settings.get('state_dir') or '').strip()
        if configured:
            return Path(self.persona._resolve_persona_path(configured))
        history = self.persona._resolve_persona_path(self.persona.persona_storage.get('response_history_path'))
        return Path(history).parent / 'ask-and-train'

    @property
    def knowledge(self):
        if self._knowledge is None:
            from .knowledge import Knowledge
            self._knowledge = Knowledge(self.state_dir() / 'persona-knowledge.sqlite3')
        return self._knowledge

    @property
    def signer(self):
        if self._signer is None:
            from .signing import Signer
            self._signer = Signer(self.state_dir())
        return self._signer

    @property
    def jobs(self):
        if self._jobs is None:
            from .jobs import JobStore
            self._jobs = JobStore(self.run_job)
        return self._jobs

    def current_settings(self) -> Dict[str, Any]:
        """Its Ask and Training settings as its owner left them (Settings applies them at once)."""
        return ask_and_train_settings(getattr(self.persona, 'raw_config', None), default=True) or dict(self.settings)

    def run_job(self, job: Any) -> Dict[str, Any]:
        """Answer one job: the Persona's own way when it has one (a coding consultant's CLI), else in steps, or quickly
        for a quick job."""
        with _asking(job.caller):
            result = self._run_job(job)
        if isinstance(result, Mapping) and result.get('llm') == 'unavailable':
            job.give_back()  # its model wrote nothing
        return result

    def _run_job(self, job: Any) -> Dict[str, Any]:
        hook = getattr(self.persona, 'persona_answer_job', None)
        if callable(hook):
            return hook(job, self)
        request = job.request
        if request.get('mode') == 'steps':
            from .agentic import answer as in_steps, settings_of
            chosen = settings_of(self.current_settings())
            return in_steps(self.persona, self.knowledge, request, complete=self.complete(), job=job, signer=self.signer,
                            helpers=chosen['helpers'], parallel=chosen['parallel'])
        from .ask import answer
        return answer(self.persona, self.knowledge, request, complete=self.complete(), signer=self.signer)

    def job_pulse(self, name: str, data: Mapping[str, Any], caller: Mapping[str, Any], payload: Any = None) -> Dict[str, Any]:
        """One job call; `payload` is the call as it came, whose verified caller a site's AI counts (site_ai.py)."""
        from .jobs import Busy, CANCELLED, NO_JOB
        caller_id = str(caller.get('id') or '')
        if not caller_id:
            return {'error': 'Open this page from your Terminal while signed in.'}
        if name == JOB_START:
            from .owner import is_owner
            try:
                hold = site_ai.take(self.persona, payload, site_ai.STEPS if data.get('mode') == 'steps' else 1)
            except site_ai.Reached as error:
                return {'error': str(error)}
            try:
                job = self.jobs.submit(caller_id, data, limited=not is_owner(self.persona, caller), give_back=hold.release)
            except Busy as error:
                hold.release()
                # The caller's own open job, or the answer waiting for it: the page follows that one instead.
                held = error.job.public(self.jobs.position(error.job)) if error.job is not None else {}
                return {'error': str(error), **({'open': held} if held else {})}
            return job.public(self.jobs.position(job))
        job = self.jobs.get(data.get('job'), caller_id)
        if job is None:
            return {'status': 'failed', 'error': NO_JOB} if name in (ASK, JOB_ANSWER) else {'error': NO_JOB}
        if name == JOB_STATUS:
            return job.public(self.jobs.position(job))
        if name == JOB_CANCEL:
            return self.jobs.cancel(job).public()
        # Collecting: only a finished answer, once, at the price of the way it was asked (ASK for quick, JOB_ANSWER for
        # steps); anything else answers `status: failed`, so the Terminal refunds the run.
        steps = job.request.get('mode') == 'steps'
        if (name == JOB_ANSWER) != steps:
            return {'status': 'failed', 'error': 'Collect this answer the way it was asked.'}
        if job.collected:
            return {'status': 'failed', 'error': ALREADY_COLLECTED}
        result = self.jobs.collect(job)
        if result is None:
            # A cancel that reached a finished answer first dropped it (jobs.py), so collecting it is refunded.
            return {'status': 'failed', 'error': WAS_CANCELLED if job.state == CANCELLED else job.error or NOT_FINISHED}
        return {**result, 'job': job.id}

    def publish(self) -> Any:
        from .release import publish
        if not getattr(self.persona, 'agent_id', None):
            try:
                self.persona._load_plaza_credentials_from_pool()
            except Exception:
                pass
        self.view_manifest = publish(self.persona, self.state_dir(), self.settings)
        if self.view_manifest:
            refresh_plaza_card(self.persona)
        return self.view_manifest

    def advertise(self) -> None:
        """List the page on the card again (a Persona that re-applies its settings rebuilds its card)."""
        mark_owner_only(self.persona)
        mark_disclaimer(self.persona, self.current_settings())
        mark_names(self.persona, self.current_settings())
        mark_forums(self.persona, self.current_settings())
        mark_ai_provider(self)
        site_ai.mark(self.persona, card_provider(self.persona))
        if self.view_manifest:
            from .release import RELEASE
            RELEASE.advertise(self.persona.agent_card, self.view_manifest)
        follow_forums(self.persona)  # its owner may just have set a channel to respond

    @staticmethod
    def handles(pulse_name: Any, pulse_address: Any = None) -> Optional[str]:
        name = str(pulse_name or '').strip()
        if name in PULSES:
            return name
        address = str(pulse_address or '').strip()
        return next((p for p in PULSES if address in ('plaza://pulse/' + p, 'local://' + p)), None) if address else None

    @staticmethod
    def caller(payload: Mapping[str, Any]) -> Dict[str, Any]:
        return verified_caller(payload)

    def free_quote(self, quote: Any, input_data: Any, pulse_name: Any = None, pulse_address: Any = None) -> Any:
        """A quote for one of its pulses, at 0 for a forum question this Persona answers for free (forum_free.py): a
        priced question from its own owner's Forum, which that Forum confirmed."""
        from .forum_free import free
        if self.handles(pulse_name, pulse_address) != ASK or not isinstance(quote, Mapping):
            return quote
        points = quote.get('cost_points', quote.get('points'))
        if type(points) is not int or points <= 0 or not self.free.confirm(input_data):
            return quote
        return free(quote)

    def free_call(self, content: Any) -> bool:
        """Whether a `get_pulse_data` call is a forum question this Persona answers for free: the question its quote
        confirmed, taken once. It asks nobody, so the server can price the call before it runs."""
        if not isinstance(content, Mapping) or self.handles(content.get('pulse_name'), content.get('pulse_address')) != ASK:
            return False
        # The parameters as the practice reads them (phemacast/practices/pulser.py): input_data, else params, else the
        # call's own fields.
        params = content.get('input_data')
        if params is None:
            params = content.get('params')
        if params is None:
            params = {k: v for k, v in content.items()
                      if k not in {'pulse_name', 'pulse_address', 'output_schema', 'ttl_seconds', 'quote_id'}}
        return self.free.take(params)

    def complete(self):
        """The Persona's LLM call for an answer. Its own, as itself (as_self): a quick answer runs inside the asker's
        call, whose delegation does not name the LLM pulser, so Plaza refused the call under it and the answer said
        the LLM was not answering (2026-12-14, #432). An answer in steps runs in the background and was already its
        own. A Persona's own persona_ask_complete chooses for itself (the Data Consultant's calls as itself too)."""
        hook = getattr(self.persona, 'persona_ask_complete', None)
        if callable(hook):
            return hook
        call = getattr(self.persona, '_call_llm', None)
        if not callable(call):
            return None

        def own(messages):
            from prompits.core.agent_calls import as_self
            with as_self():
                return call(messages)
        return own

    def ai_provider(self) -> Optional[str]:
        """The outside company this Persona's answers are written by (None: a model on a local server). A Persona with
        its own way to answer names it with ``persona_ai_provider``; else its model settings tell it."""
        hook = getattr(self.persona, 'persona_ai_provider', None)
        if callable(hook):
            return hook()
        return ai_consent_agents.provider_of(getattr(self.persona, 'persona_llm', None))

    def pulse(self, name: str, input_data: Any) -> Dict[str, Any]:
        payload = dict(input_data) if isinstance(input_data, Mapping) else {}
        data = {key: value for key, value in payload.items() if key != '_caller'}
        if getattr(self.persona, 'PERSONA_OWNER_ONLY', False) and name != CONSOLE:
            # A Persona that answers only its owner: only its owner asks it, and only its owner or an admin trains it.
            from .owner import is_owner, is_trainer
            from .train import OWNER_ONLY_MESSAGE
            caller = self.caller(payload)
            if (name == ASK or name in JOB_PULSES) and not is_owner(self.persona, caller):
                return {'error': OWNER_ASKS}
            if name == TRAIN and not is_trainer(self.persona, caller):
                return {'error': OWNER_ONLY_MESSAGE}
        if name == CONSOLE:
            # The viewer decides which Plaza Personas it may see (its own beside this Persona's owner's; all for an admin).
            return self.console.dispatch(data, self.caller(payload))
        if name == TRAIN:
            from .train import Trainer, dispatch
            return dispatch(Trainer(self.persona, self.knowledge), data, self.caller(payload))
        from jsonschema import Draft202012Validator
        from .ask import ASK_INPUT, INPUT, START_INPUT, answer
        collecting = name == ASK and 'job' in data
        # The page's consent to send a question to the Persona's outside AI provider (App Review 5.1.2(i)). The Ask page
        # always sends it, and a question from the page without consent for that provider is refused before anything
        # is sent (and refunded). A caller that sends none (the Terminal's own `ask` for AI apps) is answered as before.
        consents = data.pop(ai_consent.PARAMETER, None) if name in (ASK, JOB_START) and not collecting else None
        if consents is not None and list(Draft202012Validator(ai_consent.schema()).iter_errors(consents)):
            return {'error': 'That question does not fit this Persona: its AI consent is not readable.'}
        schema = (JOB_INPUT if collecting or name in (JOB_STATUS, JOB_ANSWER, JOB_CANCEL) else
                  START_INPUT if name == JOB_START else ASK_INPUT if name == ASK else INPUT)
        errors = sorted(Draft202012Validator(schema).iter_errors(data), key=lambda e: list(e.path))
        if errors:
            return {'error': 'That question does not fit this Persona: ' + errors[0].message[:200]}
        caller = self.caller(payload)
        if not caller:
            return {'error': 'Open this page from your Terminal while signed in.'}
        if consents is not None:
            provider = self.ai_provider()
            if provider and not ai_consent.granted(consents, provider):
                return {'error': ai_consent_agents.ask_first(provider), 'consent': ai_consent.required(provider)['consent']}
        if isinstance(data.get('forum'), Mapping):
            # What its owner attached to channels on its Forum tab: a question from another channel, or someone else's
            # where only the owner may ask, is refused before anything is sent, as a failure, so the Terminal refunds
            # the asker. The Forum refuses them before holding any points too; this stays as the Persona's own check.
            refused = forum_refusal(self.persona, self.current_settings(), name, data['forum'], caller)
            if refused:
                return {'status': 'failed', 'error': refused}
        if collecting or name in JOB_PULSES:
            return self.job_pulse(name, data, caller, payload)
        if getattr(self.persona, 'PERSONA_ANSWERS_AS_JOBS', False):
            return {'error': 'This Persona answers each question as a job: ask it on its Ask and Train page.'}
        try:
            hold = site_ai.take(self.persona, payload)
        except site_ai.Reached as error:
            return site_ai.refused(error)
        try:
            with _asking(caller.get('id')):
                result = answer(self.persona, self.knowledge, data, complete=self.complete(), signer=self.signer)
        except ValueError as error:
            hold.release()
            return {'error': str(error)[:300]}
        except BaseException:
            hold.release()
            raise
        if result.get('llm') == 'unavailable':
            hold.release()  # its model wrote nothing
        if isinstance(data.get('forum'), Mapping):
            posted = post_to_forum(self.persona, data, result, self.current_settings())
            if not posted['posted']:
                hold.release()
                # A refusal, not delivered work (prompits.agents.base.refused_result): Plaza pays work recorded as
                # delivered even on a refund, so an answer nobody sees in the forum would still cost the asker.
                return {'status': 'failed', 'error': posted['error'], 'forum': posted}
            result['forum'] = posted
        return result

    def close(self) -> None:
        if getattr(self, '_guest_sites', None) is not None:
            self._guest_sites.close()
        if getattr(self, '_responder', None) is not None:
            self._responder.close()
        if self._jobs is not None:
            self._jobs.close()


FORUM_ANSWER = 'forum_answer'   # the Forum's pulse a Persona posts its answer through (phemacast/forum, never imported)
FORUM_SECONDS = 30
NOT_WRITTEN = 'No answer was written, so nothing was posted in the forum.'


def post_to_forum(persona: Any, parameters: Mapping[str, Any], result: Mapping[str, Any],
                  chosen: Mapping[str, Any]) -> Dict[str, Any]:
    """Post the answer to a question asked in a forum, where it was asked, as this Persona: the Forum Plaza lists by
    the exact id the question named (one narrowed search), called as the Persona itself with the question's ticket and
    the digest of what it was asked. Only an answer its model wrote is posted; the Forum refunds the person otherwise."""
    from prompits.core import directory_search
    from prompits.core.agent_calls import as_self
    from .ask import forum_digest
    forum = parameters['forum']
    text = str(result.get('answer') or '').strip()[:4000]
    if result.get('llm') != 'answered' or not text:
        return {'posted': False, 'error': NOT_WRITTEN}
    try:
        headers = persona._ensure_token_valid()
        response = persona._plaza_request('get', directory_search.PATH, headers=headers or None, timeout=10, retries=0,
                                          params=directory_search.params(ids=[forum['agentId']], pulse=FORUM_ANSWER,
                                                                         view='endpoints', live_only=True, limit=1))
        rows = (response.json() or {}).get('agents') if response.status_code == 200 else []
        row = next((r for r in rows or [] if isinstance(r, Mapping) and r.get('agent_id') == forum['agentId']
                    and r.get('address')), None)
        if row is None:
            return {'posted': False, 'error': 'The forum could not be reached to post the answer.'}
        call = {'ask': forum['ask'], 'ticket': forum['ticket'], 'text': text,
                'asked': forum_digest(parameters.get('question'), forum.get('messages')),
                'disclaimer': disclaimer_of((chosen or {}).get('answer_disclaimer'))}
        with as_self():
            posted = persona.UsePractice('get_pulse_data', {'pulse_name': FORUM_ANSWER, 'params': call},
                                         pit_address={'agent_id': row['agent_id'], 'address': row['address']},
                                         timeout=FORUM_SECONDS)
    except Exception as error:  # noqa: BLE001 - the Forum hears no answer, says so and refunds the person
        logging.getLogger(__name__).info('Forum answer not posted: %s', type(error).__name__)
        return {'posted': False, 'error': 'The forum could not be reached to post the answer.'}
    if isinstance(posted, Mapping) and posted.get('message'):
        return {'posted': True, 'message': str(posted['message'])}
    error = posted.get('error') if isinstance(posted, Mapping) else ''
    return {'posted': False, 'error': str(error or 'The forum did not take the answer.')[:200]}


def verified_caller(payload: Any) -> Dict[str, Any]:
    """The signed-in account a call is made for: the verified caller (prompits replaces any caller-supplied one), which
    a Plaza grant, when there is one, must name too."""
    from prompits.core.call_grants import CURRENT
    payload = payload if isinstance(payload, Mapping) else {}
    caller = payload.get('_caller') if isinstance(payload.get('_caller'), Mapping) else {}
    user = dict(caller.get('user')) if isinstance(caller.get('user'), Mapping) else {}
    user_id = str(user.get('id') or user.get('user_id') or '').strip()
    grant = CURRENT.get() or {}
    granted = str(((grant.get('user') or {}) if isinstance(grant, Mapping) else {}).get('id') or '').strip()
    if not user_id or (granted and granted != user_id):
        return {}
    return {**user, 'id': user_id}


def settings_pulse(persona: Any, pulse_name: Any, pulse_address: Any, input_data: Any) -> Optional[Dict[str, Any]]:
    """The answer to a `persona_settings` call, or None when the call names another pulse."""
    from .settings import SETTINGS, pulse
    name, address = str(pulse_name or '').strip(), str(pulse_address or '').strip()
    if name != SETTINGS and address not in ('plaza://pulse/' + SETTINGS, 'local://' + SETTINGS):
        return None
    return pulse(persona, input_data, verified_caller(input_data))


def install(persona: Any, config: Any, default: bool = False) -> Optional[PersonaTraining]:
    """Give a Persona its Ask and Training when it offers them (its pulses are already in its list, ensure_pulses)."""
    chosen = ask_and_train_settings(config, default=default)
    if chosen is None:
        return None
    training = PersonaTraining(persona, chosen)
    persona.persona_training = training
    mark_owner_only(persona)
    mark_disclaimer(persona, chosen)
    mark_names(persona, chosen)
    mark_forums(persona, chosen)
    mark_ai_provider(training)
    site_ai.mark(persona, card_provider(persona))
    training.publish()
    from .guest_sites import sites_of
    sites_of(persona).start()  # answers in the forums it is in as a guest; nothing runs when it is in none
    follow_forums(persona)
    return training


def refresh_plaza_card(persona: Any) -> bool:
    """Send Plaza the card that lists the view now, when the Persona registered before its capture finished.

    A Persona that registers as it starts (a Pulser with `auto_register`) holds its Plaza token before its view is
    captured, and registering again at startup sends nothing while that token is valid: Plaza would keep the card
    without the view until the next re-registration, about an hour later. A Persona that has not registered yet sends
    the card with the view when it does (one that registers itself later keeps that order), so nothing is sent then.
    """
    lock = getattr(persona, '_register_lock', None)
    if lock is not None:
        with lock:  # a registration in flight may be sending the card from before the capture: let it finish first
            pass
    refresh = getattr(persona, 'refresh_registration', None)
    if not getattr(persona, 'plaza_url', None) or not getattr(persona, 'plaza_token', None) or not callable(refresh):
        return False
    try:
        refresh()
    except Exception as exc:  # the view still serves; the next registration lists it
        logging.getLogger(__name__).warning('Persona Ask and Training view not re-advertised to Plaza: %s', exc)
        return False
    return True


def mark_owner_only(persona: Any) -> None:
    """A Persona that answers only its owner says so on its card, so the page offers others no paid question."""
    if getattr(persona, 'PERSONA_OWNER_ONLY', False) and isinstance(getattr(persona, 'agent_card', None), dict):
        persona.agent_card.setdefault('meta', {})['persona_owner_only'] = True


def mark_disclaimer(persona: Any, chosen: Mapping[str, Any]) -> None:
    """The note a Persona's settings declare for under each of its answers (`answer_disclaimer`, its owner's words by
    language), on its card, where the page's picker reads it; a Persona that declares none carries none."""
    card = getattr(persona, 'agent_card', None)
    if not isinstance(card, dict):
        return
    note = disclaimer_of((chosen or {}).get('answer_disclaimer'))
    meta = card.get('meta') if isinstance(card.get('meta'), dict) else None
    if note:
        card.setdefault('meta', {})[DISCLAIMER] = note
    elif meta is not None:
        meta.pop(DISCLAIMER, None)


def mark_names(persona: Any, chosen: Mapping[str, Any]) -> None:
    """The name a Persona's settings give it by language (`names`, such as {'en': 'Data Consultant', 'zh-Hant':
    '資料顧問'}), on its card, where the page's picker reads it; one that gives none carries none."""
    card = getattr(persona, 'agent_card', None)
    if not isinstance(card, dict):
        return
    names = names_of((chosen or {}).get('names'))
    meta = card.get('meta') if isinstance(card.get('meta'), dict) else None
    if names:
        card.setdefault('meta', {})[NAMES] = names
    elif meta is not None:
        meta.pop(NAMES, None)


FORUMS_META = 'persona_forums'
FORUM_OWNER_ONLY = 'In forums this Persona answers only its owner.'
FORUM_NOT_HERE = 'This Persona does not answer in that channel.'


def ask_price(persona: Any) -> int:
    """The price of its `persona_ask` as listed with its pulses (a member's price in forums until its owner sets one)."""
    listed = next((p for p in getattr(persona, 'supported_pulses', []) or []
                   if isinstance(p, Mapping) and (p.get('pulse_name') or p.get('name')) == 'persona_ask'), None) or {}
    value = listed.get('cost_points', listed.get('cost'))
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else 0


def forum_refusal(persona: Any, chosen: Any, pulse_name: Any, forum: Mapping[str, Any], caller: Any) -> str:
    """Why a question that came through a forum isn't answered: its pulse isn't attached to that channel, or only the
    owner may use it there. Empty when it may be."""
    from .owner import attached, is_owner
    pulses = attached(chosen)
    if pulses is None:
        return ''
    entry = pulses.get(str(pulse_name)) or {}
    here = (entry.get('channels') or {}).get(str(forum.get('agentId') or '')) or {}
    if f"{forum.get('forum') or ''}/{forum.get('channel') or ''}" not in here:
        return FORUM_NOT_HERE
    return FORUM_OWNER_ONLY if entry['asks'] == 'owner' and not is_owner(persona, caller) else ''


def forum_price(chosen: Mapping[str, Any], pulse_name: Any, params: Any) -> Optional[int]:
    """A question's price when it comes through a forum and its owner attached the pulse to channels, at a price of its
    own (its Forum tab), else None (the price listed with the pulse)."""
    if not isinstance(params, Mapping) or not isinstance(params.get('forum'), Mapping):
        return None
    from .owner import attached
    entry = (attached(chosen) or {}).get(str(pulse_name))
    return entry['points'] if entry else None


def mark_forums(persona: Any, chosen: Mapping[str, Any]) -> None:
    """Say on the card that this Persona answers questions asked in forums, so a forum's admins can add it: every
    Persona with Ask and Training does, unless its settings say ``"forums": false``, it answers only its owner, or it
    answers every question as a job (which a forum's question can't wait for)."""
    card = getattr(persona, 'agent_card', None)
    if not isinstance(card, dict):
        return
    answers = ((chosen or {}).get('forums', True) is not False and not getattr(persona, 'PERSONA_OWNER_ONLY', False)
               and not getattr(persona, 'PERSONA_ANSWERS_AS_JOBS', False))
    if answers:
        # Its pulses' channels, who may use each and a member's price, as its owner attached them on its Forum tab, so a
        # Forum can say so before anyone asks. Without `pulses`, every channel, at its Ask price.
        from .owner import attached
        pulses = attached(chosen)
        if pulses is not None:
            # Sites it joins as a guest (guest_sites.py) are its owner's business: no Plaza Forum reads them here.
            from .guest_sites import KEY
            pulses = {name: {**entry, 'channels': {site: places for site, places in entry['channels'].items()
                                                   if not site.startswith(KEY)}} for name, entry in pulses.items()}
        ask = (pulses or {}).get('persona_ask') or {}
        card.setdefault('meta', {})[FORUMS_META] = {
            'answers': True, 'asks': ask.get('asks', 'members' if pulses is None else 'owner'),
            'points': ask.get('points', ask_price(persona)), **({} if pulses is None else {'pulses': pulses})}
    elif isinstance(card.get('meta'), dict):
        card['meta'].pop(FORUMS_META, None)


def follow_forums(persona: Any) -> None:
    """Follow the channels its owner set to "Respond on its own" (responds.py). Nothing is loaded or run without one: a
    package whose Persona takes no part in forums leaves that module out."""
    listed = ((getattr(persona, 'agent_card', None) or {}).get('meta') or {}).get(FORUMS_META) or {}
    channels = ((listed.get('pulses') or {}).get('persona_ask') or {}).get('channels') or {}
    if any(mode == 'respond' for places in channels.values() for mode in places.values()):
        from .responds import responder_of
        responder_of(persona).start()


# The card's meta field naming the outside company that writes this Persona's answers (App Review 5.1.2(i)): a provider
# id (ai_consent.PROVIDER_PATTERN), or null when its model runs on a local server. A caller can then ask the person for
# consent before the first paid question, instead of learning the provider from a refused one. Absent: the card doesn't
# say (a Persona from before it, or one whose provider could not be told), and the Persona's refusal still tells it.
AI_PROVIDER_META = ai_consent.CARD_META


def card_provider(persona: Any) -> Optional[str]:
    """The outside company the Persona's card names now (mark_ai_provider), or None."""
    return ai_consent.card_provider((getattr(persona, 'agent_card', None) or {}).get('meta'))


def mark_ai_provider(training: 'PersonaTraining') -> None:
    """Name on the Persona's card the outside AI provider its answers go to, as `ai_provider()` tells it now."""
    import re
    card = getattr(training.persona, 'agent_card', None)
    if not isinstance(card, dict):
        return
    meta = card.setdefault('meta', {})
    try:
        provider = training.ai_provider()
    except Exception:  # noqa: BLE001 - its provider can't be told now: the card says nothing rather than guess
        meta.pop(AI_PROVIDER_META, None)
        return
    if not provider:  # as pulse() reads it: no outside provider, so no consent is asked
        meta[AI_PROVIDER_META] = None
    elif isinstance(provider, str) and re.fullmatch(ai_consent.PROVIDER_PATTERN, ai_consent.company(provider)):
        meta[AI_PROVIDER_META] = ai_consent.company(provider)
    else:
        meta.pop(AI_PROVIDER_META, None)


__all__ = ['ASK', 'CONSOLE', 'asker', 'PULSES', 'PersonaTraining', 'TITLES', 'TITLE_LOCALES', 'TRAIN', 'ask_and_train_settings',
           'ensure_pulses', 'install', 'pulse_definitions', 'settings_pulse', 'ui_catalog', 'verified_caller']
