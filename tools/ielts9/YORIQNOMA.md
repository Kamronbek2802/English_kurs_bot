# IELTS 9.0 kursi (ielts9): darsni yozish yo'riqnomasi

Alohida kurs: **7.0 → 9.0**, 365 kun, erkin sur'at. ielts7 ga tegilmaydi.
Har kun — bitta fayl `tools/ielts9/dNNN.json`. Namuna: `tools/ielts9/d001.json` (darajasi, uslubi, izoh uzunligi shunday bo'lsin). Hafta mavzusi, grammatikasi, savol turi va bosqichi: `tools/ielts9/plan.json` (N-hafta = 7N-6 … 7N-kun).
Izohlar o'zbekcha lotinda (o‘ g‘ — ‘ belgisi bilan), dars matni inglizcha.

## Oddiy kun (aynan shu tartibda 6 blok)
- `vocab`: 12 ta C1/C2 so'z yoki birikma (`w`, `pos`, `uz`, `ex`), 20 savol (10 mcq + 10 gap, gap savolida `___`). ielts7 da va oldingi kunlarda bo'lmagan so'zlar (check.py tekshiradi).
- `grammar`: `explain` o'zbekcha (nega 9.0 uchun muhim, qoida, misollar, 7.0 darajadagi odatiy xatolar); 25 savol (13 gap + 12 mcq).
- `reading`: matn 800+ so'z (17-haftadan 900+), A, B, C… abzaslar; 12–14 savol, hafta savol turi + aralash; `tip` 9.0 strategiyasi.
- `listening`: `script` («A: …» qatorlari, 600+ so'z), `voices` {"A": "female", "B": "male"}, 10 savol, hafta bo'limi (Part 1–4) uslubida, haqiqiy imtihon tezligi va distraktorlari bilan.
- `writing`: `task`, `task_uz` (band 7 va 9 farqi), `words`, `model` (band 9 sifatida, so'zi `words` dan kam emas), `check` ro'yxati. Task 1 da raqamlar `data` da (`title`, `cols`, `rows`).
- `speaking`: `part`, `qs` (2-qismda bitta cue card), `model` (band 9), `phrases`, `task_uz`.

## 7-kunlar (yakshanba)
`review` (10 savol, hafta so'zi va grammatikasi), `reading`, `listening`, `writing`, `speaking1`–`speaking3`.

## Daraja — «mukammal IELTS»
- Matnlar haqiqiy Academic Reading darajasida: uzun murakkab gaplar, akademik leksika, muallif pozitsiyasi.
- Savollar oson emas: distraktorlar ishonarli, paraphrase bor, javob so'zma-so'z ko'chirilmagan (gap/short javobi esa matnda aynan bor).
- Model insho va speaking javobi haqiqatan band 9: xatosiz, tabiiy, aniq so'z, chuqur dalil; yodlangan «shablon» emas.

## Qat'iy qoidalar
1. Matn, savol, insho va skript TO'LIQ o'zingizniki. Kitob, Cambridge testlari, o'quv markaz materiallaridan gap, savol, insho yoki audio matni ko'chirilmaydi va qayta aytib berilmaydi; faqat mavzu va usul.
2. Faktlar to'g'ri. O'ylab topilgan tadqiqot haqiqiy odam, universitet yoki jurnal nomi bilan berilmaydi.
3. Diniy va siyosiy bahsli mavzu yo'q.
4. Har savolda bitta to'g'ri javob; gap/short da boshqa to'g'ri yozilishlar `|` bilan. NOT GIVEN haqiqatan aytilmagan bo'lsin. `why` — o'zbekcha, dalil gap bilan.
5. MCQ da to'g'ri javob o'rni har xil (A/B/C/D taxminan teng); TFNG/YNNG javoblari ham aralash.

## Ish tartibi
Har kunni yozishingiz bilan Write orqali saqlang. `python tools/ielts9/check.py A B` — XATOLAR: 0. Keyin diskdan qayta o'qib, har savolni o'zingiz yechib ko'ring. Boshqa faylga tegmang (ayniqsa kurs/, tools/ielts/), git/build/audio ishlatmang, yangi agent yollamang. Hisobotda o'qilmagan narsani o'qildi demang.
