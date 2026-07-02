"""
Ingest lex.uz legal documents into the ChromaDB vector store.

Lists every document in the Konstitutsiya and Kodekslar categories, fetches
each document's full text, splits it into per-article chunks, embeds them
with the configured Ollama embedding model, and upserts into the collection
used by agents/lex_agent.py for retrieval.

Usage:
    cd backend && .venv/bin/python ingest_lex.py [--reset] [--limit N]
                    [--category Konstitutsiya|Kodekslar] [--batch-size N]

Re-runs are idempotent: chunk ids are deterministic and each document's stale
chunks are deleted before its fresh ones are upserted.
"""

import argparse
import asyncio
import json
import logging
import re
from pathlib import Path

import chromadb
import httpx
from bs4 import BeautifulSoup

from lex_rag import embed_texts, get_collection
from settings import settings

logger = logging.getLogger("ingest_lex")

_CATEGORY_FFORM = {
    "Konstitutsiya": 4131,
    "Kodekslar": 3964,
}

# ---------------------------------------------------------------------------
# lex.uz HTTP layer — document listing and fetch (scraping, no LLM)
# ---------------------------------------------------------------------------

BASE_URL = "https://lex.uz"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "uz,en;q=0.9",
}

# CSS classes that carry actual document content (from lex.uz HTML structure)
_CONTENT_CLASSES = {
    "ACCEPTING_BODY", "ACT_FORM", "ACT_TITLE", "GRIF_PARLAMENT",
    "ACT_TEXT", "CLAUSE", "CLAUSE_TITLE", "CLAUSE_DEFAULT",
    "ARTICLE", "PARAGRAPH", "SUBPARAGRAPH",
    "SIGNATURE", "ACT_ESSENTIAL_ELEMENTS",
    "TEXT_HEADER_DEFAULT",  # chapter/section headings ("I bob", "II bo'lim")
}

# lex.uz's /search/nat endpoint is a full-text search filtered by fform_id, not a
# pure category browse — it still needs a `query` term that actually matches titles
# in that category, or it returns zero rows.
_CATEGORY_SEARCH_TERM = {
    4131: "konstitutsiya",  # Konstitutsiya
    3964: "kodeks",  # Kodekslar
}


def _parse_rows(soup: BeautifulSoup) -> list[dict]:
    """Extract document rows from a lex.uz search results page."""
    results = []
    for row in soup.select("tr.dd-table__main-item"):
        link = row.select_one("a.lx_link[href*=\"/docs/\"]")
        if not link:
            continue
        href = link.get("href", "")
        doc_id = href.split("/docs/")[-1].split("?")[0].strip("/")
        title = link.get_text(strip=True)

        badge = row.select_one(".badge")
        badge_text = badge.get_text(strip=True) if badge else ""

        date_str = ""
        m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", badge_text)
        if m:
            date_str = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"

        reg_num = ""
        m2 = re.search(r"([\w’ʼ\-]+\-son)\b", badge_text)
        if m2:
            reg_num = m2.group(1)

        doc_type = badge_text.split(",")[0].strip() if badge_text else ""

        status = "unknown"
        status_icon = row.select_one("span.lx_act_state i")
        if status_icon:
            classes = " ".join(status_icon.get("class") or [])
            if "status_code_y" in classes:
                status = "active"
            elif "status_code_r" in classes:
                status = "repealed"
            elif "status_code_n" in classes:
                status = "not_in_force"

        results.append({
            "doc_id": doc_id,
            "title": title,
            "date": date_str,
            "reg_num": reg_num,
            "doc_type": doc_type,
            "status": status,
            "url": f"{BASE_URL}{href}",
        })
    return results


