#!/usr/bin/env python3
"""Build Retis Terminal, the public desktop app, for macOS or Windows.

    build_desktop_app.py --platform mac --tag T --version 0.1.0-beta            Retis-Terminal-0.1.0-beta.dmg
    build_desktop_app.py --platform windows --tag T --version 0.1.0-beta        Retis-Terminal-Setup-0.1.0-beta.exe
    build_desktop_app.py ... --untagged                                          a local dry build of HEAD
    build_desktop_app.py --payload-only --output DIR ...                         only the platform-independent kit

In the public retis-terminal-beta repository this file is desktop/build_desktop_app.py and builds the app from that
repository's own source, with the version, site and update feed in its VERSION.json (BUILDING.md has the steps):

    python desktop/build_desktop_app.py --platform mac                             dist/Retis-Terminal-<version>.dmg
    python desktop/build_desktop_app.py --platform windows                         the installer (on Windows)

What the app carries, so a user installs with a double-click and never needs a command line, Node or Python:
  kit/       the public package (build_user_terminal_package.py --profile public), its captured UI and agent views
             prebuilt here (kit/prebuilt), and the controller both native shells call (packaging/desktop); beside it,
             Retis MAS Manager (kit/manager) and the components the app ships for it (kit/components: Local yfinance's
             own code, never its libraries, which the manager downloads from PyPI when the user clicks Install)
  pip/       pip, from the pip wheel python-build-standalone carries (its archive's pinned SHA-256 covers it), kept
             outside the Python's site-packages: only the manager runs it, to install a component's hashed lock
  python/    a relocatable CPython 3.13 (python-build-standalone, pinned in config/releases/desktop-python.json) with
             only the libraries the Terminal imports, installed from config/releases/user-terminal-requirements.lock;
             on Windows its two programs carry Retis names, icon and version information (WINDOWS_RUNTIME)
  a native shell: a Dock app with a menu-bar item on macOS (packaging/desktop/mac), a tray app on Windows (packaging/desktop/windows)

macOS: one universal .app (arm64 + x86_64) in a .dmg, and the same app in an installer package (.pkg) whose
distribution lists it under <must-close>: Apple's Installer asks a running Retis Terminal to quit first, which asks the
person about unsaved work (Alvin, 2026-12-06), and installs nothing if it stays open. Without --sign-identity the app
is signed ad hoc, which runs but shows Gatekeeper's "unidentified developer" screen; --sign-identity "Developer ID
Application: ..." signs it for distribution, --installer-identity "Developer ID Installer: ..." signs the .pkg, and
--notary-profile (an xcrun notarytool keychain profile) notarizes and staples the .dmg and a signed .pkg.
Windows: one per-user Inno Setup installer that needs no administrator rights, in the Terminal's six languages
(English, Traditional and Simplified Chinese, Japanese, Spanish, French) as Windows' display language says. The
staging folder is built anywhere; the tray app and the installer compile on Windows (csc from .NET Framework 4.8 and
Inno Setup's iscc), as the Windows workflow does. --windows-sign-command signs each executable, e.g.
'signtool sign /fd SHA256 ... {file}'.

Every download is pinned by SHA-256 (Python, the installer's translations) or by the lock's hashes (libraries).
Nothing in the checkout changes but the output folder (dist/ by default). Every text file is read as UTF-8 and written
as UTF-8 with LF line ends on every system, so a build on Windows (cp950 on Traditional Chinese Windows, CRLF by
default) holds the same files as the downloaded app.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import ssl
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# Where each file this script reads sits in the public repository (left) and in the source it is generated from
# (right). The publisher copies them; in the public repository, PUBLIC, this script reads its own layout.
PUBLIC_LAYOUT = {
    'desktop/build_desktop_app.py': 'scripts/build_desktop_app.py',
    'desktop/python.json': 'config/releases/desktop-python.json',
    'desktop/webview2.json': 'config/releases/desktop-webview2.json',
    'desktop/mac-overrides.lock': 'config/releases/desktop-mac-overrides.lock',
    'desktop/icon.png': 'packaging/desktop/icon.png',
    'desktop/agent-view-tools/package.json': 'packaging/data-terminal/agent-view-tools/package.json',
    'desktop/agent-view-tools/package-lock.json': 'packaging/data-terminal/agent-view-tools/package-lock.json',
}
PUBLIC = HERE.name == 'desktop'
here = (lambda public, source: ROOT / public) if PUBLIC else (lambda public, source: ROOT / source)
if not PUBLIC:
    sys.path.insert(0, str(ROOT / 'scripts'))
DESKTOP = ROOT / 'desktop' if PUBLIC else ROOT / 'packaging' / 'desktop'
# The package's record of the release tag and commit it came from (build_user_terminal_package.PROVENANCE): read here,
# never copied into an app. A build from the public repository has none.
PROVENANCE = 'build-provenance.json'
PYTHON_SPEC = here('desktop/python.json', 'config/releases/desktop-python.json')
# Microsoft.Web.WebView2: the Windows app's own windows (RetisWindows.cs), its three files from the pinned NuGet package.
WEBVIEW2_SPEC = here('desktop/webview2.json', 'config/releases/desktop-webview2.json')
# The public repository's requirements.lock already holds only DESKTOP_PACKAGES.
LOCK = here('requirements.lock', 'config/releases/user-terminal-requirements.lock')
MAC_OVERRIDES = here('desktop/mac-overrides.lock', 'config/releases/desktop-mac-overrides.lock')
AGENT_VIEW_TOOLS = here('desktop/agent-view-tools', 'packaging/data-terminal/agent-view-tools')
LICENSE = here('LICENSE', 'packaging/retis-terminal-beta/LICENSE')
# The Terminal's own folders in a package's runtime/, which the public repository keeps at its top level.
RUNTIME = ('attas', 'phemacast', 'prompits', 'scripts')
PUBLIC_REPOSITORY = 'retis-ai-sg/retis-terminal-beta'
# The public guide's root, which the Terminal's Help button opens (release 0.3.1, S5; build_user_terminal_package.GUIDE).
GUIDE = 'https://retis-ai-sg.github.io/retis-terminal-beta/'
PUBLIC_VERSION = re.compile(r'^\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?$')
# The enterprise relay's files, which never ship in the app (AGENTS.md, "The relay is an enterprise part"): a copy of
# build_user_terminal_package.NEVER_SHIP, since this script also builds from the public repository, which has no
# builder (tests/test_relay_never_ships.py keeps the two equal).
NEVER_SHIP = ('prompits/agents/pipeline.py', 'prompits/core/pipeline_plaza.py', 'prompits/core/pipeline_access.py',
              'prompits/core/enterprise_roles.py', 'prompits/core/remote_mcp.py')
# The enterprise edition's marker, which the app never carries: a copy of build_user_terminal_package.EDITION_MARKER
# (tests/test_open_edition.py keeps the two equal). Without it the app is the open version (prompits/edition.py).
EDITION_MARKER = 'prompits/enterprise-edition.json'
# A line scripts/edition_strip.py cuts or rewrites: one left in the app's kit means a file skipped the cut.
EDITION_LINE = re.compile(r'^[ \t]*(?:#|//|/\*|<!--)[ \t]*enterprise:(?:begin|end|open)\b', re.M)
EDITION_TEXT = ('.py', '.js', '.mjs', '.css', '.html', '.sh')
# Libraries with no Intel Mac wheel whose compiled modules are optional accelerators of their own Python source:
# the Mac app installs the arm64 wheel for both architectures and keeps only the Python source.
MAC_PURE_PYTHON = ('zeroconf',)
# The Retis Terminal icon, the chevron and bars (Alvin, 2026-12-01: "I want to use the ios one"): the same picture as
# the iPhone app's AppIcon-1024.png and the web app's app-icon-192/512.png. The old three-block mark is retired.
ICON = here('desktop/icon.png', 'packaging/desktop/icon.png')
PRODUCT = 'Retis Terminal'
BUNDLE_ID = 'ai.retis.terminal'
MAC_MINIMUM = '12.0'
# The libraries the Terminal imports (checked against its modules in check_imports), with what they need on any OS.
# The lock is resolved for every platform (uv pip compile --universal): a library one OS alone needs carries an
# environment marker, which pip honours where the lock is installed and lock_for where an app is built.
# The full lock it is cut from also carries what Retis's other agents use (boto3, paramiko, supabase, playwright,
# psycopg, pandas, yfinance, pytest, ...); none of it is imported by the Terminal, so the app leaves it out.
# MCP_PACKAGES serve AI apps that control the Terminal (attas/data_terminal_phemar/mcp_access.py): the MCP SDK and what
# it needs beyond the rest, pywin32 on Windows only (its lock line carries sys_platform == 'win32').
MCP_PACKAGES = ('httpcore2', 'httpx2', 'mcp', 'mcp-types', 'opentelemetry-api', 'pyjwt', 'python-multipart', 'pywin32',
                'sse-starlette', 'truststore')
DESKTOP_PACKAGES = tuple(sorted(('annotated-doc', 'annotated-types', 'anyio', 'attrs', 'certifi', 'cffi', 'charset-normalizer',
                    'click', 'cryptography', 'fastapi', 'h11', 'httpcore', 'httpx', 'idna', 'ifaddr', 'jsonschema',
                    'jsonschema-specifications', 'pillow', 'psutil', 'pycparser', 'pydantic', 'pydantic-core',
                    'referencing', 'requests', 'rpds-py', 'sniffio', 'starlette', 'typing-extensions',
                    'typing-inspection', 'urllib3', 'uvicorn', 'websockets', 'zeroconf') + MCP_PACKAGES))
# Import names that differ from their distribution's name.
IMPORT_NAMES = {'PIL': 'pillow', 'pydantic_core': 'pydantic-core', 'typing_extensions': 'typing-extensions',
                'jwt': 'pyjwt', 'multipart': 'python-multipart', 'opentelemetry': 'opentelemetry-api',
                'jsonschema_specifications': 'jsonschema-specifications', 'rpds': 'rpds-py',
                'charset_normalizer': 'charset-normalizer', 'typing_inspection': 'typing-inspection',
                'annotated_types': 'annotated-types', 'annotated_doc': 'annotated-doc'}
# Parts of the standard library the Terminal never uses: the Tk GUI toolkit, IDLE, the test suite.
STDLIB_UNUSED = ('idlelib', 'tkinter', 'turtledemo', 'turtle.py', 'test', 'ensurepip', 'pydoc_data', 'lib2to3')
MACHO = {b'\xfe\xed\xfa\xce', b'\xfe\xed\xfa\xcf', b'\xce\xfa\xed\xfe', b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe'}
WHEEL_PLATFORMS = {'mac-arm64': ['macosx_12_0_arm64'], 'mac-x86_64': ['macosx_12_0_x86_64'], 'windows-x86_64': ['win_amd64']}
# Each platform a lock is installed on, as environment markers (PEP 508) see it there.
MARKER_PLATFORMS = {
    'mac-arm64': {'os_name': 'posix', 'sys_platform': 'darwin', 'platform_system': 'Darwin', 'platform_machine': 'arm64'},
    'mac-x86_64': {'os_name': 'posix', 'sys_platform': 'darwin', 'platform_system': 'Darwin', 'platform_machine': 'x86_64'},
    'windows-x86_64': {'os_name': 'nt', 'sys_platform': 'win32', 'platform_system': 'Windows', 'platform_machine': 'AMD64'},
    'linux-x86_64': {'os_name': 'posix', 'sys_platform': 'linux', 'platform_system': 'Linux', 'platform_machine': 'x86_64'},
    'linux-arm64': {'os_name': 'posix', 'sys_platform': 'linux', 'platform_system': 'Linux', 'platform_machine': 'aarch64'},
}


def run(*argv, **kwargs):
    kwargs.setdefault('check', True)
    return subprocess.run([str(a) for a in argv], **kwargs)


def normalized(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def remove(path):
    """Delete a folder an earlier build left, read-only files included: captured host releases are read-only, and
    Windows refuses to delete a read-only file (as a POSIX system refuses one in a read-only folder)."""
    def writable(function, failed, error):
        for target in (failed, os.path.dirname(failed)):
            try:
                os.chmod(target, os.stat(target).st_mode | stat.S_IWRITE)
            except OSError:
                pass
        function(failed)
    if os.path.lexists(path):
        shutil.rmtree(path, onexc=writable)


# -- the platform-independent kit ------------------------------------------------------------------------------------

def check_imports():
    """Every third-party library the shipped Terminal imports must be one the app installs."""
    import ast
    if PUBLIC:
        terminal = sorted(p for name in RUNTIME for p in (ROOT / name).rglob('*.py') if '__pycache__' not in p.parts)
        first_party = set(RUNTIME)
    else:
        import build_user_terminal_package as builder
        terminal, _ = builder.terminal_closure(local_yfinance=False)
        first_party = set(builder.PACKAGES)
    wanted = {}
    # The open version's text: a build from the source repository cuts the enterprise edition (scripts/edition_strip.py);
    # the public repository carries only the open version.
    read = (lambda p: p.read_text(encoding='utf-8')) if PUBLIC else __import__('edition_strip').source
    for path in terminal:
        for node in ast.walk(ast.parse(read(path), str(path))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and not node.level and node.module else []
            for name in names:
                top = name.split('.')[0]
                if top not in first_party and top not in sys.stdlib_module_names and top not in ('scripts', '__future__'):
                    wanted.setdefault(top, str(path.relative_to(ROOT)))
    missing = {top: where for top, where in wanted.items() if normalized(IMPORT_NAMES.get(top, top)) not in DESKTOP_PACKAGES}
    if missing:
        raise SystemExit('The Terminal imports libraries the app would not install:\n  ' +
                         '\n  '.join(f'{name} (imported by {where})' for name, where in sorted(missing.items())))
    return sorted(wanted)


def lock_blocks(path):
    """Each requirement of a hashed lock file, with its hash lines, by normalized name. A requirement's first line may
    carry an environment marker (`pywin32==312 ; sys_platform == 'win32' \\`); a library pinned twice, as a resolver
    fork would, stops the build rather than lose one of its pins."""
    blocks, current = {}, None
    for line in path.read_text(encoding='utf-8').splitlines():
        match = re.match(r'^([A-Za-z0-9_.-]+)==\S+', line)
        if match:
            current = normalized(match.group(1))
            if current in blocks:
                raise SystemExit(f'{path.name} pins {current} more than once; give it one pin for every platform.')
            blocks[current] = [line]
        elif current and line.startswith((' ', '\t')):
            blocks[current].append(line)
        else:
            current = None
    return blocks


def requirement_marker(block):
    """(`name==version`, its environment marker or '') of a lock block's first line."""
    pin, _, marker = block[0].rstrip(' \\').partition(';')
    return pin.strip(), marker.strip()


