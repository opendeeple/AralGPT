"""
EmergencyAI Step 1 — analyze an emergency call transcript, grounded by the
lex tool for a preliminary read of which legal article(s) might apply based
on the caller's account. Provisional — the inspector's own conclusion is
independently re-verified in Step 2 (DocumentModel).
"""

from typing import AsyncGenerator

from articles import stream_with_articles
from models.base.base_model import BaseModel
from settings import settings
from transcription import transcribe_audio


class AudioModel:
    async def transcribe(self, file_bytes: bytes, filename: str) -> str:
        return await transcribe_audio(file_bytes, filename)

    def analyze(self, transcript: str) -> AsyncGenerator[bytes, None]:
        user_content = f"Emergency call transcript:\n\n{transcript}"
        base = BaseModel("audio-system.md", model=settings.emergency_model, think=True)
        return stream_with_articles(base, [{"role": "user", "content": user_content}])
