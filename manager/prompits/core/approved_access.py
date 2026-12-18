"""Owner-approved agents: practice calls only, never UI or configuration.

When the Plaza owner approves another account's agent (an agent-trust request),
that agent and the account using it through the approved session may call the
practices of agents the Plaza owner owns. Nothing else is granted: UI routes and
configuration stay with each agent's owner, and personal trust lists confer no
access. Same-owner agents keep connecting automatically.

Only the names of the bases live here, for agents and Terminals that read them. Plaza's decisions, which read its own
records, are in plaza_approved_access.py, which ships in no package (Alvin, 2026-12-16: "never import plaza code in any
open source files").
"""


BASIS = 'owner_approved_agent'
SAME_OWNER = 'same_owner'
# A practice its provider published for any registered agent (paid, or marked public).
PUBLISHED = 'published_practice'
# Another account the viewer chose to trust on the Agent trust page (account_trust.py).
TRUSTED_ACCOUNT = 'viewer_trusted_account'
