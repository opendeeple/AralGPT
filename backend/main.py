import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import openai
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic_settings import BaseSettings

from models import ChatRequest, HealthResponse
from vision import extract_video_frames, process_image
from lex_tools import TOOLS as LEX_TOOLS
from agents import execute_agent_tool


class Settings(BaseSettings):
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_native_url: str = "http://localhost:11434"
    model_name: str = "qwen2.5vl:7b"
    max_video_frames: int = 8
    frame_interval_seconds: int = 5

    class Config:
        env_file = ".env"


settings = Settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="QwenChat API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ollama_client = openai.AsyncOpenAI(
    base_url=settings.ollama_base_url,
    api_key="ollama",
)


@app.get("/health", response_model=HealthResponse)
async def health():
    reachable = False
    try:
        await ollama_client.models.list()
        reachable = True
    except Exception:
        pass
    return HealthResponse(
        status="ok",
        ollama_reachable=reachable,
        model=settings.model_name,
    )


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


@app.get("/api/search")
async def search(query: str, page: int = 1, limit: int = 20):
    from lex_tools import search_lex_uz
    return await search_lex_uz(query=query, limit=limit, page=page)


@app.get("/api/document/{doc_id:path}")
async def document(doc_id: str):
    from lex_tools import read_lex_uz_document
    return await read_lex_uz_document(doc_id=doc_id, max_chars=None)


@app.get("/api/document-html/{doc_id:path}")
async def document_html(doc_id: str):
    from fastapi.responses import HTMLResponse
    from lex_tools import fetch_document_html
    html = await fetch_document_html(doc_id)
    return HTMLResponse(html)


SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "system.md").read_text()


@app.post("/api/chat")
async def chat(request: ChatRequest):
    model = request.model or settings.model_name
    messages = [_serialize_message(m) for m in request.messages]
    conversation = _to_ollama_messages(messages)
    if not conversation or conversation[0].get("role") != "system":
        conversation.insert(0, {"role": "system", "content": SYSTEM_PROMPT})

    async def event_stream():
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                for _iteration in range(12):
                    tool_calls_found = []
                    full_content = ""

                    async def _run_inference(think: bool):
                        nonlocal tool_calls_found, full_content
                        async with client.stream(
                            "POST",
                            f"{settings.ollama_native_url}/api/chat",
                            json={
                                "model": model,
                                "stream": True,
                                "think": think,
                                "messages": conversation,
                                "tools": LEX_TOOLS,
                                "options": {"num_ctx": 32768},
                            },
                        ) as response:
                            async for line in response.aiter_lines():
                                if not line:
                                    continue
                                try:
                                    data = json.loads(line)
                                except json.JSONDecodeError:
                                    continue

                                msg = data.get("message", {})
                                thinking = msg.get("thinking", "")
                                content = msg.get("content", "")
                                tool_calls = msg.get("tool_calls") or []
                                if thinking:
                                    yield f"data: {json.dumps({'type': 'thinking', 'text': thinking})}\n\n"

                                if content:
                                    full_content += content
                                    yield f"data: {json.dumps({'type': 'token', 'text': content})}\n\n"

                                if tool_calls:
                                    tool_calls_found = tool_calls

                    async for chunk in _run_inference(think=False):
                        yield chunk

                    if not tool_calls_found:
                        break  # Final answer streamed (or nothing)

                    conversation.append({
                        "role": "assistant",
                        "content": full_content,
                        "tool_calls": tool_calls_found,
                    })

                    # Extract most recent user message for search agent context
                    user_question = next(
                        (
                            m["content"]
                            for m in reversed(conversation)
                            if m.get("role") == "user" and isinstance(m.get("content"), str)
                        ),
                        "",
                    )

                    # Parse all tool calls upfront
                    parsed_calls = []
                    for tc in tool_calls_found:
                        fn = tc.get("function", {})
                        fn_name = fn.get("name", "")
                        fn_args = fn.get("arguments", {})
                        if isinstance(fn_args, str):
                            try:
                                fn_args = json.loads(fn_args)
                            except Exception:
                                fn_args = {}
                        parsed_calls.append((fn_name, fn_args))

                    # Emit tool_start for all tools before executing any
                    for fn_name, fn_args in parsed_calls:
                        yield f"data: {json.dumps({'type': 'tool_start', 'name': fn_name, 'args': fn_args})}\n\n"

                    # Execute all tool calls in parallel (HTTP fetches and embeddings overlap)
                    tool_results = await asyncio.gather(
                        *[
                            execute_agent_tool(fn_name, fn_args, user_question=user_question)
                            for fn_name, fn_args in parsed_calls
                        ],
                        return_exceptions=True,
                    )

                    # Emit results and append to conversation
                    for (fn_name, _fn_args), result in zip(parsed_calls, tool_results):
                        if isinstance(result, Exception):
                            result = {"error": str(result)}
                        yield f"data: {json.dumps({'type': 'tool_result', 'name': fn_name, 'title': result.get('title'), 'total_found': result.get('total_found'), 'returned': result.get('returned'), 'results': result.get('results'), 'summary': result.get('summary'), 'error': result.get('error')})}\n\n"
                        conversation.append({
                            "role": "tool",
                            "content": json.dumps(result, ensure_ascii=False),
                        })

        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    file_bytes = await file.read()
    fname = file.filename or "upload"
    mime = file.content_type or ""

    loop = asyncio.get_event_loop()

    if mime.startswith("video/") or fname.lower().endswith((".mp4", ".mov", ".avi", ".webm", ".mkv")):
        result = await loop.run_in_executor(
            None,
            extract_video_frames,
            file_bytes,
            fname,
            settings.max_video_frames,
            settings.frame_interval_seconds,
        )
    else:
        result = await loop.run_in_executor(None, process_image, file_bytes, fname)

    return result
