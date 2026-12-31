"""The page's console: which Personas the picker offers, and the calls the Terminal makes to the chosen one.

The picker offers every Persona the viewer may use here, with where it runs:
- on Plaza: the Personas that share this Persona's owner, and the viewer's own (an admin sees every Persona Plaza
  lists), from this Persona's directory read;
- on the viewer's computer: the Personas the viewer's Terminal finds there (a `local-resources` data request).

A Persona that opted in to Ask and Training is asked through `persona_ask` and trained through `persona_train`; any
other Persona is asked through its own `conversation` pulse and offers no training here. Every question and training
step, to this Persona too, comes back as a data request (phemacast.core.data_requests): the Terminal calls the Persona
on the signed-in account, pays its price, and calls the console again with the answer. The console never acts as the
person and never calls another agent itself.

A program on the viewer's computer that keeps several Personas (Local Trader keeps any number of Traders) publishes
`persona_members` (kept.py): each Persona it keeps is offered as its own row, `<program>#<member>`, asked and trained
with `member` naming it. Its owner is whoever uses the computer, so it is asked free and trained by them. It reaches an
LLM only through the Terminal: when it answers with a data request for its model, the console passes those items on
(model calls only) and calls it again with their answers.

A question answered in steps (or by a Persona that answers every question as a job, such as a coding consultant) is a
job: `persona_job_start` (free) starts it, the page follows it with `persona_job_status` (free, through its second,
light reference) and collects the answer with `persona_job_answer` (the Steps price) or, for a quick job,
`persona_ask` (the question's price); `persona_job_cancel` (free) stops it. A collection that finds no answer answers
`status: failed`, so the Terminal refunds what the run held; so does any call whose step the Persona did not answer.
"""
from __future__ import annotations

import copy
import hashlib
import re
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional

from jsonschema import Draft202012Validator

from phemacast.core import ai_consent
from phemacast.core import ai_consent_agents
from phemacast.core.data_requests import (AGENTS, LLM_GENERATION, LOCAL_RESOURCES, MODEL_DATA, REQUEST, SUPPLIED, checked_request,
                                          is_request)

from . import site_ai
from .ask import source_label
from .owner import entry_owner, is_owner, owners

CONSOLE, ASK, TRAIN, CONVERSATION, SETTINGS = 'persona_console', 'persona_ask', 'persona_train', 'conversation', 'persona_settings'
MEMBERS = 'persona_members'
JOB_START, JOB_STATUS, JOB_ANSWER, JOB_CANCEL = 'persona_job_start', 'persona_job_status', 'persona_job_answer', 'persona_job_cancel'
JOB_PULSES = (JOB_START, JOB_STATUS, JOB_ANSWER, JOB_CANCEL)
PLAZA, LOCAL = 'plaza', 'local'
REQUEST_KEY = {'type': 'string', 'pattern': '^[A-Za-z0-9_-]{8,128}$'}
AGENT = {'type': 'string', 'minLength': 1, 'maxLength': 200}
JOB = {'type': 'string', 'pattern': '^[0-9a-f]{16}$'}
MODE = {'enum': ['quick', 'steps']}


def _job_operation(*extra: str) -> Dict[str, Any]:
    properties = {'persona': AGENT, 'local': {'type': 'boolean'}, 'job': JOB, **({'mode': MODE} if 'mode' in extra else {})}
    return {'type': 'object', 'additionalProperties': False, 'required': ['persona', 'job', *extra], 'properties': properties}


