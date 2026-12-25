"""What other agents on this computer keep about a person, brought into Local Chat part by part (release 0.3 #10, Alvin,
2026-12-22, "Approve the note"; docs/plans/release-0.3-10-import.md): their global instructions, memories and skills' text.

- **A fixed list, never a search.** `found` names the files of PLACES that are there, by name, size and date, without
  reading them. Nothing else is ever opened: no config, `.env`, `auth.json`, database or session, and of a skill only its
  SKILL.md. `read` takes an id `found` gave, never a path, and looks the file up again.
- **Links.** A file is named by where it really is: one that ends outside these apps' own folders, or under another
  file name, is left out.
- **Parts.** `parts` cuts a text where its app does (Hermes' § marks, headings, list items) and says where each part fits
  first. No model reads, sorts or rewrites anything.

Nothing here writes: Local Chat (phemacast/pulsers/local_chat.py) keeps the parts the person chose.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from phemacast.llm_chat import memory as mem

MEMORY, NOTE, INSTRUCTIONS = 'memory', 'note', 'instructions'  # where a part may go
FILE_MOST = 256 * 1024  # bytes; a larger file is listed, never opened
FILES_MOST = 400
PARTS_MOST = 400  # of one file
PAGE_PARTS, PAGE_CHARS = 40, 40_000  # of one answer: a view's answer may be 300,000 bytes
APPS = {'hermes': 'Hermes', 'openclaw': 'OpenClaw', 'claude-code': 'Claude Code', 'codex': 'Codex',
        'shared': 'Shared skills'}
SKILL = 'SKILL.md'


class NotRead(ValueError):
    """A file that can't be read: its message is shown to the person."""


@dataclass(frozen=True)
class Place:
    app: str
    base: str  # the app's folder under the person's home; a * stands for one folder name
    path: str  # the file in it; for skills, their folder
    holds: str  # memory, instructions or skill


# Each app's own documentation, 2026-12-22. Its other files (configs, sessions, generated memories, daily notes) are never named.
PLACES = (
    *(Place('hermes', base, path, holds) for base in ('.hermes', '.hermes/profiles/*')
      for path, holds in (('SOUL.md', 'instructions'), ('memories/MEMORY.md', 'memory'), ('memories/USER.md', 'memory'),
                          ('skills', 'skill'))),
    *(Place('openclaw', base, path, holds) for base in ('.openclaw/workspace', '.openclaw-*/workspace')
      for path, holds in (('SOUL.md', 'instructions'), ('USER.md', 'memory'), ('MEMORY.md', 'memory'), ('skills', 'skill'))),
    Place('openclaw', '.openclaw', 'skills', 'skill'),
    Place('claude-code', '.claude', 'CLAUDE.md', 'instructions'),
    Place('claude-code', '.claude', 'skills', 'skill'),
    Place('codex', '.codex', 'AGENTS.override.md', 'instructions'),
    Place('codex', '.codex', 'AGENTS.md', 'instructions'),
    Place('codex', '.codex', 'skills', 'skill'),
    Place('shared', '.agents', 'skills', 'skill'),
)
# Claude Code keeps a memory folder for each project: its files are listed only once the person opens that project.
PROJECTS = Place('claude-code', '.claude', 'projects', 'memory')


@dataclass(frozen=True)
class File:
    id: str
    app: str
    holds: str
    name: str
    shown: str  # where it is, from the home folder
    path: Path
    size: int
    modified: float

    def row(self) -> Dict[str, Any]:
        """For the page: never the file's text."""
        return {'id': self.id, 'app': APPS[self.app], 'holds': self.holds, 'name': self.name, 'path': '~/' + self.shown,
                'size': self.size, 'modified': self.modified, 'large': self.size > FILE_MOST}


def identity(shown: str) -> str:
    return hashlib.sha256(shown.encode('utf-8', 'surrogatepass')).hexdigest()[:20]


def _folders(folder: Path) -> List[Path]:
    """The folders in one, by name; hidden ones, and what can't be listed, are left out."""
    try:
        return sorted(entry for entry in folder.iterdir() if not entry.name.startswith('.') and entry.is_dir())
    except OSError:
        return []


def _bases(home: Path, base: str) -> List[Path]:
    """The folders `base` names: a * stands for one whole folder name, or the rest of one."""
    found = [home]
    for part in base.split('/'):
        if '*' not in part:
            found = [folder / part for folder in found]
            continue
        start = part[:-1]
        following = []
        for folder in found:
            try:
                following += sorted(entry for entry in folder.iterdir() if entry.name.startswith(start)
                                    and entry.name != start and (start or not entry.name.startswith('.')) and entry.is_dir())
            except OSError:
                pass
        found = following
    return found


def _roots(home: Path) -> List[Path]:
    """Where a listed file may really be: these apps' own folders, wherever they are kept."""
    found = []
    for base in dict.fromkeys(place.base for place in PLACES):
        for folder in _bases(home, base):
            try:
                found.append(folder.resolve(strict=True))
            except (OSError, RuntimeError):
                pass
    return found


