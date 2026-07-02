"""Main chat agent — user-facing streaming agent with the `lex` tool."""

from typing import AsyncGenerator, Optional

from articles import stream_with_articles
from models.base.base_model import BaseModel
from settings import settings


class ChatModel:
    def __init__(self, model: Optional[str] = None):
        self.model = model or settings.main_model

    def run(self, conversation: list[dict]) -> AsyncGenerator[bytes, None]:
        base = BaseModel("chat-system.md", model=self.model, think=True)
        return stream_with_articles(base, conversation)
