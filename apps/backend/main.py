import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Optional

import httpx
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from schemas import ChatRequest, HealthResponse
from settings import settings
from vision import process_image
from models.base.base_model import sse_bytes
from models.chat_model import ChatModel
from models.audio_model import AudioModel
from models.document_model import DocumentModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="AralGPT API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health():
    reachable = False
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{settings.ollama_native_url}/api/tags")
            reachable = resp.status_code == 200
    except Exception:
        pass
    return HealthResponse(
        status="ok",
        ollama_reachable=reachable,
        model=settings.main_model,
    )


# ---------------------------------------------------------------------------
# Chat endpoint
# ---------------------------------------------------------------------------

def _serialize_message(msg) -> dict:
    content = msg.content
    if isinstance(content, str):
        return {"role": msg.role, "content": content}
    parts = []
    for part in content:
        parts.append(part.model_dump())
    return {"role": msg.role, "content": parts}


def _to_ollama_messages(messages: list[dict]) -> list[dict]:
    """Convert OpenAI-style content parts to Ollama native format."""
    result = []
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, str):
            result.append({"role": msg["role"], "content": content})
        elif isinstance(content, list):
            text_parts = []
            images = []
            for part in content:
                if part.get("type") == "text":
                    text_parts.append(part["text"])
                elif part.get("type") == "image_url":
                    url = part["image_url"]["url"]
                    if "," in url:
                        images.append(url.split(",", 1)[1])
            ollama_msg: dict = {"role": msg["role"], "content": " ".join(text_parts)}
            if images:
                ollama_msg["images"] = images
            result.append(ollama_msg)
    return result


@app.post("/api/chat")
async def chat(request: ChatRequest):
    model_name = request.model or settings.main_model
    messages = [_serialize_message(m) for m in request.messages]
    conversation = _to_ollama_messages(messages)
    chat_model = ChatModel(model=model_name)

    async def event_stream():
        try:
            async for chunk in chat_model.run(conversation):
                yield chunk
        except Exception as e:
            logger.exception("chat stream failed")
            yield sse_bytes({"error": str(e)})
            yield b"data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# Upload endpoint
# ---------------------------------------------------------------------------

@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    file_bytes = await file.read()
    fname = file.filename or "upload"
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, process_image, file_bytes, fname)
    return result


# ---------------------------------------------------------------------------
# EmergencyAI endpoints
# ---------------------------------------------------------------------------

@app.post("/api/emergency/audio-analyze")
async def emergency_audio(file: UploadFile = File(...)):
    file_bytes = await file.read()
    fname = file.filename or "audio"
    audio_model = AudioModel()

    async def event_stream():
        try:
            yield sse_bytes({"type": "transcribe_start"})
            transcript = await audio_model.transcribe(file_bytes, fname)
            yield sse_bytes({"type": "transcribe_done", "transcript": transcript})
            async for chunk in audio_model.analyze(transcript):
                yield chunk
        except Exception as e:
            logger.exception("emergency audio analysis failed")
            yield sse_bytes({"type": "error", "error": str(e)})
            yield b"data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/emergency/document-analyze")
async def emergency_document(file: UploadFile = File(...), audio_context: Optional[str] = Form(None)):
    file_bytes = await file.read()
    fname = file.filename or "document.pdf"
    try:
        parsed_context = json.loads(audio_context) if audio_context else None
    except json.JSONDecodeError:
        parsed_context = None
    document_model = DocumentModel()

    async def event_stream():
        try:
            yield sse_bytes({"type": "extract_start"})
            pdf_text = ""
            async for item in document_model.scan(file_bytes, fname):
                if item.get("done"):
                    pdf_text = item["text"]
                else:
                    yield sse_bytes({"type": "extract_progress", "page": item["page"], "total": item["total"]})
            yield sse_bytes({"type": "extract_done", "text": pdf_text})
            async for chunk in document_model.analysis(pdf_text, parsed_context):
                yield chunk
        except Exception as e:
            logger.exception("emergency document analysis failed")
            yield sse_bytes({"type": "error", "error": str(e)})
            yield b"data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
