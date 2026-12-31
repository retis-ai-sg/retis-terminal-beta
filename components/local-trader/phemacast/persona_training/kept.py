"""Personas a program on the person's own computer keeps for them, asked and trained like any other Persona.

Alvin, 2026-12-03, of a Trader kept in Local Trader: "they are both consultant and make sure they can access by ask and
train". One program (Local Trader keeps any number of Traders) is one resource on the computer, so the Ask and Training
page offers each Persona it keeps as a row of its own, named `<program>#<member>` as Trader View names a kept Trader:

- `persona_members` (free) lists them: `{members: [{member, name}]}`;
- `persona_ask` (free) answers one question for `member`;
- `persona_train` (free) trains `member`: lessons, ratings and corrections (train.py).

What each one keeps (its answers, its owner's reviews of them, its lessons and the model that answered it last) stays
in the program's own state folder (AGENTS.md: a local service may keep its user's data). Only this computer's owner
reaches the program (local resources are trusted by being on the computer), so every caller is the owner, who trains
and corrects directly.

The program holds no key and calls no agent: a question's LLM is a data request the person's Terminal answers, passed
on by the page's console (console.py). The model is the one that answered this Persona last; else the first model
on this computer (Local LLM, free), then the site's default model, then a model the person keeps a key for
(llm_choice.py).
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from jsonschema import Draft202012Validator

from phemacast.core import ai_consent, llm_choice
from phemacast.core.data_requests import REQUEST, SUPPLIED

from . import ask as asking
from . import train as training
from .knowledge import Knowledge

MEMBERS = 'persona_members'
ASK, TRAIN = 'persona_ask', 'persona_train'
PULSES = (MEMBERS, ASK, TRAIN)
MEMBER = {'type': 'string', 'pattern': '^[A-Za-z0-9_-]{1,64}$'}
MEMBER_KEY = re.compile(MEMBER['pattern'])
# Who calls a program on this computer: its owner (no Plaza account is known here; local resources need none).
OWNER = 'local-owner'
OWNER_USER = {'id': OWNER, 'role': 'owner'}
MOST_MEMBERS = 32
ANSWER_TOKENS = 1500
INPUTS = {
    MEMBERS: {'type': 'object', 'additionalProperties': False, 'properties': {}},
    ASK: {'type': 'object', 'additionalProperties': False, 'required': ['member', 'question'], 'properties': {
        'member': MEMBER, **asking.INPUT['properties'], SUPPLIED: {'type': 'object'},
        # The page sends the viewer's consent for outside AI providers with every question; the model here is the one
        # the person's own Terminal runs, under its own rules, so it is not read.
        ai_consent.PARAMETER: ai_consent.schema()}},
    TRAIN: {'type': 'object', 'additionalProperties': False, 'required': ['member', 'operation', 'parameters'],
            'properties': {'member': MEMBER, 'operation': {'type': 'string', 'pattern': '^[a-z_]{1,40}$'},
                           'parameters': {'type': 'object'}}},
}
DESCRIPTIONS = {
    MEMBERS: 'The Personas this program keeps on this computer, each asked and trained on its own.',
    ASK: 'Answer one question as one of the Personas kept here, from what its owner taught it.',
    TRAIN: 'Teach one of the Personas kept here: lessons, ratings and corrected answers.',
}


def definitions(tags=('local',)) -> List[Dict[str, Any]]:
    """The three pulses, free, as a program's card lists them."""
    return [{'name': name, 'pulse_name': name, 'pulse_address': 'phemacast:' + name, 'description': DESCRIPTIONS[name],
             'input_schema': INPUTS[name], 'output_schema': {'type': 'object'}, 'tags': ['persona', *tags], 'cost': 0,
             'cost_points': 0} for name in PULSES]


