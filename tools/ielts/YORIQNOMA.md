# IELTS kursi darsini yozish yo'riqnomasi (29-kundan)

Har kun — bitta fayl: `tools/ielts/dNNN.json` (`{"day", "title", "focus", "blocks": [...]}`), sxema va uslub namunasi — `kurs/ielts7/w04.json` (22–28-kun). Hafta mavzusi, grammatikasi, savol turlari va darajasi — `kurs/ielts7/plan.json` (N-hafta = 7N-6 … 7N-kun). Izohlar o'zbekcha lotinda (o‘ g‘ — ‘ belgisi), dars matni inglizcha.

## Oddiy kun (aynan shu tartibda 6 blok)
- `vocab`: 12 ta so'z (`w`, `pos`, `uz`, `ex`), 20 savol (mcq va gap aralash). Hafta mavzusidan, oldingi kunlarda bo'lmagan; so'z va birikmalar (collocation).
- `grammar`: `explain` o'zbekcha, misollar va odatiy xatolar bilan; 25 savol (mcq va gap).
- `reading`: matn 550+ so'z (9-haftadan 650+, 17-haftadan 750+), 8–13 savol, hafta savol turida; `tip` strategiya.
- `listening`: `script` («A: …» qatorlari), `voices` {"A": "female", "B": "male"}, 10 savol, hafta bo'limi (Part 1–4) uslubida.
- `writing`: vazifa, `task_uz` qadamlar, `words`, `model` (so'zi `words` dan kam emas), `check` ro'yxati. Task 1 da raqamlar `data` da (w01–w04 dagi ko'rinishda).
- `speaking`: `part`, `qs` (matn qatorlari; 2-qismda bitta cue card), `model`, `phrases`, `task_uz`.

## 7-kunlar (yakshanba)
`review` (8 savol, 28-kundagi kabi), `reading`, `listening`, `writing`, `speaking1`–`speaking3` — tuzilishi 28-kun kabi.

## Qat'iy qoidalar
1. Matn, savol, insho va skript TO'LIQ o'zingizniki. Kitob va testlardan (Cambridge, Mindset, o'quv markaz materiallari) gap, savol, insho yoki audio matni KO'CHIRILMAYDI va qayta aytib berilmaydi; faqat mavzu, savol turi va usul olinadi.
2. Faktlar to'g'ri bo'lsin. O'ylab topilgan tadqiqot va odamlar haqiqiy odam/universitet nomi bilan berilmasin.
3. Diniy va siyosiy bahsli mavzu yo'q.
4. Har savolda bitta to'g'ri javob; gap/short da boshqa to'g'ri yozilishlar `|` bilan. Reading/listening javobi matnda aynan bor. NOT GIVEN haqiqatan aytilmagan bo'lsin. `why` — o'zbekcha, dalil bilan.
5. Noto'g'ri variantlar ishonarli. 4 variantli savollar tartibini ilova aralashtiradi; 5+ variantli va belgili (A–F, i–x) ro'yxatlar aralashmaydi, ularda to'g'ri javob o'rni teng taqsimlansin.
6. Band darajasi plandagi fazaga mos; namuna insho va speaking javobi shu band uchun halol yozilsin.

## Ish tartibi
Har kunni yozishingiz bilan Write orqali saqlang. `python tools/ielts/check.py A B` — XATOLAR: 0. Keyin diskdan qayta o'qib, har savolni o'zingiz yechib ko'ring. Boshqa faylga tegmang, git/build/audio ishlatmang, yangi agent yollamang. Hisobotda o'qilmagan narsani o'qildi demang.
