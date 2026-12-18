"""Revocable delegated client sessions, approved by an authenticated Plaza user.

Only hashes of device, access and refresh secrets are persisted. A device grant
is short lived, proof-key bound, and consumed atomically. No upstream login
session or provider refresh token is copied to the client.

A grant may name where its approval returns (RFC 8252: a loopback address on the
client's computer, or a configured client origin). Approving it then sends a
one-time ticket there, and only device code, proof and ticket together become a
session. Whoever starts a grant and sends its link to someone else never receives
the ticket, so a phishing link signs nobody in.
"""
from __future__ import annotations

import base64
import hashlib


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def challenge(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
