"""PDF text extraction via a vision-capable Ollama model (e.g. Qwen VL).

Render each PDF page to an image and OCR it, one page at a time. Pages are
processed sequentially rather than concurrently: firing every page's vision
call at once against a single Ollama instance with a limited parallel-request
slot count (commonly 1) causes requests to stall/timeout rather than queue
cleanly — confirmed empirically (a single page completes quickly in isolation,
but two concurrent calls to the same model both hang past a 600s timeout).
"""

import asyncio
import base64
import logging
from pathlib import Path

import fitz  # PyMuPDF
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from models.base.base_model import NUM_CTX
from settings import settings

logger = logging.getLogger(__name__)

_RENDER_DPI = 200
# Generous: a full-resolution page image is a large vision-model call: OCR
# extraction on CPU (no GPU acceleration) can take several minutes per page.
_EXTRACT_TIMEOUT = 600

_EXTRACT_SYSTEM = (Path(__file__).parent / "prompts" / "ocr-system.md").read_text()

# Same NUM_CTX as every other model call site — Ollama unloads/reloads a model
# whenever num_ctx differs across calls to the same model instance.
_vision_model = ChatOllama(model=settings.vision_model, num_ctx=NUM_CTX, base_url=settings.ollama_native_url)


def _render_pdf_pages(file_bytes: bytes) -> list[bytes]:
    images = []
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    try:
        for page in doc:
            pix = page.get_pixmap(dpi=_RENDER_DPI)
            images.append(pix.tobytes("png"))
    finally:
        doc.close()
    return images


async def _extract_page_text(image_bytes: bytes, page_num: int, total: int) -> str:
    b64 = base64.b64encode(image_bytes).decode()
    msg = HumanMessage(content=[
        {"type": "text", "text": f"Page {page_num}/{total}. Transcribe all text from this image."},
        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
    ])
    async with asyncio.timeout(_EXTRACT_TIMEOUT):
        response = await _vision_model.ainvoke([SystemMessage(content=_EXTRACT_SYSTEM), msg])
    content = (response.content or "").strip()
    if not content or "NOTHING_RELEVANT" in content:
        return ""
    return content


async def extract_pdf_text(file_bytes: bytes, filename: str) -> str:
    """Render every page of the PDF and OCR it via the vision model, one page at a time."""
    pages = _render_pdf_pages(file_bytes)
    if not pages:
        return ""

    parts = []
    for i, img in enumerate(pages):
        try:
            text = await _extract_page_text(img, i + 1, len(pages))
        except Exception as exc:
            logger.warning("page %d OCR extraction failed: %s", i + 1, exc)
            continue
        if text.strip():
            parts.append(f"--- Page {i + 1} ---\n{text.strip()}")

    return "\n\n".join(parts)
