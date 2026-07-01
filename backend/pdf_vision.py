"""PDF text extraction via a vision-capable Ollama model (e.g. Qwen VL).

Parallel-pages pattern: render each PDF page to an image, run OCR-style
extraction on every page concurrently, then join.
"""

import asyncio
import base64
from pathlib import Path

import fitz  # PyMuPDF

from agents._ollama import call_chat
from settings import settings

_RENDER_DPI = 200

_EXTRACT_SYSTEM = (Path(__file__).parent / "prompts" / "emergency" / "pdf-ocr-system.md").read_text()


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
    msg = await call_chat(
        native_url=settings.ollama_native_url,
        model=settings.vision_model,
        messages=[
            {"role": "system", "content": _EXTRACT_SYSTEM},
            {
                "role": "user",
                "content": f"Page {page_num}/{total}. Transcribe all text from this image.",
                "images": [b64],
            },
        ],
        num_ctx=8192,
        timeout=180,
    )
    content = (msg.get("content") or "").strip()
    if not content or "NOTHING_RELEVANT" in content:
        return ""
    return content


async def extract_pdf_text(file_bytes: bytes, filename: str) -> str:
    """Render every page of the PDF and OCR it via the vision model, in parallel."""
    pages = _render_pdf_pages(file_bytes)
    if not pages:
        return ""

    results = await asyncio.gather(
        *[_extract_page_text(img, i + 1, len(pages)) for i, img in enumerate(pages)],
        return_exceptions=True,
    )

    parts = []
    for i, r in enumerate(results):
        if isinstance(r, str) and r.strip():
            parts.append(f"--- Page {i + 1} ---\n{r.strip()}")

    return "\n\n".join(parts)
