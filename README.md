# 🎓 English kurs boti

Ingliz tilini o‘rganmoqchi bo‘lgan **hamma** uchun Telegram bot + mini-ilova (Web App).
Oila botidagi (`maktab-vazifa-bot` → `family.py`) ingliz tili kursining barcha imkoniyatlari shu yerga ko‘chirilgan.

## Imkoniyatlar
- **🎓 IELTS 7.0 kursi** — 30 hafta, kunlik 2 soatlik dars: Lug‘at, Grammatika, Reading, Listening, Writing, Speaking; mock imtihonlar, maqsad daraxti
- **📚 Darsliklar** — 41 kitob: 4000 Essential, Vocabulary in Use, Round-Up, Grammarway, Destination, Collocations, IELTS Vocabulary, Mindset, Global Storybooks; 13 xil mashq, SRS takrorlash
- **🧑‍🏫 SI ustoz** — Writing/Speaking’ni tekshiradi (Claude), ovoz va talaffuz (Gemini), savol-javob
- **⚔️ Duel** — do‘stlar bilan jonli duel, «kim birinchi», chaqiruv; ELO reyting (umumiy TOP-10 + do‘stlar), haftalik turnir
- **👥 Do‘stlar** — taklif havolasi (`t.me/<bot>?start=f<id>`) orqali; haftalik raqib, natijalar, tanga sovg‘asi
- **🪙 Tangalar** — kunlik sandiq, shaxsiy mukofotlar, jamg‘arma maqsadi, do‘kon (muzlatgich, qo‘shimcha savollar)
- **🔔 Eslatmalar** — har ko‘nikma uchun o‘z vaqti; audio va videolar **@english_kurs_er** kanalidan

## Fayllar
| Fayl / papka | Nima |
|---|---|
| `kurs_bot.py` | Bot + API + ilova serveri (aiogram 3, aiohttp) |
| `webapp/index.html` | Mini-ilova; `webapp/en.json` — inglizcha interfeys |
| `kurs/ielts7/` | Kurs rejasi va kunlik darslar (JSON), audio |
| `lugat/` | 41 kitob (JSON) va rasmlar |

## O‘rnatish (Render + Neon)
1. **Telegram**: @BotFather → `/newbot` → token. Botni **@english_kurs_er** kanaliga **admin** qiling (audio/video `file_id` lari har bot uchun alohida).
2. **Neon**: yangi loyiha → connection string (`postgresql://...`).
3. **Render** → New → Web Service → shu repo:
   - Build: `pip install -r requirements.txt`
   - Start: `python kurs_bot.py`
   - Environment:

| Nomi | Qiymati |
|---|---|
| `BOT_TOKEN` | BotFather tokeni |
| `DATABASE_URL` | Neon manzili |
| `ADMIN_IDS` | sizning Telegram ID (bir nechta — vergul bilan) |
| `ANTHROPIC_API_KEY` | Writing/Speaking tekshiruvi va ustoz |
| `GEMINI_API_KEY` | ovozli tekshiruv (ixtiyoriy) |
| `KURS_AI_DAY` / `KURS_ASK_DAY` / `GEM_DAY` | kunlik SI limitlari (standart 8 / 20 / 20) |

4. Deploy → botga `/start` → pastdagi **«Kurs»** tugmasi.

## Lokal ishga tushirish
`.env.example` dan `.env` yarating, so‘ng `python kurs_bot.py`. `DATABASE_URL` bo‘lmasa — `kurs.db` (SQLite), `BASE_URL` bo‘lmasa — polling.

## Bot buyruqlari
`/start` — boshlash · `/dost` — taklif havolasi · `/myid` — Telegram ID · `/stat` — statistika (faqat admin)
