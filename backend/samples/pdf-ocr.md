# PDF OCR — Sample Responses

Leaf step inside `pdf_vision.py`, prompt `prompts/emergency/pdf-ocr-system.md`. Each page of an uploaded PDF is rendered to an image and OCR'd independently and in parallel via a vision model; the results are joined page-by-page and fed into the emergency document-review step (see `emergency-agent.md`).

---

## Sample 1 — Legible typed page with a stamp

**Input:** image of page 1/2 of an inspector's decision document (typed text, official stamp, handwritten signature).

**Output (verbatim transcription):**
```
ELLIQAL'A TUMANI IIB
PROFILAKTIKA XIZMATI

QAROR
jinoiy ish qo'zg'atishni rad etish to'g'risida

2024-yil 31-dekabr                                    Elliqal'a tumani

Men, Elliqal'a tumani IIB profilaktika inspektori A. Mamutov, fuqaro
Zuhra Qoznazarovaning arizasini ko'rib chiqib, quyidagilarni aniqladim:
...

[MUHR: O'ZBEKISTON RESPUBLIKASI IIV ELLIQAL'A TUMANI IIB]

Inspektor:                                    A. Mamutov
                                               (imzo)
```

Stamps, letterhead, dates, and the signature line are all transcribed as they appear — nothing is summarized or cleaned up.

---

## Sample 2 — Blank or illegible page

**Input:** image of page 2/2 — a mostly blank page with only a faint photocopy artifact, no readable text.

**Output:**
```
NOTHING_RELEVANT
```
