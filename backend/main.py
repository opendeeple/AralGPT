import asyncio
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from models import ChatRequest, HealthResponse
from settings import settings
from vision import process_image
from lex_tools import search_lex_uz, read_lex_uz_document, fetch_document_html
from agents.main_agent import run_main_agent


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="AralGPT API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
    ],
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
# lex.uz passthrough endpoints (for the frontend's document viewer)
# ---------------------------------------------------------------------------

@app.get("/api/search")
async def search(query: str, page: int = 1, limit: int = 20):
    return await search_lex_uz(query=query, limit=limit, page=page)


@app.get("/api/document/{doc_id:path}")
async def document(doc_id: str):
    return await read_lex_uz_document(doc_id=doc_id)


@app.get("/api/document-html/{doc_id:path}")
async def document_html(doc_id: str):
    from fastapi.responses import HTMLResponse
    html = await fetch_document_html(doc_id)
    return HTMLResponse(html)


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
    model = request.model or settings.main_model
    messages = [_serialize_message(m) for m in request.messages]
    conversation = _to_ollama_messages(messages)

    async def event_stream():
        try:
            async for chunk in run_main_agent(conversation, model=model):
                yield chunk
        except Exception as e:
            import json
            yield f"data: {json.dumps({'error': str(e)})}\n\n".encode()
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
