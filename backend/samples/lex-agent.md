# Lex Agent — Sample Responses (RAG)

The lex agent receives a `(query, date)` pair from the main agent. It no longer
browses lex.uz: it embeds the query (bge-m3 via Ollama), retrieves the top-K
article chunks from the ChromaDB store (built by `ingest_lex.py`), drops hits
below `lex_score_threshold`, and runs ONE streaming synthesis call over the
surviving articles. SSE events: `tool_start` → `tool_result` → tokens → `lex_done`.

---

## Sample 1 — Successful retrieval and synthesis

**Input (from main agent):**
```
query: "ishdan bo'shatishda kompensatsiya to'lovlari"
date:  "2026-07-02"
```

**SSE `tool_start`:**
```json
{"type": "tool_start", "name": "search_lex_articles",
 "args": {"query": "ishdan bo'shatishda kompensatsiya to'lovlari", "date": "2026-07-02"}}
```

**SSE `tool_result` (retrieval, truncated):**
```json
{
  "type": "tool_result", "name": "search_lex_articles",
  "total_found": 8, "returned": 8,
  "results": [
    {"doc_id": "-6257288", "title": "Oʻzbekiston Respublikasining Mehnat kodeksi — 289-modda",
     "doc_type": "Xodim boshqa joydagi ishga koʻchib oʻtayotganda kompensatsiya toʻlovlari",
     "date": "2022-10-28", "status": "active",
     "url": "https://lex.uz/uz/docs/-6257288", "score": 0.678},
    {"doc_id": "-4674902", "title": "Oʻzbekiston Respublikasining Soliq kodeksi — 373-modda",
     "doc_type": "Kompensatsiya toʻlovlari (kompensatsiya)",
     "date": "2019-12-30", "status": "active",
     "url": "https://lex.uz/uz/docs/-4674902", "score": 0.675}
  ],
  "date_filter": "2026-07-02", "error": null
}
```

**Synthesis (streamed as `token` events, then repeated in `lex_done`):**
```
Ishdan bo'shatishda xodimga quyidagi kompensatsiya to'lovlari beriladi:

1. Foydalanilmagan mehnat ta'tili uchun pul kompensatsiyasi — mehnat
   shartnomasi bekor qilinganda barcha foydalanilmagan ta'til kunlari uchun
   to'lanadi (O'zbekiston Respublikasining Mehnat kodeksi, 286-modda).
2. Ish beruvchining tashabbusi bilan shartnoma bekor qilinganda ishdan
   bo'shatish nafaqasi to'lanadi (Mehnat kodeksi, 335-modda).
...
```

**Terminal event:**
```json
{"type": "lex_done", "text": "Ishdan bo'shatishda xodimga quyidagi kompensatsiya..."}
```

---

## Sample 2 — Nothing above the threshold (honest not-found, no synthesis)

**Input:**
```
query: "pizza retsepti qanday tayyorlanadi"
date:  "2026-07-02"
```

**SSE `tool_result`:**
```json
{"type": "tool_result", "name": "search_lex_articles",
 "total_found": 0, "returned": 0, "results": [],
 "date_filter": "2026-07-02", "error": null}
```

**Terminal event (static bilingual message — no LLM call is made, so nothing
can be hallucinated):**
```json
{"type": "lex_done",
 "text": "Lex.uz bazasidan ushbu so'rov bo'yicha tegishli moddalar topilmadi. / По данному запросу релевантные статьи в базе lex.uz не найдены."}
```

---

## Sample 3 — Store not built / retrieval error

If ChromaDB is missing or Ollama is down, retrieval raises; the agent reports
the error in `tool_result.error`, returns the not-found text in `lex_done`,
and the main agent tells the user the search failed. Fix: run
`python ingest_lex.py --reset` and ensure `ollama pull bge-m3` was done.
