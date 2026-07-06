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


# ---------------------------------------------------------------------------
# EmergencyAI Step 2 — strict structured QC conclusion
# ---------------------------------------------------------------------------

class LegalBasisItem(BaseModel):
    document_title: str
    article: str
    explanation: str


class DocumentConclusion(BaseModel):
    factual_recap: str
    judgment: Literal["justified", "knowledge_gap", "concealment_suspected"]
    judgment_reasoning: str
    offense_likelihood_percent: int
    legal_basis: List[LegalBasisItem]
    missing_investigative_steps: List[str]
