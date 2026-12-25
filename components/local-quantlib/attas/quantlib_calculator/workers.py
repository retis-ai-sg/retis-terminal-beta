"""Bounded process workers with hard execution deadlines and crash recovery."""
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
import multiprocessing
import queue
import threading
import time
from fastapi import HTTPException
from .contracts import QUANTLIB_VERSION
from .worker import serve

# How long a worker may take to load QuantLib: its first load on a busy computer took over 8 seconds (2026-12-24).
START_SECONDS = 30


@dataclass(eq=False)
class Worker:
    process: object
    connection: object


class QuantlibWorkers:
    def __init__(self, *, workers=1, max_pending=8, timeout_seconds=20):
        if type(workers) is not int or not 1 <= workers <= 8:
            raise ValueError('QuantLib workers must be an integer from 1 to 8.')
        if type(max_pending) is not int or not workers <= max_pending <= 128:
            raise ValueError('QuantLib max_pending must be between workers and 128.')
        if type(timeout_seconds) not in (int, float) or not 0.01 <= timeout_seconds <= 30:
            raise ValueError('QuantLib timeout_seconds must be between 0.01 and 30.')
        self.count, self.timeout = workers, timeout_seconds
        self.context = multiprocessing.get_context('spawn')
        self.available = queue.Queue(maxsize=workers)
        self.pending = threading.BoundedSemaphore(max_pending)
        self.lock = threading.RLock()
        self.workers = set()
        self.closed = False

    def _spawn(self):
        parent, child = self.context.Pipe()
        process = self.context.Process(target=serve, args=(child,), daemon=True, name='attas-quantlib')
        worker = Worker(process, parent)
        try:
            process.start()
            child.close()
            if not parent.poll(START_SECONDS):
                raise RuntimeError('QuantLib worker did not become ready.')
            try:
                ready = parent.recv()
            except EOFError as exc:
                raise RuntimeError('QuantLib could not be loaded in its worker.') from exc
            if ready.get('version') != QUANTLIB_VERSION:
                raise RuntimeError('QuantLib worker version does not match the published contract.')
        except Exception:
            child.close()
            self._stop(worker)
            raise
        self.workers.add(worker)
        return worker

    @staticmethod
    def _stop(worker):
        if worker.process.pid is not None:
            if worker.process.is_alive():
                worker.process.terminate()
            worker.process.join(timeout=1)
            if worker.process.is_alive():
                worker.process.kill()
                worker.process.join(timeout=1)
        worker.connection.close()

    def start(self):
        """Fill the pool. After a worker that could not start, the next call tries again: one slow start on a busy
        computer never leaves the pool unavailable."""
        with self.lock:
            if self.closed:
                raise HTTPException(503, 'QuantLib calculator is shutting down.')
            if len(self.workers) >= self.count:
                return
            try:
                installed = version('QuantLib')
            except PackageNotFoundError as exc:
                raise RuntimeError('Install QuantLib=='+QUANTLIB_VERSION+' in the Calculator runtime.') from exc
            if installed != QUANTLIB_VERSION:
                raise RuntimeError('The QuantLib backend requires QuantLib=='+QUANTLIB_VERSION+'.')
            while len(self.workers) < self.count:
                self.available.put_nowait(self._spawn())

    def close(self):
        with self.lock:
            self.closed = True
            for worker in self.workers:
                self._stop(worker)
            self.workers.clear()
            while not self.available.empty():
                self.available.get_nowait()

    def _replace(self, worker):
        with self.lock:
            self._stop(worker)
            self.workers.discard(worker)
            if self.closed:
                return None
            try:
                return self._spawn()
            except Exception:
                return None  # the next call's `start` tries again

    def run(self, job, *, timeout_seconds=None):
        if not self.pending.acquire(blocking=False):
            raise HTTPException(429, 'QuantLib calculation queue is full.')
        worker = None
        try:
            try:
                self.start()
            except RuntimeError as exc:
                raise HTTPException(503, str(exc)+' Try again.') from exc
            # A worker's own start is not the calculation's time.
            timeout = min(self.timeout, timeout_seconds) if timeout_seconds is not None else self.timeout
            deadline = time.monotonic()+timeout
            try:
                worker = self.available.get(timeout=max(0, deadline-time.monotonic()))
            except queue.Empty as exc:
                raise HTTPException(504, 'QuantLib calculation queue deadline exceeded.') from exc
            try:
                if not worker.process.is_alive():
                    raise EOFError('Worker stopped.')
                worker.connection.send(job)
                if not worker.connection.poll(max(0, deadline-time.monotonic())):
                    replacement = self._replace(worker)
                    worker = replacement
                    raise HTTPException(504, 'QuantLib calculation deadline exceeded; '+
                                        ('worker replaced.' if replacement else 'its replacement did not start; try again.'))
                response = worker.connection.recv()
            except (EOFError, OSError) as exc:
                worker = self._replace(worker)
                raise HTTPException(503, 'QuantLib worker stopped; retry this calculation.') from exc
            if response.get('kind') == 'validation':
                raise ValueError(response['error'])
            if 'error' in response:
                raise HTTPException(502, response['error'])
            return response['values']
        finally:
            with self.lock:
                if worker is not None and not self.closed:
                    self.available.put_nowait(worker)
            self.pending.release()