async def list_lex_documents(fform_id: int) -> dict:
    """
    List ALL documents in a lex.uz category by fform_id.

    Fetches page 1 via GET, then uses ASP.NET postback to retrieve subsequent
    pages, collecting every document in the category.

    Returns dict with: total_found, results (list of dicts with doc_id, title, date, status, url).
    """
    search_term = _CATEGORY_SEARCH_TERM.get(fform_id, "kodeks")
    base_url = f"{BASE_URL}/uz/search/nat?query={search_term}&fform_id={fform_id}"

    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            resp = await client.get(base_url, headers=HEADERS)
            resp.raise_for_status()
            html = resp.text
            soup = BeautifulSoup(html, "lxml")

            m = re.search(r"([\d\s]+)\s+hujjat\s+topildi", html)
            total = int(m.group(1).replace(" ", "")) if m else 0

            docs: dict[str, dict] = {}
            for doc in _parse_rows(soup):
                docs[doc["doc_id"]] = doc

            vs_tag = soup.find("input", {"id": "__VIEWSTATE"})
            vsg_tag = soup.find("input", {"id": "__VIEWSTATEGENERATOR"})
            viewstate = vs_tag["value"] if vs_tag else ""
            viewstate_gen = vsg_tag["value"] if vsg_tag else ""

            # Fetch remaining pages via ASP.NET postback
            page = 2
            while len(docs) < total and viewstate:
                form_data = {
                    "__VIEWSTATE": viewstate,
                    "__VIEWSTATEGENERATOR": viewstate_gen,
                    "__EVENTTARGET": "ucFoundActsControl$lblpage",
                    "__EVENTARGUMENT": str(page),
                }
                resp2 = await client.post(base_url, data=form_data, headers={
                    **HEADERS,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Referer": base_url,
                })
                soup2 = BeautifulSoup(resp2.text, "lxml")
                new_docs = _parse_rows(soup2)
                if not new_docs:
                    break
                for doc in new_docs:
                    docs[doc["doc_id"]] = doc
                # Update viewstate for next postback
                vs2 = soup2.find("input", {"id": "__VIEWSTATE"})
                if vs2:
                    viewstate = vs2["value"]
                page += 1

    except Exception as e:
        logger.exception("list_lex_documents failed (fform_id=%s)", fform_id)
        return {"error": str(e), "total_found": 0, "results": []}

    all_docs = list(docs.values())
    return {"total_found": total, "results": all_docs}


async def read_lex_uz_document(doc_id: str) -> dict:
    """
    Fetch a lex.uz document and return its full text.

    Returns dict with: doc_id, title, url, full_text, total_chars.
    """
    url = f"{BASE_URL}/uz/docs/{doc_id}"

    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            resp = await client.get(url, headers=HEADERS)
            resp.raise_for_status()
    except Exception as e:
        logger.exception("read_lex_uz_document failed (doc_id=%s)", doc_id)
        return {"error": str(e), "doc_id": doc_id, "url": url}

    soup = BeautifulSoup(resp.text, "lxml")
    cont = soup.find("div", id="divCont")

    if not cont:
        return {"error": "Document not found or unsupported format", "doc_id": doc_id, "url": url}

    # Remove tooltip overlays and hidden elements
    for el in cont.find_all("div", class_=re.compile(r"lx_elem[23]")):
        el.decompose()
    for el in cont.find_all(style=re.compile(r"display\s*:\s*none")):
        el.decompose()

    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""

    # Validity dates: docHeader carries the effective-from date; repealed
    # documents additionally show an act_warning banner with the repeal date.
    effective_from = ""
    for item in soup.select(".docHeader__item"):
        label = item.select_one(".docHeader__item-label")
        value = item.select_one(".docHeader__item-value")
        if label and value and "Kuchga kirish" in label.get_text():
            effective_from = _to_iso(value.get_text(strip=True))
            break

    repeal_date = ""
    banner = ""
    warning = soup.select_one("div.act_warning")
    if warning:
        banner = " ".join(warning.get_text(separator=" ", strip=True).split())
        m = re.search(r"kuchini yo[^\d]*(\d{2}\.\d{2}\.\d{4})", banner, re.IGNORECASE)
        if m:
            repeal_date = _to_iso(m.group(1))

    # Revision dates: lex.uz links amended passages to historical snapshots via
    # ?ONDATE=dd.mm.yyyy — the set of those dates is the doc's revision history
    # (snapshots exist ONLY at these dates; arbitrary ONDATE values 404).
    revision_dates = sorted({
        _to_iso(d) for d in re.findall(r"ONDATE=(\d{2}\.\d{2}\.\d{4})", resp.text)
    } - {""})

    parts = []
    seen: set[str] = set()
    for div in cont.find_all(True, recursive=True):
        css = set(div.get("class") or [])
        if css & _CONTENT_CLASSES:
            text = " ".join(div.get_text(separator=" ", strip=True).split())
            if text and text not in seen:
                parts.append(text)
                seen.add(text)

    if not parts:
        parts = [cont.get_text(separator="\n", strip=True)]

    full_text = "\n\n".join(parts)

    return {
        "doc_id": doc_id,
        "title": title,
        "url": url,
        "full_text": full_text,
        "total_chars": len(full_text),
        "effective_from": effective_from,
        "repeal_date": repeal_date,
        "banner": banner,
        "revision_dates": revision_dates,
    }


