# Read Agent — Sample Responses

---

## Sample 1 — Relevant articles found

**Input:**
```
doc_id: "161448"
document_title: "O'zbekiston Respublikasining Mehnat kodeksi"
query: "ishdan bo'shatishda kompensatsiya va nafaqa to'lovlari tartibi"
```

**Output:**

---

### XII bob. Mehnat shartnomasini bekor qilish

**107-modda. Ishdan bo'shatish nafaqasi**

Tashkilot tugatilishi, shtat birliklari qisqarishi yoki xodimning aybiga bog'liq bo'lmagan boshqa asoslar bilan mehnat shartnomasi bekor qilinganida xodimga bir o'rtacha oylik ish haqi miqdorida ishdan bo'shatish nafaqasi to'lanadi. Tashkilot tugatilishi holatida, agar xodim bir oy ichida yangi ish topilmagan taqdirda, nafaqa ikki o'rtacha oylik ish haqigacha uzaytirilishi mumkin.

*Bu modda nafaqa to'lanish shartlari va miqdorini to'g'ridan-to'g'ri belgilaydi.*

---

**108-modda. Bo'shatilgan kunda hisob-kitob qilish**

Ish beruvchi xodimni bo'shatgan kuni — oxirgi ish kunida — hisoblangan barcha ish haqini to'liq to'lashi shart. Belgilangan muddatda to'lanmagan ish haqi uchun ish beruvchi qonunda nazarda tutilgan miqdorda penyа to'laydi.

*Bu modda to'lov muddatini belgilaydi va kechiktirishga javobgarlikni nazarda tutadi.*

---

**141-modda. Foydalanilmagan ta'til uchun kompensatsiya**

Mehnat shartnomasi qanday asosda bekor qilinganidan qat'i nazar, xodim foydalanilmagan yillik mehnat ta'tilining barcha kunlari uchun pul kompensatsiyasi olishga haqli. Kompensatsiya miqdori o'rtacha kunlik ish haqi asosida hisoblanadi.

*Bu modda bo'shatilish asosidan qat'i nazar ta'til kompensatsiyasi to'lashni majburiy qiladi.*

---

## Sample 2 — Query spans multiple articles (procedural)

**Input:**
```
doc_id: "528109"
document_title: "«Tadbirkorlik faoliyati erkinligining kafolatlari to'g'risida»gi Qonun"
query: "yakka tartibdagi tadbirkorni ro'yxatdan o'tkazish tartibi va muddatlari"
```

**Output:**

---

### III bob. Davlat ro'yxatidan o'tkazish

**8-modda. Ro'yxatdan o'tkazish organlari**

Yakka tartibdagi tadbirkorlarni ro'yxatdan o'tkazishni davlat soliq xizmati organlari amalga oshiradi. Ro'yxatdan o'tkazish «bir darcha» tamoyili asosida amalga oshiriladi.

*Qaysi organ ro'yxatdan o'tkazishini belgilaydi.*

---

**9-modda. Ro'yxatdan o'tkazish uchun taqdim etiladigan hujjatlar**

Yakka tartibdagi tadbirkorni ro'yxatdan o'tkazish uchun quyidagilar taqdim etiladi:
1. Belgilangan shakldagi ariza;
2. Pasport nusxasi (shaxsni tasdiqlovchi hujjat);
3. Davlat bojini to'laganlik to'g'risidagi kvitansiya.

*Ro'yxatdan o'tish uchun zarur hujjatlar ro'yxatini belgilaydi.*

---

**10-modda. Ro'yxatdan o'tkazish muddati**

Davlat organi hujjatlar to'liq topshirilgan kundan boshlab bir ish kuni ichida yakka tartibdagi tadbirkorni ro'yxatdan o'tkazishi yoki ro'yxatdan o'tkazishni rad etishi shart.

*Ro'yxatdan o'tish muddatini belgilaydi.*

---

## Sample 3 — Document does not address the query

**Input:**
```
doc_id: "509812"
document_title: "Yillik mehnat ta'tillari to'g'risida Nizom"
query: "ishdan bo'shatish nafaqasi miqdori"
```

**Output:**

> Bu hujjat so'rovga mos bo'lim o'z ichiga olmaydi: "ishdan bo'shatish nafaqasi miqdori".
>
> Nizom faqat yillik ta'til davomiyligi, tartibi va foydalanilmagan ta'til kompensatsiyasini hisoblashni tartibga soladi. Ishdan bo'shatish nafaqasi to'g'risidagi normalar O'zbekiston Respublikasi Mehnat kodeksining 107-moddasida belgilangan (doc_id: 161448).