# What a question carries to the Persona that answers it.
QUESTION_KEYS = ('question', 'language', 'history', ai_consent.PARAMETER)
OPERATIONS = {
    'personas': {'type': 'object', 'additionalProperties': False, 'properties': {}},
    'ask': {'type': 'object', 'additionalProperties': False, 'required': ['persona', 'question'],
            'properties': {'persona': AGENT, 'local': {'type': 'boolean'},
                           'question': {'type': 'string', 'minLength': 1, 'maxLength': 2000},
                           'language': {'type': 'string', 'maxLength': 20}, 'mode': MODE,
                           'history': {'type': 'array', 'maxItems': 8},
                           # The viewer's consent to send the question to the Persona's outside AI provider.
                           ai_consent.PARAMETER: ai_consent.schema()}},
    'job_status': _job_operation(),
    'job_answer': _job_operation('mode'),
    'job_cancel': _job_operation(),
    'train': {'type': 'object', 'additionalProperties': False, 'required': ['persona', 'operation', 'parameters'],
              'properties': {'persona': AGENT, 'local': {'type': 'boolean'},
                             'operation': {'type': 'string', 'pattern': '^[a-z_]{1,40}$'}, 'parameters': {'type': 'object'}}},
    'settings': {'type': 'object', 'additionalProperties': False, 'required': ['persona', 'operation', 'parameters'],
                 'properties': {'persona': AGENT, 'local': {'type': 'boolean'},
                                'operation': {'type': 'string', 'pattern': '^[a-z_]{1,40}$'}, 'parameters': {'type': 'object'}}},
}
# The view's reference sends this envelope; the pulse also takes the Terminal's answers to its data request.
ENVELOPE = {'type': 'object', 'additionalProperties': False, 'required': ['operation', 'parameters', 'request_key'],
            'properties': {'operation': {'enum': sorted(OPERATIONS)}, 'parameters': {'type': 'object'},
                           'request_key': REQUEST_KEY}}
PULSE_INPUT = {**copy.deepcopy(ENVELOPE), 'properties': {**copy.deepcopy(ENVELOPE['properties']), SUPPLIED: {'type': 'object'}}}
# The view's second, light reference sends only this: a running job's steps (free, changes nothing).
STATUS_ENVELOPE = {'type': 'object', 'additionalProperties': False, 'required': ['operation', 'parameters', 'request_key'],
                   'properties': {'operation': {'enum': ['job_status']}, 'parameters': {'type': 'object'},
                                  'request_key': REQUEST_KEY}}
ROLES = ('persona', 'consultant')
LISTING_SECONDS = 60.0
# What a program on the viewer's computer must run to be offered: (item suffix, pulses).
LOCAL_FINDS = (('ask', [ASK]), ('conversation', [CONVERSATION]), ('train', [TRAIN]), ('settings', [SETTINGS]),
               ('steps', [JOB_START, JOB_ANSWER]), ('members', [MEMBERS]))
# A kept Persona is `<program>#<member>`; a program lists at most this many, and the page asks at most this many programs.
MEMBER_MARK, MOST_MEMBERS, MOST_KEEPERS = '#', 32, 4
MEMBER_KEY = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
# What a kept Persona may have the Terminal do for it: find and call a model, nothing else; and how many times.
RELAYED_PULSES = ('llm_chat', 'llm_models')
MOST_RELAYS = 4
KEPT_ASKS_TOO_MUCH = 'The Persona asked for more than a model to answer with.'
NO_SUCH_PERSONA = 'That Persona is not offered here. Choose one from the list.'
NOT_ASKABLE = 'This Persona cannot be asked here.'
OWNER_ASKS = 'This Persona answers only its owner.'
OWNER_TRAINS = 'Only the owner of this Persona or an admin can do this.'
NOT_TRAINABLE = 'This Persona has not turned on training.'
NO_SETTINGS = 'This Persona offers no settings here yet. It gets them at its next restart.'
NO_STEPS = 'This Persona does not answer in steps here.'
NO_MEMBER = 'That Persona is no longer kept on this computer. Choose one from the list.'
NOT_ANSWERED = 'The Persona did not answer.'
HISTORY_CHARS = 4000
# A Persona's own short note under each of its answers, in its owner's words, by language: its card says it under this
# key (the Persona's `ask_and_train.answer_disclaimer`), and the picker row carries it to the page.
DISCLAIMER = 'persona_answer_disclaimer'
DISCLAIMER_CHARS, DISCLAIMER_LANGUAGES = 200, 12
LANGUAGE_TAG = re.compile(r'^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$')
# A Persona's name by language, as its card says it (its `ask_and_train.names`, such as {'en': 'Data Consultant',
# 'zh-Hant': '資料顧問'}): the page shows the one in the viewer's language, else the row's `name`.
NAMES = 'persona_names'
NAME_CHARS = 80
# A name written as a code (cyrus_vale), which people never read: the row shows the person its card names, or the words.
CODE_NAME = re.compile(r'^[a-z0-9]+(?:_[a-z0-9]+)+$')


