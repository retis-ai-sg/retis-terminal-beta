"""Signed answers: a Persona can tell its own earlier answers from words someone says it said.

Each answer a Persona gives on its Ask page carries `signature`, an HMAC over the answer's id and a digest of its text,
with a key kept in the Persona's own state folder (an agent secret, never user state, never sent anywhere). When a
follow-up sends the conversation back, a Persona turn counts as the Persona's own words only when its signature checks
out; any other Persona turn is shown to the model as quoted by the person, unverified.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
from pathlib import Path
from typing import Any, Mapping, Optional

KEY_FILE = 'answer-signing.key'
# A conversation sends each turn shortened to this many characters (ask.TURN_CHARS), so that is what is signed.
SIGNED_CHARS = 2000
SIGNATURE = {'type': 'string', 'pattern': '^[0-9a-f]{64}$'}


def _digest(text: Any) -> str:
    return hashlib.sha256(str(text or '')[:SIGNED_CHARS].encode('utf-8')).hexdigest()


class Signer:
    """Signs and checks one Persona's answers with its own key, made on first use."""

    def __init__(self, folder: Any):
        self.path = Path(folder) / KEY_FILE
        self._key: Optional[bytes] = None
        self._lock = threading.Lock()

    def _load(self) -> bytes:
        with self._lock:
            if self._key is None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                if not self.path.exists():
                    fd = os.open(str(self.path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    with os.fdopen(fd, 'w') as handle:
                        handle.write(secrets.token_hex(32))
                self._key = bytes.fromhex(self.path.read_text().strip())
            return self._key

    def sign(self, answer_id: Any, text: Any) -> str:
        message = (str(answer_id or '') + '\n' + _digest(text)).encode('utf-8')
        return hmac.new(self._load(), message, hashlib.sha256).hexdigest()

    def verified(self, turn: Mapping[str, Any]) -> bool:
        """Whether a Persona turn of a sent conversation is an answer this Persona gave, word for word."""
        signature, answer_id = str(turn.get('signature') or ''), str(turn.get('answer_id') or '')
        if not signature or not answer_id:
            return False
        try:
            return hmac.compare_digest(signature, self.sign(answer_id, turn.get('text')))
        except (OSError, ValueError):
            return False
