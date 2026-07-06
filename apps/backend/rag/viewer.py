"""
Standalone web viewer for the lex.uz vector store.

Read/inspect the ChromaDB collection built by the ingestion pipeline: browse
documents and their article chunks as text, run semantic-search tests with
scores (via RAG.search, same retrieval path the chat model's `lex` tool
uses), see store stats, and delete a document's chunks.

Run:  cd apps/backend && .venv/bin/python bin/rag.py
Then open http://localhost:8001
"""

import html
import re
from collections import Counter
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel

from rag.rag import RAG, get_vectorstore
from settings import settings

app = FastAPI(title="Lex vector store viewer")


# ---------------------------------------------------------------------------
# JSON API response models (for the React store-viewer app) — flat, no
# aliasing, matching backend/schemas.py's style.
# ---------------------------------------------------------------------------

class CategoryCount(BaseModel):
    name: str
    count: int


class StatsResponse(BaseModel):
    doc_count: int
    chunk_count: int
    categories: list[CategoryCount]
    disk_bytes: int


class DocumentSummary(BaseModel):
    doc_id: str
    doc_title: str
    category: str
    validity: str
    status: str
    chunk_count: int


class ChunkOut(BaseModel):
    chunk_id: str
    article: str
    article_title: str
    chapter: str
    text: str


class DocumentDetail(BaseModel):
    doc_id: str
    doc_title: str
    url: str
    chunk_count: int
    chunks: list[ChunkOut]


class SearchHit(BaseModel):
    id: str
    score: float
    text: str
    doc_id: str
    doc_title: str
    article: str
    article_title: str
    chapter: str
    url: str
    date_from: str
    date_to: str
    validity: str
    status: str
    doc_type: str


class SearchResponse(BaseModel):
    query: str
    threshold: float
    hits: list[SearchHit]


class DeleteResponse(BaseModel):
    deleted: str

_PAGE = """<!DOCTYPE html>
<html lang="uz">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
body{{margin:0;padding:2rem;font:15px/1.6 -apple-system,system-ui,sans-serif;background:#f6f7f9;color:#1a1a1a;max-width:62rem;margin-inline:auto;}}
h1{{font-size:1.3rem}} h2{{font-size:1.05rem;margin-top:2rem}}
a{{color:#0b57d0;text-decoration:none}} a:hover{{text-decoration:underline}}
table{{border-collapse:collapse;width:100%;background:#fff;border-radius:8px;overflow:hidden;box-shadow:0 1px 2px rgba(0,0,0,.07)}}
th,td{{text-align:left;padding:.5rem .75rem;border-bottom:1px solid #eee;vertical-align:top}}
th{{background:#fafafa;font-weight:600;font-size:.8rem;color:#555}}
.chunk{{background:#fff;border-radius:8px;padding:1rem 1.25rem;margin:.75rem 0;box-shadow:0 1px 2px rgba(0,0,0,.07);white-space:pre-wrap}}
.meta{{font-size:.75rem;color:#777;margin-bottom:.5rem}}
.score{{font-variant-numeric:tabular-nums;font-weight:600}}
.low{{color:#b00}} .ok{{color:#0a7a2f}}
.stats{{display:flex;gap:1rem;flex-wrap:wrap;margin:1rem 0}}
.stat{{background:#fff;border-radius:8px;padding:.75rem 1.25rem;box-shadow:0 1px 2px rgba(0,0,0,.07)}}
.stat b{{display:block;font-size:1.3rem}}
input[type=text]{{width:60%;padding:.5rem .75rem;border:1px solid #ccc;border-radius:6px;font-size:1rem}}
button{{padding:.5rem 1rem;border:0;border-radius:6px;background:#0b57d0;color:#fff;font-size:.95rem;cursor:pointer}}
button.danger{{background:#b3261e}}
form.inline{{display:inline}}
.crumb{{font-size:.85rem;margin-bottom:1rem}}
</style>
</head>
<body>
{body}
</body>
</html>"""


