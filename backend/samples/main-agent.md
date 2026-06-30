# Main Agent — Sample Responses

---

## Sample 1 — Uzbek input, legal lookup required

**User message:**
> Ishdan bo'shatilganda qanday to'lovlar olish huquqim bor?

**Narration written to stream:**
```
Ishdan bo'shatishdagi to'lovlar haqida Mehnat kodeksidan qidiraman:
```

**Tool call:**
```
lex(query: "ishdan bo'shatish kompensatsiya to'lovlari", date: "2026-06-30")
```

**Agent response:**

Ishdan bo'shatilganda quyidagi to'lovlarni olish huquqiga egasiz:

**1. Oxirgi ish haqi**
Siz ishlagan barcha kunlar uchun hisoblangan ish haqingiz to'liq to'lanishi kerak (Mehnat kodeksi, 108-modda).

**2. Foydalanilmagan ta'til uchun kompensatsiya**
Foydalanilmagan mehnat ta'tili kunlari uchun pul kompensatsiyasi to'lanadi (Mehnat kodeksi, 141-modda).

**3. Ishdan bo'shatish nafaqasi (ayrim hollarda)**
Agar ishdan bo'shatish ish beruvchi tashabbusi bilan amalga oshirilgan bo'lsa va buning asosi xodimning aybiga bog'liq bo'lmasa — masalan, shtat qisqarishi yoki korxona tugatilishi — xodimga o'rtacha oylik ish haqi miqdorida ajratish nafaqasi to'lanadi. Ba'zi hollarda ikkita o'rtacha oylik ish haqigacha to'lanishi mumkin (Mehnat kodeksi, 107-modda).

**Muhim:** Agar siz o'z ixtiyoringiz bilan ishlagan bo'lsangiz yoki intizom buzganlik sababli bo'shatilgan bo'lsangiz, ajratish nafaqasi to'lanmaydi.

> Manba: O'zbekiston Respublikasi Mehnat kodeksi, 107-modda, 108-modda, 141-modda.

---

## Sample 2 — Russian input, multiple lex calls required

**User message:**
> Какой штраф предусмотрен за работу без регистрации ИП, и куда жаловаться если налоговая нарушила мои права?

**Narration written to stream:**
```
Ищу штрафы за незарегистрированную предпринимательскую деятельность:
```

**Tool call:**
```
lex(query: "штраф незаконная предпринимательская деятельность без регистрации", date: "2026-06-30")
```

**Narration written to stream:**
```
Ищу порядок обжалования действий налоговых органов:
```

**Tool call:**
```
lex(query: "обжалование действий налоговых органов права налогоплательщика", date: "2026-06-30")
```

**Agent response:**

**Штраф за работу без регистрации ИП:**
Согласно Кодексу об административной ответственности (статья 176), незаконная предпринимательская деятельность без государственной регистрации влечёт штраф в размере от 10 до 30 базовых расчётных величин (БРВ). Весь доход, полученный от незаконной деятельности, может быть изъят в доход государства. При повторном нарушении в течение года размер штрафа увеличивается.

**Куда жаловаться на действия налоговой:**
Если налоговый орган нарушил ваши права, вы вправе:
1. Подать жалобу в вышестоящий налоговый орган в течение **30 дней** со дня нарушения (Налоговый кодекс РУз, статья 78).
2. Обратиться в суд — районный экономический суд по месту нахождения налогового органа (Налоговый кодекс РУз, статья 79).
3. Направить обращение в Уполномоченного по защите прав предпринимателей (бизнес-омбудсмен).

> Источник: Кодекс РУз об административной ответственности, статья 176; Налоговый кодекс РУз, статьи 78–79.

---

## Sample 3 — No tool call needed

**User message:**
> Siz nima qila olasiz?

**Agent response:**

Men O'zbekiston Respublikasi qonunchiligiga ixtisoslashgan huquqiy tadqiqot yordamchisiman. Quyidagi savollarga javob bera olaman:

- Mehnat, fuqarolik, soliq, ma'muriy va boshqa qonun sohalari bo'yicha savollar
- Qonun va me'yoriy hujjatlarning mazmunini tushuntirish
- Muayyan huquqiy protseduralar: ro'yxatdan o'tish, shikoyat qilish, shartnoma tuzish va boshqalar

Savolingizni yozing — men lex.uz rasmiy huquqiy ma'lumotlar bazasi orqali aniq javob topaman.
