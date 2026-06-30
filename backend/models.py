from pydantic import BaseModel
from typing import Literal, Union, List, Optional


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


class UploadImageResponse(BaseModel):
    type: Literal["image"]
    filename: str
    data_url: str
    width: int
    height: int


class UploadVideoResponse(BaseModel):
    type: Literal["video"]
    filename: str
    frames: List[str]
    frame_count: int
    duration_seconds: Optional[float] = None
