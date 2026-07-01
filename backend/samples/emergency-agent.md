# Emergency Agent — Sample Responses

Two independent steps: Step 1 analyzes a raw call transcript, grounded by the `lex` tool for a preliminary (caller's-account-only) read of applicable articles; Step 2 audits an inspector's conclusion document, grounded by the `lex` tool, optionally linked to Step 1's transcript/conclusion.

---

## Sample 1 — Step 1: audio transcript summary

**Input (transcript, mixed Russian/Uzbek as actually spoken):**
```
Оператор: 103, слушаю вас.
Звонящий: Мени исмим Тимур, "Абат макон" маҳалласи олдида икки киши жанжаллашмоқда, биттасининг қўлида пичоқ бор...
```

**Agent's response (Uzbek Latin only, regardless of the transcript's script):**

Qo'ng'iroq qiluvchi Timur o'zining yashash manzili («Abat makon» mahallasi) oldida ikki nafar shaxs qattiq janjallashayotganligini ma'lum qildi. Uning so'zlariga ko'ra, janjallashayotganlarning birining qo'lida pichoq bor. Vaziyat xavfli bo'lganligi sababli, zudlik bilan militsiya xodimlarini yuborishni so'ragan.

---

## Sample 2 — Step 2: document review, linked to Step 1

**Input:**
- Step 1 transcript + conclusion (as above)
- Inspector's conclusion document (OCR-extracted text): inspector closed the case citing only Article 83 of the Criminal Procedure Code (refusal grounds), without addressing the reported weapon.

**Tool call:**
```
lex(query: "pichoq bilan tahdid qilish yoki tan jarohati yetkazish moddasi", date: "2026-06-30")
```

**Agent's response (structure is the model's own choice — no fixed template):**

Fuqaro Timur qo'ng'iroq qilib, ikki kishi o'rtasidagi janjalda pichoq ishlatilganini xabar bergan, biroq inspektor xulosasida faqat Jinoyat-protsessual kodeksining 83-moddasiga (jinoyat ishini qo'zg'atishni rad etish asoslari) tayangan va pichoq haqidagi ma'lumotni ko'rib chiqmagan.

Bu asossiz ko'rinadi: qo'ng'iroqda aniq qurol zikr etilgan bo'lsa-da, inspektor Jinoyat kodeksining tan jarohati yetkazish yoki tahdid bilan bog'liq moddalarini tekshirmagan. Jinoyat ehtimolini taxminan 55% deb baholayman — pichokning haqiqatda ishlatilgani yoki faqat ko'rsatilgani transkriptdan aniq emas, shu sababli aniqlovchi tekshiruv zarur.

O'tkazib yuborilgan harakatlar: voqea guvohlarini so'roq qilish, agar mavjud bo'lsa tibbiy xulosani tekshirish, pichok bilan bog'liq video/fotosuratlarni so'rash.
