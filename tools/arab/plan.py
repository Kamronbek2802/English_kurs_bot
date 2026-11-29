"""Arab tili: 365 kunlik reja (53 hafta, 8 bosqich) va boshlash imtihoni."""

PHASES = [
    (1, "Alifbo va o‘qish", 1, 4, "A0", "28 harf, harakatlar, erkin o‘qish, salomlashuv, 150 so‘z"),
    (2, "Tanishuv va kundalik hayot", 5, 12, "A1", "Ot jumlasi, olmoshlar, moziy va muzoriʼ, 600 so‘z"),
    (3, "Uy, bozor, yo‘l", 13, 20, "A1+", "Sifatlovchi, izofa, ko‘plik, buyruq, 1000 so‘z"),
    (4, "Mustaqil muloqot", 21, 28, "A2", "Mansub va majzum fe’l, I–IV boblar, 1500 so‘z"),
    (5, "Matn va suhbat", 29, 36, "B1", "V–X boblar, shart jumlasi, sifatdosh, 2100 so‘z"),
    (6, "Matbuot va ma’ruza", 37, 44, "B1+/B2", "Inna va kana oilalari, hol, tamyiz, 2700 so‘z"),
    (7, "Adabiy va ilmiy matn", 45, 49, "B2+", "Balog‘at asoslari, murakkab jumlalar, 3100 so‘z"),
    (8, "Yuqori bosqich", 50, 53, "C1 sari", "Tahlil, insho, taqdimot, umumiy imtihon, 3400 so‘z"),
]
WEEKS = """Harflar: ا – ل|Harakatlar (fatha, kasra, zamma), harf shakllari
Harflar: م – ي, birinchi gaplar|Madd, sukun, shadda, tanvin, al-
Erkin o‘qish|So‘zlarni bo‘g‘inlab o‘qish, vasl hamzasi, ta marbuta
Men va atrofim|هذا / هذه / ذلك / تلك, savol: ما، من، هل
Tanishuv|Ajratilgan olmoshlar, ot jumlasi
Oila|Birikkan olmoshlar (-ي، -ك، -ه)
Kasblar va joylar|Muzakkar va muannas, ism nisbat
Sonlar 1–10, vaqt|Son va sanaladigan ot (3–10)
O‘tgan zamon|Moziy fe’l tuslanishi
Kun tartibi|Muzoriʼ fe’l tuslanishi
Ovqat va ichimlik|Maʼful bihi (mansub)
Takror va A1 sinovi|A1 umumiy takror
Uy va xonalar|Jar harflari: في، على، إلى، من، بـ، لـ
Bozor va narxlar|Sonlar 11–100
Kiyim va ranglar|Sifat va mavsuf
Shahar va yo‘l|Izofa birikmasi
Ob-havo va fasllar|Tasniya (juftlik)
Sog‘liq|Sog‘lom ko‘plik (muzakkar, muannas)
Maktab va o‘qish|Siniq ko‘plik qoliplari
Takror va A2 ga o‘tish|Buyruq va taqiq
Sayohat|Kelasi zamon: سـ، سوف
Ish va kasb|Mansub muzoriʼ: أن، لن، كي
Bayramlar va urf-odat|Majzum muzoriʼ: لم، لا
Do‘stlik|II va III boblar
Texnologiya|IV bob
Tabiat va hayvonlar|Ortiqlik darajasi (afʼal)
Sport va bo‘sh vaqt|Masdar
Takror va A2 sinovi|A2 umumiy takror
Tarix va shaxslar|V va VI boblar
Yangiliklar|VII va VIII boblar
Iqtisod asoslari|IX va X boblar
Ta’lim tizimi|Ism foʼil va ism mafʼul
Jamiyat|Nisbiy olmoshlar: الذي، التي
Salomatlik va fan|Shart jumlasi: إن، لو، إذا
Madaniyat|Majhul nisbat
Takror va B1 sinovi|B1 umumiy takror
Matbuot tili|Inna va singillari
Siyosat va qonun|Kana va singillari
Atrof-muhit|Hol
Psixologiya|Tamyiz
Adabiy hikoya|Istisno
Rasmiy xat|Masdar muavval
Bahs va fikr|Bog‘lovchilar, dalillash
Takror va B2 sinovi|B2 umumiy takror
Mumtoz nasr|Zaif fe’llar chuqur
Hikmat va maqollar|Balog‘at: tashbih
Ilmiy matn|Balog‘at: istiora, kinoya
She’riyat|Vazn va qofiya tushunchasi
Qiyosiy uslub|Murakkab jumla tahlili
Insho|Kirish, dalil, xulosa
Taqdimot|Og‘zaki nutq uslublari
Tarjima|O‘zbekcha–arabcha tarjima amaliyoti
Yakuniy imtihon|Umumiy takror""".split("\n")
assert len(WEEKS) == 53
PLAN = {
    "key": "arab365", "title": "Arab tili", "icon": "🕌", "lang": "ar", "order": 10, "self_paced": True, "days": 365, "minutes": 45,
    "goal": "Arab tili: 0 dan yuqori darajagacha", "from_band": "0", "start": "2026-11-29", "end": "2027-11-28",
    "phases": [{"n": n, "title": t, "weeks": [a, b], "level": lv, "band": lv, "goal": g} for n, t, a, b, lv, g in PHASES],
    "weeks": [{"n": i + 1, "phase": next(p[0] for p in PHASES if p[2] <= i + 1 <= p[3]), "topic": w.split("|")[0], "grammar": w.split("|")[1], "reading_listening": "", "writing": "", "speaking": ""}
              for i, w in enumerate(WEEKS)],
}
D = lambda week: 7 * (week - 1) + 1
# start — shu bosqichdan o'tolmasa qaysi kundan; after — oxirgi bosqichdan ham o'tsa
PLACE = {"need": 4, "stages": [
    {"title": "Alifbo va o‘qish", "level": "A0", "start": 1, "after": D(5), "qs": [
        ("بَيْتٌ — qanday o‘qiladi?", "baytun", "bitun", "nabtun", "taybun"),
        ("«shīn» harfi qaysi?", "ش", "س", "ث", "ض"),
        ("كِتَابٌ so‘zida nechta harf bor?", "4", "3", "5", "6"),
        ("الشَّمْسُ — to‘g‘ri o‘qilishi?", "ash-shamsu", "al-shamsu", "al-samsu", "as-samsu"),
        ("قَلَمٌ — ma’nosi?", "qalam", "kitob", "eshik", "uy")]},
    {"title": "Tanishuv", "level": "A1", "start": D(5), "after": D(13), "qs": [
        ("___ طَالِبٌ. (Men talabaman)", "أَنَا", "هُوَ", "أَنْتَ", "نَحْنُ"),
        ("هَذِهِ ___. (Bu mashina)", "سَيَّارَةٌ", "قَلَمٌ", "بَيْتٌ", "كِتَابٌ"),
        ("كِتَابُكَ — ma’nosi?", "sening kitobing", "mening kitobim", "uning kitobi", "bizning kitobimiz"),
        ("Kecha yozdim:", "كَتَبْتُ", "أَكْتُبُ", "سَأَكْتُبُ", "اُكْتُبْ"),
        ("ثَلَاثَةُ ___ (uchta kitob)", "كُتُبٍ", "كِتَابٍ", "كِتَابًا", "كِتَابَانِ")]},
    {"title": "Uy, bozor, yo‘l", "level": "A1+", "start": D(13), "after": D(21), "qs": [
        ("الكِتَابُ ___ الطَّاوِلَةِ. (stol ustida)", "عَلَى", "فِي", "مِنْ", "إِلَى"),
        ("بَيْتٌ ___ (katta uy)", "كَبِيرٌ", "كَبِيرَةٌ", "الكَبِيرُ", "كَبِيرَانِ"),
        ("بَابُ ___ (uyning eshigi)", "البَيْتِ", "البَيْتُ", "البَيْتَ", "بَيْتًا"),
        ("«Ikki talaba» (bosh kelishik):", "طَالِبَانِ", "طَالِبَيْنِ", "طُلَّابٌ", "طَالِبَاتٌ"),
        ("«Yoz!» (erkak kishiga):", "اُكْتُبْ", "تَكْتُبُ", "كَتَبَ", "يَكْتُبْ")]},
    {"title": "Mustaqil muloqot", "level": "A2", "start": D(21), "after": D(29), "qs": [
        ("أُرِيدُ أَنْ ___ (bormoqchiman)", "أَذْهَبَ", "أَذْهَبُ", "أَذْهَبْ", "ذَهَبْتُ"),
        ("لَمْ ___ أَمْسِ. (u kecha kelmadi)", "يَحْضُرْ", "يَحْضُرُ", "يَحْضُرَ", "حَضَرَ"),
        ("«O‘rgatdi» (II bob):", "عَلَّمَ", "عَلِمَ", "أَعْلَمَ", "تَعَلَّمَ"),
        ("هَذَا أَكْبَرُ ___ ذَلِكَ.", "مِنْ", "عَنْ", "إِلَى", "فِي"),
        ("كَتَبَ fe’lining masdari:", "كِتَابَةٌ", "كَاتِبٌ", "مَكْتُوبٌ", "مَكْتَبَةٌ")]},
    {"title": "Matn va suhbat", "level": "B1", "start": D(29), "after": D(37), "qs": [
        ("«Foydalandi» (X bob):", "اِسْتَخْدَمَ", "خَدَمَ", "اِنْخَدَمَ", "تَخَدَّمَ"),
        ("الطَّالِبَةُ ___ نَجَحَتْ (muvaffaqiyat qozongan talaba qiz)", "الَّتِي", "الَّذِي", "الَّذِينَ", "اللَّذَانِ"),
        ("كُتِبَ الدَّرْسُ — ma’nosi?", "dars yozildi", "dars yozdi", "darsni yozing", "dars yozyapti"),
        ("إِنْ تَدْرُسْ ___ (o‘qisang, muvaffaqiyat qozonasan)", "تَنْجَحْ", "تَنْجَحُ", "تَنْجَحَ", "نَجَحُ"),
        ("مَكْتُوبٌ — qaysi shakl?", "ism mafʼul", "ism foʼil", "masdar", "fe’l")]},
    {"title": "Yuqori", "level": "B2", "start": D(37), "after": D(45), "qs": [
        ("إِنَّ ___ مُجْتَهِدٌ.", "الطَّالِبَ", "الطَّالِبُ", "الطَّالِبِ", "طَالِبٌ"),
        ("كَانَ الجَوُّ ___.", "جَمِيلًا", "جَمِيلٌ", "جَمِيلٍ", "الجَمِيلُ"),
        ("جَاءَ الوَلَدُ ___ (kulib)", "ضَاحِكًا", "ضَاحِكٌ", "ضَاحِكٍ", "الضَّاحِكُ"),
        ("اِشْتَرَيْتُ كِيلُوغْرَامًا ___ (olma)", "تُفَّاحًا", "تُفَّاحٌ", "التُّفَّاحُ", "تُفَّاحُ"),
        ("حَضَرَ الطُّلَّابُ إِلَّا ___.", "وَاحِدًا", "وَاحِدٌ", "وَاحِدٍ", "الوَاحِدُ")]},
]}
