"""Resource-bounded validation for schemas supplied by content publishers.

Values are validated in a disposable worker process (schema_worker.py) that is
killed when it uses more CPU time than its budget. The budget counts CPU time,
not wall-clock time: a hostile schema or value has to make the worker compute to
do harm, while a worker that only waits for a CPU on a busy machine uses none, so
a slow machine cannot fail a valid schema (a built-in Phema at startup, say).
Wall-clock time is only a backstop for a worker that stops making progress.
"""
import asyncio
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import hashlib
import threading
import time
from collections import OrderedDict
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError, SchemaError

MAX_SCHEMA_BYTES = 256_000
MAX_VALUE_BYTES = 4_000_000
CPU_SECONDS = 2  # CPU time one worker may spend reading and validating its input
# Where this process measures the worker's whole CPU time (no `resource` module: Windows), interpreter start and
# imports are counted too; they get this much more, which keeps the total at the old 3 s wall-clock limit.
STARTUP_CPU_SECONDS = 1
WALL_BACKSTOP_SECONDS = 120  # a worker this late has stalled rather than computed; it is killed
POLL_SECONDS = 0.1
WORKER = Path(__file__).with_name('schema_worker.py')
BOUND_FAILED = 3  # the worker's exit status when it cannot install its CPU limit
LIMIT_SIGNALS = {getattr(signal, name) for name in ('SIGXCPU', 'SIGKILL') if hasattr(signal, name)}
try:
    import resource  # noqa: F401  (the worker sets a kernel CPU limit on itself where this exists)
    KERNEL_CPU_LIMIT = True
except ImportError:
    KERNEL_CPU_LIMIT = False
_successes = OrderedDict()
_cache_lock = threading.Lock()
_workers = threading.BoundedSemaphore(4)


def check_schema(schema):
    if not isinstance(schema, dict):
        raise ValueError('Expected a schema object.')
    if len(json.dumps(schema, allow_nan=False).encode()) > MAX_SCHEMA_BYTES:
        raise ValueError('Schema exceeds 256 KB.')
    nodes = 0
    def inspect(value, depth=0):
        nonlocal nodes
        nodes += 1
        if depth > 32 or nodes > 10_000:
            raise ValueError('Schema complexity exceeds limits.')
        if isinstance(value, dict):
            for key in ('$ref', '$dynamicRef', '$recursiveRef'):
                if key in value and (key != '$ref' or not str(value[key]).startswith('#')):
                    raise ValueError('External or dynamic schema references are not supported.')
            patterns = [value['pattern']] if 'pattern' in value else []
            patterns.extend(value.get('patternProperties', {}).keys())
            for pattern in patterns:
                if not isinstance(pattern, str) or len(pattern) > 256:
                    raise ValueError('Schema pattern exceeds limits.')
                # Restrict authored patterns to literals/classes and flat
                # quantifiers. Group repetition, backrefs and lookaround are
                # unnecessary for field contracts and prone to CPU attacks.
                if re.search(r'\)[+*{]|\(\?[^:]|\\[1-9]|\{\d{5,}', pattern):
                    raise ValueError('Complex schema patterns are not supported.')
                try: re.compile(pattern)
                except re.error as exc: raise ValueError('Invalid schema pattern.') from exc
            for child in value.values(): inspect(child, depth + 1)
        elif isinstance(value, list):
            for child in value: inspect(child, depth + 1)
    inspect(schema)
    try: Draft202012Validator.check_schema(schema)
    except SchemaError as exc: raise ValueError('Invalid composition schema.') from exc


