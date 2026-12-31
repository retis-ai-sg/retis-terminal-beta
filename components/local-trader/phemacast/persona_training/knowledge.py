"""What a Persona has been taught through Ask and Train, kept in its own state folder.

- lessons: short notes its owner approved, about something the Persona names (a scope its owner chose) or in general.
  Answers use the active ones; a lesson turned off stays listed but unused, and a deleted one is gone.
- suggestions: a lesson or a corrected answer someone signed in proposed, waiting for the owner. The suggester is kept
  only as a digest, so people see their own suggestions without the Persona keeping who they are.
- ratings: stars other people gave an answer, by digest. The owner's own rating and corrections go to the Persona's
  review history instead, where its other pulses learn from them too.

Pending suggestions go after `KEEP_DAYS`. Deletion is real: nothing keeps an old copy. Answers themselves are the
Persona's response history, as for its conversation pulse.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
import sqlite3
import threading
from typing import Any, Callable, Dict, Iterable, List, Optional

KEEP_DAYS = 30
LESSON_CHARS = 1000
ANSWER_CHARS = 12000
ADVICE_CHARS = 1000  # how to answer better, given with a correction
MAX_LESSONS = 500
MAX_PENDING = 200
MAX_PENDING_EACH = 20
GENERAL = 'general'
SUGGESTION_KINDS = ('lesson', 'correction')
_TOKEN = re.compile(r'[a-z0-9][a-z0-9_.\-]*|[㐀-鿿]', re.IGNORECASE)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _text(value: Any, limit: int = 0) -> str:
    text = str(value or '').strip()
    return text[:limit] if limit else text


def tokens(value: Any) -> set:
    """Lowercased words, and single CJK characters, for matching a question to what was taught."""
    return {token.lower().strip('.-') for token in _TOKEN.findall(str(value or '')) if token.strip('.-')}


def digest(value: Any) -> str:
    """A stable, non-reversible name for a caller (never stored as the caller's own id)."""
    return hashlib.sha256(('persona-training-caller:' + str(value or '')).encode()).hexdigest()[:24]


def scope_of(value: Any, kinds: Iterable[str] = (GENERAL, 'topic')) -> Dict[str, str]:
    """A lesson's scope: in general, or about one named thing of a kind the Persona offers."""
    scope = dict(value) if isinstance(value, dict) else {}
    kind = _text(scope.get('type')) or GENERAL
    if kind not in set(kinds) | {GENERAL}:
        raise ValueError('Choose what this lesson is about.')
    if kind == GENERAL:
        return {'type': GENERAL}
    target = _text(scope.get('target'), 160)
    if not target:
        raise ValueError('Name what this lesson is about.')
    result = {'type': kind, 'target': target}
    within = _text(scope.get('within'), 120)
    if within:
        result['within'] = within
    return result


class Knowledge:
    """A Persona's taught knowledge in one SQLite file."""

    def __init__(self, path: Any, *, now: Callable[[], datetime] = _now):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.path.parent.chmod(0o700)
        except OSError:
            pass
        self.now = now
        self._guard = threading.RLock()
        with self._guard, self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS lessons (
                    id TEXT PRIMARY KEY, scope_json TEXT NOT NULL, text TEXT NOT NULL, active INTEGER NOT NULL,
                    origin TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS suggestions (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, scope_json TEXT NOT NULL, text TEXT NOT NULL,
                    answer_id TEXT NOT NULL, rating INTEGER NOT NULL, suggester TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ratings (
                    answer_id TEXT NOT NULL, rater TEXT NOT NULL, rating INTEGER NOT NULL, comment TEXT NOT NULL,
                    rated_at TEXT NOT NULL, PRIMARY KEY (answer_id, rater));
            """)
            # A suggested correction may also say how to answer better (added 2026-11-26; older stores get the column).
            columns = {row['name'] for row in connection.execute('PRAGMA table_info(suggestions)')}
            if 'comment' not in columns:
                connection.execute("ALTER TABLE suggestions ADD COLUMN comment TEXT NOT NULL DEFAULT ''")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _stamp(self) -> str:
        return self.now().isoformat()

    @staticmethod
    def new_id(kind: str) -> str:
        return f'{kind}-{secrets.token_hex(12)}'

    # --- lessons ------------------------------------------------------------------------------------------------

    @staticmethod
    def _lesson(row: sqlite3.Row) -> Dict[str, Any]:
        return {'id': row['id'], 'scope': json.loads(row['scope_json']), 'text': row['text'], 'active': bool(row['active']),
                'origin': row['origin'], 'created_at': row['created_at'], 'updated_at': row['updated_at']}

    def lessons(self, *, active_only: bool = False) -> List[Dict[str, Any]]:
        query = 'SELECT * FROM lessons' + (' WHERE active=1' if active_only else '') + ' ORDER BY updated_at DESC, id'
        with self._guard, self._connect() as connection:
            return [self._lesson(row) for row in connection.execute(query).fetchall()]

    def lesson(self, lesson_id: str) -> Optional[Dict[str, Any]]:
        with self._guard, self._connect() as connection:
            row = connection.execute('SELECT * FROM lessons WHERE id=?', (_text(lesson_id),)).fetchone()
        return self._lesson(row) if row else None

    def add_lesson(self, scope: Dict[str, str], text: Any, *, origin: str = 'owner') -> Dict[str, Any]:
        text = _text(text, LESSON_CHARS)
        if not text:
            raise ValueError('Write the lesson first.')
        stamp, lesson_id = self._stamp(), self.new_id('lesson')
        with self._guard, self._connect() as connection:
            if connection.execute('SELECT COUNT(*) FROM lessons').fetchone()[0] >= MAX_LESSONS:
                raise ValueError(f'A Persona keeps at most {MAX_LESSONS} lessons. Delete some first.')
            connection.execute('INSERT INTO lessons VALUES (?, ?, ?, 1, ?, ?, ?)',
                               (lesson_id, json.dumps(scope, sort_keys=True), text, origin, stamp, stamp))
        return self.lesson(lesson_id)

    def update_lesson(self, lesson_id: str, *, text: Any = None, scope: Optional[Dict[str, str]] = None,
                      active: Optional[bool] = None) -> Dict[str, Any]:
        current = self.lesson(lesson_id)
        if current is None:
            raise KeyError('That lesson is no longer there.')
        new_text = current['text'] if text is None else _text(text, LESSON_CHARS)
        if not new_text:
            raise ValueError('Write the lesson first.')
        new_scope = current['scope'] if scope is None else scope
        new_active = current['active'] if active is None else bool(active)
        with self._guard, self._connect() as connection:
            connection.execute('UPDATE lessons SET text=?, scope_json=?, active=?, updated_at=? WHERE id=?',
                               (new_text, json.dumps(new_scope, sort_keys=True), int(new_active), self._stamp(),
                                current['id']))
        return self.lesson(current['id'])

    def delete_lesson(self, lesson_id: str) -> bool:
        with self._guard, self._connect() as connection:
            return connection.execute('DELETE FROM lessons WHERE id=?', (_text(lesson_id),)).rowcount > 0

    def relevant(self, question: Any, *, mentioned: Iterable[str] = (), limit: int = 8) -> List[Dict[str, Any]]:
        """The active lessons that bear on a question: those about something it names, then by shared words.
        General lessons come along, newest first, after the matching ones."""
        asked = tokens(question)
        lowered = str(question or '').lower()
        named = {str(item).lower() for item in mentioned if str(item).strip()}
        scored = []
        for lesson in self.lessons(active_only=True):
            scope = lesson['scope']
            target = str(scope.get('target') or '').lower()
            about = tokens(target) | ({str(scope.get('within')).lower()} if scope.get('within') else set())
            words = tokens(lesson['text'])
            shared = len(asked & (words | about))
            hit = bool(target) and (target in named or target in asked or target in lowered or bool(about & named))
            if scope['type'] == GENERAL:
                score = 1.0 + shared / (len(words) or 1)
            elif hit:
                score = 10.0 + shared
            elif shared:
                score = 2.0 + shared / (len(words) or 1)
            else:
                continue
            scored.append((score, lesson['updated_at'], lesson))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [lesson for _, _, lesson in scored[:limit]]

    def about(self, kind: str, target: str) -> List[Dict[str, Any]]:
        """The active lessons about one named thing of one kind."""
        wanted = str(target or '').lower()
        return [lesson for lesson in self.lessons(active_only=True)
                if lesson['scope']['type'] == kind and str(lesson['scope'].get('target') or '').lower() == wanted]

    # --- suggestions --------------------------------------------------------------------------------------------

    @staticmethod
    def _suggestion(row: sqlite3.Row) -> Dict[str, Any]:
        return {'id': row['id'], 'kind': row['kind'], 'scope': json.loads(row['scope_json']), 'text': row['text'],
                'comment': row['comment'] if 'comment' in row.keys() else '',
                'answer_id': row['answer_id'], 'rating': int(row['rating']), 'suggester': row['suggester'],
                'created_at': row['created_at']}

    def suggest(self, kind: str, *, text: Any, suggester: str, scope: Optional[Dict[str, str]] = None,
                answer_id: str = '', rating: int = 0, comment: Any = '') -> Dict[str, Any]:
        if kind not in SUGGESTION_KINDS:
            raise ValueError('Suggest a lesson or a corrected answer.')
        text = _text(text, LESSON_CHARS if kind == 'lesson' else ANSWER_CHARS)
        comment = _text(comment, ADVICE_CHARS) if kind == 'correction' else ''
        if not text and not comment:
            raise ValueError('Write the suggestion first.')
        if not suggester:
            raise PermissionError('Sign in to suggest.')
        self.prune()
        with self._guard, self._connect() as connection:
            if connection.execute('SELECT COUNT(*) FROM suggestions').fetchone()[0] >= MAX_PENDING:
                raise ValueError('Many suggestions are waiting for the owner. Try again later.')
            if connection.execute('SELECT COUNT(*) FROM suggestions WHERE suggester=?', (suggester,)).fetchone()[0] >= MAX_PENDING_EACH:
                raise ValueError(f'You have {MAX_PENDING_EACH} suggestions waiting. Wait for the owner to review them.')
            suggestion_id = self.new_id('suggestion')
            connection.execute('INSERT INTO suggestions (id, kind, scope_json, text, answer_id, rating, suggester, '
                               'created_at, comment) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                               (suggestion_id, kind, json.dumps(scope or {'type': GENERAL}, sort_keys=True), text,
                                _text(answer_id, 128), max(0, min(int(rating or 0), 5)), suggester, self._stamp(), comment))
        return self.suggestion(suggestion_id)

    def suggestion(self, suggestion_id: str) -> Optional[Dict[str, Any]]:
        with self._guard, self._connect() as connection:
            row = connection.execute('SELECT * FROM suggestions WHERE id=?', (_text(suggestion_id),)).fetchone()
        return self._suggestion(row) if row else None

    def suggestions(self, *, suggester: Optional[str] = None) -> List[Dict[str, Any]]:
        self.prune()
        query, args = 'SELECT * FROM suggestions', ()
        if suggester is not None:
            query, args = query + ' WHERE suggester=?', (suggester,)
        with self._guard, self._connect() as connection:
            return [self._suggestion(row) for row in connection.execute(query + ' ORDER BY created_at DESC', args).fetchall()]

    def drop_suggestion(self, suggestion_id: str) -> bool:
        with self._guard, self._connect() as connection:
            return connection.execute('DELETE FROM suggestions WHERE id=?', (_text(suggestion_id),)).rowcount > 0

    def prune(self) -> int:
        """Forget pending suggestions older than KEEP_DAYS."""
        cutoff = (self.now() - timedelta(days=KEEP_DAYS)).isoformat()
        with self._guard, self._connect() as connection:
            return connection.execute('DELETE FROM suggestions WHERE created_at<?', (cutoff,)).rowcount

    # --- ratings ------------------------------------------------------------------------------------------------

    def rate(self, answer_id: str, rater: str, rating: int, comment: Any = '') -> Dict[str, Any]:
        if not 1 <= int(rating) <= 5:
            raise ValueError('Choose one to five stars.')
        with self._guard, self._connect() as connection:
            connection.execute('INSERT OR REPLACE INTO ratings VALUES (?, ?, ?, ?, ?)',
                               (_text(answer_id, 128), rater, int(rating), _text(comment, 1000), self._stamp()))
        return {'answer_id': answer_id, 'rating': int(rating)}

    def ratings(self, answer_id: str) -> List[Dict[str, Any]]:
        with self._guard, self._connect() as connection:
            rows = connection.execute('SELECT * FROM ratings WHERE answer_id=?', (_text(answer_id),)).fetchall()
        return [{'rating': row['rating'], 'comment': row['comment'], 'rated_at': row['rated_at']} for row in rows]
