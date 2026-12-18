"""Local Voice: a short spoken clip to text on the person's own computer, a Retis MAS Manager component.

Plan: docs/plans/forum-agent.md, P6 ("Local Voice, a Retis MAS Manager component"); Alvin, 2026-12-15, W4 as
recommended. A Forum voice room's "Ask <Persona>" records the question in the person's Terminal, which hands the clip
to Local Voice through its `/api/local-resources/call` route and drops it; the audio never leaves this computer. Local
Voice answers its one pulse, `speech_to_text`, with faster-whisper on the CPU (whisper.py). It keeps no audio and no
text, never registers with Plaza and calls no other agent.
"""
from __future__ import annotations

from fastapi import HTTPException
from phemacast.agents.pulser import Pulser

from . import contracts

NAME = 'Local Voice'
DESCRIPTION = ('Speech to text on this computer with Whisper (faster-whisper): a spoken question of at most 30 seconds '
               'becomes text. The audio and the text are not kept.')


class LocalVoice(Pulser):
    # What a paired device may do with Local Voice once its owner shares it (phemacast/network/paired.py). Only in this
    # computer's descriptor.
    LOCAL_PERMISSION_GROUPS = [
        {'name': 'Speech to text', 'level': 'read',
         'description': 'Turn a short spoken clip into text on this computer; the clip and the text are not kept.',
         'operations': [contracts.PULSE]},
    ]

    def __init__(self, config, *, transcriber, language=contracts.DEFAULT_LANGUAGE, **kwargs):
        config = {**dict(config), 'supported_pulses': [contracts.definition()], 'role': 'speech'}
        kwargs.setdefault('auto_register', False)
        super().__init__(config=config, **kwargs)
        self.transcriber = transcriber
        self.language = language if language in contracts.LANGUAGES else contracts.DEFAULT_LANGUAGE

    def get_pulse_data(self, input_data=None, pulse_name=None, pulse_address=None, output_schema=None):
        name = pulse_name or (pulse_address.split(':', 1)[-1] if pulse_address else '')
        if name != contracts.PULSE or not isinstance(input_data, dict):
            raise HTTPException(422, 'Local Voice answers only speech_to_text, with object input.')
        try:
            clip, language = contracts.request({k: v for k, v in input_data.items() if k != '_caller'}, self.language)
            return self.transcriber.transcribe(clip, language)
        except contracts.Refused as refused:
            raise HTTPException(refused.status, str(refused)) from None


__all__ = ['DESCRIPTION', 'LocalVoice', 'NAME']