def checked(name: str, value: Any) -> Dict[str, Any]:
    errors = sorted(Draft202012Validator(INPUTS[name]).iter_errors(value), key=lambda error: list(error.path))
    if errors:
        raise ValueError('That request does not fit this Persona: ' + errors[0].message[:200])
    return dict(value)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    """What every Persona one program keeps holds, in its state folder: `personas.sqlite` (answers, reviews and the
    model that answered last) and one lessons file each (`lessons/<member>.sqlite`)."""

    def __init__(self, folder: Any, *, now: Callable[[], str] = _now):
        self.folder = Path(folder).expanduser().resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path, self.now = self.folder / 'personas.sqlite', now
        self.lock = threading.Lock()
        self._knowledge: Dict[str, Knowledge] = {}
        with self._connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS answers (id TEXT PRIMARY KEY, member TEXT NOT NULL, created TEXT NOT NULL, '
                       'entry TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS reviews (seq INTEGER PRIMARY KEY AUTOINCREMENT, member TEXT NOT NULL, '
                       'answer TEXT NOT NULL, created TEXT NOT NULL, review TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS models (member TEXT PRIMARY KEY, choice TEXT NOT NULL)')

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def knowledge(self, member: str) -> Knowledge:
        if not MEMBER_KEY.fullmatch(member):
            raise ValueError('That is not a Persona kept here.')
        with self.lock:
            if member not in self._knowledge:
                self._knowledge[member] = Knowledge(self.folder / 'lessons' / f'{member}.sqlite')
            return self._knowledge[member]

    def record(self, member: str, entry: Mapping[str, Any]) -> Dict[str, Any]:
        saved = {**dict(entry), 'id': 'answer-' + secrets.token_hex(12), 'created_at': self.now()}
        with self.lock, self._connect() as db:
            db.execute('INSERT INTO answers (id, member, created, entry) VALUES (?, ?, ?, ?)',
                       (saved['id'], member, saved['created_at'], json.dumps(saved, default=str)))
        return saved

    def answers(self, member: str) -> Dict[str, Dict[str, Any]]:
        with self.lock, self._connect() as db:
            rows = db.execute('SELECT id, entry FROM answers WHERE member = ? ORDER BY created DESC LIMIT 500', (member,))
            return {key: json.loads(entry) for key, entry in rows}

    def review(self, member: str, review: Mapping[str, Any]) -> Dict[str, Any]:
        saved = {**dict(review), 'created_at': self.now()}
        with self.lock, self._connect() as db:
            db.execute('INSERT INTO reviews (member, answer, created, review) VALUES (?, ?, ?, ?)',
                       (member, str(review.get('history_id') or ''), saved['created_at'], json.dumps(saved, default=str)))
        return saved

    def reviews(self, member: str) -> Dict[str, Dict[str, Any]]:
        """The latest review of each answer: a later one replaces the earlier."""
        with self.lock, self._connect() as db:
            rows = db.execute('SELECT answer, review FROM reviews WHERE member = ? ORDER BY seq', (member,))
            return {answer: json.loads(review) for answer, review in rows}

    def model(self, member: str) -> Optional[Dict[str, str]]:
        with self.lock, self._connect() as db:
            row = db.execute('SELECT choice FROM models WHERE member = ?', (member,)).fetchone()
        try:
            return llm_choice.checked(json.loads(row[0])) if row else None
        except (ValueError, TypeError):
            return None

    def keep_model(self, member: str, choice: Optional[Mapping[str, str]]) -> None:
        with self.lock, self._connect() as db:
            if choice:
                db.execute('INSERT OR REPLACE INTO models (member, choice) VALUES (?, ?)', (member, json.dumps(dict(choice))))
            else:
                db.execute('DELETE FROM models WHERE member = ?', (member,))

    def forget(self, member: str) -> None:
        """Everything one Persona kept here, when its program removes it."""
        with self.lock, self._connect() as db:
            for table in ('answers', 'reviews', 'models'):
                db.execute(f'DELETE FROM {table} WHERE member = ?', (member,))
        with self.lock:
            self._knowledge.pop(member, None)
        lessons = self.folder / 'lessons' / f'{member}.sqlite'
        if MEMBER_KEY.fullmatch(member) and lessons.exists():
            lessons.unlink()


