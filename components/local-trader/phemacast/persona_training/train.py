"""Training a Persona: lessons, corrected answers, ratings, and reviews of what it wrote.

Anyone signed in may rate an answer and suggest a lesson or a corrected answer. The Persona's owner, or a Plaza admin,
approves suggestions, teaches and corrects directly, turns lessons off or deletes them, and removes corrections. The owner's
ratings and corrections go to the Persona's review history (`record_review`), where its other pulses learn from them
too; the latest review of an answer replaces earlier ones, so a removed correction stops counting. A Persona may also
offer things it wrote for its owner to approve or send back (`persona_reviewables`, `persona_review_item`).

`persona_train` takes `{operation, parameters}` from the Terminal, on the signed-in account, and answers
`{response}` or `{error}`; a refusal is an answer, not a failed call.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Mapping, Optional

from jsonschema import Draft202012Validator

from .knowledge import ADVICE_CHARS, ANSWER_CHARS, GENERAL, LESSON_CHARS, Knowledge, digest, scope_of
from .owner import is_admin, is_owner

ANSWER_ID = {'type': 'string', 'pattern': '^[A-Za-z0-9_.:-]{1,128}$'}
LESSON_ID = {'type': 'string', 'pattern': '^lesson-[0-9a-f]{16,32}$'}
SUGGESTION_ID = {'type': 'string', 'pattern': '^suggestion-[0-9a-f]{16,32}$'}
ITEM_ID = {'type': 'string', 'pattern': '^[A-Za-z0-9_.:-]{1,160}$'}


def record(properties: Mapping[str, Any], required=()) -> Dict[str, Any]:
    return {'type': 'object', 'additionalProperties': False, 'properties': dict(properties), 'required': list(required)}


SCOPE = record({'type': {'type': 'string', 'pattern': '^[a-z_]{1,32}$'}, 'target': {'type': 'string', 'maxLength': 160},
                'within': {'type': 'string', 'maxLength': 120}}, ['type'])
LESSON = {'type': 'string', 'minLength': 1, 'maxLength': LESSON_CHARS}
RATING = {'type': 'integer', 'minimum': 1, 'maximum': 5}
ADVICE = {'type': 'string', 'maxLength': ADVICE_CHARS}
OPERATIONS = {
    'state': record({}),
    'lesson_add': record({'scope': SCOPE, 'text': LESSON}, ['scope', 'text']),
    'lesson_update': record({'lesson_id': LESSON_ID, 'scope': SCOPE, 'text': LESSON, 'active': {'type': 'boolean'}}, ['lesson_id']),
    'lesson_delete': record({'lesson_id': LESSON_ID}, ['lesson_id']),
    'suggestion_approve': record({'suggestion_id': SUGGESTION_ID, 'text': {'type': 'string', 'maxLength': ANSWER_CHARS},
                                  'comment': ADVICE}, ['suggestion_id']),
    'suggestion_reject': record({'suggestion_id': SUGGESTION_ID}, ['suggestion_id']),
    'rate': record({'answer_id': ANSWER_ID, 'rating': RATING, 'comment': {'type': 'string', 'maxLength': 1000}}, ['answer_id', 'rating']),
    # A correction is an edited answer, advice on how to answer better, or both.
    'correct': record({'answer_id': ANSWER_ID, 'text': {'type': 'string', 'maxLength': ANSWER_CHARS}, 'comment': ADVICE,
                       'rating': RATING}, ['answer_id']),
    'corrections': record({}),
    'answers': record({}),
    'correction_remove': record({'answer_id': ANSWER_ID}, ['answer_id']),
    'reviews': record({'language': {'type': 'string', 'maxLength': 20}}),
    'review_decide': record({'item': ITEM_ID, 'decision': {'enum': ['approve', 'send_back']},
                             'reason': {'type': 'string', 'maxLength': 600}, 'language': {'type': 'string', 'maxLength': 20}},
                            ['item', 'decision']),
}
OWNER_ONLY = {'lesson_update', 'lesson_delete', 'suggestion_approve', 'corrections', 'answers', 'correction_remove',
              'reviews', 'review_decide'}
NOTHING_TO_SAVE = 'Edit the answer or say how to answer better.'
ANSWERS_SHOWN = 50
OWNER_ONLY_MESSAGE = 'Only the owner of this Persona or an admin can do this.'
CORRECTION_RATING = 2  # an answer the owner had to correct was not a good one
INPUT = record({'operation': {'enum': sorted(OPERATIONS)}, 'parameters': {'type': 'object'}}, ['operation', 'parameters'])
DEFAULT_SCOPES = [{'type': 'topic', 'label': {'en': 'Topic', 'zh-Hant': '主題'},
                   'hint': {'en': 'A topic, e.g. Taiwan semiconductors', 'zh-Hant': '主題，例如台灣半導體'}}]


def follows(entry: Mapping[str, Any]) -> Dict[str, str]:
    """The question a follow-up answer followed, as the Corrections and Answers lists show it."""
    context = entry.get('context') if isinstance(entry.get('context'), Mapping) else {}
    earlier = str(context.get('question') or '').strip()[:300]
    return {'follows': earlier} if earlier else {}


def check(value: Any) -> Dict[str, Any]:
    errors = sorted(Draft202012Validator(INPUT).iter_errors(value), key=lambda error: list(error.path))
    if not errors:
        errors = sorted(Draft202012Validator(OPERATIONS[value['operation']]).iter_errors(value['parameters']),
                        key=lambda error: list(error.path))
    if errors:
        raise ValueError('That request does not fit this Persona: ' + errors[0].message[:200])
    return copy.deepcopy(value)


class Trainer:
    """The train operations for one Persona."""

    def __init__(self, persona: Any, knowledge: Knowledge):
        self.persona, self.knowledge = persona, knowledge

    # --- what this Persona offers -------------------------------------------------------------------------------

    def scopes(self) -> List[Dict[str, Any]]:
        hook = getattr(self.persona, 'persona_lesson_scopes', None)
        offered = hook() if callable(hook) else None
        return copy.deepcopy(offered or DEFAULT_SCOPES)

    def scope(self, value: Any) -> Dict[str, str]:
        return scope_of(value, [row['type'] for row in self.scopes()])

    def reviewables(self, language: str = 'en') -> Optional[Dict[str, Any]]:
        hook = getattr(self.persona, 'persona_reviewables', None)
        return hook(language) if callable(hook) else None

    @staticmethod
    def suggester(user: Mapping[str, Any]) -> str:
        return digest(user.get('id') or user.get('user_id') or '')

    def role_of(self, user: Mapping[str, Any]) -> str:
        """'owner' or 'admin' (both train directly), else 'viewer' (suggests)."""
        return 'owner' if is_owner(self.persona, user) else 'admin' if is_admin(user) else 'viewer'

    # --- answers, from the Persona's response history -----------------------------------------------------------

    def answer(self, answer_id: str) -> Dict[str, Any]:
        try:
            return dict(self.persona._history_entries_by_id().get(answer_id) or {})
        except Exception:
            return {}

    def owner_review(self, answer_id: str) -> Dict[str, Any]:
        try:
            return dict(self.persona._latest_reviews_by_history_id().get(answer_id) or {})
        except Exception:
            return {}

    def correct_as_owner(self, answer_id: str, text: str, rating: int, comment: Optional[str] = None) -> Dict[str, Any]:
        """The owner's correction: the edited answer and the advice on how to answer better, as given (None keeps the
        advice already recorded)."""
        if not self.answer(answer_id):
            raise KeyError('That answer is no longer kept, so it cannot be corrected.')
        advice = self.owner_review(answer_id).get('review') or '' if comment is None else comment
        if not str(text or '').strip() and not str(advice or '').strip():
            raise ValueError(NOTHING_TO_SAVE)
        return self.persona.record_review({'history_id': answer_id, 'rating': int(rating), 'preferred_text': text,
                                           'review': advice})

    def answers(self) -> List[Dict[str, Any]]:
        """The answers this Persona gave on its Ask page, newest first, each with the owner's correction and advice."""
        try:
            history = self.persona._history_entries_by_id()
            latest = self.persona._latest_reviews_by_history_id()
        except Exception:
            return []
        rows = []
        for answer_id, entry in history.items():
            if entry.get('pulse_name') != 'persona_ask':
                continue
            review = latest.get(answer_id) or {}
            corrected = bool(review.get('rating')) and bool(review.get('preferred_text') or review.get('review'))
            rows.append({'answer_id': answer_id, 'question': str(entry.get('incoming_text') or '')[:600],
                         **follows(entry), **({'steps': True} if entry.get('mode') == 'steps' else {}),
                         'answer': str(entry.get('outgoing_text') or '')[:ANSWER_CHARS], 'asked_at': entry.get('created_at'),
                         'corrected': (review.get('preferred_text') or '') if corrected else '',
                         'comment': (review.get('review') or '') if corrected else '',
                         'rating': review.get('rating') or None})
        rows.sort(key=lambda row: str(row.get('asked_at') or ''), reverse=True)
        return rows[:ANSWERS_SHOWN]

    def corrections(self) -> List[Dict[str, Any]]:
        """Every answer whose latest owner review gives a corrected answer or a note."""
        history = {}
        try:
            history = self.persona._history_entries_by_id()
            latest = self.persona._latest_reviews_by_history_id()
        except Exception:
            return []
        rows = []
        for answer_id, review in latest.items():
            if not (review.get('preferred_text') or review.get('review')) or not review.get('rating'):
                continue
            asked = history.get(answer_id) or {}
            rows.append({'answer_id': answer_id, 'question': str(asked.get('incoming_text') or '')[:600], **follows(asked),
                         'corrected': review.get('preferred_text') or '', 'comment': review.get('review') or '',
                         'rating': review.get('rating'), 'recorded_at': review.get('created_at')})
        rows.sort(key=lambda r: str(r.get('recorded_at') or ''), reverse=True)
        return rows[:200]

    # --- reads and changes ----------------------------------------------------------------------------------------

    def state(self, user: Mapping[str, Any], owner: bool) -> Dict[str, Any]:
        mine = self.suggester(user)
        suggestions = self.knowledge.suggestions() if owner else self.knowledge.suggestions(suggester=mine)
        reviewables = self.reviewables() if owner else None
        rows = []
        for suggestion in suggestions:
            row = {**{k: v for k, v in suggestion.items() if k != 'suggester'}, 'mine': suggestion['suggester'] == mine}
            if suggestion['kind'] == 'correction':
                asked = self.answer(suggestion['answer_id'])
                row.update(question=str(asked.get('incoming_text') or ''), answer=str(asked.get('outgoing_text') or ''))
            rows.append(row)
        return {'role': self.role_of(user), 'persona': str(getattr(self.persona, 'name', '') or ''),
                'learning': True, 'scopes': self.scopes(), 'lessons': self.knowledge.lessons(active_only=not owner),
                'suggestions': rows, 'reviews': ({'label': reviewables.get('label')} if reviewables else None)}

    def run(self, operation: str, parameters: Mapping[str, Any], user: Mapping[str, Any]) -> Dict[str, Any]:
        # The owner or a Plaza admin trains directly; anyone else signed in suggests.
        role = self.role_of(user)
        owner = role != 'viewer'
        if operation in OWNER_ONLY and not owner:
            raise PermissionError(OWNER_ONLY_MESSAGE)
        k = self.knowledge
        if operation == 'state':
            return self.state(user, owner)
        if operation == 'lesson_add':
            scope = self.scope(parameters['scope'])
            if owner:
                lesson = k.add_lesson(scope, parameters['text'])
                return {**self.state(user, owner), 'done': 'lesson_added', 'lesson_id': lesson['id']}
            k.suggest('lesson', text=parameters['text'], scope=scope, suggester=self.suggester(user))
            return {**self.state(user, owner), 'done': 'suggested'}
        if operation == 'lesson_update':
            scope = self.scope(parameters['scope']) if 'scope' in parameters else None
            k.update_lesson(parameters['lesson_id'], text=parameters.get('text'), scope=scope, active=parameters.get('active'))
            return {**self.state(user, owner), 'done': 'lesson_updated'}
        if operation == 'lesson_delete':
            if not k.delete_lesson(parameters['lesson_id']):
                raise KeyError('That lesson is no longer there.')
            return {**self.state(user, owner), 'done': 'lesson_deleted'}
        if operation == 'suggestion_approve':
            suggestion = k.suggestion(parameters['suggestion_id'])
            if suggestion is None:
                raise KeyError('That suggestion is no longer waiting.')
            if suggestion['kind'] == 'lesson':
                k.add_lesson(suggestion['scope'], parameters.get('text') or suggestion['text'], origin='suggestion')
            else:
                text = parameters['text'] if 'text' in parameters else suggestion['text']
                comment = parameters['comment'] if 'comment' in parameters else suggestion.get('comment') or ''
                self.correct_as_owner(suggestion['answer_id'], text, suggestion['rating'] or CORRECTION_RATING, comment)
            k.drop_suggestion(suggestion['id'])
            return {**self.state(user, owner), 'done': 'suggestion_approved'}
        if operation == 'suggestion_reject':
            suggestion = k.suggestion(parameters['suggestion_id'])
            if suggestion is None:
                raise KeyError('That suggestion is no longer waiting.')
            if not owner and suggestion['suggester'] != self.suggester(user):
                raise PermissionError(OWNER_ONLY_MESSAGE)
            k.drop_suggestion(suggestion['id'])
            return {**self.state(user, owner), 'done': 'suggestion_rejected' if owner else 'suggestion_withdrawn'}
        if operation == 'rate':
            answer_id, rating = parameters['answer_id'], parameters['rating']
            if not self.answer(answer_id):
                raise KeyError('That answer is no longer kept, so it cannot be rated.')
            if owner:
                # The owner's rating is a review, which keeps a correction the owner already gave on that answer.
                kept = self.owner_review(answer_id)
                self.persona.record_review({'history_id': answer_id, 'rating': rating,
                                            'preferred_text': kept.get('preferred_text') or '',
                                            'review': parameters.get('comment') or kept.get('review') or ''})
            else:
                rater = self.suggester(user)
                k.rate(answer_id, rater, rating, parameters.get('comment') or '')
                hook = getattr(self.persona, 'persona_viewer_rating', None)
                if callable(hook):
                    hook(answer_id, rating, parameters.get('comment') or '', rater)
            return {'done': 'rated', 'answer_id': answer_id, 'rating': rating, 'role': role}
        if operation == 'correct':
            answer_id = parameters['answer_id']
            text, comment = str(parameters.get('text') or '').strip(), str(parameters.get('comment') or '').strip()
            if not text and not comment:
                raise ValueError(NOTHING_TO_SAVE)
            if owner:
                kept = self.owner_review(answer_id)
                self.correct_as_owner(answer_id, text, parameters.get('rating') or kept.get('rating') or CORRECTION_RATING, comment)
                return {**self.state(user, owner), 'done': 'corrected', 'answer_id': answer_id, 'answers': self.answers()}
            if not self.answer(answer_id):
                raise KeyError('That answer is no longer kept, so it cannot be corrected.')
            k.suggest('correction', text=text, comment=comment, answer_id=answer_id, rating=parameters.get('rating') or 0,
                      suggester=self.suggester(user))
            return {**self.state(user, owner), 'done': 'suggested', 'answer_id': answer_id}
        if operation == 'corrections':
            return {'role': role, 'corrections': self.corrections()}
        if operation == 'answers':
            return {'role': role, 'answers': self.answers()}
        if operation == 'correction_remove':
            answer_id = parameters['answer_id']
            if not any(row['answer_id'] == answer_id for row in self.corrections()):
                raise KeyError('That correction is no longer there.')
            self.persona.record_review({'history_id': answer_id, 'rating': 0, 'preferred_text': '', 'review': ''})
            return {'role': role, 'done': 'correction_removed', 'corrections': self.corrections(), 'answers': self.answers()}
        if operation == 'reviews':
            found = self.reviewables(parameters.get('language') or 'en')
            if not found:
                raise RuntimeError('This Persona offers nothing to review.')
            return {'role': role, 'review_list': found}
        if operation == 'review_decide':
            hook = getattr(self.persona, 'persona_review_item', None)
            if not callable(hook):
                raise RuntimeError('This Persona offers nothing to review.')
            language = parameters.get('language') or 'en'
            if parameters['decision'] == 'send_back' and not str(parameters.get('reason') or '').strip():
                raise ValueError('Say what is wrong, so it can be done again without it.')
            done = hook(parameters['item'], parameters['decision'], str(parameters.get('reason') or '').strip(), language)
            return {'role': role, 'done': 'review_decided', **dict(done or {}), 'review_list': self.reviewables(language)}
        raise ValueError('That is not a training operation.')


def dispatch(trainer: Trainer, data: Mapping[str, Any], user: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """One training call: its answer, or the reason it was refused."""
    data = check(data)
    if not user or not (user.get('id') or user.get('user_id')):
        return {'error': 'Open this page from your Terminal while signed in.'}
    try:
        return {'response': trainer.run(data['operation'], data['parameters'], user)}
    except (PermissionError, KeyError, ValueError, RuntimeError) as error:
        text = error.args[0] if isinstance(error, KeyError) and error.args else str(error)
        return {'error': str(text)[:300]}


__all__ = ['GENERAL', 'OPERATIONS', 'OWNER_ONLY_MESSAGE', 'Trainer', 'check', 'dispatch']
