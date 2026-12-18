"""Reading a relay operation Plaza granted (`parse_operation`): which component and level it names. Only the Retis MAS
Manager reads grants (its door and its Plaza link); the Terminal only names operations (`relay.operation_name`).
"""
from .relay import COMPONENT

LEVELS = ('read', 'write')


def parse_operation(name) -> tuple[str, str]:
    """(component, level) of a relay operation such as `local-rss:read`; ('', '') when it names none."""
    component, _, level = str(name or '').rpartition(':')
    return (component, level) if COMPONENT.match(component) and level in LEVELS else ('', '')