def check(value: Any) -> Dict[str, Any]:
    errors = sorted(Draft202012Validator(PULSE_INPUT).iter_errors(value), key=lambda error: list(error.path))
    if not errors:
        errors = sorted(Draft202012Validator(OPERATIONS[value['operation']]).iter_errors(value['parameters']),
                        key=lambda error: list(error.path))
    if errors:
        raise ValueError('That request does not fit this page: ' + errors[0].message[:200])
    return copy.deepcopy(value)


def _pulses(card: Mapping[str, Any]) -> Dict[str, Mapping[str, Any]]:
    meta = card.get('meta') if isinstance(card.get('meta'), Mapping) else {}
    listed = meta.get('supported_pulses') or card.get('supported_pulses') or []
    return {str(p.get('pulse_name') or p.get('name')): p for p in listed if isinstance(p, Mapping)}


def _points(pulse: Optional[Mapping[str, Any]]) -> Optional[int]:
    value = (pulse or {}).get('cost_points', (pulse or {}).get('cost'))
    return value if type(value) is int and value >= 0 else None


def disclaimer_of(value: Any, chars: int = DISCLAIMER_CHARS) -> Dict[str, str]:
    """A Persona's note under its answers, by language tag ({'en': ..., 'zh-Hant': ...}): each a short line of plain
    text, at most `chars`; a single text is English. Anything else gives no note."""
    if isinstance(value, str):
        value = {'en': value}
    if not isinstance(value, Mapping):
        return {}
    found: Dict[str, str] = {}
    for language, text in value.items():
        line = ' '.join(str(text).split())[:chars] if isinstance(text, str) else ''
        if isinstance(language, str) and LANGUAGE_TAG.match(language) and line and len(found) < DISCLAIMER_LANGUAGES:
            found[language] = line
    return found


def names_of(value: Any) -> Dict[str, str]:
    """A Persona's name by language tag, as its card says it (NAMES): read as its note is, each at most NAME_CHARS."""
    return disclaimer_of(value, NAME_CHARS)


def shown_name(name: Any, meta: Any = None) -> str:
    """The name people read for a Persona: the name it is listed under, unless that is a code (cyrus_vale), which
    reads as the person its card names (meta.persona.name: Cyrus Vale) or else as words (Cyrus Vale)."""
    text = ' '.join(str(name or '').split())
    if not CODE_NAME.fullmatch(text):
        return text
    persona = meta.get('persona') if isinstance(meta, Mapping) and isinstance(meta.get('persona'), Mapping) else {}
    person = ' '.join(str(persona.get('name') or '').split())[:NAME_CHARS]
    return person or ' '.join(part.capitalize() for part in text.split('_'))


def offers_something(row: Mapping[str, Any]) -> bool:
    """Whether a picker row has anything for the viewer to do here, or says why it doesn't (it answers only its
    owner). A Plaza Persona with none of them, such as an App Consultant, is not listed."""
    return bool(row.get('ask') or row.get('train') or row.get('settings') or row.get('ownerOnly'))


