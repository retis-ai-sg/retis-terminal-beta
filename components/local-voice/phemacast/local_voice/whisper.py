"""faster-whisper on this computer's CPU (int8), with the Whisper model kept in Local Voice's own state folder.

A clip is decoded in memory (PyAV, through faster-whisper's decode_audio, reads a file-like object) and turned into
text; neither is written anywhere or logged. One clip is turned into text at a time. The model stays loaded while it is
used and is let go after IDLE_SECONDS unused, since it holds hundreds of MB.

The model never downloads during a call: `download()` fetches it from Hugging Face into the state folder when the owner
clicks Download data in Retis MAS Manager (the component's data set), as Local Natural Earth fetches its files.
faster-whisper and huggingface_hub are imported only here, inside the functions that need them, so the component starts,
and says what it needs, without them.
"""
import importlib.util
import io
import logging
import os
from pathlib import Path
import shutil
import sys
import threading

from . import contracts

SAMPLE_RATE = 16_000
# The files of a CTranslate2 Whisper model faster-whisper reads (faster_whisper.utils.download_model asks for the same).
FILES = ('config.json', 'model.bin', 'tokenizer.json')
VOCABULARY = ('vocabulary.txt', 'vocabulary.json')
DOWNLOADED = ['config.json', 'preprocessor_config.json', 'model.bin', 'tokenizer.json', 'vocabulary.*']
# A clip whose loudest sample is below this (about -60 dBFS) is a muted microphone, not speech. Whisper runs with no
# voice activity filter (it needs onnxruntime, which has no Python 3.13 wheel for macOS 12), and would make words up from
# silence, so such a clip is refused as silent.
SILENCE_PEAK = 0.001
# A question waits this long for the one before it.
WAIT_SECONDS = 60
IDLE_SECONDS = 600

NOT_INSTALLED = 'faster-whisper is not installed on this computer. Reinstall Local Voice in Retis MAS Manager.'
# In Chinese, Retis MAS Manager is called by the name its page shows, Retis MAS 管理員.
NOT_INSTALLED_ZH = '這台電腦尚未安裝 faster-whisper。請在 Retis MAS 管理員中重新安裝本機語音。'
BUSY = 'Local Voice is turning another question into text. Try again in a moment.'


def installed() -> bool:
    """Whether faster-whisper can be imported here, without importing it."""
    if 'faster_whisper' in sys.modules:
        return True
    try:
        return importlib.util.find_spec('faster_whisper') is not None
    except (ImportError, ValueError):
        return False


def model_folder(state, model) -> Path:
    return Path(state) / 'models' / ('faster-whisper-' + model)


def complete(folder) -> bool:
    """Whether a model's folder holds every file faster-whisper reads, none of them empty."""
    folder = Path(folder)
    present = lambda name: (folder / name).is_file() and (folder / name).stat().st_size > 0
    return all(present(name) for name in FILES) and any(present(name) for name in VOCABULARY)


def missing_model(model):
    about = contracts.MODELS[model]['about']
    return (f'The Whisper {model} model (about {about}) is not downloaded yet. Download it in Retis MAS Manager: '
            'Local Voice, Download data.',
            f'尚未下載 Whisper {model} 模型（約 {about}）。請在 Retis MAS 管理員的本機語音按「下載資料」。')


