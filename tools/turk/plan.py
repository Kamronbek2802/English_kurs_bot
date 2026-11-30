"""Turk tili: 365 kunlik reja (53 hafta, 8 bosqich) va boshlash imtihoni. O'quvchi — o'zbek tilida so'zlashuvchi."""

PHASES = [
    (1, "Harflar va birinchi gaplar", 1, 4, "A0", "Talaffuz, unlilar uyg‘unligi, tanishuv, 150 so‘z"),
    (2, "Kundalik hayot", 5, 12, "A1", "Kelishiklar, hozirgi zamon, 500 so‘z"),
    (3, "Shahar, bozor, sayohat", 13, 20, "A1+", "O‘tgan va kelasi zamon, buyruq, 900 so‘z"),
    (4, "Mustaqil muloqot", 21, 28, "A2", "Keng zamon, -miş, -ebilmek, 1400 so‘z"),
    (5, "Matn va suhbat", 29, 36, "B1", "Sifatdosh va ravishdoshlar, shart, nisbatlar, 2000 so‘z"),
    (6, "Matbuot va ma’ruza", 37, 44, "B2", "Qo‘shma zamonlar, ko‘chirma gap, 2600 so‘z"),
    (7, "Adabiy va ilmiy matn", 45, 49, "B2+", "Uslub, ibora, murakkab gaplar, 3000 so‘z"),
    (8, "Yuqori bosqich", 50, 53, "C1 sari", "Tahlil, insho, taqdimot, umumiy imtihon, 3300 so‘z"),
]
WEEKS = """Harflar va salomlashuv|Turk alifbosi: c ç ş j, ı ö ü, ğ; ism aytish
Unlilar uyg‘unligi|Ko‘plik -lar/-ler, bu/şu/o, mi savoli, değil, -(y)im
Men va oilam|Egalik qo‘shimchalari: -(i)m, -(i)n, -(s)i
Uyim va narsalarim|var / yok, egalik va bor-yo‘qlik
Qayerda?|O‘rin kelishigi -de/-da, ichida-ustida
Sonlar, vaqt, kunlar|Soat, sana, tartib sonlar -inci
Yo‘nalish|Jo‘nalish -(y)e va chiqish -den kelishiklari
Kun tartibi|Hozirgi zamon -(i)yor (tasdiq)
Ovqat va ichimlik|-(i)yor inkor va savol; istemek
Bozor va narxlar|Tushum kelishigi -(y)i
Kiyim, rang, ob-havo|Sifat darajalari: daha, en
Takror va A1 sinovi|A1 umumiy takror
Kecha nima qildim?|O‘tgan zamon -di
Dam olish kuni|-di inkor, savol; idi (-ydi)
Shahar va yo‘l|Buyruq va iltimos: -in, -ir misin
Kim bilan, nima bilan|ile / -(y)le; qaratqich -(n)in va izofa
Rejalar|Kelasi zamon -(y)ecek
Sog‘liq|Tana a’zolari, ağrımak; -meli
Maktab va o‘qish|-mek istemek, -meyi sevmek
Takror va A1+ sinovi|A1+ umumiy takror
Odatlar|Keng zamon -(i)r tasdiq
Va’da va taklif|Keng zamon inkor -mez; -elim
Qila olaman|-(y)ebilmek, -(y)ememek
Eshitganlarim|-miş o‘tgan zamon
Ish va kasb|-mek için, -mek üzere
Tabiat va hayvonlar|Ravishlar, gibi, kadar
Sport va bo‘sh vaqt|-mek, -me, -iş harakat nomlari
Takror va A2 sinovi|A2 umumiy takror
Shaxslar va tarix|-(y)en sifatdoshi
Yangiliklar|-dik sifatdoshi (-diği)
Iqtisod asoslari|-(y)ecek sifatdoshi
Ta’lim|-(y)ince, -(y)ken, -meden ravishdoshlari
Jamiyat|-(y)ip, -(y)erek, -dikçe
Fan va salomatlik|Shart: -se, eğer
Madaniyat|Majhul -il/-in, orttirma -dir/-t
Takror va B1 sinovi|B1 umumiy takror
Matbuot tili|-mekte, -miştir, rasmiy uslub
Qonun va davlat|Ko‘chirma gap: -diğini söylemek
Atrof-muhit|Qo‘shma zamonlar: -iyordu, -mişti
Psixologiya|-ecekti, -irdi; pushaymon
Hikoya|O‘zlik va birgalik nisbatlari -in, -iş
Rasmiy xat|Xat qoliplari, -mesini rica etmek
Bahs va fikr|Bog‘lovchilar: oysa, halbuki, rağmen
Takror va B2 sinovi|B2 umumiy takror
Zamonaviy nasr|-mişçesine, -casına
Maqol va iboralar|Deyimler ve atasözleri
Ilmiy matn|Ilmiy uslub, atamalar
She’riyat|She’r tili, vazn, obraz
Qiyosiy uslub|O‘zbekcha–turkcha: aldamchi so‘zlar va farqlar
Insho|Kirish, dalil, xulosa
Taqdimot|Og‘zaki nutq uslublari
Tarjima|O‘zbekcha–turkcha tarjima amaliyoti
Yakuniy imtihon|Umumiy takror""".split("\n")
assert len(WEEKS) == 53
PLAN = {
    "key": "turk365", "title": "Turk tili", "icon": "🇹🇷", "lang": "tr", "order": 20, "self_paced": True, "days": 365, "minutes": 40,
    "goal": "Turk tili: 0 dan yuqori darajagacha", "from_band": "0", "start": "2026-11-30", "end": "2027-11-29",
    "phases": [{"n": n, "title": t, "weeks": [a, b], "level": lv, "band": lv, "goal": g} for n, t, a, b, lv, g in PHASES],
    "weeks": [{"n": i + 1, "phase": next(p[0] for p in PHASES if p[2] <= i + 1 <= p[3]), "topic": w.split("|")[0], "grammar": w.split("|")[1], "reading_listening": "", "writing": "", "speaking": ""}
              for i, w in enumerate(WEEKS)],
}


