"""
Historical revision snapshots of lex.uz documents (ONDATE patching).

The vector store holds each document's live consolidated text, which is wrong
for dates before later amendments. lex.uz serves per-revision snapshots at
`/uz/docs/{id}?ONDATE=dd.mm.yyyy 00` — but only at the document's actual
revision dates (arbitrary dates 404). ingest_lex.py records those dates in
chroma_dir/revisions.json; this module picks the right revision for a query
date, fetches its snapshot once (disk-cached), and returns per-article text.
"""

import functools
import json
import logging
from pathlib import Path

import httpx

from settings import settings

logger = logging.getLogger(__name__)

_SNAPSHOT_TIMEOUT = 20  # seconds per ONDATE fetch


@functools.lru_cache(maxsize=1)
def load_revisions() -> dict[str, list[str]]:
    path = Path(settings.chroma_dir) / "revisions.json"
    if not path.exists():
        logger.warning("revisions.json missing — run `python ingest_lex.py --revisions-only`")
        return {}
    try:
        return json.loads(path.read_text())
    except Exception:
        logger.exception("failed to read revisions.json")
        return {}


def pick_revision(doc_id: str, date: str) -> str | None:
    """Latest known revision date <= `date` (ISO), or None."""
    revs = [r for r in load_revisions().get(doc_id, []) if r <= date]
    return max(revs) if revs else None


def needs_patch(doc_id: str, date: str) -> bool:
    """True when the doc's text changed after `date` — the stored (live)
    consolidation is then historically wrong for that date."""
    return any(r > date for r in load_revisions().get(doc_id, []))


async def get_snapshot_articles(doc_id: str, rev: str) -> dict[str, dict]:
    """
    Article map {article_no: {"article_title", "text"}} of `doc_id` as of
    revision `rev` (ISO). Fetched once from lex.uz, then served from
    chroma_dir/ondate_cache/.
    """
    cache_dir = Path(settings.chroma_dir) / "ondate_cache"
    cache_file = cache_dir / f"{doc_id}_{rev}.json"
    if cache_file.exists():
        try:
            return json.loads(cache_file.read_text())
        except Exception:
            pass

    # Local imports — ingest_lex imports httpx/bs4 heavy parsing we reuse
    from ingest_lex import BASE_URL, HEADERS, _CONTENT_CLASSES, split_articles
    from bs4 import BeautifulSoup
    import re

    ondate = f"{rev[8:10]}.{rev[5:7]}.{rev[0:4]}"  # ISO -> dd.mm.yyyy
    url = f"{BASE_URL}/uz/docs/{doc_id}?ONDATE={ondate} 00"

    async with httpx.AsyncClient(timeout=_SNAPSHOT_TIMEOUT, follow_redirects=True) as client:
        resp = await client.get(url, headers=HEADERS)
        resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "lxml")
    cont = soup.find("div", id="divCont")
    if not cont:
        raise RuntimeError(f"snapshot has no content (doc={doc_id}, rev={rev})")

    for el in cont.find_all("div", class_=re.compile(r"lx_elem[23]")):
        el.decompose()
    for el in cont.find_all(style=re.compile(r"display\s*:\s*none")):
        el.decompose()

    parts: list[str] = []
    seen: set[str] = set()
    for div in cont.find_all(True, recursive=True):
        css = set(div.get("class") or [])
        if css & _CONTENT_CLASSES:
            text = " ".join(div.get_text(separator=" ", strip=True).split())
            if text and text not in seen:
                parts.append(text)
                seen.add(text)

    articles: dict[str, dict] = {}
    for unit in split_articles("\n\n".join(parts)):
        if unit["article"]:
            articles[unit["article"]] = {
                "article_title": unit["article_title"],
                "text": unit["text"],
            }

    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(articles, ensure_ascii=False))
    logger.info("snapshot cached: doc=%s rev=%s (%d articles)", doc_id, rev, len(articles))
    return articles


async def patch_hits(hits: list[dict], date: str, *, max_snapshots: int = 2) -> None:
    """
    In place: replace each hit's text with the article text as of `date`'s
    revision when the document changed after `date`. Hits that can't be
    patched get `revision_caveat=True` so the synthesis can hedge honestly.
    """
    by_doc: dict[str, list[dict]] = {}
    for h in hits:
        by_doc.setdefault(h["doc_id"], []).append(h)

    fetched = 0
    for doc_id, doc_hits in by_doc.items():
        if not needs_patch(doc_id, date):
            continue  # stored text already valid for this date
        rev = pick_revision(doc_id, date)
        if rev is None or fetched >= max_snapshots:
            for h in doc_hits:
                h["revision_caveat"] = True
            continue
        try:
            articles = await get_snapshot_articles(doc_id, rev)
            fetched += 1
        except Exception as exc:
            logger.warning("snapshot fetch failed (doc=%s rev=%s): %s", doc_id, rev, exc)
            for h in doc_hits:
                h["revision_caveat"] = True
            continue
        for h in doc_hits:
            art = articles.get(h.get("article") or "")
            if art:
                h["text"] = art["text"]
                h["article_title"] = art["article_title"] or h.get("article_title", "")
                h["revision"] = rev
            else:
                h["revision_caveat"] = True