def _row(agent_id: str, name: str, location: str, pulses: Mapping[str, Mapping[str, Any]], here: bool = False,
         owner_only: bool = False, viewer_owns: bool = False, viewer_trains: bool = False, jobs: bool = False,
         disclaimer: Any = None, meta: Any = None) -> Dict[str, Any]:
    """One picker row. A Persona that answers only its owner (its card says persona_owner_only) is asked by its owner
    alone and trained by its owner or an admin; anyone else sees why, before anything is paid. `steps` says it answers
    in steps (at `stepsPoints`); `jobs` says it answers every question as a job (its card says persona_answers_as_jobs);
    `disclaimer` is the note its card declares for under each answer (persona_answer_disclaimer); `aiProvider` is the
    outside company its card says writes its answers (ai_consent.CARD_META), which the viewer agrees to first; `siteAi`
    says it is the site's own AI, free up to `daily` questions a day, an answer in steps counting as `steps` (site_ai.py).
    `name` reads as people read it (shown_name), and `names` holds it by language when its card gives them (NAMES)."""
    note = disclaimer_of(disclaimer)
    names = names_of(_meta({'meta': meta}).get(NAMES))
    ask = ASK if ASK in pulses else CONVERSATION if CONVERSATION in pulses else None
    train = TRAIN in pulses
    if owner_only:
        ask, train = (ask if viewer_owns else None), (train and viewer_trains)
    steps = ask == ASK and JOB_START in pulses and JOB_ANSWER in pulses
    provider = ai_consent.card_provider(meta)
    free = site_ai.card_row(meta) if ask else None
    return {'agentId': agent_id, 'name': shown_name(name, meta)[:120] or 'Persona', 'location': location, 'here': here, 'ask': ask,
            'train': train, 'settings': SETTINGS in pulses, 'askPoints': _points(pulses.get(ask)) if ask else None,
            'steps': steps, 'stepsPoints': _points(pulses.get(JOB_ANSWER)) if steps else None,
            **({'jobs': True} if steps and jobs else {}),
            **({'ownerOnly': True} if owner_only and not viewer_owns else {}),
            **({'disclaimer': note} if note else {}),
            **({'names': names} if names else {}),
            **({'aiProvider': provider} if provider else {}),
            **({'siteAi': {'daily': free['daily'], 'steps': free['steps']}} if free else {})}


def here_name(persona: Any, mine: Optional[Mapping[str, Any]]) -> str:
    """The name the page's own Persona is listed under: as Plaza lists it to everyone (its own entry's card), else as it
    registers (a Persona's "<name> (Persona)"), else its agent name. Its agent name alone showed cyrus_vale (#928)."""
    card = mine.get('card') if isinstance(mine, Mapping) and isinstance(mine.get('card'), Mapping) else {}
    listed = str(card.get('name') or (mine or {}).get('name') or '').strip()
    if listed:
        return listed
    registered = getattr(persona, '_plaza_registration_persona_name', None)
    if callable(registered):
        try:
            return str(registered() or '').strip() or str(getattr(persona, 'name', '') or 'Persona')
        except Exception:
            pass
    return str(getattr(persona, 'name', '') or 'Persona')


def _meta(source: Any) -> Mapping[str, Any]:
    meta = source.get('meta') if isinstance(source, Mapping) else None
    return meta if isinstance(meta, Mapping) else {}


def failed(error: str, receipt: str) -> Dict[str, Any]:
    """An answer after a step the Persona did not answer: `status: failed` makes the Terminal refund what the run held
    (a top-level status would end the run in an error instead)."""
    return {'response': {'status': 'failed', 'error': str(error or NOT_ANSWERED)[:300]}, 'channel_receipt': receipt}


def _key(*parts: str) -> str:
    return hashlib.sha256('|'.join(parts).encode()).hexdigest()[:24]


def _admin(user: Mapping[str, Any]) -> bool:
    return str(user.get('role') or '').strip().lower() == 'admin'


