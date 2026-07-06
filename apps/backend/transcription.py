"""Audio transcription via openai-whisper, run off the event loop."""

import asyncio
import os
import tempfile

from settings import settings

_model = None
_model_lock = asyncio.Lock()


def _load_model():
    import whisper
    return whisper.load_model(settings.whisper_model)


async def _get_model():
    global _model
    if _model is None:
        async with _model_lock:
            if _model is None:
                loop = asyncio.get_event_loop()
                _model = await loop.run_in_executor(None, _load_model)
    return _model


def _transcribe(model, path: str) -> str:
    result = model.transcribe(path)
    return (result.get("text") or "").strip()


async def transcribe_audio(file_bytes: bytes, filename: str) -> str:
    """Transcribe an audio file's bytes to text using the configured Whisper model."""
    suffix = os.path.splitext(filename or "")[1] or ".wav"
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(file_bytes)
        model = await _get_model()
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, _transcribe, model, path)
    finally:
        os.remove(path)