def _to_iso(date_str: str) -> str:
    """'30.04.2023' → '2023-04-30'; '' on mismatch."""
    m = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", date_str.strip())
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""


def _date_num(iso: str, default: int) -> int:
    """'2023-04-30' → 20230430; `default` when empty/unknown."""
    return int(iso.replace("-", "")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso or "") else default

# "1-modda." / "60-1-modda" (inserted articles) at the start of a text block
_ARTICLE_RE = re.compile(r"^(\d+(?:-\d+)?)\s*-\s*modda\b\.?\s*(.*)", re.IGNORECASE)
# Chapter/section headings: "I bob", "5-bob", "II bo'lim" ...
# (apostrophe class covers all variants used on lex.uz: ʻ U+02BB, ‘ ’ ' ʼ `)
_SECTION_RE = re.compile(r"^(?:[IVXLC]+|\d+)\s*(?:-\s*)?(?:bob|bo[ʻ‘’'ʼ`]lim)\b", re.IGNORECASE)

MAX_CHUNK_CHARS = 3500
OVERLAP = 300


def _split_text(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split oversized text at paragraph boundaries with overlap."""
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + max_chars
        if end >= len(text):
            chunks.append(text[start:])
            break
        cut = text.rfind("\n\n", start, end)
        if cut <= start:
            cut = end
        chunks.append(text[start:cut])
        start = max(start + 1, cut - overlap)
    return [c for c in chunks if c.strip()]


def split_articles(full_text: str) -> list[dict]:
    """
    Split a document's full_text into article units.

    Returns [{"article": "125" | "", "article_title": str, "chapter": str, "text": str}].
    Text before the first article header becomes one preamble unit (article="").
    """
    units: list[dict] = []
    section = ""  # bo'lim — names the tax/institution ("... Qo'shilgan qiymat solig'i")
    bob = ""      # bob — names the topic within it ("35-bob. Soliq stavkalari")
    current: dict | None = None
    preamble_blocks: list[str] = []

    def flush():
        nonlocal current
        if current and current["text"].strip():
            units.append(current)
        current = None

    for block in full_text.split("\n\n"):
        block = block.strip()
        if not block:
            continue

        m = _ARTICLE_RE.match(block)
        if m:
            flush()
            current = {
                "article": m.group(1),
                "article_title": m.group(2).strip(),
                "chapter": " — ".join(s for s in (section, bob) if s),
                "text": "",
            }
            continue

        if _SECTION_RE.match(block):
            flush()
            # Keep the full bo'lim → bob hierarchy: a bob alone ("Soliq
            # stavkalari") doesn't say WHICH tax — that lives in the bo'lim.
            if re.search(r"bo[ʻ‘’'ʼ`]lim\b", block[:40], re.IGNORECASE):
                section, bob = block, ""
            else:
                bob = block
            continue

        if current is not None:
            current["text"] += ("\n\n" if current["text"] else "") + block
        else:
            preamble_blocks.append(block)

    flush()

    if preamble_blocks:
        units.insert(0, {
            "article": "",
            "article_title": "",
            "chapter": "",
            "text": "\n\n".join(preamble_blocks),
        })

    return units


def build_chunks(doc: dict, units: list[dict]) -> tuple[list[str], list[str], list[dict]]:
    """Expand article units into (ids, texts, metadatas) ready for upsert."""
    ids: list[str] = []
    texts: list[str] = []
    metas: list[dict] = []

    date_from = doc.get("date_from", "")
    date_to = doc.get("date_to", "")
    # 99999999 = still in force; 0 in date_to_num = validity unknown → never retrieved
    date_from_num = _date_num(date_from, 0)
    date_to_num = _date_num(date_to, 99999999) if date_to != "unknown" else 0
    validity = f"{date_from or '????'} → {date_to if date_to and date_to != 'unknown' else 'hozirgacha'}"

    for unit in units:
        article = unit["article"]
        label = f"{article}-modda" if article else "muqaddima"
        parts = (
            _split_text(unit["text"], MAX_CHUNK_CHARS, OVERLAP)
            if len(unit["text"]) > MAX_CHUNK_CHARS
            else [unit["text"]]
        )
        for part_idx, part in enumerate(parts):
            header = "\n".join(
                s for s in (
                    doc["title"],
                    f"[Amal qilish davri: {validity}]",
                    unit["chapter"],
                    f"{label}. {unit['article_title']}".strip(". "),
                ) if s
            )
            ids.append(f"{doc['doc_id']}:{article or 'preamble'}:{part_idx}")
            texts.append(f"{header}\n\n{part}")
            metas.append({
                "doc_id": doc["doc_id"],
                "doc_title": doc["title"],
                "article": article,
                "article_title": unit["article_title"],
                "chapter": unit["chapter"],
                "url": doc.get("url", ""),
                "date_from": date_from,
                "date_from_num": date_from_num,
                "date_to": date_to if date_to != "unknown" else "",
                "date_to_num": date_to_num,
                "validity": validity,
                "status": doc.get("status", ""),
                "doc_type": doc.get("doc_type", ""),
                "reg_num": doc.get("reg_num", ""),
                "category": doc.get("category", ""),
            })

    return ids, texts, metas


def save_revisions(revisions: dict[str, list[str]]) -> None:
    """Merge {doc_id: [iso revision dates]} into chroma_dir/revisions.json."""
    path = Path(settings.chroma_dir) / "revisions.json"
    existing: dict[str, list[str]] = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text())
        except Exception:
            pass
    existing.update(revisions)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, ensure_ascii=False, indent=1))
    logger.info("revisions.json updated: %d documents", len(existing))


def _norm_title(title: str) -> str:
    """Normalize a doc title for successor matching: apostrophes, 'ning', punctuation."""
    t = title.lower()
    t = re.sub(r"[ʻʼ'’`]", "", t)
    t = t.replace("respublikasining", "respublikasi")
    t = re.sub(r"\([^)]*\)", "", t)  # "(birinchi qism)" etc.
    return re.sub(r"[^a-z0-9а-яё]", "", t)


def resolve_validity(docs: list[dict]) -> None:
    """
    Fill each doc's date_from / date_to in place.

    - date_from: the page's "Kuchga kirish sanasi".
    - date_to: the act_warning repeal date; for non-active docs without one
      (e.g. the old Constitution: "yangi tahrirda qabul qilingan"), fall back
      to the successor's date_from — the same-titled doc that came into force
      later. Unresolvable non-active docs get date_to="unknown" (excluded
      from retrieval, reported in the summary).
    """
    for doc in docs:
        doc["date_from"] = doc.get("effective_from", "")
        doc["date_to"] = doc.get("repeal_date", "")

    for doc in docs:
        if doc["date_to"] or doc.get("status") == "active":
            continue
        norm = _norm_title(doc["title"])
        successors = [
            d["date_from"] for d in docs
            if d is not doc and d["date_from"] and _norm_title(d["title"]) == norm
            and (not doc["date_from"] or d["date_from"] > doc["date_from"])
        ]
        if successors:
            doc["date_to"] = min(successors)
            logger.info(
                "  %s: repeal date resolved from successor → %s", doc["doc_id"], doc["date_to"]
            )
        else:
            doc["date_to"] = "unknown"
            logger.warning(
                "  %s (%s): non-active but no repeal date found — EXCLUDED from retrieval",
                doc["doc_id"], doc["title"][:50],
            )


async def ingest_document(col, doc: dict, raw: dict, batch_size: int) -> int:
    """Chunk, embed and upsert one pre-fetched document. Returns chunk count."""
    units = split_articles(raw.get("full_text", ""))
    if not units:
        raise RuntimeError("no article units extracted")

    ids, texts, metas = build_chunks(doc, units)

    embeddings: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        embeddings.extend(await embed_texts(texts[i:i + batch_size]))

    await asyncio.to_thread(col.delete, where={"doc_id": doc["doc_id"]})
    for i in range(0, len(ids), 500):  # keep upsert payloads modest
        await asyncio.to_thread(
            col.upsert,
            ids=ids[i:i + 500],
            embeddings=embeddings[i:i + 500],
            documents=texts[i:i + 500],
            metadatas=metas[i:i + 500],
        )

    n_articles = sum(1 for u in units if u["article"])
    logger.info(
        "%s [%s → %s] — %d articles, %d chunks",
        doc["title"], doc.get("date_from") or "????",
        doc.get("date_to") or "hozirgacha", n_articles, len(ids),
    )
    return len(ids)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--limit", type=int, default=None, help="max documents per category")
    parser.add_argument("--reset", action="store_true", help="drop the collection first")
    parser.add_argument("--category", choices=list(_CATEGORY_FFORM), default=None,
                        help="ingest only this category (default: all)")
    parser.add_argument("--batch-size", type=int, default=16, help="embedding batch size")
    parser.add_argument("--revisions-only", action="store_true",
                        help="only refresh revisions.json for already-ingested docs (no embedding)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if args.revisions_only:
        col = get_collection()
        metas = col.get(include=["metadatas"])["metadatas"] or []
        doc_ids = sorted({m["doc_id"] for m in metas})
        logger.info("refreshing revision dates for %d stored documents ...", len(doc_ids))
        revisions: dict[str, list[str]] = {}
        for idx, doc_id in enumerate(doc_ids, 1):
            raw = await read_lex_uz_document(doc_id)
            if "error" in raw:
                logger.error("[%d/%d] FAILED %s: %s", idx, len(doc_ids), doc_id, raw["error"])
                continue
            revisions[doc_id] = raw.get("revision_dates", [])
            logger.info("[%d/%d] %s — %d revisions", idx, len(doc_ids), doc_id, len(revisions[doc_id]))
        save_revisions(revisions)
        return

    if args.reset:
        client = chromadb.PersistentClient(path=settings.chroma_dir)
        try:
            client.delete_collection(settings.chroma_collection)
            logger.info("collection %r dropped", settings.chroma_collection)
        except Exception:
            pass
        get_collection.cache_clear()

    col = get_collection()

    categories = [args.category] if args.category else list(_CATEGORY_FFORM)
    total_chunks = 0
    ok = 0
    failed: list[str] = []

    unresolved: list[str] = []

    for category in categories:
        listing = await list_lex_documents(_CATEGORY_FFORM[category])
        if listing.get("error"):
            logger.error("listing %s failed: %s", category, listing["error"])
            continue

        # ALL documents — including repealed ones; retrieval filters by
        # validity range so historical questions hit the right edition.
        docs = listing["results"]
        if args.limit:
            docs = docs[:args.limit]
        logger.info("== %s: %d documents to ingest ==", category, len(docs))

        # Phase 1: fetch every document (text + dates) so repeal dates missing
        # from a page can be resolved from its successor's effective date.
        raws: dict[str, dict] = {}
        for idx, doc in enumerate(docs, 1):
            doc["category"] = category
            logger.info("[%d/%d] fetching %s ...", idx, len(docs), doc["doc_id"])
            raw = await read_lex_uz_document(doc["doc_id"])
            if "error" in raw:
                failed.append(f"{doc['doc_id']} ({doc['title'][:60]}): {raw['error']}")
                logger.error("[%d/%d] FAILED %s: %s", idx, len(docs), doc["doc_id"], raw["error"])
                continue
            doc["effective_from"] = raw.get("effective_from", "")
            doc["repeal_date"] = raw.get("repeal_date", "")
            raws[doc["doc_id"]] = raw

        fetched = [d for d in docs if d["doc_id"] in raws]
        resolve_validity(fetched)
        save_revisions({d["doc_id"]: raws[d["doc_id"]].get("revision_dates", []) for d in fetched})
        unresolved.extend(
            f"{d['doc_id']} ({d['title'][:60]})" for d in fetched if d["date_to"] == "unknown"
        )

        # Phase 2: chunk, embed, upsert.
        for idx, doc in enumerate(fetched, 1):
            try:
                total_chunks += await ingest_document(col, doc, raws[doc["doc_id"]], args.batch_size)
                ok += 1
            except Exception as exc:
                failed.append(f"{doc['doc_id']} ({doc['title'][:60]}): {exc}")
                logger.error("[%d/%d] FAILED %s: %s", idx, len(fetched), doc["doc_id"], exc)

    logger.info(
        "\nDone: %d documents ingested, %d chunks in collection %r (%d total), %d failed",
        ok, total_chunks, settings.chroma_collection, col.count(), len(failed),
    )
    for f in failed:
        logger.info("  failed: %s", f)
    for u in unresolved:
        logger.warning("  validity unresolved (excluded from retrieval): %s", u)


if __name__ == "__main__":
    asyncio.run(main())
