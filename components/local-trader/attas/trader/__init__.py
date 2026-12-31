"""LLM-directed opportunity allocation and processor-backed trading in Attas."""
__all__ = ['Trader', 'GenericTrader', 'TraderEngine', 'TraderStore', 'TraderConflict']


def __getattr__(name):
    if name == 'TraderEngine':
        from .engine import TraderEngine
        return TraderEngine
    if name in ('TraderStore', 'TraderConflict'):
        from .store import TraderStore, TraderConflict
        return {'TraderStore': TraderStore, 'TraderConflict': TraderConflict}[name]
    if name == 'Trader':
        from attas.agents.trader import Trader
        return Trader
    if name == 'GenericTrader':
        from .agent import GenericTrader
        return GenericTrader
    raise AttributeError(name)
