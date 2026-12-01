# Rus kursi darsini yozish yo'riqnomasi

O'quvchi — o'zbek tilida so'zlashuvchi (ko'pchilik rus so'zlarini biroz eshitgan, lekin grammatikani bilmaydi). Izohlar o'zbekcha (LOTIN yozuvi: o‘ g‘ — ‘ belgisi, tutuq — ’), misollar ruscha (adabiy rus tili, kirill).
Format `build.py` boshida. FORMAT namunasi — turk kursidan: `tools/turk/d008.txt`, `tools/turk/d012.txt`, `tools/turk/d023.txt`, `tools/turk/d100.txt`, `tools/turk/d250.txt` (faqat tuzilishini oling, mazmun ruscha bo'ladi). Hafta mavzusi va grammatikasi — `tools/rus/plan.py` dagi WEEKS (N-hafta = 7N-6 … 7N-kun). Daraja — PHASES.

## Har kun
- `# sarlavha | maqsad` — maqsad «…siz» bilan (Kecha nima qilganingizni aytasiz).
- `@explain` 10–22 qator: qoida jadvali (rod, kelishik qo'shimchalari, tuslanish), istisnolar, 8+ misol tarjimasi bilan, o'zbekcha bilan solishtirish; mavzuga oid «aldamchi so'z» (⚠️) haqiqatan bo'lsa (o'ylab topilmasin; o'zbekchaga kirgan ruscha so'zlarning boshqa ma'nosi, masalan, «кабинет», «тормоз»; «магазин» aldamchi emas — ma’nosi bir xil). Urg‘u muhim bo'lsa, urg‘uli unlini izohda katta harf bilan ko'rsating, `[[ ]]` dan TASHQARIDA: «molOko».
- 6–8 ta savol: 6 ta `@q` (4 variant, birinchisi to'g'ri) + 2 ta `@g` (yozma). Faqat shu kun va oldingi kunlar grammatikasi.
- `@w` 8 ta yangi so'z (7-kunlarda yo'q). Ot — bosh kelishikda, fe'l — infinitivda (juft bo'lsa nesovershenniy: «читать»; sovershenniyni misolda ko'rsatish mumkin). Misol 3–7 so'zli, so'zning o'zi (yoki shakli) ishlatilgan, emoji bilan.
- `@read` — darajaga mos: A0/A1 6–8 qator, A1+/A2 8–12 qator, B1 120–160 so'z, B2 160–220 so'z, B2+/C1 200–280 so'z. `@rq` 3 ta (B1 dan 4 ta).
- `@listen` 6–8 qator suhbat (A/B; B2 dan monolog ham mumkin, qatorlar 8–16 so'z), `@lq` 3 ta, oldida `[qator]` yoki `[2-4]`.
- `@write` vazifa | namuna | eng kam so'z (namunadagi so'zdan kam yoki teng: A1 10–15, A2 25–35, B1 50–70, B2 80–110, C1 120–150).
- Har 7-kun — takror: `@w` yo'q, hafta qoidalari jamlanadi, 7 ta @q + 2 ta @g, matn va tinglash uzunroq.
- 1–14-kunlar (alifbo): har kunda 2–4 ta `@letter` kartasi: `@letter Ж ж | жэ | talaffuz izohi (o'zbekcha) | жук=qo'ng'iz | жена=xotin | нож=pichoq` — nomi ruscha (u o'qiladi), 3 ta so'z=ma'no. Alifbo 1–2-haftaga (33 harf) bo'lib chiqiladi.

## Qat'iy qoidalar
1. Ruscha bo'lak izoh/savol/`=` izohida `[[...]]` ichida (bosilsa o'qiladi): faqat TO'G'RI, to'liq ruscha so'z yoki gap, kirillda. Ichida o'zbekcha, lotin harfi, +, →, =, *, qo'shimcha bo'lagi (-ом), xato shakl bo'lmasin (qo'shimchani `**-ом**` kabi qalin yozing). Bo'shliq `___` faqat `[[...]]` ichida yoki @g da. Xato shaklni «…» ichida yozing.
2. `[[ ... ]]` bo'sh joysiz bo'lsa savol oldidan o'qiladi — javobni oshkor qilmasin. `[[... ___ ...]]` to'ldirilgach butun gap TO'G'RI va to'liq bo'lsin (qavsdagi izoh `[[ ]]` tashqarisida).
3. Variantlarda `[[ ]]` yo'q; 4 tasi har xil; faqat bittasi to'g'ri — boshqasi ham to'g'ri bo'lib qolmasin (sinonim, so'z tartibi erkinligi, ikki xil vid ham to'g'ri bo'lishi). Har savolda ` = izoh` bor; izohdan boshqa joyda « = » va `|` ishlatilmasin.
4. Grammatika aniq bo'lsin: rod, kelishik, son bilan kelishik (2 книги, 5 книг), vid, harakat fe'llari, imlo qoidalari (жи-ши, ча-ща, чу-щу; г, к, х, ж, ч, ш, щ dan keyin ы yozilmaydi), bosh harf (oylar va hafta kunlari kichik harf bilan: в понедельник, в мае). `ё` ni yozing (ещё, всё, её). Ruscha matnda o'zbekcha kirill harflari (ў қ ғ ҳ) va lotin harflari bo'lmasin.
5. DINIY MAVZU YO'Q (namoz, masjid, cherkov, ro'za, duo, Xudo/Бог, bayramlarning diniy ma'nosi, din allomalari, «слава богу», «ей-богу» kabi iboralar). Siyosiy bahsli mavzu ham yo'q (urush, chegaralar, siyosatchilar). Tarix/adabiyotda faqat betaraf faktlar. Haqiqiy odam haqida uydirma gap yozmang. Mashhur asar/she'r matnini ko'chirmang — matnlar o'zingizniki (maqollar mumkin).
6. Ismlar: Анна, Иван, Ольга, Максим, Наташа, Дмитрий, Сардор, Нодира, Алишер, Мадина, Тимур, Лола. Joylar: Ташкент, Самарканд, Бухара, Москва va h.k. Takroriy qolip gaplardan qoching, matnlar tabiiy va qiziqarli bo'lsin.
7. Yangi so'zlar oldingi `@w` larda bo'lmasin (check.py aytadi) va hafta mavzusidan olinsin. Boshqa agentlar parallel yozyapti — juda keng tarqalgan so'zlarni (дом, мама, книга, вода, хлеб…) faqat o'z haftangiz mavzusiga tegishli bo'lsa oling.

## Ish tartibi
Faqat o'zingizga berilgan kunlarning `tools/rus/dNNN.txt` fayllarini yozing (Write bilan, bittadan; yoki scratchpad'da `=== 29` bilan ajratilgan bitta fayl + `python tools/rus/_split.py fayl`). Katta matnni bash heredoc bilan yozmang (`\n` buziladi). Boshqa hech bir faylga tegmang, git/build/audio ishlatmang.
Oxirida `python tools/rus/check.py A B` — XATOLAR: 0 bo'lsin («so'z takror» xatosi boshqa agentning hali yozilmagan/yangi kuni bilan bo'lsa, o'zingizdagini boshqa so'zga almashtiring). Keyin o'z fayllaringizni bir marta qayta o'qib, ruscha grammatika (kelishik, rod, vid), tarjima va javoblarning yagona to'g'riligini tekshiring.

## Ko'rik (kun yozilgandan keyin)
Faqat o'z oralig'ingizdagi `tools/rus/dNNN.txt` ga tegasiz (Edit yoki kichik skript bilan aniq qatorlarni), build/git/audio ishlatilmaydi, yangi agent yollanmaydi.
1. Har faylni diskdan boshidan oxirigacha o'qing. Tekshiring: ruscha grammatika va imlo (kelishik, rod, vid, tinish belgisi, ё), tarjima to'g'riligi, javob yagonaligi (2 ta to'g'ri variant yo'q; birinchi variant haqiqatan to'g'ri), @g da boshqa tabiiy javob ham to'g'ri bo'lsa `|` bilan qo'shing, izohdagi qoida to'g'riligi, @rq/@lq javobi matndan chiqishi va [qator] raqami, savol oldidan o'qiladigan `[[ ]]` javobni oshkor qilmasligi, diniy/siyosiy mavzu yo'qligi.
2. `python tools/rus/check.py A B` — «so'z takror» chiqqan @w ni shu hafta mavzusidagi boshqa so'zga almashtiring (hech bir dNNN.txt ning @w ida yo'qligini grep bilan ko'ring); kunda kamida 6 so'z qolsin. Almashtirilgan so'z boshqa joyda ishlatilgan bo'lsa, zarar yo'q.
3. XATOLAR: 0 bo'lguncha. Hisobot qisqa: nechta fayl to'liq o'qildi, nimalar tuzatildi (raqam), nima shubhali qoldi. O'qimaganingizni o'qidim demang.