def _marker(text):
    try:
        from packaging.markers import Marker
    except ImportError:  # a building Python without packaging: pip, which every build runs, carries it
        from pip._vendor.packaging.markers import Marker
    return Marker(text)


def lock_for(lock, key, target):
    """`lock` as pip installs it on `key` (MARKER_PLATFORMS), written to `target`: each requirement whose marker holds
    there, without its marker, hashes kept.

    pip evaluates markers for the computer it runs on, even with --platform, so a build that installs wheels for
    another platform (a Windows app staged on a Mac, the notices' wheels of every platform) resolves them here: a
    Windows app gets pywin32 wherever it is built, and a Mac app never does."""
    version = json.loads(PYTHON_SPEC.read_text(encoding='utf-8'))['version']
    environment = {'implementation_name': 'cpython', 'platform_python_implementation': 'CPython', 'platform_release': '',
                   'platform_version': '', 'python_version': '.'.join(version.split('.')[:2]),
                   'python_full_version': version, 'implementation_version': version, **MARKER_PLATFORMS[key]}
    text = [f'# {Path(lock).name} for {key} (build_desktop_app.lock_for).']
    for block in lock_blocks(Path(lock)).values():
        pin, marker = requirement_marker(block)
        if marker and not _marker(marker).evaluate(environment):
            continue
        hashes = [line.rstrip(' \\') for line in block[1:]]
        text += [pin + (' \\' if hashes else '')] + [line + ' \\' for line in hashes[:-1]] + hashes[-1:]
    Path(target).write_text('\n'.join(text) + '\n', encoding='utf-8', newline='\n')
    return Path(target)


def desktop_lock(target, overrides=None, names=DESKTOP_PACKAGES):
    """LOCK with only `names` (default DESKTOP_PACKAGES), hashes kept; fails when one is missing.

    `overrides` is a lock file whose pins replace LOCK's (the Mac app's, for libraries that no longer publish Intel
    wheels)."""
    blocks = lock_blocks(LOCK)
    if overrides:
        blocks.update(lock_blocks(overrides))
    absent = [name for name in names if name not in blocks]
    if absent:
        raise SystemExit(f'{LOCK.name} has no pin for: {", ".join(absent)}')
    text = ['# Retis Terminal: the libraries the Terminal imports, with their hashes (build_desktop_app.py).']
    for name in names:
        block = blocks[name]
        block[-1] = block[-1].rstrip(' \\')  # the last hash line of each block ends the requirement
        text += block
    target.write_text('\n'.join(text) + '\n', encoding='utf-8', newline='\n')
    return target


def build_payload(kit, *, tag, version, site, feed, tools=None, cache=None, held=None):
    """The public package plus its prebuilt UI and agent views and the desktop controller, sealed by one manifest.

    The agent views are built with the tools the public repository's lock installs (agent_view_tools), as a build
    from that repository is, never with this computer's own Terminal tools: the runtime's folder is named after the
    tools' lock, so another lock gives the app a folder a build from source does not have."""
    import build_user_terminal_package as builder
    check_imports()
    remove(kit)
    builder.build(kit, profile='public', tag=tag, site=site, public_version=version, update_feed=feed)
    shipped = add_manager(kit, version, held=held)  # held components as their release shipped them (add_manager)
    shutil.copyfile(DESKTOP / 'retis_desktop.py', kit / 'retis_desktop.py')
    shutil.copyfile(DESKTOP / 'report_tools.py', kit / 'report_tools.py')
    desktop_lock(kit / 'requirements.lock')
    prebuild(kit, tools=tools or agent_view_tools(cache))
    details = json.loads((kit / 'package-manifest.json').read_text(encoding='utf-8'))
    details.pop('files', None)
    details['prebuilt'] = True
    details['docs'] = details.get('docs') or GUIDE
    details['groups'] = {**details.get('groups', {}), **shipped}
    check_relay(kit)
    builder.seal(kit, details)
    return details


# Components the app ships for the MAS Manager to install (D3, D9): their code only, versioned as the app, each with the
# notices of the libraries Install downloads. Local AssetStorage, Local RSS with its RSS Viewer, Local LLM and Local
# Analyst joined Local yfinance and Local OpenStreetMap on 2026-11-27 (Alvin). Local Calculator joined on 2026-12-03,
# and Local QuantLib on 2026-12-08 (Alvin: "Yes, ship it").
# Local Alerts is prepared to join them (LSEG Workspace gaps doc rank 3, 2026-12-08); it ships with the next release
# Alvin approves.
# Local Trader and Local Virtual Venue join them in release 0.3.5, whose site offers Trader View and its paper trading
# team (Alvin, 2026-12-29: "Include it and show it", then "Kit and beta apps"). Local Virtual Data is in the kit alone
# (below). Local QuantLib joined in release 0.3, as in the other kit. Local Fugle was retired before it shipped (Alvin,
# 2026-12-16: "Build P4").
INCLUDED_COMPONENTS = ('local-yfinance', 'local-openstreetmap', 'local-asset-storage', 'local-rss', 'local-llm',
                       'local-analyst', 'local-calculator', 'local-alerts',
                       'local-graph',  # Graph View, as in the kit (Alvin, 2026-12-14: "Ship Local Graph")
                       'local-voice',  # asking a Persona by voice in a Forum room (Alvin, 2026-12-18: "Ship Local Voice")
                       'local-quantlib',  # release 0.3 (Alvin, 2026-12-08: "Yes, ship it", which waited for it)
                       # Release 0.3.5, with the site's paper trading team (Alvin, 2026-12-29: "Kit and beta apps").
                       'local-trader', 'local-virtual-venue')
