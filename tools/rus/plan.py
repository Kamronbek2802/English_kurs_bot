"""Rus tili: 365 kunlik reja (53 hafta, 8 bosqich) va boshlash imtihoni. O'quvchi — o'zbek tilida so'zlashuvchi."""

PHASES = [
    (1, "Alifbo va birinchi gaplar", 1, 4, "A0", "Kirill alifbosi, urg‘u, tanishuv, 150 so‘z"),
    (2, "Kundalik hayot", 5, 12, "A1", "Rod, ko‘plik, hozirgi zamon, 3 kelishik, 500 so‘z"),
    (3, "Shahar, bozor, sayohat", 13, 20, "A1+", "O‘tgan va kelasi zamon, fe’l turi, buyruq, 900 so‘z"),
    (4, "Mustaqil muloqot", 21, 28, "A2", "Hamma kelishiklar, -ся, harakat fe’llari, 1400 so‘z"),
    (5, "Matn va suhbat", 29, 36, "B1", "который, ko‘chirma gap, shart, sifatdosh va ravishdosh, 2000 so‘z"),
    (6, "Matbuot va ma’ruza", 37, 44, "B2", "Rasmiy uslub, murakkab predloglar, kirish so‘zlar, 2600 so‘z"),
    (7, "Adabiy va ilmiy matn", 45, 49, "B2+", "Uslub, ibora, murakkab gaplar, 3000 so‘z"),
    (8, "Yuqori bosqich", 50, 53, "C1 sari", "Tahlil, insho, taqdimot, umumiy imtihon, 3300 so‘z"),
]
WEEKS = """Alifbo: tanish harflar|А О У Э Ы И, М П Т К Б В Д Н Л Р С; urg‘u; Это…, Да / Нет
Alifbo: yangi harflar|Г Ж З Ф Х Ц Ч Ш Щ Й; Е Ё Ю Я; Ъ Ь; Меня зовут…, Как дела?
Men va oilam|Rod: он / она / оно; мой, моя, моё, мои; кто? что?
Uyim va narsalarim|Ko‘plik -ы / -и / -а; У меня есть… / нет
Qayerda?|Predlojniy kelishik: в / на + -е; Где? Здесь, там
Sonlar, vaqt, kunlar|Sonlar 1–1000, Который час?, hafta kunlari: в понедельник
Kun tartibi|Hozirgi zamon, I tuslanish: читать, делать, жить
Ovqat va ichimlik|II tuslanish: говорить, любить; есть, пить, хотеть
Bozor va narxlar|Vinitelniy kelishik (что? кого?): воду, книгу, брата; Сколько стоит?
Kiyim, rang, ob-havo|Sifat va otning moslashuvi: новый, новая, новое, новые; какой?
Qayoqqa boraman?|идти / ехать, ходить / ездить; Куда? в / на + vinitelniy
Takror va A1 sinovi|A1 umumiy takror
Kecha nima qildim?|O‘tgan zamon: -л, -ла, -ло, -ли; был, была
Dam olish kuni|Fe’l turi: делать / сделать, читать / прочитать
Shahar va yo‘l|Buyruq: читай(те), скажи(те); пожалуйста, налево, направо
Kim bilan, nima bilan|Tvoritelniy kelishik: с + -ом / -ой; работать кем?
Rejalar|Kelasi zamon: буду + infinitiv; сделаю, прочитаю
Sog‘liq|Datelniy kelishik: мне, тебе, брату; нужно, болит
Maktab va o‘qish|Roditelniy kelishik: нет + rod., у кого, из, от, после
Takror va A1+ sinovi|A1+ umumiy takror
Odatlar va qiziqishlar|-ся fe’llari: заниматься, нравиться, учиться
Taklif va iltimos|можно, нельзя, надо, должен; давай(те)…
Qila olaman|мочь, уметь; son va kelishik: 1 книга, 2 книги, 5 книг
Ko‘plik kelishiklari|Ko‘plikda kelishiklar: книг, книгам, книгами, о книгах
Ish va kasb|потому что, поэтому, чтобы, если, когда
Tabiat va hayvonlar|Qiyosiy daraja: больше, лучше, интереснее; самый
Sport va bo‘sh vaqt|Old qo‘shimchali harakat fe’llari: при-, у-, вы-, в-, пере-, до-
Takror va A2 sinovi|A2 umumiy takror
Shaxslar va tarix|Nisbiy gap: который (hamma kelishiklarda)
Yangiliklar|Ko‘chirma gap: сказал, что…; спросил, …ли; попросил, чтобы
Iqtisod asoslari|Shart mayli: если бы…, бы; хотел бы
Ta’lim|Ravishdosh: читая, прочитав
Jamiyat|Faol sifatdosh: читающий, читавший
Fan va salomatlik|Majhul sifatdosh: прочитанный, написан, открыт
Madaniyat|Majhul nisbat: строится, был построен
Takror va B1 sinovi|B1 umumiy takror
Matbuot tili|Rasmiy uslub: в связи с, в течение, в ходе; ot birikmalar
Qonun va jamiyat qoidalari|Murakkab predloglar: благодаря, несмотря на, в результате, по сравнению с
Atrof-muhit|Sabab va oqibat: так как, поскольку, из-за, вследствие
Psixologiya|Shaxssiz gaplar: мне кажется, хочется, не спится, приходится
Hikoya|Fe’l turi nozikliklari, hikoyada zamonlar
Rasmiy xat|Ariza va xat: Прошу…, Уважаемый…, С уважением
Bahs va fikr|Kirish so‘zlar: во-первых, однако, тем не менее, с одной стороны
Takror va B2 sinovi|B2 umumiy takror
Zamonaviy nasr|Badiiy uslub, so‘z tartibi va urg‘u
Maqol va iboralar|Фразеологизмы и пословицы
Ilmiy matn|Ilmiy uslub, atamalar, majhul qurilmalar
She’riyat|She’r tili, urg‘u va vazn, obraz
Qiyosiy uslub|O‘zbekcha–ruscha: aldamchi so‘zlar va farqlar
Insho|Kirish, dalil, xulosa
Taqdimot|Og‘zaki nutq uslublari
Tarjima|O‘zbekcha–ruscha tarjima amaliyoti
Yakuniy imtihon|Umumiy takror""".split("\n")
assert len(WEEKS) == 53
PLAN = {
    "key": "rus365", "title": "Rus tili", "icon": "🇷🇺", "lang": "ru", "order": 30, "self_paced": True, "days": 365, "minutes": 40,
    "goal": "Rus tili: 0 dan yuqori darajagacha", "from_band": "0", "start": "2026-11-30", "end": "2027-11-29",
    "phases": [{"n": n, "title": t, "weeks": [a, b], "level": lv, "band": lv, "goal": g} for n, t, a, b, lv, g in PHASES],
    "weeks": [{"n": i + 1, "phase": next(p[0] for p in PHASES if p[2] <= i + 1 <= p[3]), "topic": w.split("|")[0], "grammar": w.split("|")[1], "reading_listening": "", "writing": "", "speaking": ""}
              for i, w in enumerate(WEEKS)],
}


