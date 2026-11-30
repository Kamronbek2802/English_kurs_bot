# Turk kursi darsini yozish yo'riqnomasi

O'quvchi — o'zbek tilida so'zlashuvchi. Izohlar o'zbekcha (lotin: o‘ g‘ — ‘ belgisi, tutuq — ’), misollar turkcha (Türkiye adabiy tili).
Format `build.py` boshida. Namuna sifatida `d008.txt`, `d012.txt`, `d023.txt`, `d027.txt`, `d028.txt` ni o'qing. Hafta mavzusi va grammatikasi — `plan.py` dagi WEEKS (N-hafta = 7N-6 … 7N-kun).

## Har kun
- `# sarlavha | maqsad` — maqsad «…siz» bilan (Kecha nima qilganingizni aytasiz).
- `@explain` 10–22 qator: qoida jadvali, unlilar uyg'unligi variantlari, undosh o'zgarishi (t/d, k/ğ), inkor/savol shakllari, 8+ misol tarjimasi bilan, o'zbekcha bilan solishtirish, mavzuga oid «aldamchi so'z» (⚠️) bo'lsa — albatta.
- 6–8 ta savol: 6 ta `@q` (4 variant, birinchisi to'g'ri) + 2 ta `@g` (yozma). Faqat shu kun va oldingi kunlar grammatikasi.
- `@w` 8 ta yangi so'z (7-kunlarda yo'q). Misol 3–7 so'zli, so'zning o'zi ishlatilgan, emoji bilan.
- `@read` — darajaga mos: A1 6–8 qator, A1+/A2 8–12 qator, B1 120–160 so'z, B2 160–220 so'z, B2+/C1 200–280 so'z. `@rq` 3 ta (B1 dan 4 ta).
- `@listen` 6–8 qator suhbat (A/B; B2 dan monolog ham mumkin, qatorlar 8–16 so'z), `@lq` 3 ta, oldida `[qator]` yoki `[2-4]`.
- `@write` vazifa | namuna | eng kam so'z (namunadagi so'zdan kam yoki teng: A1 10–15, A2 25–35, B1 50–70, B2 80–110, C1 120–150).
- Har 7-kun — takror: `@w` yo'q, hafta qoidalari jamlanadi, 7 ta @q + 2 ta @g, matn va tinglash uzunroq.

## Qat'iy qoidalar
1. Turkcha bo'lak izoh/savol/`=` izohida `[[...]]` ichida (bosilsa o'qiladi): faqat TO'G'RI, to'liq turkcha so'z yoki gap. Ichida o'zbekcha, +, →, =, *, qo'shimcha bo'lagi (-di), xato shakl bo'lmasin (`**-di**` kabi qalin yozing). Bo'shliq `___` faqat `[[...]]` ichida yoki @g da. Xato shaklni «…» ichida yozing.
2. `[[ ... ]]` bo'sh joysiz bo'lsa savol oldidan o'qiladi — javobni oshkor qilmasin. `[[... ___ ...]]` to'ldirilgach butun gap TO'G'RI va to'liq bo'lsin (qavsdagi izoh `[[ ]]` tashqarisida).
3. Variantlarda `[[ ]]` yo'q; 4 tasi har xil; faqat bittasi to'g'ri — boshqasi ham to'g'ri bo'lib qolmasin (sinonim, uyg'unlikda ikki yo'l). Har savolda ` = izoh` bor; izohdan boshqa joyda « = » va `|` ishlatilmasin.
4. Grammatika aniq bo'lsin: uyg'unlik, yumshash, buyruq, -iyor da unli torayishi (bekle → bekliyor), keng zamon istisnolari (gelir, alır, bilir…), imlo (de/da, ki, mi alohida; ki birga). Atoqli otga qo'shimcha apostrof bilan ’ : Ankara’ya, Ali’nin. Millatga shaxs qo'shimchasi: Özbek’im. -lı bilan apostrof yo'q: Taşkentliyim.
5. DINIY MAVZU YO'Q (namoz, masjid, ro'za, duo, Alloh, hayit, maşallah/inşallah kabi iboralar, din allomalari). Siyosiy bahsli mavzu ham yo'q; tarix/adabiyotda faqat betaraf faktlar. Haqiqiy odam haqida uydirma gap yozmang. Mashhur asar/she'r matnini ko'chirmang — matnlar o'zingizniki (maqollar mumkin).
6. Ismlar: Ali, Elif, Zeynep, Murat, Can, Ayşe, Deniz, Emre, Selin, Sardor, Nodira. Takroriy qolip gaplardan qoching, matnlar tabiiy va qiziqarli bo'lsin.
7. Yangi so'zlar oldingi `@w` larda bo'lmasin (check.py aytadi) va hafta mavzusidan olinsin. Fe'llar -mek/-mak shaklida.

## Ish tartibi
Faqat o'zingizga berilgan kunlarning `tools/turk/dNNN.txt` fayllarini yozing (Write bilan, bittadan yoki scratchpadda `=== 29` bilan ajratilgan fayl + `_split.py`). Katta matnni bash heredoc bilan yozmang. Boshqa hech bir faylga tegmang, git/build/audio ishlatmang.
Oxirida `python tools/turk/check.py A B` — XATOLAR: 0 bo'lsin. Keyin o'z fayllaringizni bir marta qayta o'qib, turkcha grammatika, tarjima va javoblarning yagona to'g'riligini tekshiring.
