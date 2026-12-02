"""The consent question for agent views (kit/ai-consent.mjs): where it lives, and how a view that isn't bundled loads it.

Before a person's request reaches an outside AI provider, the view of the agent that makes the call asks once, naming
the provider and what is sent (phemacast/core/ai_consent.py). A view bundled by `ViewRelease` imports the module; a view
whose release ships one hand-written script puts `plain_script()` before its own, and reads the question from
`globalThis.phemacastAiConsent`.
"""
from pathlib import Path
import re

# Named in full beside this module, so a package that ships this module ships the kit's file with it
# (scripts/build_user_terminal_package.py missing_references).
SCRIPT = Path(__file__).resolve().parent / 'kit' / 'ai-consent.mjs'
GLOBAL = 'phemacastAiConsent'


def plain_script():
    """The kit as one plain script: its one export, `aiConsent`, becomes the frozen `globalThis.phemacastAiConsent`."""
    text = SCRIPT.read_text(encoding='utf-8')
    if re.search(r'^\s*import\b', text, re.M) or re.findall(r'^export\b.*', text, re.M) != [
            next(iter(re.findall(r'^export const aiConsent=.*', text, re.M)), None)]:
        raise ValueError('The consent kit stays one file without imports, exporting `aiConsent` alone.')
    return '(()=>{\n' + re.sub(r'^export ', '', text, flags=re.M) + '\nglobalThis.' + GLOBAL + '=Object.freeze(aiConsent);\n})();\n'
