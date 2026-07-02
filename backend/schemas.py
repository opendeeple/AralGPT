from typing import List, Literal, Optional, Union
from pydantic import BaseModel


class TextContent(BaseModel):
    type: Literal["text"]
    text: str


class ImageUrlInner(BaseModel):
    url: str


class ImageContent(BaseModel):
    type: Literal["image_url"]
    image_url: ImageUrlInner


MessageContent = Union[str, List[Union[TextContent, ImageContent]]]


class Message(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: MessageContent


class ChatRequest(BaseModel):
    messages: List[Message]
    model: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    ollama_reachable: bool
    model: str