class Kept:
    """One kept Persona as Ask (ask.py) and Training (train.py) see it: its name and voice, and its answers and reviews
    in the program's store. Its owner is whoever reaches the program on this computer."""

    PERSONA_OWNER_ONLY = True

    def __init__(self, store: Store, member: str, name: str, voice: str):
        if not MEMBER_KEY.fullmatch(member):
            raise ValueError('That is not a Persona kept here.')
        self.store, self.member, self.name, self.voice = store, member, str(name or 'Persona')[:120], str(voice or '')

    def _configuration_owner_id(self) -> str:
        return OWNER

    def _system_prompt(self, mode: str = 'conversation') -> str:
        return self.voice

    def persona_ask_material(self, query: str) -> List[Any]:
        return []  # everything it knows is its voice and its owner's lessons and corrections

    def _record_response(self, entry: Mapping[str, Any]) -> Dict[str, Any]:
        return self.store.record(self.member, entry)

    def _history_entries_by_id(self) -> Dict[str, Dict[str, Any]]:
        return self.store.answers(self.member)

    def _latest_reviews_by_history_id(self) -> Dict[str, Dict[str, Any]]:
        return self.store.reviews(self.member)

    def record_review(self, review: Mapping[str, Any]) -> Dict[str, Any]:
        return self.store.review(self.member, review)


def voice(name: str, fields: Mapping[str, Any], role: str = 'Persona') -> str:
    """A kept Persona's voice from its profile, the fields its owner wrote (each one line of data, quoted)."""
    lines = [f'You are {str(name or role)[:120]}, a {role} your owner keeps on their own computer.']
    for label, value in fields.items():
        text = ' '.join(str(value or '').split())[:2000]
        if text:
            lines.append(f'{label}: {text}')
    return '\n'.join(lines)


def _request(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {'schema': REQUEST, 'requests': items}


def pick(found: Mapping[str, List[Mapping[str, Any]]]) -> Optional[Dict[str, str]]:
    """The model a kept Persona answers with when it has none yet: the first on this computer (free), then the site's
    default, then one the person keeps a key for."""
    for group, usable in (('local', lambda c: True), ('site', lambda c: True), ('own', lambda c: c.get('key'))):
        for choice in found.get(group) or []:
            if usable(choice):
                try:
                    return llm_choice.checked(choice)
                except ValueError:
                    continue
    return None


def ask(store: Store, persona: Kept, data: Mapping[str, Any]) -> Dict[str, Any]:
    """One question: a data request for its model while the Terminal has not answered it, else the answer, recorded."""
    data = checked(ASK, data)
    supplied = data.pop(SUPPLIED, None) or {}
    data.pop('member', None)
    data.pop(ai_consent.PARAMETER, None)
    knowledge = store.knowledge(persona.member)
    messages = asking.prepare(persona, knowledge, data)['messages']
    choice, remembered = store.model(persona.member), True
    if choice is None:
        remembered = False
        state, found = llm_choice.listing(supplied)
        if state == 'request':
            return _request(found)
        choice = pick(found)
    text = None
    if choice is not None:
        item_id = 'kept-llm-' + hashlib.sha256(json.dumps([choice, messages], sort_keys=True).encode()).hexdigest()[:24]
        if item_id not in supplied:
            return _request([llm_choice.item(item_id, choice, messages, ANSWER_TOKENS)])
        text, _ = llm_choice.text_of(supplied[item_id])
        if text is None and remembered:
            store.keep_model(persona.member, None)  # the model it used last didn't answer: choose again
            state, found = llm_choice.listing(supplied)
            if state == 'request':
                return _request(found)
            again = pick(found)
            if again is not None and again != choice:
                return ask(store, persona, {**data, 'member': persona.member, SUPPLIED: supplied})
        store.keep_model(persona.member, choice if text is not None else None)
    return asking.answer(persona, knowledge, data, complete=(lambda _messages: text) if text else None)


def train(store: Store, persona: Kept, data: Mapping[str, Any]) -> Dict[str, Any]:
    """One training step, by this computer's owner: `{response}` or `{error}`."""
    data = checked(TRAIN, data)
    return training.dispatch(training.Trainer(persona, store.knowledge(persona.member)),
                             {'operation': data['operation'], 'parameters': data['parameters']}, OWNER_USER)


__all__ = ['ASK', 'INPUTS', 'Kept', 'MEMBERS', 'OWNER', 'PULSES', 'Store', 'TRAIN', 'ask', 'checked', 'definitions', 'pick',
           'train', 'voice']