def D(week):
    return 7 * (week - 1) + 1


# start — shu bosqichdan o'tolmasa qaysi kundan; after — oxirgi bosqichdan ham o'tsa
PLACE = {"need": 4, "stages": [
    {"title": "Birinchi gaplar", "level": "A0", "start": 1, "after": D(5), "qs": [
        ("[[Это мой брат.]] — ma’nosi?", "Bu mening akam.", "Bu mening uyim.", "Bu sening akang.", "Bu mening otam."),
        ("«Mening ismim Anvar»:", "Меня зовут Анвар.", "Я зовут Анвар.", "Мне зовут Анвар.", "Моё зовут Анвар."),
        ("«Mening kitobim»:", "моя книга", "мой книга", "моё книга", "мои книга"),
        ("[[У меня есть сестра.]] — ma’nosi?", "Mening opam (singlim) bor.", "Men opamman.", "Opam uyda.", "Mening opam yo‘q."),
        ("«Stollar»:", "столы", "столи", "стола", "столе")]},
    {"title": "Kundalik hayot", "level": "A1", "start": D(5), "after": D(13), "qs": [
        ("[[Книга лежит на стол___.]]", "е", "у", "ом", "а"),
        ("[[Мы чита___ книгу.]]", "ем", "ет", "ют", "ешь"),
        ("[[Ты говор___ по-русски?]]", "ишь", "ит", "ешь", "ят"),
        ("«Men suv ichaman» (suvni):", "Я пью воду.", "Я пью вода.", "Я пью воде.", "Я пью водой."),
        ("«Yangi ko‘ylak»:", "новое платье", "новый платье", "новая платье", "новые платье")]},
    {"title": "Shahar va sayohat", "level": "A1+", "start": D(13), "after": D(21), "qs": [
        ("«Kecha u (qiz) kinoga bordi»:", "Вчера она ходила в кино.", "Вчера она ходил в кино.", "Вчера она ходит в кино.", "Вчера она будет ходить в кино."),
        ("[[Я пишу ручк___.]] (ruchka bilan)", "ой", "у", "е", "а"),
        ("«Ertaga men xat yozaman (yozib tugataman)»:", "Завтра я напишу письмо.", "Завтра я написал письмо.", "Завтра я пишу письмо вчера.", "Завтра я буду написать письмо."),
        ("[[Мне нужно к врачу.]] — ma’nosi?", "Menga shifokorga borish kerak.", "Men shifokorman.", "Shifokor menga keldi.", "Shifokorga qo‘ng‘iroq qildim."),
        ("«Bugun dars yo‘q»:", "Сегодня нет урока.", "Сегодня нет урок.", "Сегодня не урок.", "Сегодня нет уроку.")]},
    {"title": "Mustaqil muloqot", "level": "A2", "start": D(21), "after": D(29), "qs": [
        ("«Menga bu film yoqadi»:", "Мне нравится этот фильм.", "Я нравлюсь этот фильм.", "Меня нравится этот фильм.", "Мне нравлюсь этот фильм."),
        ("«Beshta talaba»:", "пять студентов", "пять студенты", "пять студента", "пять студентами"),
        ("[[Он пришёл домой.]] — ma’nosi?", "U uyga keldi.", "U uydan chiqdi.", "U uyga ketyapti.", "U uyni aylanib o‘tdi."),
        ("[[Москва больше, чем Ташкент?]] — «больше» nima?", "kattaroq", "eng katta", "katta", "kichikroq"),
        ("[[Я не пришёл, потому что ___ болел.]]", "я", "мне", "меня", "мной")]},
    {"title": "Matn va suhbat", "level": "B1", "start": D(29), "after": D(37), "qs": [
        ("«Men kecha ko‘rgan film»:", "фильм, который я видел вчера", "фильм, которого я видел вчера", "фильм, что я видел вчера был", "фильм, которому я видел вчера"),
        ("[[Он сказал, что придёт.]] — ma’nosi?", "U kelishini aytdi.", "U kelganini aytdi.", "«Kel», dedi u.", "U kelmasligini aytdi."),
        ("[[Если бы я знал, я бы помог.]] — ma’nosi?", "Bilganimda, yordam berardim.", "Bilsam, yordam beraman.", "Bildim va yordam berdim.", "Bilmasam ham yordam beraman."),
        ("«Kitob o‘qiyotib…»:", "читая книгу", "прочитав книгу", "читающий книгу", "прочитанная книга"),
        ("[[Дом был построен в 1990 году.]] — ma’nosi?", "Uy 1990-yilda qurilgan.", "U 1990-yilda uy qurdi.", "Uy 1990-yilda quriladi.", "Uyni 1990-yilda buzishdi.")]},
    {"title": "Yuqori", "level": "B2", "start": D(37), "after": D(45), "qs": [
        ("«Yomg‘irga qaramay»:", "несмотря на дождь", "благодаря дождю", "из-за дождя", "в течение дождя"),
        ("[[Мне не спится.]] — ma’nosi?", "Uyqum kelmayapti.", "Men uxlamayman.", "Menga uxlash mumkin emas.", "Men uxlab qoldim."),
        ("«Hurmat bilan» (xat oxirida):", "С уважением", "Уважаемый", "Прошу вас", "Тем не менее"),
        ("[[Тем не менее]] — ma’nosi?", "shunga qaramay", "shuning uchun", "masalan", "birinchidan"),
        ("[[Вешать нос]] — ma’nosi?", "tushkunlikka tushmoq", "burnini ko‘tarmoq", "aralashmoq", "aldamoq")]},
]}
