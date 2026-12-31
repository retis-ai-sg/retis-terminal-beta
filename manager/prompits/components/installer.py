"""Download, verify and unpack a component beside its older versions; switch, roll back and remove.

Installing never touches the running version: the package goes into `versions/<version>/` and only
`activate` switches the component's current version, keeping the previous one for `rollback`.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from typing import IO, Callable, Sequence

from prompits.components.parts_list import Artifact, Component
from prompits.components.platforms import current_platform
from prompits.components.state import Layout, State

CHUNK = 256 * 1024

Opener = Callable[[str], IO[bytes]]
Progress = Callable[[int, int], None]
# Which step an install is on, for the page that shows it: download, unpack (a downloaded package), copy (one the host app
# ships), libraries (its Python libraries, the long one) and place.
Step = Callable[[str], None]
Libraries = Callable[..., None]  # (folder) or (folder, previous=<installed version folder>)
LOCK = "requirements.lock"
INDEX = "https://pypi.org/simple"
# A package may also carry locks for one platform, which only that platform reads (an Intel Mac's: release 0.3.1, D4,
# Alvin, 2026-12-25: "A: as the app"). `requirements-<platform>.lock` holds pins that take the place of requirements.lock's
# pins of the same libraries there (cryptography 48.0.1, the last with an Intel Mac wheel). `requirements-<platform>-
# source.lock` holds libraries whose compiled modules only speed up their own Python source and have no wheel for that
# platform (zeroconf): they install from the wheel of SOURCE_WHEELS[platform], by hash, and keep their Python source
# alone. Both come from the package index as wheels only, as the Mac app installs them (scripts/build_desktop_app.py,
# MAC_OVERRIDES and MAC_PURE_PYTHON).
SOURCE_WHEELS = {"macos-x86_64": "macosx_11_0_arm64"}
COMPILED = (".so", ".pyd")


def platform_lock(platform: str) -> str:
    return f"requirements-{platform}.lock"


def source_lock(platform: str) -> str:
    return f"requirements-{platform}-source.lock"
# Windows: the manager may run without a console; its pip and interpreter checks must not open a console window.
NO_WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}


class InstallError(RuntimeError):
    """A download, checksum, unpack or switch failed; nothing was changed for the running version."""


class _HttpsOnlyRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not str(newurl).startswith("https://"):
            raise InstallError(f"refusing redirect to non-https {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def https_opener(url: str) -> IO[bytes]:
    """Open an https URL with no proxy and https-only redirects."""
    if not url.startswith("https://"):
        raise InstallError(f"refusing non-https download {url}")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _HttpsOnlyRedirects())
    return opener.open(urllib.request.Request(url, headers={"User-Agent": "prompits-component-manager"}), timeout=60)


def folder_opener(folder: Path) -> Opener:
    """For tests and offline installs: read each package by its file name from `folder` instead of over HTTPS.

    The signed parts list and every checksum are checked exactly as for a download."""
    folder = Path(folder).resolve()

    def open_package(url: str) -> IO[bytes]:
        name = url.rsplit('/', 1)[-1]
        if not name or name in ('.', '..') or '\\' in name or not (folder / name).is_file():
            raise InstallError(f'{name or url} is not in {folder}')
        return open(folder / name, 'rb')
    return open_package


def download(artifact: Artifact, destination: Path, *, opener: Opener = https_opener,
             progress: Progress | None = None) -> Path:
    """Fetch `artifact` to `destination`, stopping past its declared size; raise unless size and SHA-256 match."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".partial")
    digest = hashlib.sha256()
    received = 0
    try:
        with opener(artifact.url) as source, open(partial, "wb") as target:
            while True:
                chunk = source.read(CHUNK)
                if not chunk:
                    break
                received += len(chunk)
                if received > artifact.size:
                    raise InstallError(f"download is larger than the declared {artifact.size} bytes")
                digest.update(chunk)
                target.write(chunk)
                if progress:
                    progress(received, artifact.size)
        if received != artifact.size:
            raise InstallError(f"download has {received} bytes, expected {artifact.size}")
        if digest.hexdigest() != artifact.sha256:
            raise InstallError("download checksum does not match the parts list")
        os.replace(partial, destination)
        return destination
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def _safe_member(name: str) -> PurePosixPath:
    path = PurePosixPath(name.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or (path.parts and ":" in path.parts[0]):
        raise InstallError(f"package entry escapes its folder: {name}")
    return path


def unpack(archive: Path, archive_format: str, target: Path):
    """Unpack only plain files and folders that stay inside `target`; links and devices are refused."""
    target.mkdir(parents=True, exist_ok=True)
    if archive_format == "zip":
        with zipfile.ZipFile(archive) as bundle:
            for info in bundle.infolist():
                relative = _safe_member(info.filename)
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    raise InstallError(f"package contains a link: {info.filename}")
                destination = target.joinpath(*relative.parts)
                if info.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(info) as source, open(destination, "wb") as output:
                    shutil.copyfileobj(source, output, CHUNK)
                if os.name != "nt" and mode & 0o111:
                    destination.chmod(0o755)
    elif archive_format == "tar.gz":
        with tarfile.open(archive, "r:gz") as bundle:
            for member in bundle.getmembers():
                relative = _safe_member(member.name)
                destination = target.joinpath(*relative.parts)
                if member.isdir():
                    destination.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    source = bundle.extractfile(member)
                    assert source is not None
                    with source, open(destination, "wb") as output:
                        shutil.copyfileobj(source, output, CHUNK)
                    if os.name != "nt" and member.mode & 0o111:
                        destination.chmod(0o755)
                else:
                    raise InstallError(f"package contains a link or special file: {member.name}")
    else:
        raise InstallError(f"unsupported package format {archive_format}")


def python_tag(python: str) -> str:
    """The interpreter's bytecode tag and platform (e.g. `cpython-313 macosx-12.0-arm64`): compiled libraries match it."""
    try:
        result = subprocess.run([python, "-I", "-c", "import sys, sysconfig; print(sys.implementation.cache_tag, sysconfig.get_platform())"],
                                capture_output=True, text=True, timeout=60, **NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return ""
    return (getattr(result, "stdout", "") or "").strip() if getattr(result, "returncode", 1) == 0 else ""


def _normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _pins(text: str) -> dict[str, list[str]]:
    """Each requirement of a hashed lock's text with its continuation lines, by normalized name."""
    blocks: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)==", line)
        if match:
            current = _normalized(match.group(1))
            blocks[current] = [line]
        elif current and line.startswith((" ", "\t")):
            blocks[current].append(line)
        else:
            current = None
    return blocks


def _platform_locks(folder: Path, platform: str) -> tuple[Path | None, Path | None]:
    """This platform's own lock and source lock in a package folder, each None when the package has none."""
    own, source = folder / platform_lock(platform), folder / source_lock(platform)
    return (own if own.is_file() else None,
            source if source.is_file() and platform in SOURCE_WHEELS else None)


def libraries_digest(folder: Path, platform: str) -> str:
    """What a version's `lib/` was installed from on `platform`: its lock's SHA-256, or, where the package carries locks
    for that platform, the SHA-256 of all three."""
    lock = (Path(folder) / LOCK).read_bytes()
    own, source = _platform_locks(Path(folder), platform)
    if own is None and source is None:
        return hashlib.sha256(lock).hexdigest()
    digest = hashlib.sha256(lock)
    for path in (own, source):
        digest.update(b"\n" + (path.read_bytes() if path else b""))
    return digest.hexdigest()


def platform_requirements(folder: Path, platform: str, scratch: Path) -> tuple[Path, Path | None]:
    """(the lock pip installs on `platform`, the source lock or None): requirements.lock with this platform's own pins in
    place of its pins of the same libraries, and without the libraries the source lock installs."""
    folder = Path(folder)
    own, source = _platform_locks(folder, platform)
    if own is None and source is None:
        return folder / LOCK, None
    replaced = {*(_pins(own.read_text(encoding="utf-8")) if own else {}),
                *(_pins(source.read_text(encoding="utf-8")) if source else {})}
    blocks = [block for name, block in _pins((folder / LOCK).read_text(encoding="utf-8")).items() if name not in replaced]
    blocks += list((_pins(own.read_text(encoding="utf-8")) if own else {}).values())
    # Each requirement ends at its last hash line, so none runs on into the next.
    lines = [line for block in blocks for line in [*block[:-1], block[-1].rstrip(" \\")]]
    wanted = Path(scratch) / LOCK
    wanted.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return wanted, source


def keep_python_source(lib: Path, source: Path):
    """Remove the compiled modules of the libraries `source` pins from `lib/`, each beside the Python file it was built
    from; one with no Python source to fall back on stops the install."""
    names = set(_pins(source.read_text(encoding="utf-8")))
    for record in sorted(Path(lib).glob("*.dist-info/RECORD")):
        if _normalized(record.parent.name[:-len(".dist-info")].rsplit("-", 1)[0]) not in names:
            continue
        for row in record.read_text(encoding="utf-8").splitlines():
            entry = row.split(",", 1)[0]
            if not entry.endswith(COMPILED) or ".." in PurePosixPath(entry).parts:
                continue
            module = Path(lib).joinpath(*PurePosixPath(entry).parts)
            if not module.is_file():
                continue
            if not module.with_name(module.name.split(".")[0] + ".py").is_file():
                raise InstallError(f"{entry} has no Python source to fall back on")
            module.unlink()


def pip_libraries(python: str, *, index_url: str = INDEX, pip: Sequence[str] | None = None,
                  platform: str | None = None) -> Libraries:
    """Install a package's `requirements.lock` (every pin hashed, no other packages) into its own `lib/` folder.

    The libraries come from the package index as wheels only (nothing is built here, so no compiler and no unhashed
    build tools), checked against the lock's hashes; the lock itself came inside the package, whose checksum the
    signed parts list fixed, or inside the host app. Each component keeps its own `lib/`.

    `pip` is how to run pip (default `<python> -m pip`); a host app may keep pip outside its Python's import path.
    `platform` is the platform `python` runs on (default this process's, since the manager runs every component on its
    own interpreter); a package's locks for that platform are read there alone (platform_lock, source_lock).
    On an update, `previous` is the installed version's folder: when its locks are the same and its `lib/` was
    installed for the same interpreter, that `lib/` is copied instead of downloaded again.
    """
    command = list(pip) if pip else [python, "-m", "pip"]
    where = platform or current_platform()

    def run_pip(*arguments: str):
        result = subprocess.run([*command, "--isolated", "install", "--no-input", "--disable-pip-version-check",
                                 "--require-hashes", "--no-deps", "--only-binary=:all:", "--index-url", index_url,
                                 *arguments], capture_output=True, text=True, **NO_WINDOW)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip().splitlines()[-1:] or ["pip failed"]
            raise InstallError("could not install the package's libraries: " + detail[0][:300])

    def install(folder: Path, previous: Path | None = None):
        lock = folder / LOCK
        if not lock.is_file():
            return
        if previous is not None and _same_libraries(folder, previous, python_tag(python), where):
            shutil.copytree(previous / "lib", folder / "lib", symlinks=True)
            return
        with tempfile.TemporaryDirectory() as scratch:
            wanted, source = platform_requirements(folder, where, Path(scratch))
            run_pip("--target", str(folder / "lib"), "-r", str(wanted))
            if source is not None:
                version = python_tag(python).split(" ", 1)[0].rpartition("-")[2]
                if not version.isdigit() or len(version) < 2:
                    raise InstallError(f"{python} did not say its interpreter tag")
                run_pip("--upgrade", "--platform", SOURCE_WHEELS[where], "--python-version", f"{version[0]}.{version[1:]}",
                        "--implementation", "cp", "--abi", f"cp{version}", "--target", str(folder / "lib"), "-r", str(source))
                keep_python_source(folder / "lib", source)
        tag = python_tag(python)
        if tag and (folder / "lib").is_dir():
            (folder / "lib" / MARKER).write_text(tag + "\n" + libraries_digest(folder, where) + "\n", encoding="utf-8", newline="\n")
    return install


MARKER = ".installed-for"


def _same_libraries(folder: Path, previous: Path, tag: str, platform: str) -> bool:
    if not tag:
        return False
    marker = previous / "lib" / MARKER
    if not marker.is_file() or not (previous / LOCK).is_file():
        return False
    digest = libraries_digest(folder, platform)
    if libraries_digest(previous, platform) != digest:
        return False
    return marker.read_text(encoding="utf-8").splitlines()[:2] == [tag, digest]


def library_tag(lib: Path) -> str:
    """The interpreter a `lib/` was installed for, from its marker ('' when it has none)."""
    marker = Path(lib) / MARKER
    try:
        return marker.read_text(encoding="utf-8").splitlines()[0].strip() if marker.is_file() else ""
    except (OSError, IndexError):
        return ""


def _aside(tag: str) -> str:
    return "lib." + "".join(c if c.isalnum() or c in "._-" else "-" for c in (tag or "unknown"))


def rebuild_libraries(root, python: str, *, libraries: Libraries | None = None, tag: str | None = None,
                      pip: Sequence[str] | None = None) -> dict[str, str]:
    """Give each installed component's current version libraries for `python`, the interpreter that runs the manager
    and so every component. A component's `lib/` holds compiled packages for the interpreter that installed it, so a
    host that moves the manager to another Python (a kit or a developer's manager moving from 3.12 to 3.13) runs this
    first, while the manager is down.

    A `lib/` built for another interpreter moves aside to `lib.<its tag>`; one already aside for this interpreter comes
    back, so moving back costs nothing; otherwise the version's `requirements.lock` installs again, by hash and from
    wheels only (`pip_libraries`). A failed install puts the old `lib/` back and is reported, never raised. Bundled
    components (kept in the host app) and versions without a lock are left alone. Returns {component: "installed",
    "restored" or "failed: <why>"} for the components it changed or tried to."""
    root = Path(root)
    if not (root / "state.json").is_file():
        return {}
    tag = python_tag(python) if tag is None else tag
    if not tag:
        raise InstallError(f"{python} did not say its interpreter tag")
    install = libraries or pip_libraries(python, pip=pip)
    layout, done = Layout(root), {}
    for component_id, record in sorted((State(root).read().get("components") or {}).items()):
        if not isinstance(record, dict) or not record.get("current") or record.get("location"):
            continue
        folder = layout.version_dir(component_id, record["current"])
        lib = folder / "lib"
        if not (folder / LOCK).is_file() or (lib.is_dir() and library_tag(lib) == tag):
            continue
        previous = folder / _aside(library_tag(lib)) if lib.is_dir() else None
        if previous is not None:
            shutil.rmtree(previous, ignore_errors=True)
            lib.rename(previous)
        back = folder / _aside(tag)
        if back.is_dir() and library_tag(back) == tag:
            back.rename(lib)
            done[component_id] = "restored"
            continue
        try:
            install(folder)
        except Exception as error:  # one component's failure must not stop the others or the manager
            shutil.rmtree(lib, ignore_errors=True)
            if previous is not None:
                previous.rename(lib)
            done[component_id] = f"failed: {error}"[:300]
            continue
        done[component_id] = "installed"
    return done


def copy_included(source: Path, target: Path):
    """Copy a component the host app ships: plain files and folders only, without bytecode or an old `lib/`."""
    if not source.is_dir():
        raise InstallError(f"{source} is not a folder")
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if relative.parts[0] == "lib" or "__pycache__" in relative.parts or path.suffix == ".pyc":
            continue
        if path.is_symlink():
            raise InstallError(f"included component contains a link: {relative}")
        destination = target / relative
        if path.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        elif path.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
    target.mkdir(parents=True, exist_ok=True)


class Installer:
    def __init__(self, state: State, layout: Layout, *, opener: Opener = https_opener, libraries: Libraries | None = None):
        self.state = state
        self.layout = layout
        self.opener = opener
        self.libraries = libraries

    def install(self, component: Component, platform: str, *, progress: Progress | None = None,
                folder: Path | None = None, step: Step | None = None) -> Path:
        """Put `component.version` beside the installed versions. The current version is not changed.

        `folder` is a component the host app ships: its files are copied instead of downloaded (its libraries still
        install as for a download). `step` hears each step as it begins."""
        step = step or (lambda name: None)
        artifact = None if folder is not None else component.artifact_for(platform)
        if folder is None and artifact is None:
            raise InstallError(f"{component.id} {component.version} has no package for {platform}")
        target = self.layout.version_dir(component.id, component.version)
        if target.exists():
            self._remember(component)
            return target
        archive = None
        if folder is None:
            suffix = ".zip" if artifact.format == "zip" else ".tar.gz"
            archive = self.layout.downloads / f"{component.id}-{component.version}{suffix}"
            step("download")
            download(artifact, archive, opener=self.opener, progress=progress)
        staging = target.with_name(target.name + ".unpacking")
        shutil.rmtree(staging, ignore_errors=True)
        try:
            if archive is not None:
                step("unpack")
                unpack(archive, artifact.format, staging)
            else:
                step("copy")
                copy_included(Path(folder), staging)
            if self.libraries:
                step("libraries")
                previous = self._current_folder(component.id)
                if previous is not None:
                    self.libraries(staging, previous=previous)
                else:
                    self.libraries(staging)
            step("place")
            os.replace(staging, target)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        finally:
            if archive is not None:
                archive.unlink(missing_ok=True)
        self.layout.data_dir(component.id).mkdir(parents=True, exist_ok=True)
        self._remember(component)
        self.state.record_event("installed", component.id, version=component.version)
        return target

    def _current_folder(self, component_id: str) -> Path | None:
        """The installed current version's folder (not a bundled component's own folder), if any."""
        record = self.state.read()["components"].get(component_id) or {}
        current = record.get("current")
        if not current or record.get("location"):
            return None
        folder = self.layout.version_dir(component_id, current)
        return folder if folder.is_dir() else None

    def _remember(self, component: Component):
        with self.state.edit() as data:
            record = data["components"].setdefault(component.id, {"current": None, "previous": None, "desired": "stopped", "entries": {}})
            record.setdefault("entries", {})[component.version] = dict(component.raw)

    def installed_versions(self, component_id: str) -> list[str]:
        folder = self.layout.versions_dir(component_id)
        if not folder.exists():
            return []
        return sorted(item.name for item in folder.iterdir() if item.is_dir() and not item.name.endswith(".unpacking"))

    def activate(self, component_id: str, version: str):
        if version not in self.installed_versions(component_id):
            raise InstallError(f"{component_id} {version} is not installed")
        with self.state.edit() as data:
            record = data["components"].get(component_id)
            if record is None:
                raise InstallError(f"{component_id} is not installed")
            if record.get("current") != version:
                record["previous"] = record.get("current")
                record["current"] = version
        self.state.record_event("activated", component_id, version=version)

    def rollback(self, component_id: str) -> str:
        record = self.state.read()["components"].get(component_id) or {}
        previous = record.get("previous")
        if not previous or previous not in self.installed_versions(component_id):
            raise InstallError(f"{component_id} has no earlier version to go back to")
        self.activate(component_id, previous)
        self.state.record_event("rolled_back", component_id, version=previous)
        return previous

    def prune(self, component_id: str) -> list[str]:
        """Remove versions other than the current and previous ones."""
        record = self.state.read()["components"].get(component_id) or {}
        keep = {record.get("current"), record.get("previous")}
        removed = []
        for version in self.installed_versions(component_id):
            if version not in keep:
                shutil.rmtree(self.layout.version_dir(component_id, version), ignore_errors=True)
                removed.append(version)
        if removed:
            with self.state.edit() as data:
                entries = (data["components"].get(component_id) or {}).get("entries") or {}
                for version in removed:
                    entries.pop(version, None)
        return removed

    def remove(self, component_id: str, *, keep_data: bool = True):
        """Remove every version; the component's data folder stays unless `keep_data` is False."""
        shutil.rmtree(self.layout.versions_dir(component_id), ignore_errors=True)
        if not keep_data:
            shutil.rmtree(self.layout.component_dir(component_id), ignore_errors=True)
        with self.state.edit() as data:
            data["components"].pop(component_id, None)
        self.state.record_event("removed", component_id, kept_data=keep_data)