def _file(home: Path, roots: List[Path], app: str, holds: str, name: str, path: Path) -> Optional[File]:
    try:
        real = path.resolve(strict=True)
        if real.name != path.name or not real.is_file() or not any(real.is_relative_to(root) for root in roots):
            return None
        status = real.stat()
    except (OSError, RuntimeError):
        return None
    if not status.st_size:
        return None
    shown = path.relative_to(home).as_posix()
    return File(identity(shown), app, holds, name, shown, real, status.st_size, status.st_mtime)


def _skills(folder: Path) -> Iterator[Tuple[str, Path]]:
    """Each skill in a skills folder: a folder with a SKILL.md, or one a folder deeper (Hermes groups its skills)."""
    for entry in _folders(folder):
        if (entry / SKILL).is_file():
            yield entry.name, entry / SKILL
            continue
        for inner in _folders(entry):
            if (inner / SKILL).is_file():
                yield inner.name, inner / SKILL


def files(home: Path) -> List[File]:
    """The files of PLACES that are there, each once (a skill two apps link to is the first one's)."""
    home, found, seen = Path(home), [], set()
    roots = _roots(home)
    for place in PLACES:
        for base in _bases(home, place.base):
            named = _skills(base / place.path) if place.holds == 'skill' else [(Path(place.path).name, base / place.path)]
            for name, path in named:
                file = _file(home, roots, place.app, place.holds, name, path)
                if file is not None and file.path not in seen:
                    seen.add(file.path)
                    found.append(file)
                if len(found) >= FILES_MOST:
                    return found
    return found


def projects(home: Path) -> List[Dict[str, Any]]:
    """Claude Code's projects that have memories: each one's folder name, and how many files, never which."""
    found = []
    for folder in _folders(Path(home) / PROJECTS.base / PROJECTS.path):
        try:
            count = sum(1 for entry in (folder / 'memory').iterdir() if entry.suffix == '.md')
        except OSError:
            continue
        if count:
            found.append({'id': identity(folder.name), 'app': APPS[PROJECTS.app], 'holds': 'project', 'name': folder.name,
                          'files': count})
    return found


def project_files(home: Path, project: str) -> List[File]:
    """The memory files of one project the person opened."""
    home = Path(home)
    for folder in _folders(home / PROJECTS.base / PROJECTS.path):
        if identity(folder.name) != project:
            continue
        roots, found = _roots(home), []
        try:
            paths = sorted(entry for entry in (folder / 'memory').iterdir() if entry.suffix == '.md')
        except OSError:
            paths = []
        for path in paths[:FILES_MOST]:
            file = _file(home, roots, PROJECTS.app, 'memory', path.name, path)
            if file is not None:
                found.append(file)
        return found
    raise NotRead('That project is not there any more.')


def read(home: Path, file: str, project: str = '') -> Tuple[File, str, str]:
    """One listed file: (it, its text, its digest). `file` is an id the list gave, never a path."""
    listed = project_files(home, project) if project else files(home)
    found = next((entry for entry in listed if entry.id == file), None)
    if found is None:
        raise NotRead('That file is not there any more.')
    if found.size > FILE_MOST:
        raise NotRead('This file is too large to bring in.')
    try:
        with found.path.open('rb') as opened:
            data = opened.read(FILE_MOST + 1)
    except OSError:
        raise NotRead('This file could not be read.') from None
    if len(data) > FILE_MOST:
        raise NotRead('This file is too large to bring in.')
    if b'\0' in data:
        raise NotRead('This file is not text.')
    text = data.decode('utf-8-sig', 'replace').replace('\r\n', '\n').replace('\r', '\n')
    return found, text, hashlib.sha256(data).hexdigest()[:20]


# ---- cutting a text into parts ---------------------------------------------------------------------------------------
HEADING = re.compile(r'^#{1,6}\s+(.+?)\s*#*$')
ITEM = re.compile(r'^(?:[-*+]|\d{1,3}[.)])\s+(.*)$')
FENCE = re.compile(r'^\s*(```|~~~)')
MARK = re.compile(r'(?m)^[ \t]*§[ \t]*$')


def front(text: str) -> Tuple[Dict[str, str], str]:
    """A file's opening `---` fields that are plain text (name, description), and what follows them."""
    lines = text.split('\n')
    if not lines or lines[0].strip() != '---':
        return {}, text
    end = next((number for number, line in enumerate(lines[1:200], 1) if line.strip() == '---'), None)
    if end is None:
        return {}, text
    fields: Dict[str, str] = {}
    key = ''
    for line in lines[1:end]:
        match = re.match(r'^([A-Za-z_][\w-]*):\s*(.*)$', line)
        if match:
            key, value = match[1].lower(), match[2].strip()
            fields[key] = '' if re.fullmatch(r'[|>][+-]?', value) else value.strip('"\'')
        elif key and line[:1] in ' \t' and line.strip():
            fields[key] = (fields[key] + ' ' + line.strip()).strip()
    return fields, '\n'.join(lines[end + 1:])


