"""
Public package exports for `phemacast.practices`.

Phemacast assembles pulse inputs, phemas, and castrs into rendered research artifacts
and interactive tooling. Within Phemacast, the practices package connects domain
behavior to the underlying Prompits runtime.

It re-exports `GetPulseDataPractice` so callers can import the package through a stable surface.
"""

from phemacast.practices.pulser import GetPulseDataPractice

__all__ = ["GetPulseDataPractice"]