def validate(schema, value, *, cpu_seconds=CPU_SECONDS):
    check_schema(schema)
    def inspect(item, depth=0):
        if depth > 32: raise ValueError('Validation input exceeds depth limit.')
        if isinstance(item, dict):
            for child in item.values(): inspect(child, depth+1)
        elif isinstance(item, list):
            for child in item: inspect(child, depth+1)
    inspect(value)
    payload = json.dumps({'schema': schema, 'value': value}, allow_nan=False).encode()
    if len(payload) > MAX_VALUE_BYTES + MAX_SCHEMA_BYTES:
        raise ValueError('Validation input exceeds 4 MB.')
    key=hashlib.sha256(payload).digest()
    with _cache_lock:
        if key in _successes:
            _successes.move_to_end(key)
            return
    # A disposable process is killed past its limit. Threads cannot interrupt a
    # pathological regex or recursive validator and must not host this work.
    with _workers:
        returncode, output = _run_worker(payload, cpu_seconds)
    if returncode < 0 and -returncode in LIMIT_SIGNALS:
        raise ValueError('Schema validation exceeded its CPU time limit.')
    if returncode == BOUND_FAILED:
        raise ValueError('Schema validation could not limit its CPU time.')
    if returncode or output != b'valid':
        raise ValidationError('Value does not match the bounded schema contract.')
    # Retain only hashes, never parameters, portfolio data or content.
    with _cache_lock:
        _successes[key]=True
        while len(_successes)>512:_successes.popitem(last=False)


def validated():
    """The digests of the inputs this process found valid, oldest first: hashes only, never schemas or values."""
    with _cache_lock:
        return [key.hex() for key in _successes]


def remember(digests):
    """Take the findings (`validated()`) of the process that started this one, so the same input starts no worker again.

    Only for a parent this process already trusts with everything it runs, such as a Terminal and its Browser worker."""
    if not isinstance(digests, list):
        return
    with _cache_lock:
        for value in digests[-512:]:
            if isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value):
                _successes[bytes.fromhex(value)] = True
        while len(_successes) > 512:
            _successes.popitem(last=False)


async def validate_async(schema, value):
    return await asyncio.to_thread(validate, schema, value)


def _run_worker(payload, cpu_seconds):
    """Validate payload in a fresh worker; return its exit status and output. Raise ValueError past a limit."""
    process = subprocess.Popen([sys.executable, '-I', str(WORKER), str(cpu_seconds)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env={name: os.environ[name] for name in ('PATH', 'SYSTEMROOT', 'WINDIR') if name in os.environ})
    started = time.monotonic()
    pending = payload  # communicate() takes the input once; later rounds only wait
    try:
        while True:
            left = started + WALL_BACKSTOP_SECONDS - time.monotonic()
            try:
                output, _ = process.communicate(pending, timeout=max(0, left if KERNEL_CPU_LIMIT else min(left, POLL_SECONDS)))
                return process.returncode, output
            except subprocess.TimeoutExpired:
                pending = None
            elapsed = time.monotonic() - started
            if elapsed >= WALL_BACKSTOP_SECONDS:
                raise ValueError('Schema validation stopped making progress.')
            if not KERNEL_CPU_LIMIT:
                used = _worker_cpu_seconds(process)
                # Where CPU time cannot be read, wall-clock time stands in for it (it is never less).
                if (elapsed if used is None else used) > cpu_seconds + STARTUP_CPU_SECONDS:
                    raise ValueError('Schema validation exceeded its CPU time limit.')
    finally:
        if process.returncode is None:
            process.kill()
            process.communicate()


def _worker_cpu_seconds(process):
    """CPU seconds a running worker has used, read where no kernel limit applies (Windows); None if unknown."""
    if os.name != 'nt':
        return None
    try:
        import ctypes
        from ctypes import wintypes
        times = [wintypes.FILETIME() for _ in range(4)]  # creation, exit, kernel, user
        if not ctypes.windll.kernel32.GetProcessTimes(wintypes.HANDLE(int(process._handle)), *map(ctypes.byref, times)):
            return None
        return sum(t.dwHighDateTime << 32 | t.dwLowDateTime for t in times[2:]) / 10_000_000
    except Exception:
        return None
