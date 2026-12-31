"""A Pit address as one reference string (`pit_ref`), apart from `prompits.core.pit`.

Agents that name another Pit in a pulse, a card or a stored record write it this way; a program that only reads
addresses leaves this module out.
"""
from __future__ import annotations


def pit_ref(address, reference_plaza: str | None = None) -> str:
    """`address` (a `prompits.core.pit.PitAddress`) as a reference: its id alone when it is on `reference_plaza` or on
    no Plaza, else `id@plaza` with its first Plaza."""
    normalized_reference = str(reference_plaza).rstrip("/") if reference_plaza else ""
    plazas = [str(item).rstrip("/") for item in address.plazas if item]
    if normalized_reference and normalized_reference in plazas:
        return str(address.pit_id)
    if plazas:
        return f"{address.pit_id}@{plazas[0]}"
    return str(address.pit_id)