class Whisper:
    """The model chosen in Retis MAS Manager, loaded at the first question."""

    def __init__(self, state, model=contracts.DEFAULT_MODEL, *, cpu_threads=0):
        if model not in contracts.MODELS:
            raise ValueError(f'Local Voice has no {model!r} model.')
        self.model, self.folder, self.cpu_threads = model, model_folder(state, model), cpu_threads
        self._loaded = None
        self._lock = threading.Lock()
        self._timer = None

    def status(self):
        """{ready, reason, reasons, needs}, as the component's health check says it."""
        if not installed():
            return {'ready': False, 'reason': NOT_INSTALLED, 'reasons': {'zh-Hant': NOT_INSTALLED_ZH}, 'needs': []}
        if not complete(self.folder):
            reason, zh = missing_model(self.model)
            return {'ready': False, 'reason': reason, 'reasons': {'zh-Hant': zh}, 'needs': ['data']}
        return {'ready': True, 'reason': '', 'reasons': {}, 'needs': []}

    def transcribe(self, clip: bytes, language: str):
        """{text, language, seconds} of one clip; contracts.Refused says why it can't."""
        if not installed():
            raise contracts.Refused(503, NOT_INSTALLED)
        if not complete(self.folder):
            raise contracts.Refused(503, missing_model(self.model)[0])
        if not self._lock.acquire(timeout=WAIT_SECONDS):
            raise contracts.Refused(429, BUSY)
        try:
            import faster_whisper
            try:
                samples = faster_whisper.decode_audio(io.BytesIO(clip), sampling_rate=SAMPLE_RATE)
            except Exception:  # noqa: BLE001  whatever PyAV says of a clip it can't read
                raise contracts.Refused(422, contracts.UNREADABLE) from None
            seconds = len(samples) / SAMPLE_RATE
            if not seconds:
                raise contracts.Refused(422, contracts.SILENT)
            if seconds > contracts.MAX_SECONDS + contracts.SLACK_SECONDS:
                raise contracts.Refused(422, contracts.TOO_LONG)
            import numpy
            if float(numpy.max(numpy.abs(numpy.asarray(samples)))) < SILENCE_PEAK:
                raise contracts.Refused(422, contracts.SILENT)
            segments, info = self._model().transcribe(
                samples, language=contracts.WHISPER_LANGUAGE[language], beam_size=5, vad_filter=False,
                condition_on_previous_text=False, initial_prompt=contracts.PROMPTS.get(language))
            # Whisper starts a word with its space, so the pieces join as they are, in any language.
            text = ''.join(segment.text for segment in segments).strip()[:contracts.MAX_TEXT]
            heard = language if language != 'auto' else str(getattr(info, 'language', '') or '')
            return {'text': text, 'language': heard, 'seconds': round(seconds, 2)}
        finally:
            self._lock.release()
            self._idle()

    def _model(self):
        """The model, loaded from its folder alone: a folder never makes faster-whisper reach the network."""
        if self._loaded is None:
            import faster_whisper
            logging.getLogger('faster_whisper').setLevel(logging.WARNING)  # it says nothing of the speech; keep it short
            self._loaded = faster_whisper.WhisperModel(str(self.folder), device='cpu', compute_type='int8',
                                                       cpu_threads=self.cpu_threads, local_files_only=True)
        return self._loaded

    def _idle(self):
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(IDLE_SECONDS, self.release)
        self._timer.daemon = True
        self._timer.start()

    def release(self):
        """Let go of the model; the next question loads it again."""
        with self._lock:
            self._loaded = None

    def close(self):
        if self._timer is not None:
            self._timer.cancel()
        self._loaded = None


def download(state, model, *, say=print) -> int:
    """Fetch the chosen model from Hugging Face into the state folder; 0 once it is there whole. A failed download keeps
    what it fetched in `<folder>.partial`, and the next one goes on from there. No Hugging Face token is ever sent."""
    entry = contracts.MODELS[model]
    final = model_folder(state, model)
    if complete(final):
        say(f'The Whisper {model} model is already on this computer.')
        return 0
    try:
        import huggingface_hub
    except ImportError:
        say(NOT_INSTALLED)
        return 1
    partial = final.with_name(final.name + '.partial')
    partial.mkdir(parents=True, exist_ok=True, mode=0o700)
    say(f'Downloading the Whisper {model} model (about {entry["about"]}) from Hugging Face ({entry["repo"]}).')
    try:
        huggingface_hub.snapshot_download(entry['repo'], revision=entry.get('revision'), local_dir=str(partial),
                                          allow_patterns=list(DOWNLOADED), token=False)
    except Exception as error:  # noqa: BLE001  the network, the disk or Hugging Face: said, then tried again later
        say(f'The download failed ({type(error).__name__}): {str(error)[:200]}')
        return 1
    if not complete(partial):
        say('The download is not complete. Try Download data again.')
        return 1
    shutil.rmtree(partial / '.cache', ignore_errors=True)  # Hugging Face's own notes for going on after a failure
    if final.exists():
        shutil.rmtree(final)
    os.replace(partial, final)
    say(f'The Whisper {model} model is ready.')
    return 0


__all__ = ['BUSY', 'DOWNLOADED', 'FILES', 'IDLE_SECONDS', 'NOT_INSTALLED', 'SAMPLE_RATE', 'VOCABULARY', 'WAIT_SECONDS',
           'Whisper', 'complete', 'download', 'installed', 'missing_model', 'model_folder']