# The other kit ships the same components (Alvin, 2026-11-27), and the coding consultant, which this app and the
# public package never carry (Alvin, 2026-12-13: "prepare release Claude and Codex consultant to kit"). Local Coding
# Consultant replaces Local Claude Consultant and Local Codex Consultant there (plan coding-consultant-environments.md,
# D3; Alvin, 2026-12-13: "add coding consultant phema to the kit"). This file is published with the app, so it names
# no audience.
# The kit ships its own components, each at main's version, and no more (Alvin, 2026-12-14: "make sure all component
# in kit is the latest version from main", then "Whole kit from main"), with Local Graph ("Ship Local Graph"); a
# release's new components join with it, and no Local Fugle ("No, I mean no Local Fugle should exist"). The kit
# took this list on 2026-12-14; main takes it back on 2026-12-15 (Alvin: "Restore kit list"), so a kit built from main
# ships no more than the last one did.
TESTER_COMPONENTS = ('local-yfinance', 'local-openstreetmap', 'local-asset-storage', 'local-rss', 'local-llm',
                     'local-analyst', 'local-calculator', 'local-alerts',
                     'local-graph',  # Graph View (Alvin, 2026-12-14: "Ship Local Graph")
                     'local-voice',  # Alvin, 2026-12-18: "Ship Local Voice"
                     'local-quantlib',  # release 0.3 (Alvin, 2026-12-08: "Yes, ship it")
                     # Release 0.3.5, with the site's paper trading team (Alvin, 2026-12-29: "Kit and beta apps").
                     'local-trader', 'local-virtual-venue',
                     'local-coding-consultant',
                     # Release 0.3.5: this list alone, not INCLUDED_COMPONENTS (Alvin, 2026-12-29: "Ship in the 0.3.5
                     # kit").
                     'local-virtual-data',
                     # Release 0.3.5: this list alone too (Alvin, 2026-12-28: "Tester kit only").
                     'local-assistant',
                     'local-files')  # release 0.3.5: this list alone too (Alvin, 2026-12-29: "Tester kit first")


def add_manager(kit, version, included=INCLUDED_COMPONENTS, held=None):
    """The MAS Manager beside the Terminal (kit/manager), as its own package: the Terminal's files stay its own. The
    components it may install without a parts list (`included`) go in kit/components, each its own package
    (build_components.include). Returns each group's summary.

    `held` ({component: its hold}, scripts/held_components.py, which a release build reads from
    config/releases/held-components.json): each of those is the copy the release it is held at shipped, built by that
    tag's own builder from that tag's own files at that tag's version; its summary names the tag (`heldAt`). In the
    public app (a version such as 0.2.4-beta) it has the app's version, as every component there: the public never had
    that tag, and nothing public names one."""
    import build_components as components
    import build_user_terminal_package as builder
    target = kit / 'manager'
    remove(target)
    import edition_strip
    for path in sorted(components.manager_files()):
        destination = target / path.relative_to(ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        edition_strip.copy(path, destination)  # the open version's text
    shipped = {'masManager': builder.summary(components.modules_of('masManager'))}
    remove(kit / 'components')
    held = {component: hold for component, hold in (held or {}).items() if component in included}
    trees = None
    if held:
        import held_components
        trees = held_components.Trees()
    try:
        for component in included:
            group = components.COMPONENTS[component]['group']
            if component in held:
                shipped[group] = held_components.include(component, kit / 'components', held[component], trees,
                                                         version if PUBLIC_VERSION.match(version) else None)
                continue
            components.include(component, kit / 'components', version)
            shipped[group] = builder.summary(components.modules_of(group))
    finally:
        if trees is not None:
            trees.close()
    return shipped


def public_payload(kit, *, version, site, feed, tools=None, cache=None):
    """The public repository's own source as the app's kit: runtime/, the controller, the lock, the prebuilt UI and
    agent views, sealed by one manifest, as a release's kit is (without the record of where a release came from)."""
    if not PUBLIC_VERSION.match(version):
        raise SystemExit(f'A version looks like 0.1.0-beta, not {version!r}.')
    check_imports()
    remove(kit)
    ignore = shutil.ignore_patterns('__pycache__', '*.pyc')
    for name in RUNTIME:
        shutil.copytree(ROOT / name, kit / 'runtime' / name, ignore=ignore)
    # The public repository publishes the MAS Manager and the components the app ships beside the Terminal.
    for name in ('manager', 'components'):
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, kit / name, ignore=ignore)
    shutil.copyfile(DESKTOP / 'retis_desktop.py', kit / 'retis_desktop.py')
    shutil.copyfile(DESKTOP / 'report_tools.py', kit / 'report_tools.py')
    desktop_lock(kit / 'requirements.lock')
    prebuild(kit, tools=tools or agent_view_tools(cache))
    details = {'package': 'retis-terminal', 'product': PRODUCT, 'version': version, 'profile': 'container',
               'site': site, 'updateFeed': feed, 'repository': PUBLIC_REPOSITORY, 'docs': GUIDE, 'prebuilt': True}
    seal(kit, details)
    return details


def check_relay(kit):
    """Stop when the app's kit would carry the enterprise relay: every file, the Terminal's runtime/, the MAS Manager's
    and the components' included, whichever repository builds it."""
    names = [p.relative_to(kit).as_posix() for p in kit.rglob('*') if p.is_file()]
    found = sorted(n for n in names if any(n == entry or n.endswith('/' + entry) for entry in NEVER_SHIP))
    if found:
        raise SystemExit('The app would ship the enterprise relay, which never ships (NEVER_SHIP, AGENTS.md):\n  ' +
                         '\n  '.join(found))
    marker = sorted(n for n in names if n == EDITION_MARKER or n.endswith('/' + EDITION_MARKER))
    marker += sorted(n for n in names if n.endswith(EDITION_TEXT)
                     and EDITION_LINE.search((kit / n).read_text(encoding='utf-8', errors='replace')))
    if marker:
        raise SystemExit('The app would ship the enterprise edition, which it never carries (EDITION_MARKER, '
                         'prompits/edition.py):\n  ' + '\n  '.join(marker))


def seal(kit, details):
    """package-manifest.json: the details and every file's SHA-256 (build_user_terminal_package.seal's rule)."""
    check_relay(kit)
    files = {p.relative_to(kit).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(kit.rglob('*')) if p.is_file() and p.name not in ('package-manifest.json', PROVENANCE)
             and not {'.venv', '.runtime', '__pycache__', '.git'} & set(p.relative_to(kit).parts)}
    (kit / 'package-manifest.json').write_text(json.dumps({**details, 'files': files}, indent=2) + '\n',
                                             encoding='utf-8', newline='\n')
    return files


def agent_view_tools(cache):
    """esbuild and QuickJS for prebuilding agent views, installed once into the cache from their lock (npm ci)."""
    tools = Path(cache or Path.home() / '.cache' / 'retis-terminal-build') / 'agent-view-tools'
    lock = (AGENT_VIEW_TOOLS / 'package-lock.json').read_bytes()
    if not ((tools / 'node_modules' / '.bin' / 'esbuild').exists() and (tools / 'package-lock.json').is_file()
            and (tools / 'package-lock.json').read_bytes() == lock):
        npm = shutil.which('npm')
        if not npm:
            raise SystemExit('Building agent views needs Node.js with npm (https://nodejs.org); install it and run again.')
        shutil.rmtree(tools, ignore_errors=True)
        tools.mkdir(parents=True)
        for name in ('package.json', 'package-lock.json'):
            shutil.copyfile(AGENT_VIEW_TOOLS / name, tools / name)
        run(npm, 'ci', '--no-audit', '--no-fund', '--loglevel=error', cwd=tools)
    return tools


def prebuild(kit, *, tools=None):
    """Capture the Terminal's UI and build the agent-view runtime and host release now, so users need no Node.

    The Terminal's launcher finds kit/prebuilt and serves these instead of building them at every start; the
    agent-view configuration names its folders by absolute path, so prebuilt.json records where they were built
    and the launcher writes a copy with this installation's path into the Terminal's state folder.

    Both come from the kit's own copy of the Terminal (kit/runtime), so a build from the public repository captures
    the same UI and views. The Terminal keeps what it captures outside the source it captures from; with the kit's
    copy as that source, the default --output, dist/ inside the checkout, is outside it.
    """
    sys.path.insert(0, str(ROOT))
    from attas.data_terminal_phemar.instance_assets import capture_ui
    runtime = kit / 'runtime'
    prebuilt = kit / 'prebuilt'
    capture_ui(prebuilt / 'terminal-ui', source=runtime / 'attas' / 'data_terminal_phemar' / 'web')
    views = prebuilt / 'agent-view'
    spec = importlib.util.spec_from_file_location('kit_launch_settings', runtime / 'attas' / 'data_terminal_phemar' / 'launch_settings.py')
    settings = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(settings)
    try:
        settings.prepare_agent_views(views, tools=tools)
    except subprocess.CalledProcessError as error:
        # The Terminal's build steps capture their output; show why one stopped.
        raise SystemExit('Prebuilding agent views stopped at: ' + ' '.join(map(str, error.cmd)) + '\n' +
                         ((error.stderr or '') + (error.stdout or ''))[-3000:]) from error
    finally:
        # Those steps import the kit's own modules; the app compiles its bytecode later (compile_bytecode).
        for cache in sorted(runtime.rglob('__pycache__')):
            remove(cache)
    for leftover in [*views.glob('*.lock'), *views.glob('*.before-*')]:
        leftover.unlink()
    (prebuilt / 'prebuilt.json').write_text(json.dumps({'ui': 'terminal-ui', 'agentView': 'agent-view',
                                                         'buildRoot': str(views)}, indent=2) + '\n',
                                            encoding='utf-8', newline='\n')
    return prebuilt


