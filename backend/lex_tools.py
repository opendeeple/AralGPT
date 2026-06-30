import re
import httpx
from bs4 import BeautifulSoup

BASE_URL = "https://lex.uz"

# Supported document type filters (lex.uz fform_id values).
# Add more here as needed; only types listed are exposed to the frontend.
DOC_TYPES: dict[int, str] = {
    4131: "Konstitutsiya",
    3964: "Kodeks",
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "uz,en;q=0.9",
}

def _normalize_query(query: str) -> str:
    # lex.uz uses U+02BC (MODIFIER LETTER APOSTROPHE) for Uzbek ʼ.
    # ASCII apostrophe and curly quotes trigger a redirect that httpx mishandles.
    return query.replace("'", "ʼ").replace("‘", "ʼ").replace("’", "ʼ")

SEARCH_TOOL = {
        "type": "function",
        "function": {
            "name": "search_lex_uz",
            "description": (
                "Search legal documents on lex.uz — the official legal database of Uzbekistan. "
                "Use this when the user asks about Uzbek laws, regulations, decrees, codes, or legal acts. "
                "Returns titles, document IDs, and metadata of matching documents."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Short search query (1–3 key words) in Uzbek Latin script or Russian. "
                            "Use core legal terms only — do NOT write full sentences or combine many words. "
                            "Good examples: 'ta\\'til', 'mehnat kodeksi', 'soliq', 'yer kadastri'. "
                            "Bad examples: 'mehnat ta\\'tili haqida qonun bormi' (too long, returns nothing)."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results to return (1–5). Default is 3.",
                        "default": 3,
                    },
                },
                "required": ["query"],
            },
        },
}

READ_TOOL = {
        "type": "function",
        "function": {
            "name": "read_lex_uz_document",
            "description": (
                "Read a legal document from lex.uz and get a focused summary answering your specific query. "
                "Use this after search_lex_uz returns relevant doc_ids."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "doc_id": {
                        "type": "string",
                        "description": "The document ID from search results (e.g. '123456' or '-123456')",
                    },
                    "query": {
                        "type": "string",
                        "description": (
                            "What specific information do you need from this document? "
                            "Be precise — e.g. 'minimum annual leave duration for employees' "
                            "or 'tax rates for individual entrepreneurs'."
                        ),
                    },
                },
                "required": ["doc_id", "query"],
            },
        },
}

TOOLS = [SEARCH_TOOL, READ_TOOL]
READ_ONLY_TOOLS = [READ_TOOL]

_CONTENT_CLASSES = {
    "ACCEPTING_BODY", "ACT_FORM", "ACT_TITLE", "GRIF_PARLAMENT",
    "ACT_TEXT", "CLAUSE", "CLAUSE_TITLE",
    "ARTICLE", "PARAGRAPH", "SUBPARAGRAPH",
    "SIGNATURE", "ACT_ESSENTIAL_ELEMENTS",
}

MAX_DOC_CHARS = 8_000


async def search_lex_uz(query: str, limit: int = 5, page: int = 1, fform_id: int | None = None) -> dict:
    """Search lex.uz.

    Args:
        fform_id: Optional document-form filter (from lex.uz's <select id="f_by_form">):
            3964 = Kodeks, 3968 = Qonun, 3973 = Farmon, 3972 = Qaror.
            Pass None to search all document types.
    """
    limit = max(1, min(20, limit))
    page = max(1, page)
    from urllib.parse import quote
    url = f"{BASE_URL}/uz/search/nat?query={quote(_normalize_query(query))}&page={page}"
    if fform_id:
        url += f"&fform_id={fform_id}"

    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url, headers=HEADERS)
            resp.raise_for_status()
    except Exception as e:
        return {"error": str(e), "results": [], "total_found": 0}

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
        badge = row.select_one(".badge")
        meta = badge.get_text(strip=True) if badge else ""
        results.append({
            "doc_id": doc_id,
            "title": title,
            "meta": meta,
            "url": f"{BASE_URL}{href}",
        })

    return {
        "query": query,
        "total_found": total,
        "returned": len(results),
        "results": results,
    }


async def read_lex_uz_document(doc_id: str, max_chars: int | None = MAX_DOC_CHARS, offset: int = 0) -> dict:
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

    header_label = ""
    doc_header = soup.find("div", class_=re.compile(r"docHeader"))
    if doc_header:
        label = doc_header.find("div", class_=re.compile(r"label|title", re.I))
        if label:
            header_label = label.get_text(strip=True)

    reg_num_tag = soup.find("div", id="lx_lact_num_top")
    reg_num = reg_num_tag.get_text(strip=True) if reg_num_tag else ""

    parts = []
    seen: set[str] = set()
    for div in cont.find_all(True, recursive=True):
        css = set(div.get("class") or [])
        if css & _CONTENT_CLASSES:
            # Use space separator so inline <a> links stay on the same line
            text = " ".join(div.get_text(separator=" ", strip=True).split())
            if text and text not in seen:
                parts.append(text)
                seen.add(text)

    if not parts:
        parts = [cont.get_text(separator="\n", strip=True)]

    full_text = "\n\n".join(parts)
    total_chars = len(full_text)
    if offset > 0:
        full_text = full_text[offset:]
    truncated = max_chars is not None and len(full_text) > max_chars
    if truncated:
        full_text = full_text[:max_chars]

    return {
        "doc_id": doc_id,
        "title": title,
        "header_label": header_label,
        "reg_num": reg_num,
        "url": url,
        "full_text": full_text,
        "total_chars": total_chars,
        "offset": offset,
        "truncated": truncated,
    }


async def fetch_document_html(doc_id: str) -> str:
    url = f"{BASE_URL}/uz/docs/{doc_id}"
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            resp = await client.get(url, headers=HEADERS)
            resp.raise_for_status()
    except Exception as e:
        return f"<p style='color:red'>Xato: {e}</p>"

    soup = BeautifulSoup(resp.text, "lxml")

    # Collect all <style> blocks and fix relative /path URLs → absolute
    css_parts = []
    for tag in soup.find_all("style"):
        css = tag.string or ""
        css = re.sub(r'url\(\s*["\']?(/[^"\')\s]+)["\']?\s*\)', lambda m: f'url({BASE_URL}{m.group(1)})', css)
        css_parts.append(css)

    cont = soup.find("div", id="divCont")
    if not cont:
        return "<p>Hujjat topilmadi</p>"

    # Remove interactive overlays / tooltips that break layout
    for el in cont.find_all("div", class_=re.compile(r"lx_elem[23]")):
        el.decompose()
    for el in cont.find_all(id=re.compile(r"tooltip|popup", re.I)):
        el.decompose()

    # Fix relative hrefs and srcs so links and images work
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


async def execute_lex_tool(name: str, args: dict) -> dict:
    if name == "search_lex_uz":
        return await search_lex_uz(
            query=str(args.get("query", "")),
            limit=int(args.get("limit", 5)),
            page=int(args.get("page", 1)),
            fform_id=args.get("fform_id"),
        )
    elif name == "read_lex_uz_document":
        return await read_lex_uz_document(doc_id=str(args.get("doc_id", "")))
    else:
        return {"error": f"Unknown tool: {name}"}
