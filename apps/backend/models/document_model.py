"""
EmergencyAI Step 2 — analyze the inspector's extracted document text, grounded
by the lex tool, optionally linked to Step 1's transcript + conclusion so
contradictions can be flagged.
"""

from typing import AsyncGenerator, Optional

from models.base.base_model import BaseModel
from pdf_vision import extract_pdf_text
from schemas import DocumentConclusion
from settings import settings


class DocumentModel:
    def scan(self, file_bytes: bytes, filename: str):
        return extract_pdf_text(file_bytes, filename)

    def analysis(self, pdf_text: str, audio_context: Optional[dict]) -> AsyncGenerator[bytes, None]:
        parts = []
        if audio_context and audio_context.get("transcript"):
            parts.append("Original emergency call transcript:\n\n" + audio_context["transcript"])
        if audio_context and audio_context.get("conclusion"):
            parts.append("Step 1 analysis conclusion of that call:\n\n" + audio_context["conclusion"])
        parts.append("Inspector's conclusion document (extracted text):\n\n" + pdf_text)
        user_content = "\n\n---\n\n".join(parts)
        base = BaseModel(
            "document-system.md",
            model=settings.emergency_model,
            think=True,
            response_schema=DocumentConclusion,
        )
        return base.run([{"role": "user", "content": user_content}])
