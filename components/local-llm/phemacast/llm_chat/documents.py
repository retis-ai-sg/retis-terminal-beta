"""Local Chat's documents (Alvin, 2026-12-09, phase 3): the text of a PDF, Word or text file, its passages, their
embeddings from a local embedding model, and where they are kept.

- Text: .txt, .md and .csv as they are (UTF-8, UTF-16 with its mark, else Big5); .pdf page by page with pypdf; .docx
  from its own XML (Python's zipfile and ElementTree), paragraphs and table rows in order.
- Passages: the text cut at paragraphs and sentences into pieces of at most PASSAGE_BYTES, each knowing its page, the
  last short piece of one carried into the next so a sentence on the cut is read with both.
- Embeddings: the model named in Local LLM's settings (`embedding_model`, chosen by the administrator in Retis MAS
  Manager; nothing is downloaded here), asked on whichever model server on this computer lists it
  (`POST <server>/embeddings`, OpenAI-compatible).
- Kept in Local AssetStorage on this computer (`AssetLink`), found by Bonjour like every local resource, so its audit
  trail and its quota apply: one vector set per document or library collection, each passage a vector whose metadata
  carries its text, its document and its page. Local Chat keeps only the asset's id.
- The office library (`Library`): the folder named in Local LLM's settings (`library_folder`), each folder in it a
  collection (the files at its top are the first), read again when the administrator asks and every LIBRARY_SECONDS.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import os
import re
import threading
import time
import unicodedata
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple
from xml.etree import ElementTree

import httpx

LOG = logging.getLogger(__name__)
KINDS = {'.txt': 'text', '.md': 'text', '.markdown': 'text', '.csv': 'text', '.pdf': 'pdf', '.docx': 'word'}
MOST_BYTES = 10 * 1024 * 1024  # a file picked in Local Chat
LIBRARY_BYTES = 50 * 1024 * 1024  # a file in the office library folder
MOST_TEXT = 2_000_000  # characters of one document's text that are kept
WORD_XML_BYTES = 40 * 1024 * 1024
PASSAGE_BYTES = 1500  # UTF-8 bytes of one passage: its text and its details fit a vector's 4 KB of metadata
CARRY_BYTES = 300
EMBED_BATCH = 16
EMBED_SECONDS = 120.0
CALL_BYTES = 700_000  # the most one call to Local AssetStorage sends (a local resource takes 1 MB)
LIBRARY_SECONDS = 600
LIBRARY_FILES = 2000
LIBRARY_DEPTH = 4
TAG = 'local-chat'
WORD = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
SENTENCE = re.compile(r'(?<=[。！？!?；;])|(?<=[.!?])\s+')


class DocumentError(Exception):
    """A document Local Chat can't read, or a place it can't keep passages; the message is shown to the person."""


# ---- text ------------------------------------------------------------------------------------------------------------
def kind_of(name: str) -> str:
    return KINDS.get(Path(str(name)).suffix.lower(), '')


def plain_text(data: bytes) -> str:
    """A text file's text: UTF-8 (with or without its mark), UTF-16 with its mark, else Big5 (cp950)."""
    if data.startswith(b'\xef\xbb\xbf'):
        return data[3:].decode('utf-8', 'replace')
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16', 'replace')
    for encoding in ('utf-8', 'cp950'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode('utf-8', 'replace')


# A PDF's fonts often map CJK characters to their Kangxi radicals (⾦ U+2FA6 for 金): they look the same but are other
# characters, so a search or a model reads other words. Each is read as the character it stands for (O8, Local Chat walk
# round 7); nothing else in the text changes.
RADICALS = {code: unicodedata.normalize('NFKC', chr(code)) for code in range(0x2E80, 0x2FE0)  # supplement and Kangxi
            if unicodedata.normalize('NFKC', chr(code)) != chr(code)}


def pdf_pages(data: bytes) -> List[Tuple[int, str]]:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError:
        raise DocumentError('Local LLM cannot read PDF files: its PDF library is missing. Install Local LLM again in '
                            'Retis MAS Manager.') from None
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(''):
            raise DocumentError('This PDF is protected with a password. Save a copy without one.')
        pages = [(number, (page.extract_text() or '').translate(RADICALS).strip())
                 for number, page in enumerate(reader.pages, 1)]
    except DocumentError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as error:
        raise DocumentError('This PDF could not be read.') from error
    pages = [(number, text) for number, text in pages if text]
    if not pages:
        raise DocumentError('This PDF has no text to read; it may be scanned pictures.')
    return pages


def word_text(data: bytes) -> str:
    """A .docx file's text, read from its own XML: paragraphs (headings marked with #) and table rows, in order."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo('word/document.xml')
            if info.file_size > WORD_XML_BYTES:
                raise DocumentError('This Word document is too large to read.')
            root = ElementTree.fromstring(archive.read(info))
    except DocumentError:
        raise
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, OSError) as error:
        raise DocumentError('This Word document could not be read. Save it as .docx and try again.') from error
    body = root.find(WORD + 'body')
    lines: List[str] = []

    def paragraph(node) -> str:
        parts = []
        for piece in node.iter():
            if piece.tag == WORD + 't' and piece.text:
                parts.append(piece.text)
            elif piece.tag == WORD + 'tab':
                parts.append('\t')
            elif piece.tag in (WORD + 'br', WORD + 'cr'):
                parts.append('\n')
        text = ''.join(parts).strip()
        style = node.find(f'{WORD}pPr/{WORD}pStyle')
        level = re.search(r'(\d)', style.get(WORD + 'val', '')) if style is not None and 'eading' in style.get(WORD + 'val', '') else None
        return ('#' * int(level.group(1)) + ' ' + text) if text and level else text

    for child in list(body) if body is not None else []:
        if child.tag == WORD + 'p':
            text = paragraph(child)
            if text:
                lines.append(text)
        elif child.tag == WORD + 'tbl':
            for row in child.iter(WORD + 'tr'):
                cells = [' '.join(filter(None, (paragraph(p) for p in cell.iter(WORD + 'p'))))
                         for cell in row.iter(WORD + 'tc')]
                if any(cells):
                    lines.append(' | '.join(cells))
    text = '\n\n'.join(lines).strip()
    if not text:
        raise DocumentError('This Word document has no text to read.')
    return text


def read_document(name: str, data: bytes) -> List[Tuple[int, str]]:
    """A document's text as (page, text) pieces: a PDF's pages from 1, one piece on page 0 for the others."""
    kind = kind_of(name)
    if not kind:
        raise DocumentError('Choose a PDF, Word (.docx), text, Markdown or CSV file.')
    if kind == 'pdf':
        pages = pdf_pages(data)
    elif kind == 'word':
        pages = [(0, word_text(data))]
    else:
        text = plain_text(data).replace('\r\n', '\n').replace('\x00', '').strip()
        if not text:
            raise DocumentError('This file has no text.')
        pages = [(0, text)]
    kept, total = [], 0
    for page, text in pages:
        text = text[:MOST_TEXT - total]
        if text:
            kept.append((page, text))
            total += len(text)
        if total >= MOST_TEXT:
            break
    return kept


def whole_text(pages: Sequence[Tuple[int, str]]) -> str:
    return '\n\n'.join((f'[p. {page}]\n' if page else '') + text for page, text in pages)


# ---- passages --------------------------------------------------------------------------------------------------------
def _size(text: str) -> int:
    return len(text.encode('utf-8'))


def _pieces(text: str) -> List[str]:
    """Paragraphs, then sentences, then characters, each at most PASSAGE_BYTES."""
    out = []
    for paragraph in re.split(r'\n\s*\n', text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if _size(paragraph) <= PASSAGE_BYTES:
            out.append(paragraph)
            continue
        for sentence in SENTENCE.split(paragraph):
            sentence = (sentence or '').strip()
            while sentence:
                if _size(sentence) <= PASSAGE_BYTES:
                    out.append(sentence)
                    break
                cut = len(sentence.encode('utf-8')[:PASSAGE_BYTES].decode('utf-8', 'ignore'))
                out.append(sentence[:cut])
                sentence = sentence[cut:].strip()
    return out


def passages(pages: Sequence[Tuple[int, str]]) -> List[Dict[str, Any]]:
    """[{page, text}]: each page's text packed into passages of at most PASSAGE_BYTES, in order."""
    found: List[Dict[str, Any]] = []
    for page, text in pages:
        current: List[str] = []
        for piece in _pieces(text):
            joined = '\n\n'.join([*current, piece])
            if current and _size(joined) > PASSAGE_BYTES:
                found.append({'page': page, 'text': '\n\n'.join(current)})
                carry = current[-1] if _size(current[-1]) <= CARRY_BYTES and _size(current[-1] + piece) <= PASSAGE_BYTES else ''
                current = [carry, piece] if carry else [piece]
            else:
                current.append(piece)
        if current:
            found.append({'page': page, 'text': '\n\n'.join(current)})
    return found


# ---- embeddings ------------------------------------------------------------------------------------------------------
class Embedder:
    """The embedding model the administrator chose, on the model server on this computer that lists it."""

    def __init__(self, local_models, model: str, client: Optional[httpx.Client] = None):
        self.local_models, self.model = local_models, str(model or '').strip()
        # tls: third-party (model servers), the same client as local_models.py
        self.client = client or getattr(local_models, 'client', None) or httpx.Client(trust_env=False, follow_redirects=False)

    def server(self) -> Dict[str, Any]:
        if not self.model:
            raise DocumentError('No embedding model is chosen: the administrator chooses one in Local LLM\'s settings '
                                'in Retis MAS Manager.')
        for refresh in (False, True):
            for server in self.local_models.servers(refresh=refresh):
                names = [*server.get('embeddings', []), *server.get('models', [])]
                if self.model in names or self.model + ':latest' in names or self.model.removesuffix(':latest') in names:
                    return server
        raise DocumentError(f'The embedding model {self.model} is not on a model server on this computer now. Load it '
                            'in its server, or choose another in Local LLM\'s settings.')

    def embed(self, texts: Sequence[str]) -> List[List[float]]:
        server = self.server()
        vectors: List[List[float]] = []
        for start in range(0, len(texts), EMBED_BATCH):
            batch = list(texts[start:start + EMBED_BATCH])
            try:
                response = self.client.post(server['url'].rstrip('/') + '/embeddings',
                                            json={'model': self.model, 'input': batch}, timeout=EMBED_SECONDS)
                data = response.json() if response.status_code < 400 else None
            except (httpx.HTTPError, ValueError) as error:
                raise DocumentError(f"{server['name']} did not answer the embedding model.") from error
            rows = data.get('data') if isinstance(data, dict) else None
            if not isinstance(rows, list) or len(rows) != len(batch):
                raise DocumentError(f"{server['name']} gave no embeddings for {self.model}.")
            rows = sorted(rows, key=lambda row: row.get('index', 0) if isinstance(row, dict) else 0)
            for row in rows:
                vector = row.get('embedding') if isinstance(row, dict) else None
                if not isinstance(vector, list) or not vector or not all(isinstance(v, (int, float)) for v in vector):
                    raise DocumentError(f"{server['name']} gave no embeddings for {self.model}.")
                vectors.append([float(v) for v in vector])
        if vectors and len({len(v) for v in vectors}) != 1:
            raise DocumentError(f'{self.model} gave embeddings of different lengths.')
        return vectors


# ---- Local AssetStorage ----------------------------------------------------------------------------------------------
NEEDED = {'asset_put', 'asset_delete', 'asset_vectors_put', 'asset_vectors_search'}
MISSING = 'Local AssetStorage is not running on this computer. Install or start it in Retis MAS Manager.'


class AssetLink:
    """Local AssetStorage on this computer, found by Bonjour (phemacast.network.client.LocalClients) and called from
    Local Chat's threads through the loop Local LLM serves on. Nothing assumes it runs: each call looks for it."""

    def __init__(self, clients, loop: asyncio.AbstractEventLoop):
        self.clients, self.loop = clients, loop

    async def _find(self) -> str:
        for described in await self.clients.all_described():
            if NEEDED <= set(described.get('operations') or ()) and not described.get('paired') and not described.get('relay'):
                return described['id']
        raise DocumentError(MISSING)

    async def _call(self, operation: str, parameters: Mapping[str, Any]) -> Dict[str, Any]:
        from fastapi import HTTPException
        resource = await self._find()
        for attempt in range(5):
            try:
                return await self.clients.call(resource, operation, dict(parameters))
            except HTTPException as error:
                if error.status_code == 429 and attempt < 4:
                    await asyncio.sleep(0.2 * (attempt + 1))
                    continue
                if error.status_code == 503:
                    raise DocumentError(MISSING) from None
                raise DocumentError('Local AssetStorage: ' + str(error.detail)[:200]) from None
        raise DocumentError(MISSING)

    def call(self, operation: str, parameters: Mapping[str, Any], seconds: float = 120.0) -> Dict[str, Any]:
        return asyncio.run_coroutine_threadsafe(self._call(operation, parameters), self.loop).result(seconds)

    def found(self, seconds: float = 5.0) -> bool:
        """Whether Local AssetStorage answers on this computer now (from a thread, as call())."""
        try:
            asyncio.run_coroutine_threadsafe(self._find(), self.loop).result(seconds)
            return True
        except Exception:  # noqa: BLE001  not running, or not answering in time
            return False


class Passages:
    """Passages and their vectors in one vector set in Local AssetStorage (`link`: AssetLink or a stand-in)."""

    def __init__(self, link):
        self.link = link

    def create(self, name: str, dimensions: int, description: str = '') -> str:
        made = self.link.call('asset_put', {'asset_type': 'vectors', 'name': name[:200], 'dimensions': dimensions,
                                            'metric': 'cosine', 'description': description[:1000], 'tags': [TAG]})
        # Local AssetStorage names an asset `asset_id` (prompits.core.asset_store.public_view) (F26, walk round 7).
        return made['asset']['asset_id']

    def put(self, asset: str, items: List[Dict[str, Any]]):
        """Write items ({id, vector, metadata}) in calls that stay under CALL_BYTES."""
        batch: List[Dict[str, Any]] = []
        size = 0
        for item in items:
            length = len(json.dumps(item, separators=(',', ':'), ensure_ascii=False).encode('utf-8'))
            if batch and (size + length > CALL_BYTES or len(batch) >= 400):
                self.link.call('asset_vectors_put', {'asset_id': asset, 'items': batch})
                batch, size = [], 0
            batch.append(item)
            size += length
        if batch:
            self.link.call('asset_vectors_put', {'asset_id': asset, 'items': batch})

    def remove(self, asset: str, ids: List[str]):
        for start in range(0, len(ids), 400):
            self.link.call('asset_vectors_put', {'asset_id': asset, 'delete': ids[start:start + 400]})

    def search(self, asset: str, vector: List[float], limit: int) -> List[Dict[str, Any]]:
        found = self.link.call('asset_vectors_search', {'asset_id': asset, 'vector': vector, 'limit': max(1, min(100, limit))})
        return [item for item in found.get('items') or [] if isinstance(item, dict)]

    def drop(self, asset: str):
        try:
            self.link.call('asset_delete', {'asset_id': asset})
        except DocumentError as error:
            if 'No such' not in str(error) and 'not found' not in str(error).lower():
                raise


def items_for(key: str, name: str, found: List[Dict[str, Any]], vectors: List[List[float]]) -> List[Dict[str, Any]]:
    """Vector items for one document's passages: id `<key>:<n>`, the passage's text, document and page as metadata."""
    short = name[:120]
    return [{'id': f'{key}:{n}', 'vector': vector,
             'metadata': {'doc': key, 'name': short, 'page': passage['page'], 'n': n, 'text': passage['text']}}
            for n, (passage, vector) in enumerate(zip(found, vectors))]


def file_key(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:20]


# ---- the office library ----------------------------------------------------------------------------------------------
def library_files(folder: Path) -> Dict[str, List[Path]]:
    """{collection: files}: the files at the folder's top are its first collection (named after the folder), each folder
    inside it another; files deeper down belong to the folder they are under. Hidden files are left out."""
    collections: Dict[str, List[Path]] = {}
    count = 0
    top = folder.name or 'Library'
    for path in sorted(folder.rglob('*')):
        relative = path.relative_to(folder)
        if any(part.startswith('.') or part.startswith('~$') for part in relative.parts):
            continue
        if not path.is_file() or not kind_of(path.name) or len(relative.parts) > LIBRARY_DEPTH + 1:
            continue
        collection = relative.parts[0] if len(relative.parts) > 1 else top
        collections.setdefault(collection, []).append(path)
        count += 1
        if count >= LIBRARY_FILES:
            break
    return collections


class Library:
    """The office library: the folder named in the settings, read into Local AssetStorage, one vector set for each
    collection. `store` is Local Chat's ChatStore (it keeps what was read); `settings()` the current settings;
    `embedder()` an Embedder; `passages()` a Passages, or None while Local AssetStorage can't be reached."""

    def __init__(self, store, settings: Callable[[], Mapping[str, Any]], embedder: Callable[[], Embedder],
                 passages: Callable[[], Optional[Passages]], clock=time.time):
        self.store, self.settings, self.embedder, self.passages, self.clock = store, settings, embedder, passages, clock
        self.lock = threading.Lock()
        self.reading = False
        self.progress = ''
        self.note = ''
        self.read_at = 0.0
        self.wake = threading.Event()
        self.stopped = threading.Event()
        self.thread: Optional[threading.Thread] = None

    def folder(self) -> Optional[Path]:
        chosen = str(self.settings().get('library_folder') or '').strip()
        return Path(os.path.expanduser(chosen)) if chosen else None

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self._loop, name='local-chat-library', daemon=True)
            self.thread.start()

    def stop(self):
        self.stopped.set()
        self.wake.set()

    def ask(self):
        """Read the folder again now (the administrator's button)."""
        self.start()
        self.wake.set()

    def _loop(self):
        while not self.stopped.is_set():
            try:
                self.read()
            except Exception:  # never stops the loop; said on the admin page
                LOG.exception('The office library could not be read.')
                self.note = 'The library could not be read. Try again.'
            self.wake.wait(LIBRARY_SECONDS)
            self.wake.clear()

    def collections(self) -> List[Dict[str, Any]]:
        rows = self.store.rows('SELECT collection, COUNT(*) AS files, SUM(state="ready") AS ready, SUM(passages) AS passages, '
                               'MAX(at) AS at FROM library GROUP BY collection ORDER BY collection')
        sets = {row['collection']: row for row in self.store.rows('SELECT collection, asset FROM library_sets')}
        return [{'collection': row['collection'], 'files': row['files'], 'ready': row['ready'] or 0,
                 'passages': row['passages'] or 0, 'at': row['at'],
                 'asked': bool(sets.get(row['collection'], {}).get('asset'))} for row in rows]

    def files(self, collection: str) -> List[Dict[str, Any]]:
        return self.store.rows('SELECT path, size, mtime, chars, passages, state, note, at FROM library WHERE collection=? '
                               'ORDER BY path', (collection,))

    def asset_of(self, collection: str) -> str:
        found = self.store.rows('SELECT asset FROM library_sets WHERE collection=?', (collection,))
        return found[0]['asset'] if found and found[0]['asset'] else ''

    def read(self):
        """Read the folder: new and changed files are read and their passages kept; removed ones are taken out."""
        with self.lock:
            if self.reading:
                return
            self.reading = True
        try:
            self.note, self.progress = '', ''
            folder = self.folder()
            if folder is None:
                self.note = 'No library folder is chosen: the administrator chooses one in Local LLM\'s settings in Retis MAS Manager.'
                return
            if not folder.is_dir():
                self.note = 'The library folder is not available. Connect its drive, or choose another in Retis MAS Manager.'
                return
            found = library_files(folder)
            kept = {row['path']: row for row in self.store.rows('SELECT * FROM library')}
            seen = set()
            store = self.passages()
            embedder = self.embedder()
            total = sum(len(paths) for paths in found.values())
            done = 0
            for collection, paths in found.items():
                for path in paths:
                    if self.stopped.is_set():
                        return
                    done += 1
                    self.progress = f'{done}/{total}'
                    relative = str(path.relative_to(folder))
                    seen.add(relative)
                    try:
                        stat = path.stat()
                    except OSError:
                        continue
                    before = kept.get(relative)
                    if (before and before['state'] == 'ready' and before['size'] == stat.st_size
                            and abs(before['mtime'] - stat.st_mtime) < 1 and before['collection'] == collection
                            and self.asset_of(collection)):
                        continue
                    self._read_file(collection, relative, path, stat, before, store, embedder)
            for relative, before in kept.items():
                if relative not in seen:
                    self._forget(before, store)
            self.read_at = self.clock()
        finally:
            self.progress = ''
            with self.lock:
                self.reading = False

    def _set(self, collection: str, relative: str, stat, *, chars=0, passages=0, state='ready', note=''):
        self.store.change(('INSERT INTO library(path, collection, size, mtime, chars, passages, state, note, at) '
                           'VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET collection=excluded.collection, '
                           'size=excluded.size, mtime=excluded.mtime, chars=excluded.chars, passages=excluded.passages, '
                           'state=excluded.state, note=excluded.note, at=excluded.at',
                           (relative, collection, stat.st_size, stat.st_mtime, chars, passages, state, note[:300], self.clock())))

    def _read_file(self, collection, relative, path, stat, before, store, embedder):
        if stat.st_size > LIBRARY_BYTES:
            return self._set(collection, relative, stat, state='error', note='Larger than 50 MB; it is left out.')
        try:
            pages = read_document(path.name, path.read_bytes())
        except (DocumentError, OSError) as error:
            return self._set(collection, relative, stat, state='error', note=str(error) if isinstance(error, DocumentError) else 'It could not be opened.')
        chars = sum(len(text) for _, text in pages)
        if store is None:
            return self._set(collection, relative, stat, chars=chars, state='waiting', note=MISSING)
        found = passages(pages)
        try:
            vectors = embedder.embed([p['text'] for p in found])
            asset = self._asset(collection, len(vectors[0]) if vectors else 0, embedder.model, store)
            key = file_key(relative)
            if before and before['passages'] and before['collection'] == collection:
                store.remove(asset, [f'{key}:{n}' for n in range(before['passages'])])
            elif before and before['passages']:
                self._forget(before, store, keep_row=True)
            store.put(asset, items_for(key, relative, found, vectors))
        except DocumentError as error:
            return self._set(collection, relative, stat, chars=chars, state='waiting', note=str(error))
        self._set(collection, relative, stat, chars=chars, passages=len(found))

    def _asset(self, collection: str, dimensions: int, model: str, store: Passages) -> str:
        """The collection's vector set, made when it has none or its embedding model changed (its files are read again)."""
        found = self.store.rows('SELECT asset, model, dimensions FROM library_sets WHERE collection=?', (collection,))
        if found and found[0]['asset'] and found[0]['model'] == model and found[0]['dimensions'] == dimensions:
            return found[0]['asset']
        if found and found[0]['asset']:
            store.drop(found[0]['asset'])
            self.store.change(("UPDATE library SET passages=0, state='waiting' WHERE collection=?", (collection,)))
        asset = store.create(f'Local Chat library · {collection}', dimensions,
                             'Passages of the office library\'s files, for Local Chat.')
        self.store.change(('INSERT INTO library_sets(collection, asset, model, dimensions) VALUES(?,?,?,?) '
                           'ON CONFLICT(collection) DO UPDATE SET asset=excluded.asset, model=excluded.model, '
                           'dimensions=excluded.dimensions', (collection, asset, model, dimensions)))
        return asset

    def _forget(self, before: Mapping[str, Any], store: Optional[Passages], keep_row: bool = False):
        asset = self.asset_of(before['collection'])
        if store is not None and asset and before['passages']:
            try:
                store.remove(asset, [f"{file_key(before['path'])}:{n}" for n in range(before['passages'])])
            except DocumentError:
                return
        if not keep_row:
            self.store.change(('DELETE FROM library WHERE path=?', (before['path'],)))

    def search(self, collections: Iterable[str], vector: List[float], limit: int, store: Passages) -> List[Dict[str, Any]]:
        hits = []
        for collection in collections:
            asset = self.asset_of(collection)
            if asset:
                for hit in store.search(asset, vector, limit):
                    hits.append({**hit, 'collection': collection})
        return sorted(hits, key=lambda hit: -float(hit.get('score', 0) or 0))[:limit]

    def status(self) -> Dict[str, Any]:
        folder = self.folder()
        return {'folder': str(folder) if folder else '', 'reading': self.reading, 'progress': self.progress,
                'note': self.note, 'read_at': self.read_at, 'embedding_model': str(self.settings().get('embedding_model') or '')}
