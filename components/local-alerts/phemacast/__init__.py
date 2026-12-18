"""
Public package exports for `phemacast`.

Phemacast assembles pulse inputs, phemas, and castrs into rendered research artifacts
and interactive tooling.

It re-exports symbols such as `Persona`, `Phema`, `PhemaBlock`, `Pulse`, and
`PhemacastSystem` so callers can import the package through a stable surface.

Every name below loads only when it is first used (PEP 562), so importing one module of this package loads neither
the `PhemacastSystem` demo nor its models, and no package ships them. Import from the owning module in new code.
"""
from importlib import import_module

# name -> "module" (same attribute name), relative to this package.
_EXPORTS = {
    "Persona": ".models",
    "Phema": ".models",
    "PhemaBlock": ".models",
    "Pulse": ".models",
    "PhemacastSystem": ".system",
}

__all__ = [
    "Persona",
    "Phema",
    "PhemaBlock",
    "Pulse",
    "PhemacastSystem",
]


def __getattr__(name):
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(target, __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(_EXPORTS))