def sections(text: str) -> List[Tuple[str, str]]:
    """(heading, text with its heading) at each heading; a # inside a code block is not one."""
    found: List[Tuple[str, List[str]]] = [('', [])]
    fenced = False
    for line in text.split('\n'):
        if FENCE.match(line):
            fenced = not fenced
        match = None if fenced else HEADING.match(line)
        if match:
            found.append((match[1], [line]))
        else:
            found[-1][1].append(line)
    cut = [(heading, '\n'.join(lines).strip()) for heading, lines in found]
    # A heading with nothing under it says nothing by itself.
    return [(heading, body) for heading, body in cut if body and not (heading and '\n' not in body)]


def pieces(text: str, most: int) -> List[str]:
    """A text in pieces of at most `most` characters, cut between paragraphs, else lines, else anywhere."""
    text = text.strip()
    if len(text) <= most:
        return [text] if text else []
    for mark in ('\n\n', '\n'):
        found: List[str] = []
        for block in text.split(mark):
            if found and len(found[-1]) + len(mark) + len(block) <= most:
                found[-1] += mark + block
            else:
                found.append(block)
        if all(len(piece) <= most for piece in found):
            return [piece.strip() for piece in found if piece.strip()]
        if mark == '\n':
            return [part.strip() for piece in found for part in (piece[at:at + most] for at in range(0, len(piece), most))
                    if part.strip()]
    return []


def items(text: str) -> List[str]:
    """Each list item (with the lines under it) and each paragraph of a text, without its headings."""
    found: List[str] = []
    open_item = fenced = False
    for line in text.split('\n'):
        if FENCE.match(line):
            fenced = not fenced
        if not fenced and (not line.strip() or HEADING.match(line)):
            open_item = False
            continue
        match = None if fenced else ITEM.match(line)
        if match:
            found.append(match[1].strip())
            open_item = True
        elif open_item:
            found[-1] += '\n' + line.rstrip()
        else:
            found.append(line.strip())
            open_item = True
    return [item.strip() for item in found if item.strip()]


def _titled(text: str) -> str:
    line = next((line for line in text.split('\n') if line.strip()), '')
    return mem.tidy(re.sub(r'^(?:#{1,6}|[-*+])\s+', '', line.strip()), mem.TITLE_MOST)


def parts(file: File, text: str) -> List[Dict[str, Any]]:
    """The file's parts in order: [{title, text, to}], `to` the place that fits it first."""
    fields, body = front(text)
    cut: List[Tuple[str, str]] = []
    if file.holds == 'skill':
        name = mem.tidy(fields.get('name') or file.name, 80)
        about = mem.tidy(fields.get('description'), 1000)
        whole = (about + '\n\n' if about else '') + body.strip()
        # As few notes as hold it, each cut at a heading where it can be.
        joined: List[Tuple[str, str]] = []
        for heading, section in sections(whole) or [('', whole)]:
            for piece in pieces(section, mem.BODY_MOST):
                if joined and len(joined[-1][1]) + 2 + len(piece) <= mem.BODY_MOST:
                    joined[-1] = (joined[-1][0], joined[-1][1] + '\n\n' + piece)
                else:
                    joined.append((heading, piece))
        for number, (heading, piece) in enumerate(joined, 1):
            title = name + (f' ({number}/{len(joined)})' if len(joined) > 1 else '')
            more = about if number == 1 else heading
            cut.append((mem.tidy(title + (': ' + more if more else ''), mem.TITLE_MOST), piece))
    elif file.holds == 'instructions':
        for heading, section in sections(body):
            cut += [(mem.tidy(heading, mem.TITLE_MOST) or _titled(piece), piece) for piece in pieces(section, mem.BODY_MOST)]
    else:
        if MARK.search(body):
            entries = [entry.strip() for entry in MARK.split(body)]
        elif fields.get('description') or fields.get('name'):
            entries = [body.strip()]  # one memory a file, as Claude Code keeps them
        else:
            entries = items(body)
        named = mem.tidy(fields.get('description') or fields.get('name'), mem.TITLE_MOST)
        for entry in entries:
            cut += [(named or _titled(piece), piece) for piece in pieces(entry, mem.BODY_MOST)]
    found = []
    for title, piece in cut[:PARTS_MOST]:
        if not title or not piece:
            continue
        held = mem.holds_secret(piece) or mem.holds_secret(title)
        short = len(mem.tidy(piece, mem.TEXT_MOST + 1)) <= mem.TEXT_MOST and not mem.secret(piece)
        to = INSTRUCTIONS if file.holds == 'instructions' else MEMORY if short and file.holds == 'memory' else NOTE
        # `unsafe`, never `secret`: the Terminal's view channel refuses any answer with a field of that name.
        found.append({'title': title, 'text': piece, 'to': to, 'short': short, 'unsafe': held})
    return found