def _render(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(_PAGE.format(title=html.escape(title), body=body))


def _article_sort_key(meta: dict) -> tuple:
    art = meta.get("article") or ""
    if not art:
        return (0, 0, 0)  # preamble first
    nums = [int(n) for n in re.findall(r"\d+", art)] or [0]
    return (1, nums[0], nums[1] if len(nums) > 1 else 0)


def _all_metadatas() -> list[dict]:
    col = get_vectorstore()._collection
    return col.get(include=["metadatas"])["metadatas"] or []


def _doc_index() -> tuple[dict[str, dict], Counter]:
    """{doc_id: first-seen metadata} and a doc_id -> chunk-count Counter."""
    by_doc: dict[str, dict] = {}
    counts: Counter = Counter()
    for m in _all_metadatas():
        doc_id = m.get("doc_id", "")
        counts[doc_id] += 1
        by_doc.setdefault(doc_id, m)
    return by_doc, counts


def _stats_summary() -> dict:
    metas = _all_metadatas()
    doc_ids = {m.get("doc_id", "") for m in metas}
    cat_counts: Counter = Counter(m.get("category", "") for m in metas)
    db_size = sum(f.stat().st_size for f in Path(settings.chroma_dir).rglob("*") if f.is_file())
    return {
        "doc_count": len(doc_ids),
        "chunk_count": len(metas),
        "categories": [{"name": c, "count": n} for c, n in cat_counts.most_common()],
        "disk_bytes": db_size,
    }


def _doc_chunks(doc_id: str) -> list[tuple[str, str, dict]] | None:
    """Sorted (chunk_id, text, metadata) triples for a document, or None if not found."""
    col = get_vectorstore()._collection
    res = col.get(where={"doc_id": doc_id}, include=["documents", "metadatas"])
    if not res["ids"]:
        return None
    return sorted(
        zip(res["ids"], res["documents"], res["metadatas"]),
        key=lambda e: (_article_sort_key(e[2]), e[0]),
    )


@app.get("/", response_class=HTMLResponse)
def home():
    by_doc, counts = _doc_index()
    stats_data = _stats_summary()

    stats = f"""
    <div class="stats">
      <div class="stat"><b>{stats_data['doc_count']}</b>hujjatlar</div>
      <div class="stat"><b>{stats_data['chunk_count']}</b>chunklar</div>
      {"".join(f'<div class="stat"><b>{c["count"]}</b>{html.escape(c["name"] or "?")}</div>' for c in stats_data['categories'])}
      <div class="stat"><b>{stats_data['disk_bytes'] / 1e6:.0f} MB</b>diskda</div>
    </div>"""

    rows = []
    for doc_id, m in sorted(by_doc.items(), key=lambda kv: kv[1].get("doc_title", "")):
        rows.append(
            f"<tr><td><a href='/doc/{html.escape(doc_id)}'>{html.escape(m.get('doc_title', doc_id))}</a></td>"
            f"<td>{html.escape(m.get('category', ''))}</td>"
            f"<td>{html.escape(m.get('validity', '') or '—')}</td>"
            f"<td>{html.escape(m.get('status', ''))}</td>"
            f"<td>{counts[doc_id]}</td>"
            f"<td><form class='inline' method='post' action='/delete/{html.escape(doc_id)}' "
            f"onsubmit=\"return confirm('Ushbu hujjatning barcha chunklari o‘chirilsinmi?')\">"
            f"<button class='danger'>o‘chirish</button></form></td></tr>"
        )

    body = f"""
    <h1>Lex vector store — {html.escape(settings.chroma_collection)}</h1>
    {stats}
    <h2>Semantik qidiruv</h2>
    <form method="get" action="/search">
      <input type="text" name="q" placeholder="masalan: yillik mehnat ta’tili muddati" required>
      <input type="date" name="date" title="Shu sanada amalda bo'lgan hujjatlardan qidirish">
      <button>Qidirish</button>
    </form>
    <h2>Hujjatlar</h2>
    <table>
      <tr><th>Hujjat</th><th>Kategoriya</th><th>Amal qilish davri</th><th>Holat</th><th>Chunklar</th><th></th></tr>
      {''.join(rows)}
    </table>"""
    return _render("Lex vector store", body)


@app.get("/doc/{doc_id:path}", response_class=HTMLResponse)
def doc_view(doc_id: str):
    entries = _doc_chunks(doc_id)
    if entries is None:
        return _render("Topilmadi", "<p>Hujjat topilmadi. <a href='/'>← ortga</a></p>")

    title = entries[0][2].get("doc_title", doc_id)

    chunks_html = []
    for chunk_id, text, meta in entries:
        label = f"{meta['article']}-modda" if meta.get("article") else "muqaddima"
        chunks_html.append(
            f"<div class='chunk'><div class='meta'>{html.escape(chunk_id)} · {html.escape(label)}"
            f"{' · ' + html.escape(meta['chapter']) if meta.get('chapter') else ''}</div>"
            f"{html.escape(text)}</div>"
        )

    body = f"""
    <div class="crumb"><a href="/">← barcha hujjatlar</a></div>
    <h1>{html.escape(title)}</h1>
    <p class="meta">{len(entries)} chunk ·
      <a href="{html.escape(entries[0][2].get('url', ''))}" target="_blank" rel="noreferrer">lex.uz da ochish</a></p>
    {''.join(chunks_html)}"""
    return _render(title, body)


@app.get("/search", response_class=HTMLResponse)
async def search(q: str = "", k: int = 12, date: str = ""):
    hits = await RAG().search(q, date=date or None, top_k=k)

    threshold = settings.lex_score_threshold
    rows = []
    for hit in hits:
        cls = "ok" if hit["score"] >= threshold else "low"
        label = f"{hit['article']}-modda" if hit.get("article") else "muqaddima"
        text = hit["text"]
        rows.append(
            f"<tr><td class='score {cls}'>{hit['score']:.3f}</td>"
            f"<td><a href='/doc/{html.escape(hit.get('doc_id', ''))}'>{html.escape(hit.get('doc_title', ''))}</a><br>"
            f"<span class='meta'>{html.escape(label)} {html.escape(hit.get('article_title', ''))} · {html.escape(hit.get('validity', ''))}</span></td>"
            f"<td>{html.escape(text[:400])}{'…' if len(text) > 400 else ''}</td></tr>"
        )

    body = f"""
    <div class="crumb"><a href="/">← ortga</a></div>
    <h1>Qidiruv: {html.escape(q)}</h1>
    <p class="meta">threshold = {threshold} — yashil ball undan yuqori (agentga uzatiladi), qizil — filtrlab tashlanadi.
      Sana berilsa, faqat o'sha sanada amalda bo'lgan hujjatlardan qidiriladi.</p>
    <form method="get" action="/search">
      <input type="text" name="q" value="{html.escape(q)}" required>
      <input type="date" name="date" value="{html.escape(date)}" title="Shu sanada amalda bo'lgan hujjatlardan qidirish">
      <button>Qidirish</button>
    </form>
    <table style="margin-top:1rem">
      <tr><th>Ball</th><th>Modda</th><th>Matn</th></tr>
      {''.join(rows)}
    </table>"""
    return _render(f"Qidiruv: {q}", body)


@app.post("/delete/{doc_id:path}")
def delete_doc(doc_id: str):
    col = get_vectorstore()._collection
    col.delete(where={"doc_id": doc_id})
    return RedirectResponse("/", status_code=303)


# ---------------------------------------------------------------------------
# JSON API — same data as the HTML pages above, for the React store-viewer
# app (apps/store-viewer). No CORS middleware: the React dev server proxies
# /api to this app, so requests are same-origin from the browser's view.
# ---------------------------------------------------------------------------

@app.get("/api/stats", response_model=StatsResponse)
def api_stats():
    return StatsResponse(**_stats_summary())


@app.get("/api/documents", response_model=list[DocumentSummary])
def api_documents():
    by_doc, counts = _doc_index()
    return [
        DocumentSummary(
            doc_id=doc_id,
            doc_title=m.get("doc_title", doc_id),
            category=m.get("category", ""),
            validity=m.get("validity", ""),
            status=m.get("status", ""),
            chunk_count=counts[doc_id],
        )
        for doc_id, m in sorted(by_doc.items(), key=lambda kv: kv[1].get("doc_title", ""))
    ]


@app.get("/api/documents/{doc_id:path}", response_model=DocumentDetail)
def api_document_detail(doc_id: str):
    entries = _doc_chunks(doc_id)
    if entries is None:
        raise HTTPException(status_code=404, detail="Document not found")
    _, _, first_meta = entries[0]
    return DocumentDetail(
        doc_id=doc_id,
        doc_title=first_meta.get("doc_title", doc_id),
        url=first_meta.get("url", ""),
        chunk_count=len(entries),
        chunks=[
            ChunkOut(
                chunk_id=chunk_id,
                article=meta.get("article", ""),
                article_title=meta.get("article_title", ""),
                chapter=meta.get("chapter", ""),
                text=text,
            )
            for chunk_id, text, meta in entries
        ],
    )


@app.get("/api/search", response_model=SearchResponse)
async def api_search(q: str = "", k: int = 12, date: str = ""):
    hits = await RAG().search(q, date=date or None, top_k=k)
    return SearchResponse(query=q, threshold=settings.lex_score_threshold, hits=hits)


@app.delete("/api/documents/{doc_id:path}", response_model=DeleteResponse)
def api_delete_document(doc_id: str):
    col = get_vectorstore()._collection
    col.delete(where={"doc_id": doc_id})
    return DeleteResponse(deleted=doc_id)
