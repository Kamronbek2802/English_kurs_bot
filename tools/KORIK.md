# Arab va turk kursi darslarini ko'rikdan o'tkazish

Kurs ishlab turibdi. Siz o'quvchi ko'radigan xatolarni topib tuzatasiz. Matnni qayta yozmang, did masalasiga tegmang.

## Avval o'qing
- Format: `tools/arab/build.py` yoki `tools/turk/build.py` boshidagi izoh.
- Reja: `tools/arab/plan.py` yoki `tools/turk/plan.py` (WEEKS: N-hafta = 7N-6 … 7N-kun).
- Turk qoidalari: `tools/turk/YORIQNOMA.md`. Arab uchun ham shu qoidalar amal qiladi, ular arab yozuviga moslab o'qiladi: arabcha matn harakatli yoziladi, namuna `[[ ]]` siz, avtomatik ajratiladi.

## Har faylni diskdan boshidan oxirigacha o'qing va faqat haqiqiy xatoni tuzating
1. Grammatika va imlo: turkcha unlilar uyg'unligi, yumshash, apostrof; arabcha harakat, i'rob, rod va son moslashuvi, hamza.
2. Tarjima: o'zbekcha ma'no to'g'ri, o'zbekcha imlo (o‘ g‘ uchun ‘ belgisi).
3. Savol: bitta to'g'ri javob, birinchi variant haqiqatan to'g'ri, `@g` da boshqa tabiiy javob bo'lsa `|` bilan qo'shing; `@rq`/`@lq` javobi matndan chiqadi, `[qator]` raqami to'g'ri; savol oldidan o'qiladigan namuna javobni oshkor qilmaydi.
4. Izohdagi qoida to'g'ri; «aldamchi so'z» deb belgilangan so'z haqiqatan aldamchi (o'ylab topilmagan).
5. Diniy mavzu va ibora yo'q (namoz, masjid, Ramazon, Alloh, duo, inşallah/maşallah, fotiha, savob, gunoh va hokazo). Arabda: diniy so'zni harakatni olib tashlab qidiring. Salomlashuvdagi «السلام عليكم» odatiy salom sifatida qoladi. Siyosiy bahsli mavzu yo'q.
6. Haqiqiy shaxs yoki joy haqidagi fakt to'g'ri. Mashhur asar yoki she'r ko'chirilmagan.

## Cheklovlar
- `@w` so'zini faqat xato bo'lsa almashtiring. Turk so'zlariga jonli odam ovozi bog'langan, so'z o'zgarsa ovozi yo'qoladi.
- Faqat o'z oralig'ingizdagi `dNNN.txt` ni Edit bilan, aniq qatorlarni tuzating. Faylni qayta yozmang, qator oxiri LF qolsin. Yordamchi skript faqat scratchpad'da bo'lsin. build, git, audio ishlatmang, yangi agent yollamang.
- Oxirida `python tools/arab/check.py A B` yoki `python tools/turk/check.py A B` ishga tushiring. Arab tekshiruvidagi «So'zlar va avtomatik o'qilishi» ro'yxati — ma'lumot, xato emas.

## Hisobot
- Nechta fayl to'liq o'qildi (o'qimaganini o'qidim demang).
- Tuzatishlar ro'yxati (kun: nima → nima).
- Ruscha/arabcha/turkcha matni o'zgargan qatorlar (ovoz uchun kerak).
- Shubhali qolganlar.