# -- Python and libraries --------------------------------------------------------------------------------------------

def download(url, sha256, cache):
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / url.rsplit('/', 1)[1].replace('%2B', '+')
    if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != sha256:
        try:
            import certifi  # python.org's macOS Python has no certificates until Install Certificates runs
            context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            context = ssl.create_default_context()
        with urllib.request.urlopen(url, timeout=300, context=context) as response, open(target.with_suffix('.part'), 'wb') as out:
            shutil.copyfileobj(response, out)
        target.with_suffix('.part').replace(target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != sha256:
        target.unlink()
        raise SystemExit(f'Checksum failed for {url}')
    return target


def site_packages(python, key):
    return python / 'Lib' / 'site-packages' if key.startswith('windows') else python / 'lib' / 'python3.13' / 'site-packages'


def python_tree(key, target, lock, cache, pure=None):
    """An unpacked python-build-standalone for one platform, with the app's libraries and without unused stdlib.

    `pure` is a lock of MAC_PURE_PYTHON libraries: installed from their arm64 wheels, compiled modules removed."""
    spec = json.loads(PYTHON_SPEC.read_text(encoding='utf-8'))['archives'][key]
    archive = download(spec['url'], spec['sha256'], cache)
    if target.exists():
        shutil.rmtree(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        with tarfile.open(archive) as bundle:
            bundle.extractall(staging, filter='data')
        shutil.move(str(Path(staging) / 'python'), target)
    stdlib = target / 'Lib' if key.startswith('windows') else target / 'lib' / 'python3.13'
    for name in STDLIB_UNUSED:
        path = stdlib / name
        shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    for pattern in ('lib-dynload/_tkinter*', 'tcl*', 'tk*'):
        for path in [*stdlib.glob(pattern), *(target / 'lib').glob(pattern), *(target / 'tcl').glob('*')]:
            shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    shutil.rmtree(target / 'tcl', ignore_errors=True)
    # Headers, import libraries, build configuration and the tools only developers run.
    for path in [target / 'include', target / 'libs', target / 'Scripts', target / 'share', target / 'lib' / 'pkgconfig',
                 *stdlib.glob('config-3.13-*'), *(target / 'bin').glob('pip*'), *(target / 'bin').glob('idle*'),
                 *(target / 'bin').glob('pydoc*'), *(target / 'bin').glob('*-config')]:
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
    for name in ('_tkinter.pyd', 'tcl86t.dll', 'tk86t.dll'):
        (target / 'DLLs' / name).unlink(missing_ok=True)
    # Wheels for this platform, by the lock's hashes, whatever platform builds the app, with the lock's markers resolved
    # for this platform (lock_for). --no-compile: the building Python's bytecode is for its own version;
    # compile_bytecode writes the app's.
    platforms = [arg for p in WHEEL_PLATFORMS[key] for arg in ('--platform', p)]
    packages = site_packages(target, key)
    with tempfile.TemporaryDirectory() as scratch:
        run(sys.executable, '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--isolated', '--no-deps', '--no-compile',
            '--require-hashes', '--only-binary=:all:', '--python-version', '3.13', '--implementation', 'cp', '--abi', 'cp313',
            *platforms, '--index-url', 'https://pypi.org/simple', '--target', packages,
            '-r', lock_for(lock, key, Path(scratch) / 'requirements.lock'))
        if pure:
            run(sys.executable, '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--isolated', '--no-deps', '--no-compile',
                '--require-hashes', '--only-binary=:all:', '--python-version', '3.13', '--implementation', 'cp', '--abi', 'cp313',
                '--platform', WHEEL_PLATFORMS['mac-arm64'][0], '--index-url', 'https://pypi.org/simple', '--target', packages,
                '-r', lock_for(pure, key, Path(scratch) / 'pure.lock'))
    if pure:
        for name in MAC_PURE_PYTHON:
            for module in (packages / name).rglob('*.so'):
                if module.with_name(module.name.split('.')[0] + '.py').is_file():
                    module.unlink()
                else:
                    raise SystemExit(f'{module.relative_to(packages)} has no Python source to fall back on.')
    # Console scripts written for the building machine's Python, and pip: the Terminal's Python never runs it (the MAS
    # Manager runs its own copy, outside site-packages: pip_folder).
    for leftover in [*packages.glob('bin'), *packages.glob('pip'), *packages.glob('pip-*.dist-info'), packages / 'README.txt']:
        shutil.rmtree(leftover) if leftover.is_dir() else leftover.unlink(missing_ok=True)
    return target


def pip_folder(key, target, cache):
    """pip, unpacked from the wheel the pinned python-build-standalone archive carries (ensurepip/_bundled), into a
    folder outside the Python's site-packages: the Terminal's Python has no pip, and the MAS Manager runs this one as
    `python -I <target>/pip ...` to install a component's hashed lock. Returns the folder."""
    import zipfile
    spec = json.loads(PYTHON_SPEC.read_text(encoding='utf-8'))['archives'][key]
    archive = download(spec['url'], spec['sha256'], cache)
    bundled = re.compile(r'^python/(?:lib/python3\.13|Lib)/ensurepip/_bundled/(pip-[0-9.]+-py3-none-any\.whl)$')
    remove(target)
    with tarfile.open(archive) as bundle:
        member = next((m for m in bundle.getmembers() if m.isfile() and bundled.match(m.name)), None)
        if member is None:
            raise SystemExit(f'The Python archive for {key} carries no pip wheel.')
        with tempfile.TemporaryDirectory() as staging:
            wheel = Path(staging) / bundled.match(member.name).group(1)
            with bundle.extractfile(member) as source, open(wheel, 'wb') as out:
                shutil.copyfileobj(source, out)
            with zipfile.ZipFile(wheel) as unpacked:
                for name in unpacked.namelist():
                    if name.startswith('/') or '..' in Path(name).parts or not (name.startswith('pip/') or '.dist-info/' in name):
                        raise SystemExit(f'Unexpected entry {name} in {wheel.name}.')
                unpacked.extractall(target)
    if not (target / 'pip' / '__main__.py').is_file():
        raise SystemExit(f'{target} holds no pip package.')
    return target


def notices(python, key, target, extra=(), kit=None):
    """THIRD_PARTY_NOTICES: each bundled library's name, version, license and license text (the Python's libraries,
    then `extra` folders such as pip's); then Python's; then the call client's and the call effects', which the kit's
    prebuilt host release carries (phemacast/agent_view/host_releases.py, call-client-notices.txt and
    call-effects-notices.txt)."""
    sections = [f'{PRODUCT} includes the following third-party software, unmodified, under their own licenses.\n']
    for info in [*sorted(site_packages(python, key).glob('*.dist-info')), *(i for folder in extra for i in sorted(Path(folder).glob('*.dist-info')))]:
        meta = (info / 'METADATA').read_text(encoding='utf-8', errors='replace')
        field = lambda name: next((l.split(':', 1)[1].strip() for l in meta.splitlines() if l.startswith(name + ':')), '')
        license_name = (field('License-Expression') or field('License'))[:120]
        if not license_name:
            license_name = ', '.join(l.split('::')[-1].strip() for l in meta.splitlines() if l.startswith('Classifier: License ::'))
        texts = sorted(p for p in info.rglob('*') if p.is_file() and re.match(r'(?i)(licen[cs]e|copying|notice|authors)', p.name))
        sections.append('=' * 78 + f'\n{field("Name")} {field("Version")} — {license_name or "see license text"}\n' +
                        (field('Home-page') or '') + '\n')
        for text in texts:
            sections.append(f'--- {text.relative_to(info)} ---\n' + text.read_text(encoding='utf-8', errors='replace').strip() + '\n')
    license_file = next((p for p in (python / 'lib' / 'python3.13' / 'LICENSE.txt', python / 'Lib' / 'LICENSE.txt',
                                     python / 'LICENSE.txt') if p.is_file()), None)
    sections.append('=' * 78 + '\nPython 3.13 (python-build-standalone) — PSF-2.0\n' +
                    (license_file.read_text(encoding='utf-8', errors='replace') if license_file else 'https://docs.python.org/3/license.html') + '\n')
    for text in [*sorted(Path(kit).glob('prebuilt/**/call-client-notices.txt')), *sorted(Path(kit).glob('prebuilt/**/call-effects-notices.txt'))] if kit else ():
        sections.append('=' * 78 + '\n' + text.read_text(encoding='utf-8'))
    target.write_text('\n'.join(sections), encoding='utf-8', newline='\n')
    return target


def compile_bytecode(python_for_compiling, *folders):
    """Compile once at build time: the app's files may be read-only, and the Terminal never writes bytecode. The
    components the app ships run from the copy the MAS Manager installs, which leaves bytecode out, so theirs isn't
    compiled; nor is pip's, which runs only when the user installs a component."""
    for folder in folders:
        run(python_for_compiling, '-m', 'compileall', '-q', '-j', '0', '--invalidation-mode', 'unchecked-hash',
            '-s', folder, folder, stdout=subprocess.DEVNULL)
        for cache in sorted(Path(folder).glob('components/**/__pycache__')):
            remove(cache)


# -- macOS ------------------------------------------------------------------------------------------------------------

def is_macho(path):
    try:
        with open(path, 'rb') as handle:
            head = handle.read(8)
    except OSError:
        return False
    # 0xcafebabe is also a Java class file; a fat Mach-O has a small architecture count where Java has its version.
    return head[:4] in MACHO and not (head[:4] == b'\xca\xfe\xba\xbe' and int.from_bytes(head[4:8], 'big') > 30)


def architectures(path):
    return set(run('lipo', '-archs', path, capture_output=True, text=True).stdout.split())


def fuse(arm, intel, target):
    """One universal tree from the arm64 and x86_64 trees: Mach-O files merged with lipo, everything else from arm64."""
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(arm, target, symlinks=True)
    merged = 0
    for path in sorted(target.rglob('*')):
        if path.is_symlink() or not path.is_file() or not is_macho(path):
            continue
        other = intel / path.relative_to(target)
        if 'x86_64' in architectures(path):
            continue
        if not (other.is_file() and is_macho(other)):
            # An accelerator built only for arm64 (zeroconf's Cython modules) beside its pure-Python source: both
            # architectures use the Python source, since Python would try, and fail, to load an arm64-only module.
            source = path.with_name(path.name.split('.')[0] + '.py')
            if path.suffix == '.so' and source.is_file():
                path.unlink()
                continue
            raise SystemExit(f'No x86_64 counterpart for {path.relative_to(target)}')
        run('lipo', '-create', path, other, '-output', path.with_name(path.name + '.universal'))
        path.with_name(path.name + '.universal').replace(path)
        merged += 1
    for path in sorted(intel.rglob('*')):
        destination = target / path.relative_to(intel)
        if not (destination.exists() or destination.is_symlink()):
            destination.parent.mkdir(parents=True, exist_ok=True)
            if path.is_symlink():
                destination.symlink_to(os.readlink(path))
            elif path.is_file():
                shutil.copy2(path, destination)
    return merged


def mac_icon(resources, work):
    """AppIcon.icns from the Retis Terminal icon, inset on a rounded square as macOS icons are."""
    from PIL import Image, ImageDraw
    source = Image.open(ICON).convert('RGBA').resize((824, 824), Image.LANCZOS)
    mask = Image.new('L', (824, 824), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 823, 823), radius=185, fill=255)
    canvas = Image.new('RGBA', (1024, 1024), (0, 0, 0, 0))
    canvas.paste(source, (100, 100), mask)
    iconset = work / 'AppIcon.iconset'
    iconset.mkdir(parents=True, exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        canvas.resize((size, size), Image.LANCZOS).save(iconset / f'icon_{size}x{size}.png')
        canvas.resize((size * 2, size * 2), Image.LANCZOS).save(iconset / f'icon_{size}x{size}@2x.png')
    run('iconutil', '-c', 'icns', iconset, '-o', resources / 'AppIcon.icns')


# What macOS shows when the app first asks for the microphone and camera (calls, Forum V8). Info.plist carries the
# development region's (zh_TW); each other language's InfoPlist.strings carries its own (mac_usage_strings).
USAGE = {
    'NSMicrophoneUsageDescription': {'zh_TW': '在您加入的通話中說話時使用麥克風。只有在您按下「允許」後才會開啟。',
                                     'zh-Hans': '在您加入的通话中说话时使用麦克风。只有在您按下“允许”后才会开启。',
                                     'en': 'Retis Terminal uses the microphone when you talk in a call you join. It turns on only after you press Allow.'},
    'NSCameraUsageDescription': {'zh_TW': '在您加入的通話中顯示您的相機畫面。只有在您按下「允許」後才會開啟。',
                                 'zh-Hans': '在您加入的通话中显示您的相机画面。只有在您按下“允许”后才会开启。',
                                 'en': 'Retis Terminal shows your camera in a call you join. It turns on only after you press Allow.'},
}


def mac_usage_strings(resources):
    """Each other language's InfoPlist.strings with the usage strings, beside the development region's in Info.plist."""
    for language in ('zh-Hans', 'en'):
        folder = resources / f'{language}.lproj'
        folder.mkdir(exist_ok=True)
        lines = [f'{key} = {json.dumps(words[language], ensure_ascii=False)};' for key, words in USAGE.items()]
        (folder / 'InfoPlist.strings').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')


def info_plist(version):
    numeric = version.split('-')[0]
    entries = {'CFBundleName': PRODUCT, 'CFBundleDisplayName': PRODUCT, 'CFBundleIdentifier': BUNDLE_ID,
               'CFBundleExecutable': 'RetisTerminal', 'CFBundlePackageType': 'APPL', 'CFBundleIconFile': 'AppIcon',
               'CFBundleShortVersionString': numeric, 'CFBundleVersion': numeric, 'RetisTerminalVersion': version,
               'LSMinimumSystemVersion': MAC_MINIMUM, 'NSHighResolutionCapable': True,
               'LSApplicationCategoryType': 'public.app-category.finance',
               'CFBundleDevelopmentRegion': 'zh_TW', 'CFBundleLocalizations': ['zh_TW', 'zh-Hans', 'en'],
               'NSHumanReadableCopyright': 'Copyright © 2026 Retis. MIT License.',
               **{key: words['zh_TW'] for key, words in USAGE.items()}}
    import plistlib
    return plistlib.dumps(entries)


def sign_mac(app, identity, entitlements):
    """Sign every Mach-O inside out, then the bundle. Ad hoc ('-') without an identity: it runs, but isn't notarized."""
    options = ['--force', '--sign', identity or '-']
    if identity:
        options += ['--options', 'runtime', '--timestamp']
    nested = sorted((p for p in app.rglob('*') if p.is_file() and not p.is_symlink() and is_macho(p)
                     and p != app / 'Contents' / 'MacOS' / 'RetisTerminal'), key=lambda p: -len(p.parts))
    for path in nested:
        extra = ['--entitlements', entitlements] if identity and path.name.startswith('python3') else []
        run('codesign', *options, *extra, path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run('codesign', *options, *(['--entitlements', entitlements] if identity else []), app)
    run('codesign', '--verify', '--deep', '--strict', app)


def distribution_xml(version, component):
    """The .pkg's distribution: one app, installed in /Applications, which must be closed first (<must-close>)."""
    from xml.sax.saxutils import escape, quoteattr
    numeric = version.split('-')[0]
    return f'''<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
    <title>{escape(PRODUCT)} {escape(version)}</title>
    <options customize="never" require-scripts="false" hostArchitectures="arm64,x86_64"/>
    <domains enable_anywhere="false" enable_currentUserHome="false" enable_localSystem="true"/>
    <volume-check><allowed-os-versions><os-version min={quoteattr(MAC_MINIMUM)}/></allowed-os-versions></volume-check>
    <choices-outline><line choice="default"><line choice={quoteattr(BUNDLE_ID)}/></line></choices-outline>
    <choice id="default"/>
    <choice id={quoteattr(BUNDLE_ID)} visible="false" title={quoteattr(PRODUCT)}><pkg-ref id={quoteattr(BUNDLE_ID + '.app')}/></choice>
    <pkg-ref id={quoteattr(BUNDLE_ID + '.app')}><must-close><app id={quoteattr(BUNDLE_ID)}/></must-close></pkg-ref>
    <pkg-ref id={quoteattr(BUNDLE_ID + '.app')} version={quoteattr(numeric)} onConclusion="none">{escape(component)}</pkg-ref>
</installer-gui-script>
'''


def build_pkg(app, out, *, version, work, identity=None, notary_profile=None):
    """Retis-Terminal-<version>.pkg: the signed app, put in /Applications, once a running Retis Terminal has quit.

    The component is not relocatable, so it replaces /Applications/Retis Terminal.app even when another copy is
    elsewhere, and not version-checked, so the same version installs again over a damaged copy.
    """
    import plistlib
    work.mkdir(parents=True, exist_ok=True)
    root = work / 'pkg-root'
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir()
    run('ditto', app, root / app.name)
    components = work / 'components.plist'
    run('pkgbuild', '--analyze', '--root', root, components, stdout=subprocess.DEVNULL)
    entries = plistlib.loads(components.read_bytes())
    for entry in entries:
        entry.update(BundleIsRelocatable=False, BundleIsVersionChecked=False, BundleHasStrictIdentifier=True,
                     BundleOverwriteAction='upgrade')
    components.write_bytes(plistlib.dumps(entries))
    component = 'RetisTerminal-app.pkg'
    run('pkgbuild', '--root', root, '--component-plist', components, '--install-location', '/Applications',
        '--identifier', BUNDLE_ID + '.app', '--version', version.split('-')[0], work / component, stdout=subprocess.DEVNULL)
    distribution = work / 'distribution.xml'
    distribution.write_text(distribution_xml(version, component), encoding='utf-8', newline='\n')
    pkg = out / f'Retis-Terminal-{version}.pkg'
    pkg.unlink(missing_ok=True)
    run('productbuild', '--distribution', distribution, '--package-path', work,
        *(['--sign', identity, '--timestamp'] if identity else []), pkg, stdout=subprocess.DEVNULL)
    if identity and notary_profile:
        run('xcrun', 'notarytool', 'submit', pkg, '--keychain-profile', notary_profile, '--wait')
        run('xcrun', 'stapler', 'staple', pkg)
    shutil.rmtree(root)
    return pkg


def build_mac(kit, out, *, version, cache, identity=None, notary_profile=None, installer_identity=None):
    if platform.system() != 'Darwin':
        raise SystemExit('The macOS app is built on a Mac (lipo, codesign, iconutil, hdiutil).')
    work = out / 'mac-work'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    lock = desktop_lock(work / 'requirements-mac.lock', overrides=MAC_OVERRIDES,
                        names=[n for n in DESKTOP_PACKAGES if n not in MAC_PURE_PYTHON])
    pure = desktop_lock(work / 'requirements-mac-pure.lock', names=MAC_PURE_PYTHON)
    trees = {key: python_tree(key, work / key, lock, cache, pure=pure) for key in ('mac-arm64', 'mac-x86_64')}
    app = out / f'{PRODUCT}.app'
    shutil.rmtree(app, ignore_errors=True)
    contents = app / 'Contents'
    resources = contents / 'Resources'
    (contents / 'MacOS').mkdir(parents=True)
    resources.mkdir()
    fuse(trees['mac-arm64'], trees['mac-x86_64'], resources / 'python')
    pip_folder('mac-arm64', resources / 'pip', cache)
    shutil.copytree(kit, resources / 'kit', ignore=shutil.ignore_patterns(PROVENANCE))
    native = 'mac-arm64' if platform.machine() == 'arm64' else 'mac-x86_64'
    host_python = trees[native] / 'bin' / 'python3'
    compile_bytecode(host_python, resources / 'kit', resources / 'python' / 'lib' / 'python3.13')
    smoke_imports(resources / 'python' / 'bin' / 'python3', resources / 'kit', resources / 'pip')
    notices(resources / 'python', 'mac', resources / 'THIRD_PARTY_NOTICES.txt', extra=(resources / 'pip',), kit=resources / 'kit')
    mac_usage_strings(resources)
    shutil.copyfile(LICENSE, resources / 'LICENSE.txt')
    # The menu-bar shell, for both architectures.
    slices = []
    for arch in ('arm64', 'x86_64'):
        binary = work / f'RetisTerminal-{arch}'
        run('xcrun', 'swiftc', '-O', '-target', f'{arch}-apple-macos{MAC_MINIMUM}', DESKTOP / 'mac' / 'RetisTerminal.swift',
            '-o', binary)
        slices.append(binary)
    run('lipo', '-create', *slices, '-output', contents / 'MacOS' / 'RetisTerminal')
    (contents / 'Info.plist').write_bytes(info_plist(version))
    (contents / 'PkgInfo').write_text('APPL????', encoding='utf-8', newline='\n')
    mac_icon(resources, work)
    sign_mac(app, identity, DESKTOP / 'mac' / 'entitlements.plist')
    pkg = build_pkg(app, out, version=version, work=work / 'pkg', identity=installer_identity, notary_profile=notary_profile)
    dmg = out / f'Retis-Terminal-{version}.dmg'
    root = work / 'dmg'
    root.mkdir()
    shutil.move(str(app), root / app.name)
    (root / 'Applications').symlink_to('/Applications')
    dmg.unlink(missing_ok=True)
    run('hdiutil', 'create', '-quiet', '-volname', f'{PRODUCT} {version}', '-srcfolder', root, '-fs', 'HFS+',
        '-format', 'UDZO', '-imagekey', 'zlib-level=9', '-ov', dmg)
    shutil.move(str(root / app.name), app)
    if identity:
        run('codesign', '--force', '--sign', identity, '--timestamp', dmg)
    if notary_profile:
        run('xcrun', 'notarytool', 'submit', dmg, '--keychain-profile', notary_profile, '--wait')
        run('xcrun', 'stapler', 'staple', dmg)
    shutil.rmtree(work)
    return dmg, pkg


def smoke_imports(python, kit, pip=None):
    """Import the Terminal and the controller, then the MAS Manager from its own package, with the bundled Python alone
    (this machine's architecture); the Terminal's Python has no pip, the manager's pip folder runs, and every
    component the app ships is in place."""
    probe = ('import sys; sys.path[:0] = [sys.argv[1] + "/runtime", sys.argv[1]]\n'
             'from attas.data_terminal_phemar.runtime import create_app\n'
             'import retis_desktop, report_tools, certifi, cryptography, uvicorn, zeroconf, psutil, PIL\n'
             'import importlib.util; assert importlib.util.find_spec("pip") is None, "the Terminal\'s Python has pip"\n'
             'print("imports ok")\n')
    manager = ('import sys; sys.path[:0] = [sys.argv[1] + "/manager"]\n'
               'import attas.mas_manager.agent, attas.mas_manager.__main__\n'
               'print("manager imports ok")\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith('PYTHON')}
    env.update(PYTHONDONTWRITEBYTECODE='1', PYTHON_DOTENV_DISABLED='1', PROMPITS_ENV_FILE='none')
    for name, code in (('the Terminal', probe), ('the MAS Manager', manager)):
        result = run(python, '-I', '-c', code, kit, capture_output=True, text=True, env=env, check=False)
        if result.returncode:
            raise SystemExit(f'The bundled Python cannot import {name}:\n' + result.stderr[-3000:])
    if pip is not None:
        # -B, as the manager runs it: nothing is written into the app's pip folder before it is signed.
        result = run(python, '-I', '-B', Path(pip) / 'pip', '--version', capture_output=True, text=True, env=env, check=False)
        if result.returncode or not result.stdout.startswith('pip '):
            raise SystemExit("The MAS Manager's pip does not run:\n" + (result.stderr or result.stdout)[-3000:])
    for component in INCLUDED_COMPONENTS:
        if not (Path(kit) / 'components' / component / 'component.json').is_file():
            raise SystemExit(f'The app does not carry {component}.')


# -- Windows ----------------------------------------------------------------------------------------------------------

def windows_icon(target):
    from PIL import Image
    Image.open(ICON).convert('RGBA').save(target, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


# The bundled Python's two programs under Retis names. Windows names a program by its file's
# version information wherever it asks or lists: the firewall's "allow this app" prompt (when sharing turns Bonjour
# on), Task Manager and the startup list. python-build-standalone's say Python / Python Software Foundation. Python
# finds its library from the folder its program is in, whatever the program is called; every program the app starts
# runs sys.executable, so the MAS Manager and its components run under these names too. Firewall rules a person made
# for an older install name python.exe or pythonw.exe in this folder: an update deletes those files, so the rules match
# nothing; removing them needs administrator rights, which the per-user installer doesn't have (the install guide says
# how).
WINDOWS_RUNTIME = {'python.exe': 'RetisRuntime.exe', 'pythonw.exe': 'RetisRuntimeW.exe'}
PUBLISHER = 'Retis AI Pte Ltd'
RT_ICON, RT_GROUP_ICON, RT_VERSION = 3, 14, 16
US_ENGLISH, UNICODE = 0x0409, 1200


def rename_runtime(python):
    """The Windows Python's programs under their Retis names. A ._pth file would hold the search path for the old
    program's name and stop applying, so the build stops if the archive ever carries one."""
    if any(python.glob('*._pth')):
        raise SystemExit("The Windows Python carries a ._pth file; renaming its programs would change Python's path.")
    for old, new in WINDOWS_RUNTIME.items():
        (python / old).rename(python / new)


def version_numbers(version):
    """The app's version as Windows' four numbers: 0.1.9-beta is 0, 1, 9, 0."""
    if not re.fullmatch(r'[0-9A-Za-z.+-]{1,40}', version):
        raise SystemExit(f'Unexpected app version {version!r}.')
    numbers = tuple(int(n) for n in (re.findall(r'\d+', version.split('-')[0].split('+')[0]) + ['0'] * 4)[:4])
    if max(numbers) > 65534:
        raise SystemExit(f'App version {version!r} does not fit Windows version numbers.')
    return numbers


def _padded(data):
    return data + b'\0' * (-len(data) % 4)


def _version_node(key, value=b'', children=(), text=False):
    """One node of a Windows version resource: its length, its value's length (characters for text), whether it is
    text, its key, its value and its children, each starting on a 4-byte boundary (VS_VERSIONINFO's layout)."""
    data = _padded(b'\0' * 6 + key.encode('utf-16-le') + b'\0\0')
    if value:
        data = _padded(data) + value
    for child in children:
        data = _padded(data) + child
    return struct.pack('<HHH', len(data), len(value) // 2 if text else len(value), 1 if text else 0) + data[6:]


def version_resource(version, program, python):
    """The version information for one of the Windows Python's programs: Retis Terminal, published by Retis AI, at
    the app's version, keeping Python's copyright notice (the PSF License asks that it be kept) and saying which
    Python it is. `python` is the program's own strings (Python's version and copyright)."""
    numbers = version_numbers(version)
    high, low = numbers[0] << 16 | numbers[1], numbers[2] << 16 | numbers[3]
    # VS_FIXEDFILEINFO: signature, structure version, file and product versions, flags mask and flags, Windows NT,
    # an application, no date.
    fixed = struct.pack('<13I', 0xFEEF04BD, 0x00010000, high, low, high, low, 0x3F, 0, 0x00040004, 1, 0, 0, 0)
    strings = {
        'CompanyName': PUBLISHER,
        'FileDescription': PRODUCT,
        'FileVersion': '.'.join(map(str, numbers)),
        'InternalName': Path(program).stem,
        'LegalCopyright': python['LegalCopyright'],
        'OriginalFilename': program,
        'ProductName': PRODUCT,
        'ProductVersion': version,
        'Comments': f"Python {python['FileVersion']} from the Python Software Foundation (PSF License), as {PRODUCT}'s "
                    'runtime.',
    }
    table = [_version_node(key, (text + '\0').encode('utf-16-le'), text=True) for key, text in strings.items()]
    return _version_node('VS_VERSION_INFO', fixed, [
        _version_node('StringFileInfo', children=[_version_node(f'{US_ENGLISH:04X}{UNICODE:04X}', children=table, text=True)], text=True),
        _version_node('VarFileInfo', children=[_version_node('Translation', struct.pack('<HH', US_ENGLISH, UNICODE))], text=True),
    ])


def icon_resources(ico):
    """An .ico file as a program's resources: each picture (RT_ICON 1, 2, ...) and the group naming them
    (RT_GROUP_ICON 1), which Windows shows for the program."""
    data = Path(ico).read_bytes()
    reserved, kind, count = struct.unpack_from('<HHH', data)
    if reserved or kind != 1 or not count:
        raise SystemExit(f'{ico} is not an icon file.')
    group, pictures = struct.pack('<HHH', 0, 1, count), {}
    for index in range(count):
        width, height, colours, _, planes, bits, size, offset = struct.unpack_from('<BBBBHHII', data, 6 + 16 * index)
        if offset + size > len(data):
            raise SystemExit(f'{ico} is cut short.')
        pictures[(RT_ICON, index + 1)] = data[offset:offset + size]
        group += struct.pack('<BBBBHHIH', width, height, colours, 0, planes, bits, size, index + 1)
    return {(RT_GROUP_ICON, 1): group, **pictures}


def _windows_version_strings(path, keys):
    """A program's own version strings (Windows only)."""
    import ctypes
    from ctypes import wintypes
    version = ctypes.WinDLL('version', use_last_error=True)
    version.GetFileVersionInfoSizeW.argtypes = (wintypes.LPCWSTR, ctypes.c_void_p)
    version.GetFileVersionInfoW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p)
    version.VerQueryValueW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT))
    size = version.GetFileVersionInfoSizeW(str(path), None)
    block = ctypes.create_string_buffer(size or 1)
    if not size or not version.GetFileVersionInfoW(str(path), 0, size, block):
        raise SystemExit(f'{path} carries no version information.')
    pointer, length = ctypes.c_void_p(), wintypes.UINT()
    if not version.VerQueryValueW(block, '\\VarFileInfo\\Translation', ctypes.byref(pointer), ctypes.byref(length)) or length.value < 4:
        raise SystemExit(f'{path} names no language for its version information.')
    language, codepage = struct.unpack('<HH', ctypes.string_at(pointer.value, 4))
    found = {}
    for key in keys:
        if version.VerQueryValueW(block, f'\\StringFileInfo\\{language:04x}{codepage:04x}\\{key}', ctypes.byref(pointer),
                                  ctypes.byref(length)) and length.value:
            found[key] = ctypes.wstring_at(pointer.value, length.value).rstrip('\0')
    missing = [key for key in keys if not found.get(key)]
    if missing:
        raise SystemExit(f"{path}'s version information has no {', '.join(missing)}.")
    return found


def _windows_resource_update(path, resources):
    """Replace every resource of the given types in a program with `resources`, {(type, id): bytes} in US English
    (Windows only: kernel32's resource update, on a program that isn't running and isn't signed yet)."""
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    names_found = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    languages_found = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p)
    kernel32.LoadLibraryExW.restype = wintypes.HMODULE
    kernel32.LoadLibraryExW.argtypes = (wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD)
    kernel32.FreeLibrary.argtypes = (wintypes.HMODULE,)
    kernel32.EnumResourceNamesW.argtypes = (wintypes.HMODULE, ctypes.c_void_p, names_found, ctypes.c_void_p)
    kernel32.EnumResourceLanguagesW.argtypes = (wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, languages_found, ctypes.c_void_p)
    kernel32.BeginUpdateResourceW.restype = wintypes.HANDLE
    kernel32.BeginUpdateResourceW.argtypes = (wintypes.LPCWSTR, wintypes.BOOL)
    kernel32.UpdateResourceW.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p, wintypes.DWORD)
    kernel32.EndUpdateResourceW.argtypes = (wintypes.HANDLE, wintypes.BOOL)

    def failed():
        return ctypes.WinError(ctypes.get_last_error())

    # What the program carries now, by type, id (or name) and language: loaded as data, never run.
    module = kernel32.LoadLibraryExW(str(path), None, 0x2 | 0x20)  # LOAD_LIBRARY_AS_DATAFILE | AS_IMAGE_RESOURCE
    if not module:
        raise failed()
    old = []
    try:
        for kind in sorted({kind for kind, _ in resources}):
            names = []
            name_callback = names_found(lambda _module, _kind, name, _param: names.append(
                name if name <= 0xFFFF else ctypes.wstring_at(name)) or True)
            kernel32.EnumResourceNamesW(module, kind, name_callback, None)  # none of this type: nothing to remove
            for name in names:
                language_callback = languages_found(lambda _module, _kind, _name, language, _param: old.append(
                    (kind, name, language)) or True)
                kernel32.EnumResourceLanguagesW(module, kind, name, language_callback, None)
    finally:
        kernel32.FreeLibrary(module)
    update = kernel32.BeginUpdateResourceW(str(path), False)
    if not update:
        raise failed()
    try:
        for kind, name, language in old:
            if not kernel32.UpdateResourceW(update, kind, name, language, None, 0):
                raise failed()
        for (kind, name), data in resources.items():
            if not kernel32.UpdateResourceW(update, kind, name, US_ENGLISH, data, len(data)):
                raise failed()
    except BaseException:
        kernel32.EndUpdateResourceW(update, True)  # leave the program as it was
        raise
    if not kernel32.EndUpdateResourceW(update, False):
        raise failed()


def stamp_runtime(python, version, icon):
    """On Windows: each of the bundled Python's programs gets the app's icon and Retis version information, before
    it is signed. The build checks what Windows then reads from each."""
    for program in WINDOWS_RUNTIME.values():
        path = python / program
        own = _windows_version_strings(path, ('FileVersion', 'LegalCopyright'))
        _windows_resource_update(path, {**icon_resources(icon), (RT_VERSION, 1): version_resource(version, program, own)})
        stamped = _windows_version_strings(path, ('FileDescription', 'ProductName', 'CompanyName'))
        if stamped != {'FileDescription': PRODUCT, 'ProductName': PRODUCT, 'CompanyName': PUBLISHER}:
            raise SystemExit(f'{program} does not carry its Retis version information: {stamped}')


# The installer's translations besides English (Inno Setup's own Default.isl, which has to match the compiler):
# Inno Setup 6.7's files, pinned by SHA-256 as they are at its 6.7.4 release commit (the same files since 6.7.1).
# Inno Setup installs Japanese, Spanish and French; a copy with the pinned checksum is used as is. The two Chinese
# files are unofficial in Inno Setup 6 (official only from 7) and not installed, so they, and any copy that differs,
# come from that commit. Without all five the build stops: RetisTerminal.iss reads them from beside itself.
ISSRC_LANGUAGES = 'https://raw.githubusercontent.com/jrsoftware/issrc/c2913c993858a781fcb455bac8b8949c1c366cb8/Files/Languages/'
INSTALLER_MESSAGES = {
    'ChineseTraditional.isl': ('Unofficial/ChineseTraditional.isl', 'ab22b0ebf82969d1c9a7208e0e9f60e5119c0c95b9dacc00eb8e5582c7d3c604'),
    'ChineseSimplified.isl': ('Unofficial/ChineseSimplified.isl', '7d544b9bb1d142cfa11f2e5d3cc8abe2e55f8e066c5124e3772675aa236e1278'),
    'Japanese.isl': ('Japanese.isl', 'd5450537bb128112347bf86a4bdc3a4be0605414df0bc4fc90f55aaef1ba369b'),
    'Spanish.isl': ('Spanish.isl', 'c61ee6287d6a10db186cce43b556422e0a8bc631784132468a9cebca4f2df0d5'),
    'French.isl': ('French.isl', '145bf4ea34eaa79c52e4fcb77ce3eee9720b0d424c69458cb99592bc52121fba'),
}


def inno_setup_folders():
    """Where Inno Setup 6 may be installed: beside PATH's iscc (Chocolatey's shim has no Languages), then its defaults."""
    found = shutil.which('iscc')
    folders = [Path(found).parent] if found else []
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA')):
        if base:
            folders += [Path(base) / 'Inno Setup 6', Path(base) / 'Programs' / 'Inno Setup 6']
    return folders


def installer_messages(target, cache):
    """Put the installer's five translations in `target`; returns where each came from."""
    sources = {}
    for name, (path, sha256) in INSTALLER_MESSAGES.items():
        bundled = next((f / 'Languages' / name for f in inno_setup_folders() if (f / 'Languages' / name).is_file()
                        and hashlib.sha256((f / 'Languages' / name).read_bytes()).hexdigest() == sha256), None)
        if bundled:
            shutil.copyfile(bundled, target / name)
            sources[name] = f'Inno Setup ({bundled})'
            continue
        try:
            shutil.copyfile(download(ISSRC_LANGUAGES + path, sha256, cache), target / name)
        except OSError as error:  # urllib's errors, offline included
            raise SystemExit(f"The installer's {name} could not be downloaded ({error}); the build stops rather "
                             'than make an installer without that language.') from error
        sources[name] = 'pinned download'
    return sources


def find_csc():
    root = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Microsoft.NET'
    return next((p for p in (root / 'Framework64' / 'v4.0.30319' / 'csc.exe', root / 'Framework' / 'v4.0.30319' / 'csc.exe') if p.is_file()), None)


def find_iscc():
    found = shutil.which('iscc')
    if found:
        return Path(found)
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA')):
        for candidate in (Path(base or '') / 'Inno Setup 6' / 'ISCC.exe', Path(base or '') / 'Programs' / 'Inno Setup 6' / 'ISCC.exe'):
            if base and candidate.is_file():
                return candidate
    return None


def sign_windows(command, *paths):
    """Sign with the given command template ({file} is each path); unsigned builds pass none."""
    if not command:
        return
    for path in paths:
        run(*[part.replace('{file}', str(path)) for part in command.split()])


def launcher_version(version):
    """RetisMASManager.exe's version attributes, from the app's version (0.1.9-beta: file version 0.1.9.0, and
    0.1.9-beta as the product version). Its name and publisher are in its own source."""
    numbers = '.'.join(map(str, version_numbers(version)))
    return ('using System.Reflection;\n'
            f'[assembly: AssemblyVersion("{numbers}")]\n'
            f'[assembly: AssemblyFileVersion("{numbers}")]\n'
            f'[assembly: AssemblyInformationalVersion("{version}")]\n')


def webview2(stage, cache):
    """The pinned Microsoft.Web.WebView2 package's three files beside RetisTerminal.exe; answers its notice section."""
    import zipfile
    spec = json.loads(WEBVIEW2_SPEC.read_text(encoding='utf-8'))
    package = download(spec['url'], spec['sha256'], cache)
    with zipfile.ZipFile(package) as archive:
        for inside, name in spec['files'].items():
            (stage / name).write_bytes(archive.read(inside))
        texts = [archive.read(name).decode('utf-8', errors='replace').strip() for name in spec['notices']]
    return ('=' * 78 + f"\nMicrosoft.Web.WebView2 {spec['version']} — {spec['licence']}\nhttps://aka.ms/webview2\n" +
            '\n\n'.join(texts) + '\n')


def build_windows(kit, out, *, version, cache, sign_command=None):
    stage = out / 'windows' / PRODUCT
    remove(stage.parent)
    stage.mkdir(parents=True)
    python = python_tree('windows-x86_64', stage / 'python', kit / 'requirements.lock', cache)
    rename_runtime(python)
    pip = pip_folder('windows-x86_64', stage / 'pip', cache)
    shutil.copytree(kit, stage / 'kit', ignore=shutil.ignore_patterns(PROVENANCE))
    # Bytecode for 3.13 is the same on every platform: the bundled Python compiles it on Windows, a 3.13 elsewhere.
    compiler = (python / WINDOWS_RUNTIME['python.exe'] if os.name == 'nt' else None) or shutil.which('python3.13') or \
        (sys.executable if sys.version_info[:2] == (3, 13) else None)
    if compiler:
        compile_bytecode(compiler, stage / 'kit', python / 'Lib')
    notices(python, 'windows', stage / 'THIRD_PARTY_NOTICES.txt', extra=(pip,), kit=stage / 'kit')
    with open(stage / 'THIRD_PARTY_NOTICES.txt', 'a', encoding='utf-8', newline='\n') as text:
        text.write('\n' + webview2(stage, cache))
    shutil.copyfile(LICENSE, stage / 'LICENSE.txt')
    windows_icon(stage / 'RetisTerminal.ico')
    source = out / 'windows' / 'shell'
    source.mkdir()
    for name in ('RetisTerminal.cs', 'RetisWindows.cs', 'RetisTerminal.manifest', 'RetisTerminal.iss', 'RetisMASManager.cs'):
        shutil.copyfile(DESKTOP / 'windows' / name, source / name)
    (source / 'RetisMASManager.version.cs').write_text(launcher_version(version), encoding='utf-8', newline='\n')
    result = {'staging': str(stage), 'installer': None, 'installerMessages': installer_messages(source, cache)}
    csc, iscc = find_csc(), find_iscc()
    if not (csc and iscc):
        result['next'] = ('Compile on Windows: csc for the tray app, the Retis icon and version information for '
                          f"{' and '.join(WINDOWS_RUNTIME.values())}, and iscc for the installer "
                          '(.github/workflows/retis-terminal-desktop.yml does all three).')
        return result
    stamp_runtime(python, version, stage / 'RetisTerminal.ico')
    # x64, as the bundled Python and WebView2Loader.dll are: the app shows the Terminal in its own windows (RetisWindows.cs).
    run(csc, '/nologo', '/optimize+', '/target:winexe', '/platform:x64', f'/win32icon:{stage / "RetisTerminal.ico"}',
        f'/win32manifest:{source / "RetisTerminal.manifest"}', '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll',
        '/r:System.Security.dll', '/r:System.Web.Extensions.dll', '/r:System.Core.dll',
        f'/r:{stage / "Microsoft.Web.WebView2.Core.dll"}', f'/r:{stage / "Microsoft.Web.WebView2.WinForms.dll"}',
        f'/out:{stage / "RetisTerminal.exe"}', source / 'RetisTerminal.cs', source / 'RetisWindows.cs')
    # The MAS Manager's start at login: Windows' startup list names it and its publisher (RetisMASManager.cs).
    run(csc, '/nologo', '/optimize+', '/target:winexe', f'/win32icon:{stage / "RetisTerminal.ico"}',
        f'/out:{stage / "RetisMASManager.exe"}', source / 'RetisMASManager.cs', source / 'RetisMASManager.version.cs')
    sign_windows(sign_command, stage / 'RetisTerminal.exe', stage / 'RetisMASManager.exe', *sorted((stage / 'python').glob('*.exe')))
    # Microsoft's three WebView2 files keep Microsoft's own signatures.
    defines = [f'/DAppVersion={version}', f'/DSourceDir={stage}', f'/DOutputDir={out}']
    signing = [f'/Sretis={sign_command.replace("{file}", "$f")}', '/DSignTool=retis'] if sign_command else []
    run(iscc, '/Q', *defines, *signing, source / 'RetisTerminal.iss')
    result['installer'] = str(out / f'Retis-Terminal-Setup-{version}.exe')
    return result


# -- checksums and the update feed ------------------------------------------------------------------------------------

def checksum(path):
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    Path(str(path) + '.sha256').write_text(f'{digest}  {Path(path).name}\n', encoding='utf-8', newline='\n')
    return digest


def compare(manifest, other):
    """Print each file the two manifests disagree on (present in one only, or with another SHA-256); 1 if any."""
    files = [json.loads(Path(path).read_text(encoding='utf-8'))['files'] for path in (manifest, other)]
    differ = sorted(name for name in files[0].keys() | files[1].keys() if files[0].get(name) != files[1].get(name))
    for name in differ:
        state = 'only in the first' if name not in files[1] else 'only in the second' if name not in files[0] else 'differs'
        print(f'{state}: {name}')
    print(f'{len(files[0])} and {len(files[1])} files; ' + (f'{len(differ)} differ.' if differ else 'all the same.'))
    return 1 if differ else 0


def main():
    # The public repository names its version, site and update feed in VERSION.json.
    published = json.loads((ROOT / 'VERSION.json').read_text(encoding='utf-8')) if PUBLIC and (ROOT / 'VERSION.json').is_file() else {}
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--platform', choices=('mac', 'windows'))
    parser.add_argument('--version', default=published.get('version'),
                        help='The Retis Terminal version, such as 0.1.0-beta' + (' (default: VERSION.json).' if PUBLIC else '.'))
    if not PUBLIC:
        parser.add_argument('--tag', help='The release tag of the source; HEAD must be exactly this tag.')
        parser.add_argument('--untagged', action='store_true', help='A local dry build of HEAD, marked untagged.')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist' / ('' if PUBLIC else 'retis-terminal'))
    parser.add_argument('--site', default=published.get('site') or 'https://tw-001-olive-canyon.retis.ai')
    parser.add_argument('--update-feed', default=published.get('updateFeed'),
                        help='The latest.json address the app checks (default: the public repository).')
    parser.add_argument('--payload', type=Path, help='Use this already built kit (from --payload-only) instead of building one.')
    parser.add_argument('--payload-only', action='store_true', help='Build only the platform-independent kit into --output/kit.')
    parser.add_argument('--agent-view-tools', type=Path, help='esbuild and QuickJS for prebuilding agent views (default: installed from their lock into --cache)')
    parser.add_argument('--cache', type=Path, default=Path.home() / '.cache' / 'retis-terminal-build')
    parser.add_argument('--sign-identity', help='macOS: a "Developer ID Application: ..." identity; without it, ad hoc.')
    parser.add_argument('--installer-identity', help='macOS: a "Developer ID Installer: ..." identity that signs the .pkg; without it, unsigned.')
    parser.add_argument('--notary-profile', help='macOS: an xcrun notarytool keychain profile; notarizes and staples the .dmg and a signed .pkg.')
    parser.add_argument('--windows-sign-command', help="Windows: a signing command with {file}, e.g. 'signtool sign /fd SHA256 ... {file}'.")
    parser.add_argument('--compare', nargs=2, type=Path, metavar=('MANIFEST', 'OTHER'),
                        help="List the files two apps' kit/package-manifest.json disagree on, and stop.")
    args = parser.parse_args()
    if args.compare:
        sys.exit(compare(*args.compare))
    if not args.version:
        parser.error('Name the --version, such as 0.1.0-beta.')
    if not PUBLIC and not args.payload and not args.tag and not args.untagged:
        parser.error('Name the release --tag, or --untagged for a local dry build.')
    if not (args.platform or args.payload_only):
        parser.error('Choose --platform mac or windows, or --payload-only.')
    out = args.output.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.payload:
        kit = args.payload.expanduser().resolve()
        details = json.loads((kit / 'package-manifest.json').read_text(encoding='utf-8'))
        if details.get('version') != args.version or not details.get('prebuilt'):
            raise SystemExit(f'{kit} is version {details.get("version")} (prebuilt: {details.get("prebuilt")}), not {args.version}.')
    elif PUBLIC:
        kit = out / 'kit'
        details = public_payload(kit, version=args.version, site=args.site, tools=args.agent_view_tools, cache=args.cache,
                                 feed=args.update_feed or f'https://github.com/{PUBLIC_REPOSITORY}/releases/latest/download/latest.json')
    else:
        import build_user_terminal_package as builder
        import held_components  # config/releases/held-components.json: components shipped as an earlier release did
        kit = out / 'kit'
        details = build_payload(kit, tag=None if args.untagged else args.tag, version=args.version, site=args.site,
                                feed=args.update_feed or builder.PUBLIC_UPDATE_FEED, tools=args.agent_view_tools,
                                cache=args.cache, held=held_components.load())
    provenance = json.loads((kit / PROVENANCE).read_text(encoding='utf-8')) if (kit / PROVENANCE).is_file() else {}
    report = {'version': args.version, 'sourceTag': provenance.get('sourceTag'), 'sourceCommit': provenance.get('sourceCommit'),
              'kit': str(kit)}
    if args.payload_only:
        print(json.dumps(report, indent=2))
        return
    if args.platform == 'mac':
        dmg, pkg = build_mac(kit, out, version=args.version, cache=args.cache, identity=args.sign_identity,
                             notary_profile=args.notary_profile, installer_identity=args.installer_identity)
        report.update(dmg=str(dmg), sha256=checksum(dmg), megabytes=round(dmg.stat().st_size / 1e6, 1),
                      pkg=str(pkg), pkgSha256=checksum(pkg), pkgMegabytes=round(pkg.stat().st_size / 1e6, 1),
                      signed=bool(args.sign_identity), pkgSigned=bool(args.installer_identity),
                      notarized=bool(args.notary_profile))
    else:
        result = build_windows(kit, out, version=args.version, cache=args.cache, sign_command=args.windows_sign_command)
        report.update(result)
        if result.get('installer'):
            report['sha256'] = checksum(result['installer'])
        report['signed'] = bool(args.windows_sign_command)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
