"""Disposable validator; deliberately independent of application imports.

Its limit counts this process's CPU time, never wall-clock time. On a busy
machine a worker waiting for a CPU uses none, so slowness cannot fail a valid
schema; a schema or value that makes validation work hard is still stopped.
argv[1] is the CPU seconds allowed for reading and validating the input.

Where the `resource` module exists (macOS, Linux) the kernel enforces the limit:
RLIMIT_CPU sends SIGXCPU at the soft limit and SIGKILL one second later.
Elsewhere (Windows) the parent measures this process's CPU time and kills it.
"""
import json
import math
import sys

# Interpreter start and imports run trusted code before any input is read; they
# get their own allowance so a cold start never eats the validation budget.
STARTUP_CPU_SECONDS = 10
BOUND_FAILED = 3  # exit status when the CPU limit cannot be installed (schema_security reads it)

try:
    budget = max(1, math.ceil(float(sys.argv[1])))
except (IndexError, ValueError):
    budget = 2
try:
    import resource
except ImportError:
    resource = None


def limit_cpu(seconds):
    """Allow this process `seconds` of CPU time in all; fail closed if the kernel refuses."""
    if resource is None:
        return
    soft, hard = seconds, seconds + 1
    try:
        current = resource.getrlimit(resource.RLIMIT_CPU)[1]
        if current != resource.RLIM_INFINITY:
            hard = min(hard, current)
            soft = min(soft, hard)
        resource.setrlimit(resource.RLIMIT_CPU, (soft, hard))
    except (ValueError, OSError):
        sys.exit(BOUND_FAILED)


limit_cpu(STARTUP_CPU_SECONDS)
if resource is not None:
    limits = [(resource.RLIMIT_CORE, 0)]  # no core file when SIGXCPU stops the worker
    if sys.platform.startswith('linux'):
        limits.append((resource.RLIMIT_AS, 512 * 1024**2))
    for kind, size in limits:
        try:
            resource.setrlimit(kind, (size, size))
        except (ValueError, OSError):
            pass
from jsonschema import Draft202012Validator, FormatChecker
raw = sys.stdin.buffer.read(4_300_001)
if resource is not None:
    used = resource.getrusage(resource.RUSAGE_SELF)
    limit_cpu(math.ceil(used.ru_utime + used.ru_stime) + budget)
try:
    data = json.loads(raw)
    Draft202012Validator(data['schema'], format_checker=FormatChecker()).validate(data['value'])
except Exception:
    sys.exit(1)
sys.stdout.buffer.write(b'valid')
