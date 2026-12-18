"""
Package `prompits.channels`.

Prompits is the base framework layer for FinMAS. The channels package holds the
small, generic delivery-lane helpers that higher layers can use for destination
publishing status.

It re-exports nothing: an agent that reads a card's store-and-forward summary imports `prompits.channels.store_forward`
and never loads the delivery lanes (`runtime`). Plaza's and Notify's delivery engine (`prompits.channels.notifications`)
ships with no agent. Code imports each name from the module that owns it.
"""