class Console:
    """The console of one Persona, `persona`, which serves the page."""

    def __init__(self, persona: Any, *, now: Callable[[], float] = time.monotonic):
        self.persona, self.now = persona, now
        self._lock = threading.Lock()
        self._entries: tuple = (float('-inf'), [])

    # --- what the picker offers ---------------------------------------------------------------------------------

    def _directory(self) -> List[Mapping[str, Any]]:
        """Plaza's Personas as this Persona reads them, kept for a minute."""
        with self._lock:
            at, entries = self._entries
        if self.now() - at < LISTING_SECONDS:
            return entries
        found: List[Mapping[str, Any]] = []
        for role in ROLES:
            try:
                found += [e for e in self.persona.search(role=role) or [] if isinstance(e, Mapping)]
            except Exception:
                continue
        with self._lock:
            self._entries = (self.now(), found)
        return found

    def plaza(self, user: Mapping[str, Any]) -> List[Dict[str, Any]]:
        """This Persona first, then the Plaza Personas the viewer may use here: its owner's and the viewer's own, or
        every one for an admin."""
        here = str(getattr(self.persona, 'agent_id', '') or '')
        entries = self._directory()
        ids, _ = owners(self.persona)
        mine = next((e for e in entries if str(e.get('agent_id') or (e.get('card') or {}).get('agent_id') or '') == here), None)
        if mine is not None and entry_owner(mine):
            ids = ids | {entry_owner(mine)}
        viewer = str(user.get('id') or user.get('user_id') or '')
        allowed = ids | ({viewer} if viewer else set())
        admin = _admin(user)
        own = {str(p.get('pulse_name') or p.get('name')): p for p in getattr(self.persona, 'supported_pulses', []) or []
               if isinstance(p, Mapping)}
        mine_only = bool(getattr(self.persona, 'PERSONA_OWNER_ONLY', False))
        owns_here = is_owner(self.persona, user)
        card_here = _meta(getattr(self.persona, 'agent_card', None))
        rows = [_row(here, here_name(self.persona, mine), PLAZA, own, here=True, owner_only=mine_only,
                     viewer_owns=owns_here, viewer_trains=owns_here or admin,
                     jobs=card_here.get('persona_answers_as_jobs') is True, disclaimer=card_here.get(DISCLAIMER),
                     meta=card_here)] if here else []
        seen = {here}
        for entry in entries:
            card = entry.get('card') if isinstance(entry.get('card'), Mapping) else {}
            agent_id = str(entry.get('agent_id') or card.get('agent_id') or '')
            if not agent_id or agent_id in seen:
                continue
            if not admin and entry_owner(entry) not in allowed:
                continue  # another owner's Persona: offered to an admin only
            seen.add(agent_id)
            only = (card.get('meta') or {}).get('persona_owner_only') is True if isinstance(card.get('meta'), Mapping) else False
            owns = bool(viewer) and entry_owner(entry) == viewer
            row = _row(agent_id, str(card.get('name') or entry.get('name') or 'Persona'), PLAZA, _pulses(card),
                       owner_only=only, viewer_owns=owns, viewer_trains=owns or admin,
                       jobs=_meta(card).get('persona_answers_as_jobs') is True, disclaimer=_meta(card).get(DISCLAIMER),
                       meta=_meta(card))
            if offers_something(row):
                rows.append(row)
        rows[1:] = sorted(rows[1:], key=lambda row: row['name'].lower())
        return rows

    @staticmethod
    def keepers(found: Mapping[str, Any]) -> List[Dict[str, str]]:
        """The programs on the viewer's computer that keep Personas (`persona_members`), at most MOST_KEEPERS."""
        entry = found.get('members') if isinstance(found.get('members'), Mapping) else {}
        rows = [{'agentId': str(r['agentId']), 'name': str(r.get('name') or '')[:120]}
                for r in entry.get('resources') or [] if entry.get('status') == 'completed'
                and isinstance(r, Mapping) and r.get('agentId') and MEMBER_MARK not in str(r['agentId'])]
        return sorted(rows, key=lambda row: row['agentId'])[:MOST_KEEPERS]

    @staticmethod
    def member_items(receipt: str, keepers: List[Mapping[str, str]]) -> List[Dict[str, Any]]:
        return [{'id': 'pt-members-' + _key(receipt, keeper['agentId']), 'kind': MODEL_DATA, 'agentId': keeper['agentId'],
                 'pulse': MEMBERS, 'parameters': {}} for keeper in keepers]

    @staticmethod
    def members(keepers: List[Mapping[str, str]], answers: Mapping[str, Any]) -> List[Dict[str, Any]]:
        """Each Persona the programs keep, as its own row: asked free and trained by this computer's owner."""
        rows = []
        for keeper in keepers:
            entry = answers.get(keeper['agentId'])
            payload = entry.get('payload') if isinstance(entry, Mapping) and entry.get('status') == 'completed' else None
            payload = payload if isinstance(payload, Mapping) else {}
            payload = payload.get('result', payload) if isinstance(payload.get('result'), Mapping) else payload
            for member in (payload.get('members') or [])[:MOST_MEMBERS] if isinstance(payload.get('members'), list) else []:
                key = member.get('member') if isinstance(member, Mapping) else None
                if isinstance(key, str) and MEMBER_KEY.fullmatch(key):
                    rows.append(Console.member_row(keeper['agentId'] + MEMBER_MARK + key, str(member.get('name') or '')))
        return rows

    @staticmethod
    def member_row(agent_id: str, name: str) -> Dict[str, Any]:
        return _row(agent_id, ' '.join(name.split())[:120] or 'Persona', LOCAL, {ASK: {'cost_points': 0}, TRAIN: {}})

    @staticmethod
    def local(found: Mapping[str, Any], kept: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
        """The Personas on the viewer's computer, from the Terminal's answers to the `local-resources` items: each
        program, or each Persona a program keeps (`kept`, its rows) instead of the program."""
        keepers = {row['agentId'] for row in Console.keepers(found)}
        by_id: Dict[str, Dict[str, Any]] = {}
        for suffix, pulses in LOCAL_FINDS:
            entry = found.get(suffix) if isinstance(found.get(suffix), Mapping) else {}
            for resource in entry.get('resources') or [] if entry.get('status') == 'completed' else []:
                if not isinstance(resource, Mapping) or not resource.get('agentId') or str(resource['agentId']) in keepers \
                        or MEMBER_MARK in str(resource['agentId']):
                    continue
                row = by_id.setdefault(str(resource['agentId']), {'agentId': str(resource['agentId']),
                                                                  'name': str(resource.get('name') or 'Persona')[:120],
                                                                  'pulses': {}})
                row['pulses'].update({pulse: {} for pulse in pulses})
        rows = [_row(row['agentId'], row['name'], LOCAL, row['pulses']) for row in by_id.values()] + list(kept or [])
        return sorted(rows, key=lambda row: row['name'].lower())

    @staticmethod
    def local_items(receipt: str) -> List[Dict[str, Any]]:
        return [{'id': 'pt-local-' + suffix + '-' + _key(receipt, suffix), 'kind': LOCAL_RESOURCES, 'pulses': list(pulses)}
                for suffix, pulses in LOCAL_FINDS]

    @staticmethod
    def local_answers(receipt: str, supplied: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        """The Terminal's answers to this call's local finds, by suffix, or None while it has not answered them."""
        answers = {suffix: supplied.get('pt-local-' + suffix + '-' + _key(receipt, suffix)) for suffix, _ in LOCAL_FINDS}
        return answers if all(value is not None for value in answers.values()) else None

    # --- one call -----------------------------------------------------------------------------------------------

    def _chosen(self, parameters: Mapping[str, Any], user: Mapping[str, Any], found: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
        if parameters.get('local') and MEMBER_MARK in parameters['persona']:
            # A kept Persona: its program says itself whether it still keeps it (the Terminal calls only a program
            # running on this computer), so this costs no round.
            program, _, member = parameters['persona'].partition(MEMBER_MARK)
            return self.member_row(parameters['persona'], 'Persona') if program and MEMBER_KEY.fullmatch(member) else None
        rows = self.local(found or {}) if parameters.get('local') else self.plaza(user)
        return next((row for row in rows if row['agentId'] == parameters['persona']), None)

    @staticmethod
    def _conversation_input(parameters: Mapping[str, Any]) -> Dict[str, Any]:
        """A question for a Persona without Ask and Training: its conversation pulse takes one text, so the last turns
        come along in it."""
        turns = [t for t in parameters.get('history') or [] if isinstance(t, Mapping) and str(t.get('text') or '').strip()]
        if not turns:
            return {'incoming_text': parameters['question']}
        earlier = '\n'.join(f"{'Me' if t.get('role') == 'user' else 'You'}: {str(t.get('text'))[:800]}" for t in turns[-6:])
        return {'incoming_text': ('Earlier in this conversation:\n' + earlier)[-HISTORY_CHARS:] + '\n\nNow: ' + parameters['question']}

    @staticmethod
    def _conversation_answer(payload: Mapping[str, Any]) -> Dict[str, Any]:
        sources = [s for s in payload.get('rag_sources') or [] if isinstance(s, Mapping)]
        titles = [source_label(s) for s in sources if s.get('title') or s.get('source')][:6]
        return {'answer_id': str(payload.get('history_id') or ''), 'answer': str(payload.get('outgoing_text') or ''),
                'used': {'lessons': [], 'items': [], 'material': titles, 'kinds': {}}, 'llm': 'answered',
                'persona': str(payload.get('persona_name') or ''), 'mode': CONVERSATION}

    @staticmethod
    def relayed(payload: Mapping[str, Any], receipt: str, round_: int) -> List[tuple]:
        """A kept Persona's data request as the console passes it on: (its id, the item under the console's id). Only
        model calls pass: finding the models (agents, programs) and asking one."""
        items = checked_request(dict(payload))
        out = []
        for item in items:
            kind = item.get('kind')
            if kind == MODEL_DATA and item.get('pulse') not in RELAYED_PULSES or kind == LOCAL_RESOURCES and \
                    not set(item.get('pulses') or []) <= set(RELAYED_PULSES) or kind == AGENTS and \
                    not set(item.get('pulses') or []) <= set(RELAYED_PULSES) or kind not in (MODEL_DATA, LOCAL_RESOURCES, AGENTS, LLM_GENERATION):
                raise ValueError(KEPT_ASKS_TOO_MUCH)
            out.append((item['id'], {**item, 'id': 'pk-' + _key(receipt, str(round_), item['id'])}))
        return out

    def dispatch(self, data: Mapping[str, Any], user: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
        user = dict(user or {})
        receipt = data.get('request_key') if isinstance(data, Mapping) else None
        try:
            data = check(data)
            operation, parameters, receipt = data['operation'], data['parameters'], data['request_key']
            supplied = data.get(SUPPLIED) or {}
            kept_one = bool(parameters.get('local')) and MEMBER_MARK in str(parameters.get('persona') or '')
            if operation == 'personas' or parameters.get('local') and not kept_one:
                found = self.local_answers(receipt, supplied)
                if found is None:
                    return {'schema': REQUEST, 'requests': self.local_items(receipt), 'channel_receipt': receipt}
            else:
                found = None
            if operation == 'personas':
                keepers = self.keepers(found)
                lists = {keeper['agentId']: item for keeper, item in zip(keepers, self.member_items(receipt, keepers))}
                missing = [item for item in lists.values() if item['id'] not in supplied]
                if missing:
                    return {'schema': REQUEST, 'requests': missing, 'channel_receipt': receipt}
                local = self.local(found, self.members(keepers, {agent: supplied.get(item['id']) for agent, item in lists.items()}))
                unanswered = [str((found.get(s) or {}).get('error') or '') for s, _ in LOCAL_FINDS
                              if (found.get(s) or {}).get('status') != 'completed']
                return {'response': {'personas': self.plaza(user) + local, 'admin': _admin(user),
                                     **({'localUnavailable': unanswered[0][:200] or True} if unanswered else {})},
                        'channel_receipt': receipt}
            chosen = self._chosen(parameters, user, found)
            if chosen is None:
                return {'error': NO_SUCH_PERSONA, 'channel_receipt': receipt}
            mode = parameters.get('mode') or 'quick'
            if operation in ('ask', 'job_status', 'job_answer', 'job_cancel'):
                if not chosen['ask']:
                    return {'error': OWNER_ASKS if chosen.get('ownerOnly') else NOT_ASKABLE, 'channel_receipt': receipt}
                jobs = chosen.get('steps') and (mode == 'steps' or chosen.get('jobs'))
                if operation != 'ask' and not chosen.get('steps'):
                    return {'error': NO_STEPS, 'channel_receipt': receipt}
                if operation == 'ask' and mode == 'steps' and not chosen.get('steps'):
                    return {'error': NO_STEPS, 'channel_receipt': receipt}
            if operation == 'ask':
                pulse = chosen['ask']
                if jobs:
                    pulse, inputs = JOB_START, {**{k: parameters[k] for k in QUESTION_KEYS if k in parameters}, 'mode': mode}
                else:
                    inputs = ({k: parameters[k] for k in QUESTION_KEYS if k in parameters} if pulse == ASK
                              else self._conversation_input(parameters))
            elif operation == 'job_status':
                pulse, inputs = JOB_STATUS, {'job': parameters['job']}
            elif operation == 'job_cancel':
                pulse, inputs = JOB_CANCEL, {'job': parameters['job']}
            elif operation == 'job_answer':
                # A quick job is collected at the question's price, one in steps at the Steps price.
                pulse, inputs = (JOB_ANSWER if mode == 'steps' else ASK), {'job': parameters['job']}
            elif operation == 'settings':
                if not chosen['settings']:
                    return {'error': NO_SETTINGS, 'channel_receipt': receipt}
                pulse, inputs = SETTINGS, {'operation': parameters['operation'], 'parameters': parameters['parameters']}
            else:
                if not chosen['train']:
                    return {'error': OWNER_TRAINS if chosen.get('ownerOnly') else NOT_TRAINABLE, 'channel_receipt': receipt}
                pulse, inputs = TRAIN, {'operation': parameters['operation'], 'parameters': parameters['parameters']}
            if operation == 'ask' and pulse in (ASK, JOB_START) and ai_consent.PARAMETER in parameters:
                # The page sends the viewer's consent with every question. A Persona whose card names an outside AI
                # provider the viewer has not agreed to is not called: the page asks the viewer first, and nothing is
                # paid (a refused paid question used to cost its price). The Persona still checks for itself.
                provider = chosen.get('aiProvider')
                if provider and not ai_consent.granted(parameters[ai_consent.PARAMETER], provider):
                    answer = failed(ai_consent_agents.ask_first(provider), receipt)
                    answer['response']['consent'] = ai_consent.required(provider)['consent']
                    return answer
            agent_id = parameters['persona']
            if kept_one:
                if pulse not in (ASK, TRAIN):
                    return {'error': NO_STEPS, 'channel_receipt': receipt}
                agent_id, _, member = agent_id.partition(MEMBER_MARK)
                inputs = {**inputs, 'member': member}
            # A kept Persona answers with a data request for its model; the console passes it on and asks again.
            relayed: Dict[str, Any] = {}
            for round_ in range(MOST_RELAYS + 1):
                item_id = 'pt-' + _key(receipt, parameters['persona'], pulse, *([str(round_)] if round_ else []))
                entry = supplied.get(item_id)
                if entry is None:
                    asked = {**inputs, SUPPLIED: dict(relayed)} if relayed else inputs
                    return {'schema': REQUEST, 'requests': [{'id': item_id, 'kind': MODEL_DATA, 'agentId': agent_id,
                                                             'pulse': pulse, 'parameters': asked}], 'channel_receipt': receipt}
                # From here a paid step may be held: an answer without one says `status: failed`, so the run refunds.
                if not isinstance(entry, Mapping) or entry.get('status') != 'completed':
                    error = str(entry.get('error') or NOT_ANSWERED) if isinstance(entry, Mapping) else NOT_ANSWERED
                    return failed(error, receipt)
                payload = entry.get('payload') if isinstance(entry.get('payload'), Mapping) else {}
                payload = payload.get('result', payload) if isinstance(payload.get('result'), Mapping) else payload
                if not (kept_one and is_request(payload)):
                    break
                try:
                    items = self.relayed(payload, receipt, round_)
                except ValueError as error:
                    return failed(str(error) if str(error) == KEPT_ASKS_TOO_MUCH else NOT_ANSWERED, receipt)
                waiting = [item for _, item in items if item['id'] not in supplied]
                if waiting:
                    return {'schema': REQUEST, 'requests': waiting, 'channel_receipt': receipt}
                relayed.update({inner: supplied[item['id']] for inner, item in items})
            else:
                return failed(NOT_ANSWERED, receipt)
            if payload.get('error'):
                answer = failed(str(payload['error']), receipt)
                if pulse == JOB_START and isinstance(payload.get('open'), Mapping):
                    answer['response']['open'] = dict(payload['open'])  # the caller's own job, which the page follows
                if isinstance(payload.get('consent'), Mapping):
                    answer['response']['consent'] = dict(payload['consent'])  # the page asks the viewer, then asks again
                return answer
            if pulse == CONVERSATION:
                response = self._conversation_answer(payload)
                if not response['answer']:
                    return failed(NOT_ANSWERED, receipt)
            else:
                response = payload.get('response') if pulse in (TRAIN, SETTINGS) else payload
            if not isinstance(response, Mapping):
                return failed(NOT_ANSWERED, receipt)
            if operation == 'job_answer' and not str(response.get('answer') or '').strip():
                return failed(NOT_ANSWERED, receipt)
            return {'response': dict(response), 'channel_receipt': receipt}
        except ValueError as error:
            return {'error': str(error)[:300], **({'channel_receipt': receipt} if isinstance(receipt, str) else {})}