def D(week):
    return 7 * (week - 1) + 1


# start — shu bosqichdan o'tolmasa qaysi kundan; after — oxirgi bosqichdan ham o'tsa
PLACE = {"need": 4, "stages": [
    {"title": "Birinchi gaplar", "level": "A0", "start": 1, "after": D(5), "qs": [
        ("Qaysi so‘zda oldingi unli cho‘zilib o‘qiladi?", "dağ", "gaz", "kaz", "dal"),
        ("[[Kitap___]] — kitoblar", "lar", "ler", "lır", "lör"),
        ("[[Bu ne?]] — ma’nosi?", "Bu nima?", "Bu kim?", "Bu qayerda?", "Bu nechta?"),
        ("«Men o‘qituvchi emasman»:", "Ben öğretmen değilim.", "Ben öğretmen yokum.", "Ben öğretmen değil.", "Ben öğretmenim yok."),
        ("«Mening uyim»:", "benim evim", "ben evin", "benim evi", "benin evim")]},
    {"title": "Kundalik hayot", "level": "A1", "start": D(5), "after": D(13), "qs": [
        ("[[Kalem masa___]] (Qalam stolda)", "da", "de", "ta", "dan"),
        ("[[Okul___ gidiyorum]] (Maktabga ketyapman)", "a", "da", "dan", "u"),
        ("[[Ben çay iç___]]", "iyorum", "iyor", "iyorsun", "yorum"),
        ("«Sutni ichyapman»:", "Sütü içiyorum.", "Sütte içiyorum.", "Sütün içiyorum.", "Süte içiyorum."),
        ("«Kattaroq»:", "daha büyük", "en büyük", "çok büyük", "büyükten")]},
    {"title": "Shahar va sayohat", "level": "A1+", "start": D(13), "after": D(21), "qs": [
        ("[[Dün sinemaya git___]] (bordim)", "tim", "dim", "tım", "iyorum"),
        ("«Uyning eshigi»:", "evin kapısı", "evi kapısı", "evden kapı", "evde kapısı"),
        ("[[Yarın Ankara’ya gid___]] (boraman)", "eceğim", "iyordum", "tim", "ecek"),
        ("«Otobus bilan»:", "otobüsle", "otobüste", "otobüsü", "otobüsten"),
        ("[[Kitap oku___ istiyorum]]", "mak", "mek", "ma", "duk")]},
    {"title": "Mustaqil muloqot", "level": "A2", "start": D(21), "after": D(29), "qs": [
        ("[[Her sabah kahve iç___]] (odatda ichaman)", "erim", "erem", "eceğim", "tim"),
        ("«Kelmaydi» (u, umuman):", "gelmez", "gelmer", "gelir değil", "gelir yok"),
        ("[[Türkçe konuş___]] (gapira olaman)", "abilirim", "ebilirim", "malıyım", "acağım"),
        ("[[Ali hastaymış.]] — ma’nosi?", "Ali kasal ekan.", "Ali kasal bo‘ladi.", "Ali kasal edi (o‘zim ko‘rdim).", "Ali kasal bo‘lsa."),
        ("«O‘qish uchun keldim»:", "Okumak için geldim.", "Okuyup geldim.", "Okumadan geldim.", "Okurken geldim.")]},
    {"title": "Matn va suhbat", "level": "B1", "start": D(29), "after": D(37), "qs": [
        ("[[Kapıda duran adam]] — ma’nosi?", "eshikda turgan odam", "odam eshikda turdi", "eshikni ochgan odam", "eshikda turmagan odam"),
        ("«Men o‘qigan kitob»:", "okuduğum kitap", "okuyan kitap", "okuyacağım kitap", "okudum kitap"),
        ("[[Yağmur yağar___ evde kalırım]] (yog‘sa)", "sa", "se", "ken", "ınca"),
        ("[[Mektup yazıldı.]] — ma’nosi?", "Xat yozildi.", "Xat yozdi.", "Xat yozdirdi.", "Xat yozyapti."),
        ("«Ko‘rmasdan ketdi»:", "Görmeden gitti.", "Görünce gitti.", "Görerek gitti.", "Görürken gitti.")]},
    {"title": "Yuqori", "level": "B2", "start": D(37), "after": D(45), "qs": [
        ("[[Geleceğini söyledi.]] — ma’nosi?", "Kelishini (kelajakda) aytdi.", "Kelganini aytdi.", "«Kel», dedi.", "Kelmasligini aytdi."),
        ("[[Ben gittiğimde o çoktan çık___]] (chiqib ketgan edi)", "mıştı", "ıyordu", "acaktı", "arsa"),
        ("«Yomg‘irga qaramay»:", "yağmura rağmen", "yağmur için", "yağmurdan beri", "yağmura göre"),
        ("[[Keşke gelseydin.]] — ma’nosi?", "Qaniydi kelgan bo‘lsang.", "Kelsang, ko‘ramiz.", "Kelishing kerak.", "Kelgan ekansan."),
        ("[[Göz atmak]] — ma’nosi?", "ko‘z yugurtirmoq", "ko‘zini yummoq", "nazardan qolmoq", "ko‘z tegmoq")]},
]}
