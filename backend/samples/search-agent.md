# Search Agent — Sample Responses

---

## Sample 1 — Focused query, multiple relevant documents

**Input:**
```
query: "ishdan bo'shatish kompensatsiya to'lovlari"
date:  "2026-06-30"
```

**Output:**

```json
[
  {
    "doc_id": "161448",
    "title": "O'zbekiston Respublikasining Mehnat kodeksi",
    "date": "1995-12-21",
    "meta": "Mehnat munosabatlarini tartibga soluvchi asosiy qonun; 107-, 108- va 141-moddalarda ishdan bo'shatish to'lovlari va nafaqalar bevosita belgilangan."
  },
  {
    "doc_id": "509812",
    "title": "Yillik mehnat ta'tillari to'g'risida Nizom",
    "date": "2020-03-05",
    "meta": "Ta'til hisoblash va kompensatsiya tartibini batafsil belgilaydi; ishdan bo'shatishdagi ta'til kompensatsiyasi uchun qo'shimcha manba."
  },
  {
    "doc_id": "731204",
    "title": "O'zbekiston Respublikasi Mehnat va aholini ijtimoiy muhofaza qilish vazirligining 2022-yil 14-apreldagi 112-sonli buyrug'i",
    "date": "2022-04-14",
    "meta": "O'rtacha ish haqi hisoblash tartibini belgilaydi; nafaqa va kompensatsiya summalarini hisoblashda qo'llaniladi."
  }
]
```

---

## Sample 2 — Query with superseded document filtered out

**Input:**
```
query: "tadbirkorlik faoliyatini ro'yxatdan o'tkazish tartibi"
date:  "2026-06-30"
```

**Output:**

```json
[
  {
    "doc_id": "528109",
    "title": "O'zbekiston Respublikasining «Tadbirkorlik faoliyati erkinligining kafolatlari to'g'risida»gi Qonuni",
    "date": "2012-05-25",
    "meta": "Tadbirkorlik sub'ektlarini ro'yxatdan o'tkazish asoslarini, muddatlarini va tartibini belgilaydi; «bir darcha» tamoyilini joriy etgan."
  },
  {
    "doc_id": "612880",
    "title": "Davlat ro'yxatidan o'tkazish to'g'risida Nizom (2022-yil tahririda)",
    "date": "2022-09-01",
    "meta": "Yuridik shaxslar va yakka tartibdagi tadbirkorlarni ro'yxatdan o'tkazishning amaldagi tartibini batafsil tartibga soladi."
  }
]
```

> Note: 2003-yilgi ro'yxatdan o'tkazish to'g'risidagi eski nizom 2022-yil yangi tahrir bilan almashtirildi va natijalardan chiqarib tashlandi.

---

## Sample 3 — No relevant documents found

**Input:**
```
query: "kosmik kema ishlab chiqarish litsenziyasi"
date:  "2026-06-30"
```

**Output:**

```json
[]
```

> Note: Lex.uz da so'rovga mos hujjat topilmadi. O'zbekiston qonunchiligida kosmik kema ishlab chiqarishni litsenziyalash alohida tartibga solinmagan; umumiy litsenziyalash qoidalari (2000-yilgi «Litsenziyalash to'g'risida»gi Qonun) qo'llanilishi mumkin, ammo bevosita mos hujjat mavjud emas.
