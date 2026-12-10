"""Local Alerts: price alerts that keep watching on a computer that stays on (Alvin, 2026-12-03: "No, always-on first").

A Retis MAS Manager component on the person's own computer. It keeps their alerts and what fired in its own state
folder, as a local service may (AGENTS.md, the 2026-11-24 exception), watches prices from a keyless source on the same
computer (Local yfinance's quote stream, canonical `market.quotes.v1` rows, read on 127.0.0.1), checks each alert's
condition itself (a price crossing a level or a drawn line, or a % move), and has Retis MAS Manager show a desktop
notification when one fires. It knows no vendor: the source's stream already speaks the canonical quote model.
"""
