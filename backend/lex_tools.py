"""HTTP layer for lex.uz — search and document fetch with no LLM involvement."""

import re
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup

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
    "ACT_TEXT", "CLAUSE", "CLAUSE_TITLE",
    "ARTICLE", "PARAGRAPH", "SUBPARAGRAPH",
    "SIGNATURE", "ACT_ESSENTIAL_ELEMENTS",
}


def _normalize_query(query: str) -> str:
    # lex.uz uses U+02BC (MODIFIER LETTER APOSTROPHE) for Uzbek ʼ.
    # ASCII apostrophe and curly quotes trigger a redirect that httpx mishandles.
    return query.replace("'", "ʼ").replace("‘", "ʼ").replace("’", "ʼ")


async def search_lex_uz(
    query: str,
    limit: int = 10,
    page: int = 1,
    fform_id: int | None = None,
) -> dict:
    """
    Search lex.uz for documents matching `query`.

    Args:
        fform_id: Optional document type filter (lex.uz fform_id):
            3964=Kodeks, 3968=Qonun, 3972=Qaror, 3973=Farmon,
            588=Farmoyish, 486=Buyruq, 487=Nizom, 4131=Konstitutsiya
    Returns dict with: query, total_found, returned, results (list of dicts).
    Each result: doc_id, title, date, meta, url.
    """
    limit = max(1, min(20, limit))
    url = f"{BASE_URL}/uz/search/nat?query={quote(_normalize_query(query))}&page={page}"
    if fform_id:
        url += f"&fform_id={fform_id}"

    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url, headers=HEADERS)
            resp.raise_for_status()
    except Exception as e:
        return {"query": query, "error": str(e), "results": [], "total_found": 0, "returned": 0}

    soup = BeautifulSoup(resp.text, "lxml")

    total = 0
    m = re.search(r"([\d\s]+)\s+hujjat\s+topildi", resp.text)
    if m:
        total = int(m.group(1).replace(" ", ""))

    results = []
    for row in soup.select("tr.dd-table__main-item")[:limit]:
        link = row.select_one("a.lx_link[href*='/docs/']")
        if not link:
            continue
        href = link.get("href", "")
        doc_id = href.split("/docs/")[-1].split("?")[0].strip("/")
        title = link.get_text(strip=True)

        # Extract adoption date from the row (format: DD.MM.YYYY)
        # All metadata lives in the badge text: "Qonun, 22.06.2026 yildagi O'RQ-1154-son"
        badge = row.select_one(".badge")
        badge_text = badge.get_text(strip=True) if badge else ""

        date_str = ""
        m2 = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", badge_text)
        if m2:
            date_str = f"{m2.group(3)}-{m2.group(2)}-{m2.group(1)}"

        # Registration number: last token ending in "-son" (e.g. "O'RQ-1154-son")
        reg_num = ""
        m3 = re.search(r"([\w'ʼ\-]+\-son)\b", badge_text)
        if m3:
            reg_num = m3.group(1)

        # Document type: text before the first comma in the badge
        doc_type = badge_text.split(",")[0].strip() if badge_text else ""

        # Active/repealed status from the icon's CSS class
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

    return {
        "query": query,
        "total_found": total,
        "returned": len(results),
        "results": results,
    }


async def read_lex_uz_document(doc_id: str, max_chars: int | None = None) -> dict:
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
    total_chars = len(full_text)

    if max_chars is not None and len(full_text) > max_chars:
        full_text = full_text[:max_chars]

    return {
        "doc_id": doc_id,
        "title": title,
        "url": url,
        "full_text": full_text,
        "total_chars": total_chars,
    }


async def fetch_document_html(doc_id: str) -> str:
    """Return a self-contained HTML page for the document (for the /api/document-html endpoint)."""
    url = f"{BASE_URL}/uz/docs/{doc_id}"
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            resp = await client.get(url, headers=HEADERS)
            resp.raise_for_status()
    except Exception as e:
        return f"<p style='color:red'>Xato: {e}</p>"

    soup = BeautifulSoup(resp.text, "lxml")

    css_parts = []
    for tag in soup.find_all("style"):
        css = tag.string or ""
        css = re.sub(
            r'url\(\s*["\']?(/[^"\')\s]+)["\']?\s*\)',
            lambda m: f'url({BASE_URL}{m.group(1)})',
            css,
        )
        css_parts.append(css)

    cont = soup.find("div", id="divCont")
    if not cont:
        return "<p>Hujjat topilmadi</p>"

    for el in cont.find_all("div", class_=re.compile(r"lx_elem[23]")):
        el.decompose()
    for el in cont.find_all(id=re.compile(r"tooltip|popup", re.I)):
        el.decompose()

    for a in cont.find_all("a", href=True):
        href = a["href"]
        if href.startswith("/"):
            a["href"] = BASE_URL + href
        a["target"] = "_blank"
        a["rel"] = "noreferrer"
    for img in cont.find_all(src=True):
        if img["src"].startswith("/"):
            img["src"] = BASE_URL + img["src"]

    content_html = str(cont)
    all_css = "\n".join(css_parts)

    return f"""<!DOCTYPE html>
<html lang="uz">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
html,body{{margin:0;padding:0;background:#fff;color:#111;font-size:14px;}}
#divCont{{padding:1.5rem 2rem;max-width:100%;box-sizing:border-box;}}
{all_css}
</style>
</head>
<body>
{content_html}
</body>
</html>"""
