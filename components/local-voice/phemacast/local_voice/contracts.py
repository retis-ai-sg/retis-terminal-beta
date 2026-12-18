"""Local Voice's one operation, `speech_to_text`, and its settings.

In: `{audio, language?, media_type?}`. `audio` is one clip as a browser's MediaRecorder gives it (WebM or Ogg with Opus,
MP4/M4A, WAV), in base64, at most 30 seconds and MAX_BYTES; a `data:` URL is taken too. `language` is a hint, `auto`,
`zh-TW` or `en`; without one, the language chosen in Retis MAS Manager. `media_type`, when given, is what the recorder
said it made. Out: `{text, language, seconds}`: what was said, the language it was heard in (the hint, else the one
Whisper heard, as its code) and the clip's length. The clip and the text are held only for the call.

The settings are data alone, which Local Voice reads at each start and scripts/build_components.py offers in Retis MAS
Manager, so building the component needs no speech library.
"""
import base64
import binascii
from copy import deepcopy

PULSE = 'speech_to_text'
# How this computer's Terminal tells Local Voice from its other programs (the `kind` it is listed with).
KIND = 'speech'
MAX_SECONDS = 30
# A container may say a little more than the 30 seconds recorded.
SLACK_SECONDS = 0.5
# One clip's bytes. Base64 makes them a third larger, and a whole call must fit the 1,000,000 bytes the Terminal's
# route and every local resource take (phemacast/network/service.py): 700 KB is 30 seconds of speech at up to about
# 180 kbit/s, more than a browser's Opus or AAC recording needs.
MAX_BYTES = 700_000
MAX_BASE64 = 4 * -(-MAX_BYTES // 3)
LANGUAGES = ('auto', 'zh-TW', 'en')
DEFAULT_LANGUAGE = 'auto'
# Whisper's own code for each hint; `auto` lets Whisper hear which.
WHISPER_LANGUAGE = {'auto': None, 'zh-TW': 'zh', 'en': 'en'}
# What Whisper is told the speech looks like, so Chinese comes out in Traditional characters.
PROMPTS = {'zh-TW': '以下是繁體中文的句子。'}
# What a recorder may say it made; the clip's own first bytes decide (container()).
MEDIA_TYPES = ('audio/webm', 'video/webm', 'audio/ogg', 'application/ogg', 'audio/mp4', 'video/mp4', 'audio/m4a',
               'audio/x-m4a', 'audio/wav', 'audio/wave', 'audio/x-wav', 'audio/vnd.wave')
MAX_TEXT = 4000
# The Whisper models Local Voice offers, converted for CTranslate2 by Systran, on Hugging Face (MIT).
MODELS = {
    'small': {'repo': 'Systran/faster-whisper-small', 'about': '480 MB'},
    'base': {'repo': 'Systran/faster-whisper-base', 'about': '145 MB'},
}
DEFAULT_MODEL = 'small'

FORMATS = 'Send the clip as WebM, Ogg, MP4 or WAV audio.'
TOO_LARGE = f'The clip is too large: at most {MAX_BYTES // 1000} KB, about {MAX_SECONDS} seconds of speech.'
TOO_LONG = f'The clip is too long: at most {MAX_SECONDS} seconds.'
UNREADABLE = 'The clip could not be read as audio.'
SILENT = 'The clip holds no sound.'

INPUT = {
    'type': 'object', 'additionalProperties': False, 'required': ['audio'],
    'properties': {
        'audio': {'type': 'string', 'minLength': 4, 'maxLength': MAX_BASE64 + 200,
                  'description': f'One clip in base64 (or a data: URL): WebM, Ogg, MP4/M4A or WAV, at most {MAX_SECONDS} '
                                 f'seconds and {MAX_BYTES} bytes.'},
        'language': {'type': 'string', 'enum': list(LANGUAGES),
                     'description': "The language spoken; without it, the one chosen in Retis MAS Manager."},
        'media_type': {'type': 'string', 'maxLength': 120, 'description': 'What the recorder said it made.'},
    },
}
OUTPUT = {
    'type': 'object', 'required': ['text', 'language', 'seconds'],
    'properties': {'text': {'type': 'string', 'maxLength': MAX_TEXT}, 'language': {'type': 'string'},
                   'seconds': {'type': 'number', 'minimum': 0}},
}

# What the owner chooses in Retis MAS Manager (prompits.components.settings), applied at the next start.
SETTINGS = (
    {'id': 'model', 'type': 'choice', 'default': DEFAULT_MODEL,
     'options': [{'value': 'small', 'names': {'en': 'Small: about 480 MB, better at Chinese',
                                              'zh-Hant': '小型：約 480 MB，中文較準確'}},
                 {'value': 'base', 'names': {'en': 'Base: about 145 MB, faster', 'zh-Hant': '基本：約 145 MB，較快'}}],
     'names': {'en': 'Model', 'zh-Hant': '模型'},
     'descriptions': {'en': 'The Whisper model that turns speech into text on this computer. After changing it, '
                            'download it with Download data.',
                      'zh-Hant': '在這台電腦上把語音轉成文字的 Whisper 模型。變更後請按「下載資料」下載。'}},
    {'id': 'language', 'type': 'choice', 'default': DEFAULT_LANGUAGE,
     'options': [{'value': 'auto', 'names': {'en': 'Automatic', 'zh-Hant': '自動'}},
                 {'value': 'zh-TW', 'names': {'en': 'Chinese (Taiwan)', 'zh-Hant': '中文（台灣）'}},
                 {'value': 'en', 'names': {'en': 'English', 'zh-Hant': '英文'}}],
     'names': {'en': 'Language', 'zh-Hant': '語言'},
     'descriptions': {'en': 'The language you speak, when a question does not say. Automatic: Whisper hears which.',
                      'zh-Hant': '問題未指定語言時，您所說的語言。自動：由 Whisper 判斷。'}},
)


class Refused(Exception):
    """A clip Local Voice won't turn into text: the HTTP status to answer and what to tell the person."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def chosen(values):
    """(model, language) from the values saved in Retis MAS Manager; a value that no longer fits is the default."""
    values = values if isinstance(values, dict) else {}
    model = values.get('model') if values.get('model') in MODELS else DEFAULT_MODEL
    language = values.get('language') if values.get('language') in LANGUAGES else DEFAULT_LANGUAGE
    return model, language


def container(clip: bytes):
    """The clip's container from its first bytes: 'webm', 'ogg', 'mp4' or 'wav'; None for anything else."""
    if clip[:4] == b'\x1a\x45\xdf\xa3':
        return 'webm'
    if clip[:4] == b'OggS':
        return 'ogg'
    if clip[4:8] == b'ftyp':
        return 'mp4'
    if clip[:4] == b'RIFF' and clip[8:12] == b'WAVE':
        return 'wav'
    return None


def _media_type(value):
    return value.split(';', 1)[0].strip().lower() if isinstance(value, str) else ''


def request(parameters, default_language=DEFAULT_LANGUAGE):
    """(clip bytes, language hint) from a call's parameters; Refused says what is wrong."""
    if not isinstance(parameters, dict) or not isinstance(parameters.get('audio'), str) \
            or set(parameters) - {'audio', 'language', 'media_type'}:
        raise Refused(422, 'Give audio (base64), and optionally language and media_type.')
    audio, media_type = parameters['audio'].strip(), parameters.get('media_type')
    if audio.startswith('data:'):
        head, comma, audio = audio.partition(',')
        if not comma or not head.endswith(';base64'):
            raise Refused(422, 'The audio is not base64.')
        media_type = media_type or head[5:-7]
    if len(audio) > MAX_BASE64:
        raise Refused(413, TOO_LARGE)
    if media_type and _media_type(media_type) not in MEDIA_TYPES:  # a recorder that said nothing leaves it empty
        raise Refused(422, FORMATS)
    try:
        clip = base64.b64decode(audio, validate=True)
    except (binascii.Error, ValueError):
        raise Refused(422, 'The audio is not base64.') from None
    if not clip:
        raise Refused(422, SILENT)
    if len(clip) > MAX_BYTES:
        raise Refused(413, TOO_LARGE)
    if container(clip) is None:
        raise Refused(422, FORMATS)
    language = parameters.get('language', default_language)
    if language not in LANGUAGES:
        raise Refused(422, 'The language is auto, zh-TW or en.')
    return clip, language


def definition():
    """Local Voice's pulse, as its card publishes it."""
    return {'name': PULSE, 'pulse_name': PULSE, 'pulse_address': 'phemacast:' + PULSE,
            'description': f'A spoken clip of at most {MAX_SECONDS} seconds to text, on this computer. The clip and the '
                           'text are not kept.',
            'input_schema': deepcopy(INPUT), 'output_schema': deepcopy(OUTPUT), 'tags': ['speech', 'local'],
            'cost': 0, 'cost_points': 0}


__all__ = ['DEFAULT_LANGUAGE', 'DEFAULT_MODEL', 'FORMATS', 'INPUT', 'KIND', 'LANGUAGES', 'MAX_BASE64', 'MAX_BYTES',
           'MAX_SECONDS', 'MAX_TEXT', 'MEDIA_TYPES', 'MODELS', 'OUTPUT', 'PROMPTS', 'PULSE', 'Refused', 'SETTINGS',
           'SILENT', 'SLACK_SECONDS', 'TOO_LARGE', 'TOO_LONG', 'UNREADABLE', 'WHISPER_LANGUAGE', 'chosen', 'container',
           'definition', 'request']
