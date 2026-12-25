"""
English kurs boti — ingliz tilini o'rganmoqchi bo'lgan HAMMA uchun: IELTS 7.0 kursi, lug'at (41 kitob), Round-Up grammatika,
hikoyalar, mock imtihonlar, SI ustoz (Writing/Speaking tekshiruvi), so'z duellari, tangalar va eslatmalar.

  • token    — BOT_TOKEN
  • baza     — DATABASE_URL (Neon Postgres); bo'lmasa — kurs.db (SQLite, lokal sinov uchun)
  • manzil   — /app (ilova), /webhook, /fapi/... (API)
  • kirish   — Telegram'dagi har kim (o'zi ro'yxatdan o'tadi); ADMIN_IDS — admin (video ulash, tanga sozlamalari)
Oila botining (maktab-vazifa-bot / family.py) kurs qismidan ajratib olingan.
"""
import asyncio
import ctypes
import hashlib
import html
import json
import logging
import os
import re
import sys
import threading
import time
import zlib
from collections import OrderedDict
from collections.abc import Mapping
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from aiohttp import web

import ai_xizmat as AI
import robot_ai
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BufferedInputFile, CallbackQuery, ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup,
                           InputMediaDocument, MenuButtonWebApp, Message, WebAppInfo)
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiogram.webhook.aiohttp_server import SimpleRequestHandler

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).with_name(".env"))
except ImportError:
    pass

TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
ADMIN_IDS = list(dict.fromkeys(int(x) for x in re.findall(r"\d+", os.getenv("ADMIN_IDS") or "")))
BASE_URL = (os.getenv("BASE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
SQLITE_PATH = os.getenv("SQLITE_PATH") or str(Path(__file__).with_name("kurs.db"))
TZ = ZoneInfo("Asia/Tashkent")
WEBAPP = Path(__file__).parent / "webapp" / "index.html"
SECRET = hashlib.sha256(("kurs:" + TOKEN).encode()).hexdigest()[:32]
WD = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
WD_SHORT = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"]
MONTHS = ["", "yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]
MONTHS_T = ["", "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"]
REMIND_WINDOW = 15
BOT_USERNAME = ""
router = Router()
log = logging.getLogger("kurs")

INDEXES = (("ix_coins_user_d", "kurs_coins(user_id, d)"), ("ix_coins_user_ref", "kurs_coins(user_id, ref)"),
           ("ix_kprog_user", "kurs_prog(user_id, course)"), ("ix_kmist_user", "kurs_mist(user_id, course)"), ("ix_kchat_user", "kurs_chat(user_id, course)"),
           ("ix_lsrs_user_due", "lugat_srs(user_id, due)"), ("ix_duel_course", "kurs_duel_match(course, state)"), ("ix_friends_b", "friends(b)"))
MIGRATE = (("books", "link TEXT"),)          # 🔗 Mutolaa sahifasi (oila botidan ko‘chadi)
SCHEMA = """
CREATE TABLE IF NOT EXISTS members (user_id BIGINT PRIMARY KEY, name TEXT, emoji TEXT, username TEXT, ref BIGINT, created_at TEXT, blocked INTEGER);
CREATE TABLE IF NOT EXISTS anketa (user_id BIGINT PRIMARY KEY, age INTEGER NOT NULL, region TEXT, place TEXT, src TEXT, src_x TEXT, who TEXT, goal TEXT, level TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS friends (a BIGINT NOT NULL, b BIGINT NOT NULL, at TEXT, PRIMARY KEY (a, b));
CREATE TABLE IF NOT EXISTS blocks (a BIGINT NOT NULL, b BIGINT NOT NULL, at TEXT, PRIMARY KEY (a, b));
CREATE TABLE IF NOT EXISTS feedback (id {pk}, user_id BIGINT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, about BIGINT, status TEXT NOT NULL DEFAULT 'new',
  reply TEXT, reply_by BIGINT, reply_at TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS books (id {pk}, user_id BIGINT NOT NULL, title TEXT NOT NULL, author TEXT, pages INTEGER, current INTEGER NOT NULL DEFAULT 0,
  start_page INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, started TEXT, due TEXT, finished TEXT, created_at TEXT, rating INTEGER, summary TEXT,
  private INTEGER, fmt TEXT);
CREATE TABLE IF NOT EXISTS book_log (book_id INTEGER NOT NULL, day TEXT NOT NULL, page INTEGER NOT NULL, PRIMARY KEY (book_id, day));
CREATE TABLE IF NOT EXISTS norms (user_id BIGINT PRIMARY KEY, quran_pages INTEGER, qazo_per_day INTEGER, qazo_total INTEGER, quran_start INTEGER,
  book_pages INTEGER, set_by BIGINT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS book_quotes (id {pk}, book_id INTEGER NOT NULL, text TEXT NOT NULL, page INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS library (id {pk}, list TEXT NOT NULL, title TEXT NOT NULL, author TEXT, pages INTEGER, note TEXT, place TEXT,
  pos INTEGER NOT NULL DEFAULT 0, created_by BIGINT, created_at TEXT, returned TEXT);
CREATE TABLE IF NOT EXISTS book_buy (id {pk}, title TEXT NOT NULL, author TEXT, price BIGINT, for_id BIGINT, prio INTEGER NOT NULL DEFAULT 2,
  shop TEXT, note TEXT, status TEXT NOT NULL DEFAULT 'want', created_by BIGINT, created_at TEXT, bought_by BIGINT, bought_at TEXT,
  paid BIGINT, expense_id INTEGER, lib_id INTEGER);
CREATE TABLE IF NOT EXISTS book_quiz (user_id BIGINT NOT NULL, book TEXT NOT NULL, best INTEGER NOT NULL DEFAULT 0, total INTEGER, tries INTEGER NOT NULL DEFAULT 0,
  last_at TEXT, PRIMARY KEY (user_id, book));
CREATE TABLE IF NOT EXISTS book_session (id {pk}, user_id BIGINT NOT NULL, book_id INTEGER NOT NULL, day TEXT NOT NULL, minutes INTEGER NOT NULL DEFAULT 0,
  pages INTEGER NOT NULL DEFAULT 0, at TEXT);
CREATE TABLE IF NOT EXISTS book_quiz_try (id {pk}, user_id BIGINT NOT NULL, book TEXT NOT NULL, score INTEGER NOT NULL, total INTEGER NOT NULL, secs INTEGER, at TEXT);
CREATE TABLE IF NOT EXISTS book_quiz_custom (id {pk}, book_title TEXT NOT NULL, author TEXT, created_by BIGINT, questions TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft',
  created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS sent (key TEXT PRIMARY KEY, day TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS app_seen (user_id BIGINT PRIMARY KEY, at TEXT);
CREATE TABLE IF NOT EXISTS app_time (user_id BIGINT NOT NULL, day TEXT NOT NULL, section TEXT NOT NULL, secs INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, day, section));
CREATE TABLE IF NOT EXISTS kurs_wcard (user_id BIGINT NOT NULL, course TEXT NOT NULL, k TEXT NOT NULL, wrong TEXT NOT NULL, rightv TEXT NOT NULL, why TEXT, cat TEXT,
  box INTEGER NOT NULL DEFAULT 0, due TEXT NOT NULL, created TEXT, source TEXT, PRIMARY KEY (user_id, course, k));
CREATE TABLE IF NOT EXISTS kurs_enroll (user_id BIGINT NOT NULL, course TEXT NOT NULL, start TEXT NOT NULL, exam TEXT, target TEXT, created_at TEXT,
  PRIMARY KEY (user_id, course));
CREATE TABLE IF NOT EXISTS kurs_prog (user_id BIGINT NOT NULL, course TEXT NOT NULL, day INTEGER NOT NULL, block TEXT NOT NULL, score INTEGER, total INTEGER,
  data TEXT, feedback TEXT, band REAL, at TEXT, PRIMARY KEY (user_id, course, day, block));
CREATE TABLE IF NOT EXISTS kurs_words (user_id BIGINT NOT NULL, course TEXT NOT NULL, w TEXT NOT NULL, uz TEXT, ex TEXT, box INTEGER NOT NULL DEFAULT 0,
  due TEXT NOT NULL, PRIMARY KEY (user_id, course, w));
CREATE TABLE IF NOT EXISTS kurs_mist (user_id BIGINT NOT NULL, course TEXT NOT NULL, day INTEGER NOT NULL, block TEXT NOT NULL, qi INTEGER NOT NULL,
  wrong TEXT, hits INTEGER NOT NULL DEFAULT 0, at TEXT, PRIMARY KEY (user_id, course, day, block, qi));
CREATE TABLE IF NOT EXISTS kurs_log (user_id BIGINT NOT NULL, course TEXT NOT NULL, d TEXT NOT NULL, kind TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0,
  ok INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, course, d, kind));
CREATE TABLE IF NOT EXISTS kurs_mock (user_id BIGINT NOT NULL, course TEXT NOT NULL, n INTEGER NOT NULL, part TEXT NOT NULL, data TEXT, score INTEGER,
  total INTEGER, band REAL, feedback TEXT, started TEXT, finished TEXT, PRIMARY KEY (user_id, course, n, part));
CREATE TABLE IF NOT EXISTS kurs_coins (id {pk}, user_id BIGINT NOT NULL, course TEXT NOT NULL, at TEXT, d TEXT NOT NULL, kind TEXT NOT NULL, ref TEXT,
  amount INTEGER NOT NULL, note TEXT);
CREATE TABLE IF NOT EXISTS kurs_duel_match (id {pk}, course TEXT NOT NULL, a BIGINT NOT NULL, b BIGINT NOT NULL, mode TEXT NOT NULL, seed BIGINT,
  qs TEXT NOT NULL, state TEXT NOT NULL, created TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS duel_ref (user_id BIGINT NOT NULL, rk TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, ok INTEGER NOT NULL DEFAULT 0,
  duels INTEGER NOT NULL DEFAULT 0, wins INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, rk));
CREATE TABLE IF NOT EXISTS lugat_prog (user_id BIGINT NOT NULL, b INTEGER NOT NULL, u INTEGER NOT NULL, ex TEXT NOT NULL, best INTEGER NOT NULL DEFAULT 0, total INTEGER,
  tries INTEGER NOT NULL DEFAULT 0, at TEXT, PRIMARY KEY (user_id, b, u, ex));
CREATE TABLE IF NOT EXISTS lugat_srs (user_id BIGINT NOT NULL, b INTEGER NOT NULL, u INTEGER NOT NULL, w TEXT NOT NULL, box INTEGER NOT NULL DEFAULT 0, due TEXT,
  PRIMARY KEY (user_id, b, w));
CREATE TABLE IF NOT EXISTS kurs_chat (id {pk}, user_id BIGINT NOT NULL, course TEXT NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL, at TEXT, tokens INTEGER);
"""


# @@@ HELPERS @@@


def esc(t) -> str:
    return html.escape(str(t or ""))


def now() -> datetime:
    return datetime.now(TZ)


_day_ctx: ContextVar = ContextVar("fam_day", default=None)   # oflayn qilingan amal — o'sha kun nomidan


def today() -> date:
    return _day_ctx.get() or now().date()


def d_iso(d) -> str:
    return d.isoformat() if isinstance(d, date) else str(d)


def d_parse(s) -> date:
    return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()


def uz_day(d: date) -> str:
    return f"{d.day}-{MONTHS[d.month]}"


# ---------------------------- Baza ----------------------------
class FamDB:
    """Postgres (asyncpg) yoki SQLite. SQL'da '?' — Postgres uchun $1, $2 ga aylanadi."""

    def __init__(self):
        self.pg = self.lite = None
        self.ver = 0   # har bir yozuvda oshadi — GET javoblar keshi shunga bog'lanadi
        self._qc = {}   # SELECT keshi: (sql, args) -> (jadvallar versiyasi, vaqt, qatorlar)
        self._tv = {}   # jadval -> versiya (yozuvda oshadi)
        self._tabs = {}

    def _bump(self, sql):
        self.ver += 1
        m = re.match(r"\s*(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+([a-z_]+)", sql, re.I)
        if m:
            t_ = m.group(1).lower()
            self._tv[t_] = self._tv.get(t_, 0) + 1
        else:   # noma'lum yozuv (ALTER va h.k.) — hamma kesh eskiradi
            self._qc.clear()

    async def connect(self, url: str = None):
        url = DATABASE_URL if url is None else url
        if url.startswith("postgres"):
            import asyncpg
            p = urlsplit(url)
            q = [(k, v) for k, v in parse_qsl(p.query) if k != "channel_binding"]
            clean = urlunsplit(("postgresql", p.netloc, p.path, urlencode(q), p.fragment))
            # min_size=1: bitta ulanish doim ochiq — har so'rovda yangi TLS-ulanish (0,3–0,5 s) qurilmaydi
            self.pg = await asyncpg.create_pool(clean, min_size=1, max_size=5, statement_cache_size=0,
                                                max_inactive_connection_lifetime=600)
            async with self.pg.acquire() as con:
                await con.execute(SCHEMA.format(pk="SERIAL PRIMARY KEY"))
                for t_, c_ in MIGRATE:
                    await con.execute(f"ALTER TABLE {t_} ADD COLUMN IF NOT EXISTS {c_}")
                for n_, on_ in INDEXES:
                    try:
                        await con.execute(f"CREATE INDEX IF NOT EXISTS {n_} ON {on_}")
                    except Exception as e:
                        log.warning("Indeks yaratilmadi (%s): %s", n_, e)
        else:
            import aiosqlite
            self.lite = await aiosqlite.connect(SQLITE_PATH)
            self.lite.row_factory = aiosqlite.Row
            await self.lite.executescript(SCHEMA.format(pk="INTEGER PRIMARY KEY AUTOINCREMENT").replace("BIGINT", "INTEGER"))
            for t_, c_ in MIGRATE:
                have = {r[1] for r in await (await self.lite.execute(f"PRAGMA table_info({t_})")).fetchall()}
                if c_.split()[0] not in have:
                    await self.lite.execute(f"ALTER TABLE {t_} ADD COLUMN {c_.replace('BIGINT', 'INTEGER')}")
            for n_, on_ in INDEXES:
                try:
                    await self.lite.execute(f"CREATE INDEX IF NOT EXISTS {n_} ON {on_}")
                except Exception as e:
                    log.warning("Indeks yaratilmadi (%s): %s", n_, e)
            await self.lite.commit()

    async def close(self):
        if self.pg:
            await self.pg.close()
        if self.lite:
            await self.lite.close()
        self.pg = self.lite = None

    @staticmethod
    def _pg(sql):
        n = 0

        def r(_):
            nonlocal n
            n += 1
            return f"${n}"
        return re.sub(r"\?", r, sql)

    async def _pgdo(self, how, sql, *a):
        """Neon uxlab qolganda ochiq ulanish uziladi — bir marta yangi ulanish bilan qayta urinamiz (foydalanuvchi xato ko'rmasin)."""
        for i in (0, 1):
            try:
                async with self.pg.acquire() as c:
                    return await getattr(c, how)(self._pg(sql), *a)
            except Exception as e:
                nm = type(e).__name__
                if i or not (nm in ("ConnectionDoesNotExistError", "InterfaceError", "ConnectionResetError", "ConnectionFailureError",
                                    "AdminShutdownError", "CannotConnectNowError", "TooManyConnectionsError") or isinstance(e, (OSError, asyncio.TimeoutError))):
                    raise
                log.warning("DB ulanishi uzildi (%s) — qayta ulanmoqda", nm)
                try:
                    await self.pg.expire_connections()
                except Exception:
                    pass

    async def fetch(self, sql, *a):
        # SELECT natijalari keshi: baza o'zgarmaguncha (ver) bir xil so'rov Neon'ga qayta yuborilmaydi.
        # Har bir so'rov — tarmoq orqali borib-kelish; sahifalar bir xil so'rovni o'nlab marta berardi.
        memo = sql.lstrip()[:6].upper() == "SELECT"
        if memo:
            k = (sql, a)
            tabs = self._tabs.get(sql)
            if tabs is None:
                tabs = self._tabs[sql] = tuple(sorted(set(re.findall(r"\b(?:FROM|JOIN)\s+([a-z_]+)", sql, re.I))))
            v0 = tuple(self._tv.get(t_, 0) for t_ in tabs)
            e = self._qc.get(k)
            if e and e[0] == v0 and time.time() - e[1] < 1800:
                return [dict(r) for r in e[2]]
        if self.pg:
            rows = [dict(r) for r in await self._pgdo("fetch", sql, *a)]
        else:
            cur = await self.lite.execute(sql, a)
            rows = [dict(r) for r in await cur.fetchall()]
        if memo and v0 == tuple(self._tv.get(t_, 0) for t_ in tabs):
            if len(self._qc) > 3000:
                self._qc.clear()
            self._qc[k] = (v0, time.time(), rows)
            return [dict(r) for r in rows]
        return rows

    async def fetchrow(self, sql, *a):
        rows = await self.fetch(sql, *a)
        return rows[0] if rows else None

    async def ping(self):
        if self.pg:
            await self._pgdo("fetchval", "SELECT 1")

    async def execute(self, sql, *a):
        self._bump(sql)
        if self.pg:
            await self._pgdo("execute", sql, *a)
            return
        await self.lite.execute(sql, a)
        await self.lite.commit()

    async def execute_quiet(self, sql, *a):
        """Yozuv, lekin GET javoblar keshini (ver) eskirtirmaydi — faqat shu jadval SELECT keshi yangilanadi (masalan, ilovada borlik vaqti)."""
        m = re.match(r"\s*(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+([a-z_]+)", sql, re.I)
        if m:
            self._tv[m.group(1).lower()] = self._tv.get(m.group(1).lower(), 0) + 1
        if self.pg:
            await self._pgdo("execute", sql, *a)
            return
        await self.lite.execute(sql, a)
        await self.lite.commit()

    async def insert(self, sql, *a) -> int:
        """INSERT ... RETURNING id"""
        self._bump(sql)
        if self.pg:
            return (await self.fetchrow(sql, *a))["id"]
        cur = await self.lite.execute(sql, a)
        row = await cur.fetchone()
        await self.lite.commit()
        return row["id"]


db = FamDB()

# @@@ KV @@@
_KV: dict = {}
_KV_OK = [False]


async def _kv_all() -> dict:
    """⚡ kv jadvali server xotirasida: ishga tushganda bir marta o'qiladi, keyin har yozuv xotirani ham yangilaydi.
    Oldin har kv o'zgarganda (duel, yutuq, video…) butun jadval Neon'dan qayta yuklanardi — hamma sahifa sekinlashardi."""
    if not _KV_OK[0]:
        rows = await db.fetch("SELECT key, value FROM kv")
        if not _KV_OK[0]:
            d = {r["key"]: r["value"] for r in rows}
            d.update(_KV)                 # o'qish paytida yozilganlar ustun
            _KV.clear(); _KV.update(d)
            _KV_OK[0] = True
    return _KV


async def kv_get(key):
    return (await _kv_all()).get(key)


async def kv_like(prefix) -> dict:
    """kv kalitlari prefiks bo'yicha (LIKE 'prefix%' o'rniga) — xotiradan."""
    return {k: v for k, v in (await _kv_all()).items() if k.startswith(prefix)}


async def kv_del(key):
    await db.execute("DELETE FROM kv WHERE key=?", key)
    _KV.pop(key, None)



async def kv_set(key, value, quiet=False):
    """quiet=True — hisob keshi (yutuqlar, o'tgan oy indeksi): GET javoblar keshini eskirtirmaydi."""
    sql = "INSERT INTO kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value"
    await (db.execute_quiet(sql, key, value) if quiet else db.execute(sql, key, value))
    _KV[key] = value


# @@@ MEMBERS @@@
# ---------------------------- 👥 Foydalanuvchilar: har kim o'zi ro'yxatdan o'tadi; do'stlar — taklif havolasi orqali ----------------------------
_members: dict = {}      # user_id -> dict (xotirada; ilovaga birinchi kirganda qo'shiladi)
_friends: dict = {}      # user_id -> set(do'stlar)
_blocks: dict = {}       # user_id -> set(u bloklaganlar); blok ikki tomonlama ta'sir qiladi
_MGR: set = set()        # 🛠 menejerlar (admin tayinlaydi; kv "managers")
_MUTE: set = set()       # yangi a'zo xabarini o'chirib qo'ygan admin/menejerlar (kv "mgr_mute")
_HID: set = set()        # 🙈 yashirilgan a'zolar (menejer belgilaydi; kv "hidden") — boshqalarga umuman ko'rinmaydi
_BKM: set = set()        # 🗄 zaxira nusxani olmaydigan admin/menejerlar (kv "bk_mute")
_ANK: dict = {}          # 📝 anketalar: uid -> qator (jadval "anketa")
_AIOFF: set = set()      # 🧠 SI yopilgan a'zolar (kv "ai_off")
_BOT = {"b": None}       # bot obyekti (HTTP so'rovlardan xabar yuborish uchun)
_sent: set = set()       # yuborilgan eslatma kalitlari


async def load_cache():
    _members.clear(); _friends.clear(); _blocks.clear(); _sent.clear()
    await seen_load()
    for r in await db.fetch("SELECT * FROM members"):
        _members[r["user_id"]] = r
    for r in await db.fetch("SELECT a, b FROM friends"):
        _friends.setdefault(r["a"], set()).add(r["b"])
        _friends.setdefault(r["b"], set()).add(r["a"])
    for r in await db.fetch("SELECT a, b FROM blocks"):
        _blocks.setdefault(r["a"], set()).add(r["b"])
    _MGR.clear(); _MGR.update(int(x) for x in _rjson(await kv_get("managers"), []) or [])
    _HID.clear(); _HID.update(int(x) for x in _rjson(await kv_get("hidden"), []) or [])
    _MUTE.clear(); _MUTE.update(int(x) for x in _rjson(await kv_get("mgr_mute"), []) or [])
    _BKM.clear(); _BKM.update(int(x) for x in _rjson(await kv_get("bk_mute"), []) or [])
    _ANK.clear()
    for r in await db.fetch("SELECT * FROM anketa"):
        _ANK[r["user_id"]] = dict(r)
    _AIOFF.clear(); _AIOFF.update(int(x) for x in _rjson(await kv_get("ai_off"), []) or [])
    for r in await db.fetch("SELECT key FROM sent WHERE day >= ?", d_iso(today() - timedelta(days=1))):
        _sent.add(r["key"])
    await db.execute("DELETE FROM sent WHERE day < ?", d_iso(today() - timedelta(days=3)))
    log.info("Kurs: %s foydalanuvchi", len(_members))


async def member_touch(user, ref=None) -> dict:
    """Yangi foydalanuvchini qo'shadi (yoki ismini yangilaydi). user — aiogram/WebApp User."""
    uid = user.id
    name = (" ".join(x for x in (user.first_name, user.last_name) if x) or "")[:40] or "O‘quvchi"
    un = (user.username or "")[:40]
    m = _members.get(uid)
    if m is None:
        m = {"user_id": uid, "name": name, "emoji": None, "username": un, "ref": ref if ref and ref != uid else None,
             "created_at": now().strftime("%Y-%m-%d %H:%M"), "blocked": None}
        _members[uid] = m
        await db.execute("INSERT INTO members(user_id, name, username, ref, created_at) VALUES(?, ?, ?, ?, ?) ON CONFLICT(user_id) DO NOTHING",
                         uid, name, un, m["ref"], m["created_at"])
        if m["ref"] and m["ref"] in _members:
            await friend_add(uid, m["ref"])
        try:
            asyncio.get_running_loop().create_task(staff_new_member(uid))
        except RuntimeError:
            pass
    elif (m.get("username") or "") != un or not m.get("name"):        # ism — foydalanuvchi o'zi o'zgartirgan bo'lsa, tegilmaydi
        m["username"], m["name"] = un, m.get("name") or name
        await db.execute_quiet("UPDATE members SET name=?, username=? WHERE user_id=?", m["name"], un, uid)
    return m


async def friend_add(a, b) -> bool:
    if a == b or b in _friends.get(a, set()):
        return False
    x, y = min(a, b), max(a, b)
    await db.execute("INSERT INTO friends(a, b, at) VALUES(?, ?, ?) ON CONFLICT DO NOTHING", x, y, now().strftime("%Y-%m-%d %H:%M"))
    _friends.setdefault(a, set()).add(b)
    _friends.setdefault(b, set()).add(a)
    return True


async def friend_del(a, b):
    x, y = min(a, b), max(a, b)
    await db.execute("DELETE FROM friends WHERE a=? AND b=?", x, y)
    _friends.get(a, set()).discard(b)
    _friends.get(b, set()).discard(a)


def blocked_pair(a, b) -> bool:
    return b in _blocks.get(a, ()) or a in _blocks.get(b, ())


def can_see(a, b) -> bool:
    """a b'ni ko'radimi (ro'yxat, karta, kitoblar, reyting): b — a'zo, bloklanmagan, yashirilmagan; bir-birini bloklamagan."""
    return a != b and b in _members and not _members[b].get("blocked") and b not in _HID and not blocked_pair(a, b)


def can_meet(a, b) -> bool:
    """O'zaro aloqa (duel, sovg'a, haftalik raqib): a b'ni ko'radi va a'ning o'zi ham yashirilmagan (aks holda ismi oshkor bo'lardi)."""
    return a not in _HID and can_see(a, b)


def seen_name(viewer, x) -> str:
    """Eski duellar tarixidagi ism — ko'rinmaydigan a'zoniki yashiriladi."""
    return member_name(x) if x == viewer or can_see(viewer, x) else "A’zo"


async def block_set(a, b, on=True):
    if on:
        await db.execute("INSERT INTO blocks(a, b, at) VALUES(?, ?, ?) ON CONFLICT DO NOTHING", a, b, now().strftime("%Y-%m-%d %H:%M"))
        _blocks.setdefault(a, set()).add(b)
        if await kv_get(f"kdvs:{a}") == str(b):
            await kv_set(f"kdvs:{a}", "")
    else:
        await db.execute("DELETE FROM blocks WHERE a=? AND b=?", a, b)
        _blocks.get(a, set()).discard(b)


def friends_of(uid) -> list:
    """Hamma a'zolar (bloklanganlardan tashqari) — duel, natijalar va sovg'alar. Tartib: hozir ilovada → do'stlar → oxirgi kirganlar."""
    fr, pc = _friends.get(uid, set()), _pclock()
    return sorted((x for x in _members if can_see(uid, x)),
                  key=lambda x: (pc - _seen.get(x, 0) > PRES_ON, x not in fr, -_seen.get(x, 0), member_name(x).lower()))


def member_name(uid) -> str:
    m = _members.get(uid) or {}
    return m.get("name") or "O‘quvchi"


def is_admin(uid) -> bool:
    return uid in ADMIN_IDS


def is_staff(uid) -> bool:
    """Admin yoki menejer — 🛠 Boshqaruv bo'limi va yangi a'zo xabarlari."""
    return uid in ADMIN_IDS or uid in _MGR


def staff_role(uid):
    return "admin" if uid in ADMIN_IDS else "manager" if uid in _MGR else None


can_manage = is_admin


def adm_on(request, uid) -> bool:
    """Admin amali faqat ilova «Admin» rejimida bo'lsa (A'zo rejimida — yo'q)."""
    return can_manage(uid) and request.get("mode") == "admin"


def staff_on(request, uid) -> bool:
    return is_staff(uid) and request.get("mode") == "admin"


def staff_kb():
    if not BASE_URL:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🛠 Boshqaruv", web_app=WebAppInfo(url=f"{BASE_URL}/app?mode=admin&tab=panel"))]])


async def staff_new_member(uid):
    """🆕 Yangi a'zo — admin va menejerlarga xabar (o'chirib qo'yganlardan tashqari)."""
    bot = _BOT["b"]
    m = _members.get(uid) or {}
    if not bot or os.getenv("NO_TELEGRAM"):
        return
    ref = m.get("ref")
    txt = (f"🆕 <b>Yangi a’zo:</b> {esc(member_name(uid))}" + (f" (@{esc(m.get('username'))})" if m.get("username") else "")
           + (f"\n🤝 {esc(member_name(ref))} taklifi bilan" if ref else "") + f"\n👥 Jami: <b>{len(_members)}</b>")
    for s in list(dict.fromkeys(list(ADMIN_IDS) + sorted(_MGR))):
        if s != uid and s not in _MUTE:
            await _notify(bot, s, txt, staff_kb())
            await asyncio.sleep(0.05)


def invite_link(uid) -> str:
    return f"https://t.me/{BOT_USERNAME}?start=f{uid}" if BOT_USERNAME else ""


async def _mark(key: str):
    _sent.add(key)
    await db.execute("INSERT INTO sent(key, day) VALUES(?, ?) ON CONFLICT DO NOTHING", key, d_iso(today()))


def _plus(hm: str, minutes: int) -> str:
    h, m = map(int, hm.split(":"))
    v = max(0, min(23 * 60 + 59, h * 60 + m + minutes))
    return f"{v // 60:02d}:{v % 60:02d}"


def _rjson(v, default):
    try:
        x = json.loads(v or "")
        return x if isinstance(x, (list, dict)) else default
    except (ValueError, TypeError):
        return default


def _pint(v, what, lo=0, hi=100000, empty=None):
    if v in (None, ""):
        return empty
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise FamError(f"{what}: raqam kiriting.")
    if not lo <= n <= hi:
        raise FamError(f"{what}: {lo} dan {hi} gacha bo‘lsin.")
    return n


NOTIFY_KEYS = ("duel", "rwreq", "cgift")


async def notify_cfg() -> dict:
    return {k: True for k in NOTIFY_KEYS}



# @@@ API @@@
# ---------------------------- Mini-ilova API ----------------------------
class FamError(Exception):
    def __init__(self, msg, status=400, data=None):
        super().__init__(msg)
        self.status = status
        self.data = data or {}


# GET javoblar keshi: bazaga biror yozuv bo'lmaguncha (db.ver) va 5 daqiqagacha bir xil so'rovga
# qayta hisoblamasdan javob beradi — bo'limdan bo'limga o'tish tezlashadi. motiv vaqtga bog'liq, keshlanmaydi.
_rc: dict = {}
_last_req = [0.0]
RC_TTL = 300
RC_SKIP = ("/fapi/streaks", "/fapi/motiv", "/fapi/kurs/duel", "/fapi/bduel", "/fapi/hduel", "/fapi/lduel", "/fapi/duel/inbox", "/fapi/presence", "/fapi/apptime")


def api(fn):
    async def wrapper(request: web.Request):
        try:
            init = request.headers.get("X-Init-Data", "")
            try:
                data = safe_parse_webapp_init_data(TOKEN, init)
            except ValueError:
                raise FamError("Ilovani Telegram ichidan oching.", 401)
            if not data.user or time.time() - data.auth_date.timestamp() > 7 * 86400:
                raise FamError("Sessiya eskirgan. Ilovani yopib, qayta oching.", 401)
            mem = await member_touch(data.user)
            if mem.get("blocked"):
                raise FamError("Siz faol bo‘lmaganingiz uchun guruhdan chiqarilgansiz. Qaytish uchun menejerga yozing." if mem.get("blocked") == 2
                               else "Siz bloklangansiz.", 403)
            request["uid"] = data.user.id
            request["mode"] = "admin" if request.headers.get("X-Mode") == "admin" and is_staff(data.user.id) else "member"
            _last_req[0] = time.time()
            _seen[data.user.id] = _pclock()
            rck = None
            if request.method == "GET" and request.path not in RC_SKIP:
                rck = (data.user.id, request["mode"], request.path_qs)
                e = _rc.get(rck)
                if e and e[0] == db.ver and e[1] == d_iso(today()) and time.time() - e[2] < RC_TTL:
                    return web.Response(text=e[3], content_type="application/json", headers={"X-Cache": "hit"})
            body = {}
            if request.method == "POST":
                try:
                    body = await request.json()
                except Exception:
                    body = {}
                if not isinstance(body, dict):
                    body = {}
            # oflayn navbatdan kelgan amal: _op — takror yuborilsa bir marta bajariladi; _at — amal qilingan kun (3 kungacha)
            op, at = body.pop("_op", None), body.pop("_at", None)
            opk = f"op:{data.user.id}:{str(op)[:48]}" if op else None
            if opk and await db.fetchrow("SELECT key FROM sent WHERE key=?", opk):
                return web.json_response({"ok": True, "dup": True})
            tok = None
            if at:
                try:
                    ad = d_parse(at)
                    if now().date() - timedelta(days=3) <= ad < now().date():
                        tok = _day_ctx.set(ad)
                except ValueError:
                    pass
            v0 = db.ver
            try:
                res = await fn(request, body)
            finally:
                if tok is not None:
                    _day_ctx.reset(tok)
            if db.ver != v0:
                rck = None   # handler o'zi yozuv qildi (masalan yangi yutuq belgilandi) — bu javob keshlanmaydi
            if opk:
                await db.execute("INSERT INTO sent(key, day) VALUES(?, ?) ON CONFLICT DO NOTHING", opk, d_iso(now().date()))
            if rck is not None:
                txt = json.dumps(res)
                if len(_rc) > 600:
                    for k_ in [k for k, v in _rc.items() if v[0] != db.ver]:
                        _rc.pop(k_, None)
                _rc[rck] = (db.ver, d_iso(today()), time.time(), txt)
                return web.Response(text=txt, content_type="application/json")
            return web.json_response(res)
        except FamError as e:
            return web.json_response({**e.data, "error": str(e)}, status=e.status)
        except Exception:
            log.exception("API xatosi: %s", request.path)
            return web.json_response({"error": "Serverda xatolik. Birozdan keyin qayta urinib ko‘ring."}, status=500)
    wrapper.inner = fn          # maktab boti umumiy kitob javoni uchun to'g'ridan-to'g'ri chaqiradi
    return wrapper


# ---------------------------- ⚡ Siqish (gzip): JSON javoblar 1 KB dan katta bo'lsa ----------------------------
@web.middleware
async def fam_gzip_mw(request, handler):
    resp = await handler(request)
    try:
        if (request.path.startswith("/fapi/") and request.path != "/fapi/kurs/ask_stream" and type(resp) is web.Response
                and resp.status == 200 and not resp.headers.get("Content-Encoding") and "gzip" in request.headers.get("Accept-Encoding", "").lower()
                and resp.body is not None and len(resp.body) > 1024 and (resp.content_type or "").endswith("json")):
            resp.enable_compression(web.ContentCoding.gzip)
            resp.headers["Vary"] = "Accept-Encoding"
    except Exception:
        pass
    return resp


# ---------------------------- ⏱ Ilovada o'tgan vaqt: har signalda (≈45 s) oraliq qo'shiladi; bo'limlar kesimida ----------------------------
TIME_SECTIONS = ("kurs", "lugat", "duel", "books", "friends")
TIME_GAP, TIME_STEP, TIME_FLUSH = 90, 60, 120
_tlast: dict = {}       # uid -> oxirgi signal (epoch)
_tacc: dict = {}        # (uid, day, section) -> yozilmagan soniyalar
_tflush = {"t": 0.0}


def app_time_tick(uid, tab):
    t = _pclock()
    last, _tlast[uid] = _tlast.get(uid), t
    if last is None or t - last > TIME_GAP or t <= last:
        return 0
    sec = int(min(t - last, TIME_STEP))
    sect = tab if tab in TIME_SECTIONS else "other"
    day = d_iso(today())
    k = (uid, day, sect)
    _tacc[k] = _tacc.get(k, 0) + sec
    return sec


async def app_time_flush(force=False):
    if not _tacc or (not force and _pclock() - _tflush["t"] < TIME_FLUSH):
        return
    _tflush["t"] = _pclock()
    items, _ = list(_tacc.items()), _tacc.clear()
    for (u, d, sct), sec in items:
        try:
            await db.execute_quiet("INSERT INTO app_time(user_id, day, section, secs) VALUES(?, ?, ?, ?) "
                                   "ON CONFLICT(user_id, day, section) DO UPDATE SET secs=app_time.secs+excluded.secs", u, d, sct, sec)
        except Exception:
            log.warning("app_time yozilmadi", exc_info=True)
            _tacc[(u, d, sct)] = _tacc.get((u, d, sct), 0) + sec


async def app_time_rows(uid, a: str, b: str) -> dict:
    """{day: {section: secs}} — bazadagi va hali yozilmagan soniyalar."""
    out: dict = {}
    for r in await db.fetch("SELECT day, section, secs FROM app_time WHERE user_id=? AND day>=? AND day<=?", uid, a, b):
        out.setdefault(r["day"], {})[r["section"]] = out.get(r["day"], {}).get(r["section"], 0) + int(r["secs"] or 0)
    for (u, d, sct), sec in _tacc.items():
        if u == uid and a <= d <= b:
            out.setdefault(d, {})[sct] = out.get(d, {}).get(sct, 0) + sec
    return out


async def app_time_sec(uid, day: str, section=None) -> int:
    r = (await app_time_rows(uid, day, day)).get(day, {})
    return int(r.get(section, 0) if section else sum(r.values()))


@api
async def f_apptime(request, body):
    """Ilovada o'tgan vaqt — faqat o'ziniki."""
    uid = request["uid"]
    who = [uid]
    t = today()
    a = d_iso(t - timedelta(days=6))
    items = []
    for x in who:
        rows = await app_time_rows(x, a, d_iso(t))
        days = [{"d": d_iso(t - timedelta(days=6 - i)), "sec": sum(rows.get(d_iso(t - timedelta(days=6 - i)), {}).values())} for i in range(7)]
        sect: dict = {}
        for v in rows.values():
            for k, s_ in v.items():
                sect[k] = sect.get(k, 0) + s_
        items.append({"id": x, "name": member_name(x), "today": days[-1]["sec"], "week": sum(d["sec"] for d in days), "days": days,
                      "today_sect": rows.get(d_iso(t), {}), "week_sect": sect})
    return {"items": items}


# ---------------------------- ✍️ Writing/Speaking xato kartalari (SI tekshiruvidan; Leitner: 1, 3, 7, 14, 30 kun) ----------------------------
WC_STEPS = (1, 3, 7, 14, 30)
WC_CAP = 15


def wc_norm(t) -> str:
    t = str(t or "").lower().replace("’", "'").replace("‘", "'").replace("`", "'")
    t = re.sub(r"[^\w' ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def wc_close(a: str, b: str) -> bool:
    a, b = wc_norm(a), wc_norm(b)
    if a == b:
        return True
    if not a or not b:
        return False
    import difflib
    return len(b) >= 12 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.93


async def wcard_add(uid, key, fb, source):
    if not isinstance(fb, dict):
        return 0
    n = 0
    for f in fb.get("fix") or []:
        if not isinstance(f, dict):
            continue
        w, r = str(f.get("wrong") or "").strip()[:300], str(f.get("right") or "").strip()[:300]
        k = wc_norm(w)[:200]
        if not k or not r or wc_norm(r) == k:
            continue
        await db.execute("INSERT INTO kurs_wcard(user_id, course, k, wrong, rightv, why, cat, box, due, created, source) VALUES(?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?) "
                         "ON CONFLICT(user_id, course, k) DO NOTHING", uid, key, k, w, r, str(f.get("why") or "")[:400], str(f.get("cat") or "other")[:20],
                         d_iso(today()), now().isoformat(timespec="seconds"), str(source)[:40])
        n += 1
    return n


async def wcard_backfill(uid, key):
    """Bir martalik: avvalgi SI tekshiruvlaridan kartalar yaratish."""
    fk = f"wcbf:{uid}:{key}"
    if await kv_get(fk):
        return
    for r in await db.fetch("SELECT day, block, feedback FROM kurs_prog WHERE user_id=? AND course=? AND feedback IS NOT NULL", uid, key):
        await wcard_add(uid, key, _rjson(r["feedback"], None), f"{r['day']}:{r['block']}")
    for r in await db.fetch("SELECT n, part, feedback FROM kurs_mock WHERE user_id=? AND course=? AND feedback IS NOT NULL AND part IN ('W', 'S')", uid, key):
        fb = _rjson(r["feedback"], None) or {}
        for f_ in (fb.values() if r["part"] == "W" else [fb]):
            await wcard_add(uid, key, f_, f"mock{r['n']}:{r['part']}")
    await kv_set(fk, "1")


async def wcard_counts(uid, key) -> dict:
    await wcard_backfill(uid, key)
    r = await db.fetchrow("SELECT COUNT(*) AS n, SUM(CASE WHEN due<=? THEN 1 ELSE 0 END) AS d, SUM(CASE WHEN box>=3 THEN 1 ELSE 0 END) AS m "
                          "FROM kurs_wcard WHERE user_id=? AND course=?", d_iso(today()), uid, key)
    return {"total": int(r["n"] or 0), "due": int(r["d"] or 0), "learned": int(r["m"] or 0)}


@api
async def f_kurs_wcards(request, body):
    uid = request["uid"]
    key = request.query.get("c") or str(body.get("c") or "")
    kurs_get(key)
    if not await kurs_enr(uid, key):
        raise FamError("Avval kursga yoziling.", 403)
    if request.method == "GET":
        cnt = await wcard_counts(uid, key)
        q = "SELECT k, wrong, rightv, why, cat, box, due FROM kurs_wcard WHERE user_id=? AND course=?"
        rows = await db.fetch(q + (" ORDER BY due, created" if request.query.get("all") else " AND due<=? ORDER BY due, created"),
                              *((uid, key) if request.query.get("all") else (uid, key, d_iso(today()))))
        items = [{"k": r["k"], "wrong": r["wrong"], "cat": r["cat"], "box": r["box"], "due": r["due"],
                  **({"right": r["rightv"], "why": r["why"]} if request.query.get("all") else {})} for r in rows[:60]]
        return {**cnt, "items": items}
    row = await db.fetchrow("SELECT * FROM kurs_wcard WHERE user_id=? AND course=? AND k=?", uid, key, str(body.get("k") or ""))
    if not row:
        raise FamError("Karta topilmadi.", 404)
    ans = str(body.get("answer") or "")
    shown = bool(body.get("shown"))
    ok = (not shown) and wc_close(ans, row["rightv"])
    box = min(len(WC_STEPS) - 1, row["box"] + 1) if ok else 0
    await db.execute("UPDATE kurs_wcard SET box=?, due=? WHERE user_id=? AND course=? AND k=?",
                     box, d_iso(today() + timedelta(days=WC_STEPS[box] if ok else 1)), uid, key, row["k"])
    await klog(uid, key, "wcard", 1, 1 if ok else 0)
    got = []
    if ok and await coins_today(uid, key, ("wcard",)) < WC_CAP:
        await coin(uid, key, "wcard", None, 1, "✍️ Xato tuzatildi", got)
    return {"ok": ok, "right": row["rightv"], "why": row["why"], "cat": row["cat"], "wrong": row["wrong"], "box": box,
            "coins": await coins_out(uid, key, got)}


# ---------------------------- 🎙 Speaking: ovozni Gemini tinglaydi (matn + talaffuz), keyin Claude baholaydi ----------------------------
GEM_DAY = int(os.getenv("GEM_DAY") or 20)          # kuniga ovozli tekshiruv (har kishiga)
GEM_MAX_B64 = 11_500_000          # ≈ 8.5 MB audio
_pron: dict = {}                   # pid -> (uid, pron dict, epoch)
GEM_PROMPT = ("You are an IELTS Speaking examiner. Listen to this recording of an Uzbek learner answering IELTS Speaking questions in English. "
              "Return ONLY a JSON object, no other text: {\"transcript\": \"exact verbatim English transcript (keep hesitations like uh, um)\", "
              "\"pronunciation\": {\"band_estimate\": 5.5, \"issues\": [{\"word\": \"word as intended\", \"heard\": \"how it sounded\", \"tip\": \"short tip in Uzbek (Latin script, o‘ g‘ ’)\"}], "
              "\"fluency_notes\": \"1–2 sentences in Uzbek about pace, pauses, intonation\"}}. Up to 6 issues, most important first. "
              "If there is no English speech, return {\"transcript\": \"\", \"pronunciation\": null}.")


def speak_crit(pron):
    if not pron:
        return '{"FC": 5.5, "LR": 5.5, "GRA": 5.5}', SPEAK_EXTRA
    notes = json.dumps(pron, ensure_ascii=False)[:2500]
    return ('{"FC": 5.5, "LR": 5.5, "GRA": 5.5, "P": 5.5}',
            "This is SPEAKING. The text is an automatic transcript of the learner's RECORDED VOICE. Do NOT penalize punctuation or capitalization. "
            "Grade Fluency & Coherence, Lexical Resource, Grammatical Range & Accuracy, and Pronunciation (P). "
            f"For Pronunciation use these notes from a listener who heard the audio: {notes}. Mention the 1–2 most important pronunciation points in 'next' (in Uzbek).")


def pron_take(uid, pid):
    x = _pron.get(str(pid or ""))
    if not x or x[0] != uid or time.time() - x[2] > 3600:
        return None
    return x[1]


@api
async def f_kurs_speak(request, body):
    """{c, audio: base64, mime} → {transcript, pron, pid}. Keyin kurs/answer yoki kurs/mock ga text + pid yuboriladi."""
    uid = request["uid"]
    key = str(body.get("c") or "")
    kurs_get(key)
    if not await kurs_enr(uid, key):
        raise FamError("Avval kursga yoziling.", 403)
    ai_guard(uid)
    if not AI.voice_on():
        raise FamError("Ovozli tekshiruv hozircha yoqilmagan — klaviatura mikrofonidan foydalaning.", 503)
    b64 = str(body.get("audio") or "")
    mime = str(body.get("mime") or "audio/webm").split(";")[0].strip().lower()
    if mime not in ("audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav", "audio/aac", "audio/x-m4a"):
        raise FamError("Bu ovoz formati qo‘llab-quvvatlanmaydi.")
    if len(b64) < 2000:
        raise FamError("Yozuv juda qisqa — kamida bir necha gap gapiring.")
    if len(b64) > GEM_MAX_B64:
        raise FamError("Yozuv juda uzun — 3 daqiqagacha gapiring.")
    dk = f"gem:{uid}:{d_iso(today())}"
    used = int(await kv_get(dk) or 0)
    if used >= GEM_DAY:
        raise FamError(f"Bugungi ovozli tekshiruvlar tugadi ({GEM_DAY} ta). Klaviatura mikrofonidan foydalaning.")
    await kv_set(dk, str(used + 1))
    out = await ai_run(AI.hear(mime, b64, GEM_PROMPT, _jparse))
    tr = str(out.get("transcript") or "").strip()[:8000]
    if not tr:
        raise FamError("Yozuvda inglizcha nutq eshitilmadi — qayta yozib ko‘ring.")
    pron = out.get("pronunciation") if isinstance(out.get("pronunciation"), dict) else None
    import secrets
    pid = secrets.token_hex(8)
    for k_ in [k for k, v in _pron.items() if time.time() - v[2] > 3600]:
        _pron.pop(k_, None)
    _pron[pid] = (uid, pron, time.time())
    return {"transcript": tr, "pron": pron, "pid": pid, "left": GEM_DAY - used - 1}


# ---------------------------- 🟢 Ilovada borlik: ilova ochiq turganda har ~45 s «ping»; oxirgi kirish vaqti ----------------------------
_pclock = time.time    # testlarda almashtiriladi
PRES_ON = 75            # shuncha soniya ichida signal kelgan bo'lsa — «ilovada»
PRES_SAVE = 120         # bazaga ko'pi bilan shuncha soniyada bir marta yoziladi
_seen: dict = {}        # uid -> oxirgi signal (epoch)
_seen_saved: dict = {}  # uid -> bazaga yozilgan oxirgi vaqt (epoch)


async def seen_load():
    _seen.clear()
    for r in await db.fetch("SELECT user_id, at FROM app_seen"):
        try:
            _seen[r["user_id"]] = datetime.fromisoformat(r["at"]).timestamp() if r["at"] else 0
        except ValueError:
            pass
        _seen_saved[r["user_id"]] = _seen.get(r["user_id"], 0)


async def seen_touch(uid, save=True):
    t = _pclock()
    _seen[uid] = t
    if save and t - _seen_saved.get(uid, 0) >= PRES_SAVE:
        _seen_saved[uid] = t
        at = datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds")
        try:
            await db.execute_quiet("INSERT INTO app_seen(user_id, at) VALUES(?, ?) ON CONFLICT(user_id) DO UPDATE SET at=excluded.at", uid, at)
        except Exception:
            log.warning("app_seen yozilmadi", exc_info=True)


def pres_one(uid) -> dict:
    t = _seen.get(uid)
    if not t:
        return {"on": False, "sec": None, "at": None}
    sec = max(0, int(_pclock() - t))
    loc = datetime.fromtimestamp(t, timezone.utc).astimezone(TZ)
    return {"on": sec <= PRES_ON, "sec": sec, "at": loc.strftime("%Y-%m-%dT%H:%M")}


def pres_for(viewer) -> dict:
    """Do'stlarning onlayn holati."""
    who = friends_of(viewer)
    return {"items": {str(x): {**pres_one(x), "name": member_name(x)} for x in who if x}}


@api
async def f_presence(request, body):
    uid = request["uid"]
    if request.method == "POST":
        app_time_tick(uid, str(body.get("tab") or ""))
        await seen_touch(uid)
        await app_time_flush()
    return pres_for(uid)


# ---------------------------- 🚨 Ilova xatolari: telefondagi JS xatosi → log + adminga xabar ----------------------------
CLIENTLOG_GAP = 6 * 3600          # bir xil xato (a'zo + matn) shu oraliqda bir marta yuboriladi
CLIENTLOG_DAY_CAP = 20            # kuniga ko'pi bilan shuncha xabar (qolgani faqat logga)
_clientlog_seen: dict = {}
_clientlog_day = {"d": "", "n": 0}


@api
async def f_clientlog(request, body):
    uid = request["uid"]
    cut = lambda k, n: str(body.get(k) or "").replace("\x00", "")[:n]
    msg, where, tab, stack = cut("msg", 300), cut("where", 80), cut("tab", 30), cut("stack", 1500)
    ua, tgv, plat = cut("ua", 160), cut("tg", 20), cut("platform", 20)
    if not msg:
        return {"ok": True}
    log.warning("Ilova xatosi [%s · %s · %s · tg %s %s]: %s\n%s", member_name(uid), where, tab, tgv, plat, msg, stack)
    t = time.time()
    key = (uid, where, msg[:160])
    if t - _clientlog_seen.get(key, 0) < CLIENTLOG_GAP:
        return {"ok": True, "sent": False}
    if len(_clientlog_seen) > 500:
        for k in [k for k, v in _clientlog_seen.items() if t - v >= CLIENTLOG_GAP]:
            _clientlog_seen.pop(k, None)
    d = d_iso(today())
    if _clientlog_day["d"] != d:
        _clientlog_day.update(d=d, n=0)
    if _clientlog_day["n"] >= CLIENTLOG_DAY_CAP:
        return {"ok": True, "sent": False}
    _clientlog_seen[key] = t
    _clientlog_day["n"] += 1
    bot = _BOT["b"]
    if bot:
        top = "\n".join(stack.splitlines()[:6])[:800]
        text = (f"🚨 <b>Ilovada xato</b>\n👤 {esc(member_name(uid))} · bo‘lim: <code>{esc(tab or '—')}</code> · joyi: <code>{esc(where or '—')}</code>\n"
                f"📱 {esc(plat or '?')} · Telegram {esc(tgv or '?')}\n\n<code>{esc(msg)}</code>")
        if top and len(text) + len(esc(top)) < 3900:          # Telegram chegarasi 4096 — teg o'rtasidan kesilmasin
            text += f"\n<pre>{esc(top)}</pre>"
        for m in ADMIN_IDS:
            await _notify(bot, m, text)
    return {"ok": True, "sent": True}


def _hhmm(v, what="Vaqt", empty_ok=True):
    if v in (None, ""):
        if empty_ok:
            return None
        raise FamError(f"{what}ni kiriting.")
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(v).strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise FamError(f"{what} noto‘g‘ri (masalan 07:30).")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def _date(v, default=None) -> date:
    if not v:
        return default or today()
    try:
        return d_parse(v)
    except ValueError:
        raise FamError("Sana noto‘g‘ri.")

# @@@ NOTIFY @@@
# ---------------------------- Bot ----------------------------
def app_kb(extra=None):
    rows = [extra] if extra else []
    if BASE_URL:
        rows.append([InlineKeyboardButton(text="📱 Ilovani ochish", web_app=WebAppInfo(url=f"{BASE_URL}/app"))])
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


async def _notify(bot: Bot, uid: int, text: str, kb=None):
    try:
        await bot.send_message(uid, text, reply_markup=kb)
    except Exception as e:
        log.info("Xabar: %s ga yuborib bo‘lmadi: %s", uid, e)


# @@@ KURS @@@
# ---------------------------- 🎓 Kurs: katta maqsad → bosqich → hafta → kunlik dars ----------------------------
# Darslar kodda emas — kurs/<kalit>/ papkasidagi JSON fayllarda: plan.json (to'liq reja) va w01.json, w02.json ... (kunlik darslar).
# Keyingi oy darslari tayyor bo'lsa — shu papkaga yangi fayl qo'shiladi, kod o'zgarmaydi.
KURS_DIR = Path(__file__).parent / "kurs"
AI_KEYS_FILE = Path(os.getenv("AI_KEYS_FILE") or Path(__file__).with_name("ai_keys.json"))   # 🔑 ilovadan kiritilgan kalitlar (git va zaxiraga kirmaydi)
try:
    AI.KEYS.update({k: str(v) for k, v in json.loads(AI_KEYS_FILE.read_text(encoding="utf-8")).items() if v})
except (OSError, ValueError, AttributeError):
    pass


def ai_keys_save(d: dict):
    tmp = AI_KEYS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, AI_KEYS_FILE)


AI.setup()               # 🤖 SI xizmatlari navbati (ai_xizmat.py): Claude → Groq → Cloudflare → OpenRouter → Z.ai → Gemini, kaliti borlari
KURS_AI_DAY = int(os.getenv("KURS_AI_DAY") or (2 if AI.free_only() else 8))          # kuniga Writing/Speaking tekshiruvi (har kishiga)
KURS_ASK_DAY = int(os.getenv("KURS_ASK_DAY") or (5 if AI.free_only() else 20))        # kuniga ustozga savol; tekin limitlar hammaga umumiy — shuning uchun kam
SRS_STEPS = (1, 2, 4, 7, 15, 30)      # so'z takrorlash oraliqlari (kun)
QUIZ_KINDS = ("vocab", "grammar", "reading", "listening", "review")
FREE_KINDS = ("writing", "speaking")
_kurs: dict = {}


class _Dars(Mapping):
    """Bitta dars, mock yoki lug'at uniti: xotirada zlib bilan siqilgan JSON holida turadi, og'ir maydoni so'ralganda ochiladi.
    Oddiy maydonlar (title, kind, pic...) va `m` (ro'yxat sahifalariga kerakli sanoqlar) ochiq — hamma darsni aylanib chiqish arzon.
    Faqat o'qish uchun. Shu usul server xotirasini ~120 MB tejaydi (hamma kurslar oddiy dict holida ~150 MB edi)."""
    __slots__ = ("z", "ochiq", "kalit", "m")
    _oxirgi: OrderedDict = OrderedDict()          # oxirgi ochilganlari: {id: (dars, dict)}
    _qulf = threading.Lock()                      # hd_index alohida oqimda ishlaydi
    SONI = 40

    def __init__(self, d: dict, m: dict):
        self.z = zlib.compress(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 6)
        self.ochiq = {k: v for k, v in d.items() if v is None or isinstance(v, (str, int, float)) and len(str(v)) <= 200}
        self.kalit = tuple(sys.intern(k) for k in d)
        self.m = m

    def toliq(self) -> dict:
        k = id(self)
        with self._qulf:
            x = self._oxirgi.get(k)
            if x:
                self._oxirgi.move_to_end(k)
                return x[1]
        d = json.loads(zlib.decompress(self.z))
        with self._qulf:
            self._oxirgi[k] = (self, d)           # self saqlanadi — id qayta ishlatilib qolmaydi
            while len(self._oxirgi) > self.SONI:
                self._oxirgi.popitem(last=False)
        return d

    def __getitem__(self, k):
        if k in self.ochiq:
            return self.ochiq[k]
        if k not in self.kalit:
            raise KeyError(k)
        return self.toliq()[k]

    def __contains__(self, k):
        return k in self.kalit

    def __iter__(self):
        return iter(self.kalit)

    def __len__(self):
        return len(self.kalit)


def _kun(L: dict) -> _Dars:
    bl = L.get("blocks") or []
    return _Dars(L, {"ids": tuple(b["id"] for b in bl),
                     "nw": sum(1 for b in bl if isinstance(b.get("words"), list) for w in b["words"] if isinstance(w, dict) and w.get("w") and w.get("uz"))})


def _unit(x: dict) -> _Dars:
    ws = x.get("words") or []
    return _Dars(x, {"ex": tuple(k["id"] for k in x.get("blocks") or [] if k.get("k") == "ex"), "nw": len(ws), "pic": ws[0].get("pic") if ws else "",
                     "story": bool(x.get("story")), "gs": bool(x.get("gs")), "cover": (x.get("gs") or {}).get("cover")})


def xotira_qaytar():
    """Yuklashdan bo'shagan xotirani tizimga qaytaradi (Linux/glibc; boshqa joyda — hech narsa)."""
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (AttributeError, OSError, TypeError):
        pass


def kurs_load():
    _kurs.clear()
    if not KURS_DIR.exists():
        return
    for d in sorted(p for p in KURS_DIR.iterdir() if p.is_dir()):
        try:
            plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
        except Exception as e:
            log.warning("Kurs rejasi o'qilmadi (%s): %s", d.name, e)
            continue
        days = {}
        for f in sorted(d.glob("w*.json")):
            try:
                for L in json.loads(f.read_text(encoding="utf-8")):
                    days[int(L["day"])] = _kun(L)
            except Exception as e:
                log.warning("Kurs darslari o'qilmadi (%s): %s", f.name, e)
        mocks = {}
        for f in sorted(d.glob("m*.json")):
            try:
                m = json.loads(f.read_text(encoding="utf-8"))
                mocks[int(m["n"])] = _Dars(m, {})
            except Exception as e:
                log.warning("Mock o'qilmadi (%s): %s", f.name, e)
        try:
            topics = json.loads((d / "topics.json").read_text(encoding="utf-8")) if (d / "topics.json").exists() else []
        except Exception:
            topics = []
        plan["key"] = plan.get("key") or d.name
        try:
            place = json.loads((d / "placement.json").read_text(encoding="utf-8")) if (d / "placement.json").exists() else None
        except Exception as e:
            log.warning("Boshlash imtihoni o'qilmadi (%s): %s", d.name, e)
            place = None
        _kurs[plan["key"]] = {"plan": plan, "days": days, "mocks": mocks, "topics": topics, "place": place}
        kurs_post_load(_kurs[plan["key"]])
    for k in sorted(_kurs, key=lambda k: (_kurs[k]["plan"].get("order", 0), k)):      # birinchi kurs — standart (inglizcha)
        _kurs[k] = _kurs.pop(k)


def kurs_lang(key) -> str:
    return (_kurs.get(key) or {}).get("plan", {}).get("lang") or "en"


def kurs_en() -> list:
    """Inglizcha kurslar — kanal audio/videolari, duel manbasi va IELTS ballari faqat shularga tegishli."""
    return [k for k in _kurs if kurs_lang(k) == "en"]


def kurs_get(key):
    if not _kurs:
        kurs_load()
    c = _kurs.get(key)
    if not c:
        raise FamError("Kurs topilmadi.", 404)
    return c


_AR_MARK = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u0640]")
_AR_LET = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})


def _norm_ans(s) -> str:
    s = _AR_MARK.sub("", str(s or "")).translate(_AR_LET)          # arabcha: harakatsiz va hamzasiz yozilgani ham to'g'ri
    s = s.replace("İ", "i").lower().replace("ı", "i").replace("ё", "е").replace("’", "'").replace("‘", "'").strip()          # ruscha: ё o'rniga е ham to'g'ri
    s = re.sub(r"[^\w' ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^(the|a|an) ", "", s).replace(" ", "")          # ortiqcha bo'shliq xato emas


def ans_ok(q: dict, given) -> bool:
    if given is None or str(given).strip() == "":
        return False
    if q.get("t") in ("mcq", "tfng", "ynng"):
        return str(given).strip().casefold() == str(q["a"]).strip().casefold()          # upper() emas: turkcha «ı» va «i» ikkalasi ham «I» bo'lib qolardi
    g = _norm_ans(given)
    return any(g == _norm_ans(a) for a in str(q["a"]).split("|"))


def band_of(pct: float) -> float:
    """Reading/Listening foizidan taxminiy IELTS ball (40 savollik shkalaga yaqin)."""
    for lim, b in ((97, 9.0), (89, 8.5), (82, 8.0), (75, 7.5), (67, 7.0), (60, 6.5), (52, 6.0), (42, 5.5), (33, 5.0), (25, 4.5), (17, 4.0)):
        if pct >= lim:
            return b
    return 3.5


def block_public(b: dict, done: bool) -> dict:
    """Javoblar faqat topshirilgandan keyin ochiladi."""
    out = {k: v for k, v in b.items() if k not in ("qs", "script", "model")}
    if b.get("qs") is not None:
        if b["kind"] == "speaking":
            out["qs"] = b["qs"]
        else:
            out["qs"] = [q if done else {k: v for k, v in q.items() if k not in ("a", "why", "sayA")} for q in b["qs"]]
    if b["kind"] == "listening":
        out["script"] = b["script"] if done else None          # matn javobdan keyin ko'rinadi
        out["audio"] = audio_lines(b)                          # ovoz uchun (ekranda ko'rsatilmaydi)
    if b.get("model") is not None:
        out["model"] = b["model"] if done else None
    return out


def audio_lines(b: dict) -> list:
    v = b.get("voices") or {}
    out = []
    for x in str(b.get("script") or "").split("\n"):
        m = re.match(r"\s*([A-Z])\s*:\s*(.+)", x)
        if m:
            out.append({"s": m.group(1), "v": v.get(m.group(1), "female"), "t": m.group(2).strip()})
        elif x.strip():
            out.append({"s": "A", "v": v.get("A", "female"), "t": x.strip()})
    return out


async def kurs_mini(uid):
    """«Bugun» sahifasi uchun: bugungi dars holati."""
    if not _kurs:
        kurs_load()
    for key, c in _kurs.items():
        enr = await kurs_enr(uid, key)
        if not enr:
            continue
        prog = await kurs_prog(uid, key)
        s = kurs_summary(c, prog, enr)
        L = c["days"].get(s["cur"])
        if not L:
            return {"key": key, "title": c["plan"]["title"], "n": s["cur"], "ready": False}
        done = [b for b in L["blocks"] if b["id"] in prog.get(s["cur"], {})]
        return {"key": key, "title": c["plan"]["title"], "n": s["cur"], "ready": True, "lesson": L["title"], "done": len(done), "total": len(L["blocks"]),
                "min_left": sum(int(b.get("min") or 0) for b in L["blocks"] if b not in done), "behind": s["cal"] - s["cur"]}
    return None


_EN_CACHE: dict = {}


async def page_en(request):
    """🌐 Ilovaning inglizcha rejimi uchun lug'at (o'zbekcha → inglizcha)."""
    p = WEBAPP.parent / "en.json"
    if not p.exists():
        raise web.HTTPNotFound()
    import gzip
    st = p.stat()
    k = (st.st_mtime_ns, st.st_size)
    if _EN_CACHE.get("key") != k:
        raw = p.read_bytes()
        _EN_CACHE.update(key=k, raw=raw, gz=gzip.compress(raw, 9), etag=f'"en-{st.st_mtime_ns:x}-{st.st_size:x}"')
    headers = {"Cache-Control": "no-cache", "ETag": _EN_CACHE["etag"], "Vary": "Accept-Encoding"}
    if _EN_CACHE["etag"] in request.headers.get("If-None-Match", ""):
        return web.Response(status=304, headers=headers)
    if "gzip" in request.headers.get("Accept-Encoding", "").lower():
        headers["Content-Encoding"] = "gzip"
        return web.Response(body=_EN_CACHE["gz"], content_type="application/json", charset="utf-8", headers=headers)
    return web.Response(body=_EN_CACHE["raw"], content_type="application/json", charset="utf-8", headers=headers)


AUD_NAME = re.compile(r"^[a-z0-9_-]{1,40}$")


async def page_audio(request):
    """🔊 Kurs audiosi (oldindan tayyorlangan inglizcha ovoz): /app/audio/<kurs>/<w01>.m4a | .json | packs.json. Range qo'llab-quvvatlanadi."""
    course, name = request.match_info["course"], request.match_info["name"]
    if not AUD_NAME.match(course):
        raise web.HTTPNotFound()
    d = KURS_DIR / course / "audio"
    hdr = {"Cache-Control": "public, max-age=604800"}
    if name == "packs.json":
        packs = set(p.stem for p in d.glob("*.json")) if d.is_dir() else set()
        packs |= {n.rsplit(".", 1)[0] for (c, n) in (await aud_registered()) if c == course and n.endswith(".json")}
        return web.json_response({"packs": sorted(packs)}, headers={"Cache-Control": "no-cache"})
    stem, _, ext = name.rpartition(".")
    if ext not in ("m4a", "json") or not AUD_NAME.match(stem):
        raise web.HTTPNotFound()
    f = d / f"{stem}.{ext}"
    info = await _kvj(f"kaudio:{course}:{stem}.{ext}", None)
    if info and not aud_is_current(course, f"{stem}.{ext}", info):
        aud_schedule(course, f"{stem}.{ext}", info, request.app.get("fam_bot"))   # kanaldagi fayl ustun — fonda yuklanadi
        # yangi versiya yuklanguncha ESKI faylni bermaymiz: aks holda yangi .json vaqtlari eski ovozga tushib, boshqa so'z eshitilardi
        # (telefon esa eski faylni yangi manzil ostida 7 kunga keshlab olardi)
        raise web.HTTPServiceUnavailable(headers={"Retry-After": "5", "Cache-Control": "no-store"}, text="Audio yuklanmoqda")
    if not f.is_file():
        raise web.HTTPNotFound()
    if ext == "json" and (stem[:1] in ("l", "k") or "_v" in stem):      # Lug‘at unit / kitob audiosi ochildi — ovoz faylini oldindan tayyorlab qo'yamiz
        mi = await _kvj(f"kaudio:{course}:{stem}.m4a", None)
        if mi and not aud_is_current(course, f"{stem}.m4a", mi):
            aud_schedule(course, f"{stem}.m4a", mi, request.app.get("fam_bot") or _AUD["bot"])
    hdr["Content-Type"] = "audio/mp4" if ext == "m4a" else "application/json; charset=utf-8"
    if ext == "json":                  # ko'rsatkich kichik — keshlanmaydi; m4a esa ?v=<versiya> bilan so'raladi (yangi ovoz chiqsa, eskisi aralashmasin)
        hdr["Cache-Control"] = "no-cache"
    return web.FileResponse(f, headers=hdr)


async def page_tinglash(request):
    """Telegram ichida ovoz bo'lmasa — Listening shu sahifada (oddiy brauzerda) o'qiladi. Faqat ovoz; matn ko'rsatilmaydi."""
    try:
        c = kurs_get(request.query.get("c") or "")
        L = c["days"].get(int(request.query.get("d") or 0)) or {}
        b = next(x for x in L.get("blocks", []) if x["id"] == request.query.get("b"))
    except Exception:
        raise web.HTTPNotFound()
    lines = json.dumps(audio_lines(b), ensure_ascii=False).replace("</", "<\\/")
    t = esc(b.get("title"))
    return web.Response(content_type="text/html", text=f"""<!doctype html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{t}</title><style>body{{font:16px system-ui,sans-serif;margin:0;padding:28px 18px;background:#F6F3EE;color:#1F2A2E;text-align:center}}
h1{{font-size:19px}}button{{font:inherit;padding:14px 22px;border-radius:14px;border:0;background:#1F2A2E;color:#fff;margin:6px;font-weight:600}}
.s button{{background:#fff;color:#1F2A2E;border:1px solid #ddd;padding:8px 14px}}.s button.on{{background:#1F2A2E;color:#fff}}p{{color:#55605F}}</style></head><body>
<h1>🎧 {t}</h1><p id="st">Tinglang, so‘ng ilovaga qaytib savollarga javob bering.</p>
<div><button id="pl">▶️ Tinglash</button><button id="sp">⏹</button></div>
<div class="s"><button data-r="0.8">0.8×</button><button data-r="0.9" class="on">0.9×</button><button data-r="1">1×</button></div>
<script>const L={lines};let R=0.9,i=0;const st=document.getElementById("st");
function vs(){{const v=speechSynthesis.getVoices().filter(x=>/^en/i.test(x.lang));const gb=v.filter(x=>/GB/i.test(x.lang));const p=gb.length?gb:v;
const f=p.find(x=>/female|woman|libby|sonia|susan|serena|kate|martha/i.test(x.name))||p[0];const m=p.find(x=>/male|man|ryan|daniel|thomas|george|arthur/i.test(x.name)&&x!==f)||p[1]||p[0];return{{female:f,male:m}};}}
function go(){{if(i>=L.length){{st.textContent="Tugadi. Ilovaga qaytib javob bering.";return;}}const V=vs();const u=new SpeechSynthesisUtterance(L[i].t);u.lang="en-GB";u.rate=R;
const vv=V[L[i].v]||V.female;if(vv)u.voice=vv;u.onend=()=>{{i++;setTimeout(go,350);}};st.textContent=`${{i+1}} / ${{L.length}}`;speechSynthesis.speak(u);}}
document.getElementById("pl").onclick=()=>{{speechSynthesis.cancel();i=0;go();}};document.getElementById("sp").onclick=()=>{{speechSynthesis.cancel();i=L.length;st.textContent="To‘xtatildi";}};
document.querySelectorAll("[data-r]").forEach(b=>b.onclick=()=>{{R=+b.dataset.r;document.querySelectorAll("[data-r]").forEach(x=>x.classList.toggle("on",x===b));}});
if(!("speechSynthesis" in window))st.textContent="Bu brauzerda ovoz yo‘q — Chrome’da oching.";</script></body></html>""")


def kurs_cal_day(start: str) -> int:
    return (today() - d_parse(start)).days + 1


async def kurs_enr(uid, key):
    r = await db.fetchrow("SELECT * FROM kurs_enroll WHERE user_id=? AND course=?", uid, key)
    if r:
        v = await kv_get(f"kfrom:{key}:{uid}")                     # imtihon bo'yicha boshlash kuni (oldingi kunlar o'tkazib yuborilgan)
        r["from_day"] = int(v) if v and v.isdigit() else 1
    return r


async def kurs_prog(uid, key) -> dict:
    rows = await db.fetch("SELECT day, block, score, total, band, at FROM kurs_prog WHERE user_id=? AND course=?", uid, key)
    out = {}
    for r in rows:
        out.setdefault(r["day"], {})[r["block"]] = r
    return out


def _day_blocks(c, n) -> list:
    L = c["days"].get(n)
    return list(L.m["ids"]) if L else []


def kurs_summary(c, prog: dict, enr) -> dict:
    plan = c["plan"]
    nweeks = len(plan["weeks"])
    total_days = plan.get("days") or nweeks * 7
    cal = max(1, min(total_days, kurs_cal_day(enr["start"]))) if enr else 1
    cur = None
    for n in range(max(1, (enr or {}).get("from_day") or 1), total_days + 1):
        bl = _day_blocks(c, n)
        if not bl or any(b not in prog.get(n, {}) for b in bl):
            cur = n
            break
    cur = cur or total_days
    if plan.get("self_paced"):                                     # har kim o'z sur'atida: «ortda» yo'q
        cal = cur
    base = d_iso(today()) if plan.get("self_paced") else plan["start"]

    def day_pct(n):
        bl = _day_blocks(c, n)
        if not bl:
            return 0.0
        return sum(1 for b in bl if b in prog.get(n, {})) / len(bl)
    weeks = []
    for w in plan["weeks"]:
        ds = range(7 * (w["n"] - 1) + 1, min(total_days, 7 * w["n"]) + 1)
        p = sum(day_pct(n) for n in ds) / max(1, len(ds))
        s0 = d_parse(enr["start"] if enr else base) + timedelta(days=7 * (w["n"] - 1)) if enr or plan.get("self_paced") else d_parse(w["start"])
        weeks.append({**w, "pct": round(100 * p), "ready": sum(1 for n in ds if n in c["days"]),
                      "start": d_iso(s0), "end": d_iso(s0 + timedelta(days=6)),
                      "days": [{"n": n, "pct": round(100 * day_pct(n)), "title": (c["days"].get(n) or {}).get("title")} for n in ds]})
    phases = []
    for ph in plan["phases"]:
        ws = [w for w in weeks if ph["weeks"][0] <= w["n"] <= ph["weeks"][1]]
        phases.append({**ph, "pct": round(sum(w["pct"] for w in ws) / len(ws)) if ws else 0, "start": ws[0]["start"], "end": ws[-1]["end"]})
    done_blocks = sum(len(v) for v in prog.values())
    all_blocks = sum(len(_day_blocks(c, n)) or 6 for n in range(1, total_days + 1))
    return {"cal": cal, "cur": cur, "behind": cal - cur, "total_days": total_days, "pct": (lambda x: round(x, 1) if 0 < x < 10 else round(x))(100 * done_blocks / all_blocks) if all_blocks else 0,
            "weeks": weeks, "phases": phases, "ready": max(c["days"]) if c["days"] else 0, "self": bool(plan.get("self_paced")),
            "from": (enr or {}).get("from_day") or 1}


def kurs_streak(dates: set) -> int:
    d, n = today(), 0
    if d_iso(d) not in dates:
        d -= timedelta(days=1)
    while d_iso(d) in dates:
        n += 1
        d -= timedelta(days=1)
    return n


async def kurs_stats(uid, key, c) -> dict:
    rows = await db.fetch("SELECT day, block, score, total, band, data, at FROM kurs_prog WHERE user_id=? AND course=?", uid, key)
    dates = {str(r["at"])[:10] for r in rows if r["at"]}
    mins = 0
    acc: dict = {}
    qt: dict = {}
    tests = {}
    wband = []
    for r in rows:
        L = c["days"].get(r["day"]) or {}
        b = next((x for x in L.get("blocks", []) if x["id"] == r["block"]), None)
        if not b:
            continue
        mins += int(b.get("min") or 0)
        k = b["kind"]
        if k in QUIZ_KINDS and r["total"]:
            a = acc.setdefault(k, [0, 0])
            a[0] += r["score"] or 0
            a[1] += r["total"]
            try:
                oks = (json.loads(r["data"] or "{}").get("ok") or [])
            except ValueError:
                oks = []
            for q, ok in zip(b.get("qs") or [], oks):
                t_ = qt.setdefault(q.get("t"), [0, 0])
                t_[0] += 1 if ok else 0
                t_[1] += 1
        if r["day"] % 7 == 0 and k in ("reading", "listening", "writing", "speaking"):
            w = tests.setdefault(r["day"] // 7, {"week": r["day"] // 7})
            if k in ("reading", "listening") and r["total"]:
                w[k] = band_of(100 * (r["score"] or 0) / r["total"])
            elif r["band"] is not None:
                w[k] = float(r["band"])
        if k == "writing" and r["band"] is not None:
            wband.append(float(r["band"]))
    for w in tests.values():
        vs = [w[k] for k in ("reading", "listening", "writing", "speaking") if k in w]
        w["overall"] = int(sum(vs) / len(vs) * 2 + 0.5) / 2 if vs else None      # IELTS: .25 → .5, .75 → keyingi butun
    for x in await mock_results(uid, key, c):
        tests[x["n"]] = {**x, "mock": True}
        if x.get("writing") is not None:
            wband.append(x["writing"])
    dates = await kurs_dates(uid, key)
    return {"streak": kurs_streak(dates), "minutes": mins, "active_days": len(dates),
            "acc": {k: round(100 * v[0] / v[1]) for k, v in acc.items() if v[1]},
            "qtypes": {k: {"pct": round(100 * v[0] / v[1]), "n": v[1]} for k, v in qt.items() if v[1]},
            "tests": sorted(tests.values(), key=lambda x: x["week"]), "writing_band": wband[-1] if wband else None}


async def srs_due(uid, key) -> int:
    r = await db.fetchrow("SELECT COUNT(*) AS n FROM kurs_words WHERE user_id=? AND course=? AND due<=?", uid, key, d_iso(today()))
    return int((r or {}).get("n") or 0)


@api
async def f_kurs(request, body):
    uid = request["uid"]
    if not _kurs:
        kurs_load()
    key = request.query.get("c") or next(iter(_kurs), None)
    if not key:
        return {"courses": [], "enrolled": False}
    c = kurs_get(key)
    enr = await kurs_enr(uid, key)
    plan = c["plan"]
    res = {"courses": [{"key": k, "title": v["plan"]["title"], "icon": v["plan"].get("icon") or "🇬🇧"} for k, v in _kurs.items()], "key": key,
           "lang": kurs_lang(key), "place": bool(c.get("place")), "days_total": plan.get("days") or len(plan["weeks"]) * 7, "title": plan["title"], "goal": plan["goal"],
           "from_band": plan.get("from_band"), "plan_start": plan["start"], "plan_end": plan["end"], "minutes": plan.get("minutes", 120),
           "ai": ai_for(uid) and kurs_lang(key) == "en", "free": AI.has_free(), "gem": AI.voice_on() and ai_for(uid) and kurs_lang(key) == "en", "enrolled": bool(enr),
           "wcards": await wcard_counts(uid, key) if enr else None, "kmin_today": await app_time_sec(uid, d_iso(today()), "kurs") // 60 if enr else 0}
    prog = await kurs_prog(uid, key) if enr else {}
    res["sum"] = kurs_summary(c, prog, enr)
    if not enr:
        return res
    s = res["sum"]
    res["enr"] = {"start": enr["start"], "exam": enr["exam"], "target": enr["target"], "from_day": enr.get("from_day") or 1}
    res["exam_in"] = (d_parse(enr["exam"]) - today()).days if enr["exam"] and not plan.get("self_paced") else None
    L = c["days"].get(s["cur"])
    res["today"] = {"n": s["cur"], "title": L["title"], "focus": L.get("focus"),
                    "blocks": [{"id": b["id"], "kind": b["kind"], "title": b["title"], "min": b.get("min"), "done": b["id"] in prog.get(s["cur"], {})}
                               for b in L["blocks"]]} if L else None
    res["video_today"] = await vid_info(uid, key, s["cur"]) if L else None
    res["stats"] = await kurs_stats(uid, key, c)
    if res["lang"] != "en":
        res["stats"]["tests"] = []                                 # IELTS ball shkalasi faqat inglizcha kursda
    res["srs"] = await srs_due(uid, key)
    res["mist"] = int((await db.fetchrow("SELECT COUNT(*) AS n FROM kurs_mist WHERE user_id=? AND course=?", uid, key) or {}).get("n") or 0)
    res["duel"] = await kurs_duel(uid, key)
    res["talk"] = talk_topic(c, enr)
    res["wmap"] = await writing_map(uid, key)
    mr = {x["n"]: x for x in await mock_results(uid, key, c)}
    res["mocks"] = [{"n": n_, "title": m_["title"], "day": 7 * n_, "open": mock_unlocked(s, n_), "done": bool(mr.get(n_, {}).get("done")),
                     "overall": mr.get(n_, {}).get("overall")} for n_, m_ in sorted(c["mocks"].items())]
    res["notify_on"] = (await kurs_notify_get(uid))["on"]
    res["coins"] = await coin_balance(uid, key)
    # 🎓 do'stlarning kurs natijalari (ko'pi bilan 20 ta)
    res["partners"] = []
    for o in friends_of(uid)[:20]:
        e2 = await kurs_enr(o, key)
        if e2:
            p2 = await kurs_prog(o, key)
            s2 = kurs_summary(c, p2, e2)
            st2 = await kurs_stats(o, key, c)
            res["partners"].append({"id": o, "name": member_name(o), "cur": s2["cur"], "pct": s2["pct"], "streak": st2["streak"],
                                    "last": (st2["tests"][-1].get("overall") if st2["tests"] else None)})
    if res["partners"]:
        res["partner"] = res["partners"][0]
    return res


@api
async def f_kurs_save(request, body):
    uid = request["uid"]
    key = str(body.get("c") or "")
    c = kurs_get(key)
    act = body.get("action")
    if act == "enroll":
        st = _date(body.get("start")) if body.get("start") else today()
        ex = _date(body.get("exam")) if body.get("exam") else (st + timedelta(days=364) if c["plan"].get("self_paced") else d_parse(c["plan"]["end"]))
        if body.get("from_day") is not None:
            fd = _pint(body.get("from_day"), "Boshlash kuni", 1, max(c["days"] or [1]))
            await kv_set(f"kfrom:{key}:{uid}", str(fd))
        if not (today() - timedelta(days=60) <= st <= today() + timedelta(days=60)):
            raise FamError("Boshlanish sanasi noto‘g‘ri.")
        if ex <= st:
            raise FamError("Imtihon sanasi boshlanishdan keyin bo‘lsin.")
        tg_ = str(body.get("target") or "7.0")[:6]
        await db.execute("INSERT INTO kurs_enroll(user_id, course, start, exam, target, created_at) VALUES(?, ?, ?, ?, ?, ?) "
                         "ON CONFLICT(user_id, course) DO UPDATE SET start=excluded.start, exam=excluded.exam, target=excluded.target",
                         uid, key, d_iso(st), d_iso(ex), tg_, now().isoformat(timespec="seconds"))
        return {"ok": True}
    if act == "leave":
        await sys.modules["oila_sync"].del_course(uid, key)          # 🔗 oila botida ham chiqsin
        for t_ in ("kurs_enroll", "kurs_prog", "kurs_words", "kurs_chat", "kurs_mist", "kurs_log", "kurs_mock", "kurs_coins"):
            await db.execute(f"DELETE FROM {t_} WHERE user_id=? AND course=?", uid, key)
        await kv_del(f"kfrom:{key}:{uid}")
        return {"ok": True}
    raise FamError("Noma’lum amal.")


@api
async def f_kurs_place(request, body):
    """🎯 Boshlash imtihoni. GET ?c — bosqichlar va savollar (javobsiz). POST {c, stage, answers} — shu bosqich natijasi;
    o'tsa — keyingisi, o'tmasa — tavsiya etilgan boshlash kuni. Kunni a'zoning o'zi tanlaydi (enroll {from_day})."""
    key = request.query.get("c") or str(body.get("c") or "")
    c = kurs_get(key)
    P = c.get("place")
    if not P:
        raise FamError("Bu kursda boshlash imtihoni yo‘q.", 404)
    ready = max(c["days"]) if c["days"] else 1
    if request.method == "GET":
        return {"stages": [{"title": s["title"], "level": s["level"], "qs": [{"q": q["q"], "opts": q["opts"]} for q in s["qs"]]} for s in P["stages"]], "need": P["need"], "ready": ready}
    i = _pint(body.get("stage"), "Bosqich", 0, len(P["stages"]) - 1)
    ans = body.get("answers") if isinstance(body.get("answers"), list) else []
    s = P["stages"][i]
    ok = sum(1 for j, q in enumerate(s["qs"]) if j < len(ans) and str(ans[j]) == q["a"])
    passed = ok >= P["need"]
    nxt = passed and i + 1 < len(P["stages"])
    want = 1 if not passed and i == 0 else s["start"] if not passed else s["after"]
    return {"ok": ok, "total": len(s["qs"]), "passed": passed, "next": i + 1 if nxt else None, "level": s["level"],
            "want": want, "day": min(want, ready), "ready": ready}


@api
async def f_kurs_day(request, body):
    uid = request["uid"]
    key = request.query.get("c") or ""
    c = kurs_get(key)
    if not await kurs_enr(uid, key):
        raise FamError("Avval kursga yoziling.", 403)
    n = int(request.query.get("d") or 0)
    L = c["days"].get(n)
    if not L:
        raise FamError("Bu kunning darsi hali tayyor emas — keyingi oy materiallari qo‘shilganda ochiladi.", 404)
    rows = {r["block"]: r for r in await db.fetch("SELECT * FROM kurs_prog WHERE user_id=? AND course=? AND day=?", uid, key, n)}
    blocks = []
    for b in L["blocks"]:
        r = rows.get(b["id"])
        x = block_public(b, bool(r))
        if r:
            x["res"] = {"score": r["score"], "total": r["total"], "band": r["band"], "at": r["at"],
                        "data": json.loads(r["data"] or "{}"), "feedback": json.loads(r["feedback"]) if r["feedback"] else None}
        blocks.append(x)
    w = c["plan"]["weeks"][(n - 1) // 7] if (n - 1) // 7 < len(c["plan"]["weeks"]) else None
    return {"n": n, "title": L["title"], "focus": L.get("focus"), "week": w and {"n": w["n"], "topic": w["topic"]}, "test": n % 7 == 0 and kurs_lang(key) == "en", "lang": kurs_lang(key),
            "blocks": blocks, "prev": n - 1 if n > 1 else None, "next": n + 1 if (n + 1) in c["days"] else None, "ai": ai_for(uid) and kurs_lang(key) == "en", "free": AI.has_free(),
            "gem": AI.voice_on() and ai_for(uid) and kurs_lang(key) == "en",
            "video": await vid_info(uid, key, n), "video_slot": n in vid_days(key).values(), "video_edit": await vid_can_edit(uid, key)}


# ---------------------------- ▶ Video darslar (ochiq Telegram kanal posti, ilova ichida) ----------------------------
# N-dars → kurs kuni (grammatika darslari)
# Ro'yxat kurs papkasidagi videos.json'dan olinadi: [{num, week, day, title}]; fayl bo'lmasa — 1-oyning 24 ta darsi (eski jadval).
VIDEO_DAYS = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 8, 8: 9, 9: 10, 10: 11, 11: 12, 12: 13, 13: 15, 14: 16, 15: 17, 16: 18,
              17: 19, 18: 20, 19: 22, 20: 23, 21: 24, 22: 25, 23: 26, 24: 27}
_VMAN: dict = {}


def vid_manifest(key) -> list:
    """[{num, week, day, title}] — kurs/<kurs>/videos.json (o'zgarsa qayta o'qiladi)."""
    f = KURS_DIR / key / "videos.json"
    try:
        mt = f.stat().st_mtime
    except OSError:
        mt = None
    hit = _VMAN.get(key)
    if hit and hit[0] == mt:
        return hit[1]
    out = []
    if mt is not None:
        try:
            for x in json.loads(f.read_text(encoding="utf-8")):
                n, d = int(x["num"]), int(x["day"])
                if 1 <= n <= 999 and 1 <= d <= 2000:
                    out.append({"num": n, "day": d, "week": int(x.get("week") or (d - 1) // 7 + 1), "title": str(x.get("title") or "")})
        except (ValueError, KeyError, TypeError) as e:
            log.warning("videos.json o'qilmadi (%s): %s", key, e)
            out = []
    if not out and kurs_lang(key) == "en":
        out = [{"num": n, "day": d, "week": (d - 1) // 7 + 1, "title": ""} for n, d in VIDEO_DAYS.items()]
    out.sort(key=lambda x: x["num"])
    _VMAN[key] = (mt, out)
    return out


def vid_days(key) -> dict:
    return {x["num"]: x["day"] for x in vid_manifest(key)}


def vid_all_nums() -> set:
    if not _kurs:
        kurs_load()
    s_ = set()
    for k in _kurs:
        s_ |= set(vid_days(k))
    return s_ or set(VIDEO_DAYS)
VIDEO_COIN = 3


def vid_norm(url) -> tuple:
    """t.me/<kanal>/<id> → (kanal, id). Yopiq kanal (t.me/c/…) — xato."""
    u = str(url or "").strip()
    m = re.match(r"^(?:https?://)?(?:www\.)?(?:t|telegram)\.me/(?:s/)?([^/?#\s]+)/(\d+)(?:[/?#].*)?$", u, re.I)
    if not m:
        raise FamError("Havola noto‘g‘ri. Masalan: https://t.me/kanal_nomi/12")
    ch, pid = m.group(1), int(m.group(2))
    if ch.lower() == "c" or ch.startswith("+") or ch.lower() == "joinchat":
        raise FamError("Kanal ochiq bo‘lishi kerak — yopiq kanal posti ilova ichida ochilmaydi.")
    if not re.match(r"^[A-Za-z][A-Za-z0-9_]{3,31}$", ch):
        raise FamError("Kanal nomi noto‘g‘ri.")
    return ch, pid


def vid_url(ch, pid) -> str:
    return f"https://t.me/{ch}/{pid}"


async def vid_get(key, day):
    v = await kv_get(f"kvideo:{key}:{int(day)}")
    if not v:
        return None
    try:
        ch, pid = vid_norm(v)
    except FamError:
        return None
    return {"url": vid_url(ch, pid), "channel": ch, "post": pid, "embed": f"https://t.me/{ch}/{pid}?embed=1&mode=tme"}


# --- ▶ Ilova ichidagi video pleyer: kanal videosi serverga yuklanadi (bir marta), so'ng <video> bilan pauza / surish / tezlik.
# file_id kanal postidan olinadi; eski postlar uchun — bot postni so'ragan foydalanuvchiga jimgina forward qiladi va darhol o'chiradi.
VP_DIR = Path(__file__).parent / "_vidcache"
VP_MAX = 40                                         # diskda ko'pi bilan shuncha video (eng eskisi o'chiriladi)
_VP = {"lock": None, "busy": set()}
VP_NAME = re.compile(r"^([A-Za-z][A-Za-z0-9_]{3,31})_(\d{1,9})\.mp4$")


def vp_path(ch, pid):
    return VP_DIR / f"{ch.lower()}_{int(pid)}.mp4"


async def vp_fid_save(ch, pid, media):
    if media and getattr(media, "file_id", None):
        await kv_set(f"kvfid:{ch.lower()}:{int(pid)}", json.dumps({"file_id": media.file_id, "uid": media.file_unique_id,
                                                                     "size": getattr(media, "file_size", 0) or 0}))


async def vp_fid(ch, pid, uid=None, bot=None):
    """Video file_id: kv'da bo'lsa — o'sha; bo'lmasa postni foydalanuvchiga jim forward qilib olib, xabarni o'chiramiz."""
    x = await _kvj(f"kvfid:{ch.lower()}:{int(pid)}", None)
    if x or not (uid and bot):
        return x
    try:
        fm = await asyncio.wait_for(bot.forward_message(chat_id=uid, from_chat_id=f"@{ch}", message_id=int(pid), disable_notification=True), 20)
    except Exception as e:
        log.warning("▶ video posti olinmadi (%s/%s): %s", ch, pid, type(e).__name__)
        return None
    try:
        await vp_fid_save(ch, pid, fm.video or fm.document or fm.animation)
    finally:
        try:
            await bot.delete_message(chat_id=uid, message_id=fm.message_id)
        except Exception:
            pass
    return await _kvj(f"kvfid:{ch.lower()}:{int(pid)}", None)


def vp_trim():
    try:
        fs = sorted(VP_DIR.glob("*.mp4"), key=lambda p: p.stat().st_atime)
        for p in fs[:max(0, len(fs) - VP_MAX)]:
            p.unlink()
    except OSError:
        pass


async def vp_download(ch, pid, info, bot) -> bool:
    f = vp_path(ch, pid)
    if f.is_file():
        return True
    if not bot or not info:
        return False
    if (info.get("size") or 0) > 20 * 1024 * 1024:
        return False                               # Bot API 20 MB dan kattasini yuklay olmaydi — Telegram’da ochiladi
    if _VP["lock"] is None:
        _VP["lock"] = asyncio.Lock()
    async with _VP["lock"]:
        if f.is_file():
            return True
        VP_DIR.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".part")
        for wait in (0, 2, 6):
            if wait:
                await asyncio.sleep(wait)
            try:
                tf = await asyncio.wait_for(bot.get_file(info["file_id"]), 30)
                await asyncio.wait_for(bot.download_file(tf.file_path, destination=str(tmp)), 180)
                if tmp.is_file() and tmp.stat().st_size > 0:
                    os.replace(tmp, f)
                    vp_trim()
                    log.info("▶ video yuklandi: %s/%s (%s bayt)", ch, pid, f.stat().st_size)
                    return True
            except Exception as e:
                log.warning("▶ video yuklanmadi (%s/%s): %s", ch, pid, type(e).__name__)
        try:
            tmp.unlink()
        except OSError:
            pass
    return False


async def page_ru_img(request):
    """/app/ru/<kitob>/<rasm>.jpg — Round-Up mashqlaridagi rasmlar (lugat/ru/img/b<kitob>/)."""
    b, name = request.match_info["b"], request.match_info["name"]
    if not b.isdigit() or not LG_RU_IMG.match(name):
        raise web.HTTPNotFound()
    if not _lg:
        lg_load()
    ser = (_lg.get(int(b)) or {}).get("series")
    if ser not in LG_GRAM and ser != "gsb":
        raise web.HTTPNotFound()
    f = LG_DIR.parent / ser / "img" / f"b{int(b)}" / name
    if not f.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(f, headers={"Cache-Control": "public, max-age=2592000"})


async def page_vid(request):
    """/app/vid/<kanal>_<post>.mp4 — Range bilan (surish ishlaydi). Fayl bo'lmasa, file_id ma'lum bo'lsa — yuklab, so'ng beradi."""
    m = VP_NAME.match(request.match_info["name"])
    if not m:
        raise web.HTTPNotFound()
    ch, pid = m.group(1), int(m.group(2))
    f = vp_path(ch, pid)
    if not f.is_file():
        info = await _kvj(f"kvfid:{ch.lower()}:{pid}", None)
        if not info or not await vp_download(ch, pid, info, request.app.get("fam_bot") or _AUD["bot"]):
            raise web.HTTPNotFound()
    try:
        os.utime(f)
    except OSError:
        pass
    return web.FileResponse(f, headers={"Content-Type": "video/mp4", "Cache-Control": "public, max-age=604800"})


async def vid_info(uid, key, day):
    v = await vid_get(key, day)
    if v:
        v["seen"] = bool(await kv_get(f"kvseen:{uid}:{key}:{int(day)}"))
        v["num"] = next((n for n, d in vid_days(key).items() if d == int(day)), None)
    return v


async def vid_can_edit(uid, key) -> bool:
    """Video havolalari (va kanal ulash) — faqat admin (ADMIN_IDS)."""
    return can_manage(uid)


def vid_title(c, day):
    L = c["days"].get(day) or {}
    g = next((b for b in L.get("blocks", []) if b.get("kind") == "grammar"), None)
    t = (g or {}).get("title") or L.get("title") or ""
    return re.sub(r"^Grammatika:\s*", "", t)


@api
async def f_kurs_video(request, body):
    """GET ?c — hamma video darslar ro'yxati; POST {c, day, url} — havola (url bo'sh → o'chirish); {c, bulk} — har qatorda bitta havola (1-darsdan);
    {c, day, watched:true} — ko'rildi (+3 tanga bir marta)."""
    uid = request["uid"]
    key = request.query.get("c") or body.get("c") or ""
    c = kurs_get(key)
    if request.method == "GET":
        items = []
        for m in vid_manifest(key):
            d = m["day"]
            v = await vid_info(uid, key, d)
            items.append({"num": m["num"], "day": d, "week": m["week"], "title": m["title"] or vid_title(c, d), "ready": d in c["days"],
                          "url": v["url"] if v else "", "seen": bool(v and v["seen"])})
        return {"items": items, "can_edit": await vid_can_edit(uid, key) and adm_on(request, uid), "channels": await vid_channels(), "audio": await aud_status(key)}
    if body.get("prep"):                             # ▶ ilova pleyeri uchun: file_id'ni topib, yuklashni boshlaydi
        v = await vid_get(key, _pint(body.get("day"), "Kun", 1, 400))
        if not v:
            raise FamError("Bu darsga video qo‘yilmagan.", 404)
        bot = request.app.get("fam_bot") or _AUD["bot"]
        info = await vp_fid(v["channel"], v["post"], uid, bot)
        if not info or (info.get("size") or 0) > 20 * 1024 * 1024:
            return {"src": None}
        ready = vp_path(v["channel"], v["post"]).is_file()
        if not ready:
            asyncio.get_running_loop().create_task(vp_download(v["channel"], v["post"], info, bot))
        return {"src": f"/app/vid/{v['channel'].lower()}_{v['post']}.mp4", "ready": ready, "size": info.get("size") or 0}
    if body.get("watched"):
        day = _pint(body.get("day"), "Kun", 1, 400)
        v = await vid_get(key, day)
        if not v:
            raise FamError("Bu darsga video qo‘yilmagan.", 404)
        if not await kurs_enr(uid, key):
            raise FamError("Avval kursga yoziling.", 403)
        if not await kv_get(f"kvseen:{uid}:{key}:{day}"):
            await kv_set(f"kvseen:{uid}:{key}:{day}", d_iso(today()))
        got = []
        await coin(uid, key, "video", f"vid:{key}:{day}", VIDEO_COIN, f"▶ Video dars ko‘rildi: {vid_title(c, day)}", got)
        return {"ok": True, "seen": True, "coins": await coins_out(uid, key, got)}
    if not (await vid_can_edit(uid, key) and adm_on(request, uid)):
        raise FamError("Video havolasini faqat admin (Admin rejimida) qo‘yadi.", 403)
    if body.get("approve") or body.get("reject") or body.get("unlink"):
        return await vid_channel_act(body)
    if body.get("bulk") is not None:
        lines = [x.strip() for x in str(body.get("bulk") or "").splitlines() if x.strip()]
        VD = vid_days(key)
        if len(lines) > len(VD):
            raise FamError(f"Ko‘pi bilan {len(VD)} ta havola.")
        start = _pint(body.get("from") or 1, "Dars", 1, max(VD))
        norm = []
        for i, ln in enumerate(lines):
            if ln in ("-", "—"):
                norm.append(None)
                continue
            try:
                norm.append(vid_norm(ln))
            except FamError as e:
                raise FamError(f"{start + i}-qator: {e}")
        n_ok = 0
        for i, x in enumerate(norm):
            n = start + i
            if n not in VD or not x:
                continue
            await kv_set(f"kvideo:{key}:{VD[n]}", vid_url(*x))
            n_ok += 1
        return {"ok": True, "saved": n_ok}
    day = _pint(body.get("day"), "Kun", 1, 2000)
    if day not in c["days"] and day not in vid_days(key).values():
        raise FamError("Bunday kun yo‘q.")
    url = str(body.get("url") or "").strip()
    if not url:
        await kv_del(f"kvideo:{key}:{day}")
        return {"ok": True, "url": ""}
    ch, pid = vid_norm(url)
    await kv_set(f"kvideo:{key}:{day}", vid_url(ch, pid))
    return {"ok": True, "url": vid_url(ch, pid)}


# --- 📺 Kanaldan avtomatik ulash: bot ochiq kanalga admin qilinadi, video postlar dars raqami bo'yicha ulanadi.
# Begona kanal havolalarni o'g'irlamasligi uchun yangi kanal avval «kutilmoqda» bo'ladi — admin tasdiqlaydi.
_RX_FN = re.compile(r"^\s*0*(\d{1,3})\s*[_\-. ]")
_RX_CAP = (re.compile(r"(?<!\d)(\d{1,3})\s*-\s*dars\b", re.I), re.compile(r"#\s*dars\s*_?\s*(\d{1,3})\b", re.I),
           re.compile(r"\bdars\s*[:#№]?\s*(\d{1,3})\b", re.I))


def vid_lesson_num(file_name, caption):
    """01_present_simple.mp4 / 125_x.mp4 → raqam; izoh: «7-dars», «#dars125», «Dars 7». Ro'yxatda bo'lmasa — None."""
    n = None
    m = _RX_FN.match(str(file_name or ""))
    if m:
        n = int(m.group(1))
    else:
        t = str(caption or "")
        for rx in _RX_CAP:
            m = rx.search(t)
            if m:
                n = int(m.group(1))
                break
    return n if n in vid_all_nums() else None


async def _kvj(key, dflt):
    v = await kv_get(key)
    try:
        return json.loads(v) if v else dflt
    except ValueError:
        return dflt


async def vid_link_all(username, msg_id, n) -> int:
    """N-dars videosini hamma kurslarga (shu kun bor bo'lsa) yozadi."""
    if not _kurs:
        kurs_load()
    k = 0
    for key, c in _kurs.items():
        d = vid_days(key).get(n)
        if d:                                         # hali tayyorlanmagan oylar kunlariga ham — kontent qo'shilganda video tayyor turadi
            await kv_set(f"kvideo:{key}:{d}", vid_url(username, msg_id))
            k += 1
    return k


# Oldindan tasdiqlangan ochiq kanal(lar): bu kanallardagi postlar «Ulash»siz darhol ulanadi. KURS_CHANNEL="kanal1,kanal2"
KURS_CHANNELS = {x.strip().lstrip("@").lower() for x in os.getenv("KURS_CHANNEL", "english_kurs_er").split(",") if x.strip()}


async def ch_ok_auto(chat) -> dict:
    """Tasdiqlangan kanallar ro'yxati; oldindan tasdiqlangan kanal birinchi postidayoq unga qo'shiladi."""
    ok = await _kvj("kvch_ok", {})
    cid, un = str(chat.id), (chat.username or "")
    if cid not in ok and un.lower() in KURS_CHANNELS:
        ok[cid] = {"username": un, "title": chat.title or "", "lessons": {}, "pre": True}
        await kv_set("kvch_ok", json.dumps(ok, ensure_ascii=False))
    return ok


# --- 🔊 Kanal — audio fayllar ombori: w01.m4a, w01.json … m04.json kanalga *fayl* qilib tashlanadi, bot serverga yuklab oladi.
# Render diski vaqtinchalik — server qayta ishga tushganda ro'yxatdagi fayllar Telegram'dan qayta yuklanadi (file_id orqali).
AUD_FILE_RX = re.compile(r"^((?:w|m)\d{2}(?:_v\d)?|l[1-6][ab]|l\d{1,2}k\d{1,2}|k\d{1,2}[a-h])\.(m4a|json)$", re.I)       # l1a … l6b — Lug‘at (4000 Essential Words); k11a — kitobning asl audiosi (📀)
_AUD = {"bot": None, "busy": set(), "lock": None, "fail": {}}


def aud_courses_for(stem) -> list:
    """Bu audio paket qaysi kurslarga tegishli: kurs papkasida shu nomli dars fayli (w01.json / m01.json) bo'lsa."""
    if not _kurs:
        kurs_load()
    return [k for k in kurs_en() if (KURS_DIR / k / f"{stem}.json").is_file()] or kurs_en()


def aud_path(course, name):
    return KURS_DIR / course / "audio" / name


def aud_marker(course, name):
    return KURS_DIR / course / "audio" / f".{name}.uid"


def aud_is_current(course, name, info) -> bool:
    f, mk = aud_path(course, name), aud_marker(course, name)
    try:
        return f.is_file() and mk.is_file() and mk.read_text().strip() == str(info.get("uid"))
    except OSError:
        return False


async def aud_download(course, name, info, bot=None):
    """Telegram'dan faylni yuklab, vaqtinchalik nom → atomik almashtirish. 3 urinish (2, 6, 15 s kutib). Token logga yozilmaydi."""
    bot = bot or _AUD["bot"]
    k = f"{course}/{name}"
    if not bot:
        _AUD["fail"][k] = "bot ulanmagan"
        return False
    if k in _AUD["busy"]:
        return False
    if _AUD["lock"] is None:
        _AUD["lock"] = asyncio.Lock()
    _AUD["busy"].add(k)
    try:
        async with _AUD["lock"]:                       # bittadan — serverga yuk tushmasin
            if aud_is_current(course, name, info):
                return True
            d = aud_path(course, name).parent
            d.mkdir(parents=True, exist_ok=True)
            tmp = d / f".{name}.part"
            for i, wait in enumerate((0, 2, 6, 15)):
                if wait:
                    await asyncio.sleep(wait)
                try:
                    tf = await asyncio.wait_for(bot.get_file(info["file_id"]), 30)
                    await asyncio.wait_for(bot.download_file(tf.file_path, destination=str(tmp)), 180)   # osilib qolgan yuklash navbatni to'smasin
                    if not tmp.is_file() or tmp.stat().st_size == 0:
                        raise IOError("bo'sh fayl")
                    os.replace(tmp, aud_path(course, name))
                    aud_marker(course, name).write_text(str(info.get("uid")))
                    _AUD["fail"].pop(k, None)
                    log.info("🔊 audio kanaldan yuklandi: %s (%s bayt)", k, aud_path(course, name).stat().st_size)
                    return True
                except Exception as e:
                    _AUD["fail"][k] = f"{type(e).__name__}: {str(e)[:120]}".replace(TOKEN or "\0", "***") if TOKEN else type(e).__name__
                    log.warning("🔊 audio yuklanmadi (%s, %d-urinish): %s", k, i + 1, type(e).__name__)
            try:
                tmp.unlink()
            except OSError:
                pass
            return False
    finally:
        _AUD["busy"].discard(k)


def aud_schedule(course, name, info, bot=None):
    if f"{course}/{name}" in _AUD["busy"]:
        return
    try:
        asyncio.get_running_loop().create_task(aud_download(course, name, info, bot))
    except RuntimeError:
        pass


async def aud_registered() -> dict:
    """{(course, name): info} — kv'dagi kanal audio yozuvlari."""
    out = {}
    for r in [{"key": k, "value": v} for k, v in (await kv_like("kaudio:")).items()]:
        try:
            _, course, name = r["key"].split(":", 2)
            out[(course, name)] = json.loads(r["value"])
        except (ValueError, TypeError):
            continue
    return out


async def aud_restore(bot=None):
    """Ishga tushganda: ro'yxatdagi, lekin diskda yo'q (yoki eski) fayllarni fonda qayta yuklash."""
    reg = None
    for i in range(40):                       # ishga tushishda baza hali ulanmagan bo'lishi mumkin — kutib turamiz
        try:
            reg = await aud_registered()
            break
        except Exception:
            await asyncio.sleep(3)
    if reg is None:
        log.warning("🔊 audio tiklanmadi: baza 2 daqiqada ulanmadi")
        return
    try:
        # Lug‘at audiosi (l*.m4a, ~10 MB dan, 74 ta) ishga tushishda yuklanmaydi — server sekinlashmasin;
        # ilova so'raganda (unit ochilganda) o'sha bitta fayl yuklanadi. Kichik .json lar va kurs audiosi — darhol.
        for (course, name), info in sorted(reg.items(), key=lambda kv: (not kv[0][1].endswith(".json"), kv[0][1])):
            if (name[:1] in ("l", "k") or "_v" in name) and name.endswith(".m4a"):      # katta fayllar va ovoz variantlari — faqat so'ralganda
                continue
            if not aud_is_current(course, name, info):
                await aud_download(course, name, info, bot)
    except Exception:
        log.exception("🔊 audio tiklanmadi")


async def aud_register(name, info, bot=None) -> int:
    """Faylni hamma mos kurslarga yozadi va yuklashni boshlaydi. Nechta kursga yozilgani."""
    stem = name.rsplit(".", 1)[0]
    n = 0
    for course in aud_courses_for(stem):
        old = await _kvj(f"kaudio:{course}:{name}", None)
        if old and old.get("msg", 0) > info.get("msg", 0):
            continue                                   # eskiroq post yangisini almashtirmaydi
        await kv_set(f"kaudio:{course}:{name}", json.dumps(info, ensure_ascii=False))
        aud_schedule(course, name, info, bot)
        n += 1
    return n


async def aud_channel_post(m: Message, bot=None, chat=None, mid=None):
    chat, mid = chat or m.chat, mid or m.message_id      # /skan: forward qilingan post — asl kanal va post raqami
    doc = m.document or m.audio          # .m4a ni Telegram ko'pincha «musiqa» (audio) qilib yuboradi — nomi baribir saqlanadi
    fm = AUD_FILE_RX.match(str(doc.file_name or "")) if doc else None
    if not fm:
        return None
    name = f"{fm.group(1).lower()}.{fm.group(2).lower()}"
    if not chat.username:
        await kv_set("kvch_warn", json.dumps({"id": chat.id, "title": chat.title or "", "at": now().isoformat(timespec="seconds")}, ensure_ascii=False))
        return "private"
    info = {"file_id": doc.file_id, "uid": doc.file_unique_id, "size": doc.file_size or 0, "msg": mid, "chat": chat.id}
    ok = await ch_ok_auto(chat)
    cid = str(chat.id)
    if cid in ok:
        await aud_register(name, info, bot)
        return "audio"
    pend = await _kvj("kvch_pend", {})
    p = pend.setdefault(cid, {"username": chat.username, "title": chat.title or "", "posts": {}})
    p.setdefault("audio", {})[name] = info
    await kv_set("kvch_pend", json.dumps(pend, ensure_ascii=False))
    return "pending"


async def aud_status(course) -> dict:
    """Sozlamalar uchun: kutilgan paketlar (kurs fayllaridan) va har birining holati."""
    if not _kurs:
        kurs_load()
    stems = sorted(p.stem for p in (KURS_DIR / course).glob("*.json") if re.match(r"^[wm]\d{2}$", p.stem)) if (KURS_DIR / course).is_dir() else []
    if not _lg:
        lg_load()
    for b, bk in sorted(_lg.items()):                  # Lug‘at audiosi: har 15 unitga bitta paket
        # faqat so'zli unitlar — grammatika kitoblarida (Round-Up, Grammarway, Destination) ovozli so'z paketi yo'q va kerak emas
        stems += sorted({lg_pack(b, u) for u, x in bk["units"].items() if x.m["nw"]}, key=lambda n: (len(n), n))
    reg = {n: i for (c, n), i in (await aud_registered()).items() if c == course}
    files = []
    for st in stems:
        for ext in ("m4a", "json"):
            nm = f"{st}.{ext}"
            f = aud_path(course, nm)
            i = reg.get(nm)
            lazy = nm.startswith("l") and nm.endswith(".m4a")
            state = ("ok" if aud_is_current(course, nm, i) else "chan" if lazy else "loading") if i else ("repo" if f.is_file() else "none")
            if state == "loading" and f"{course}/{nm}" not in _AUD["busy"] and _AUD["bot"]:
                aud_schedule(course, nm, i, _AUD["bot"])      # o'zini tiklash: navbatdan tushib qolgan fayl qayta yuklanadi
            files.append({"name": nm, "state": state, "size": (i or {}).get("size") or (f.stat().st_size if f.is_file() else 0),
                          "err": _AUD["fail"].get(f"{course}/{nm}")})
    return {"files": files, "ready": sum(1 for x in files if x["state"] in ("ok", "repo", "chan")), "total": len(files),
            "channel": sum(1 for x in files if x["state"] in ("ok", "loading", "chan"))}


async def vid_channel_post(m: Message, bot=None, chat=None, mid=None):
    chat, mid = chat or m.chat, mid or m.message_id
    a = await aud_channel_post(m, bot, chat, mid)
    if a:
        return a
    v = m.video
    doc = m.document
    is_vid = bool(v) or bool(doc and ((doc.mime_type or "").startswith("video/") or re.search(r"\.(mp4|mov|m4v|webm|mkv)$", doc.file_name or "", re.I)))
    if not is_vid:
        return "skip"
    un = chat.username
    if not un:
        await kv_set("kvch_warn", json.dumps({"id": chat.id, "title": chat.title or "", "at": now().isoformat(timespec="seconds")}, ensure_ascii=False))
        return "private"
    n = vid_lesson_num((v.file_name if v else None) or (doc.file_name if doc else None), m.caption or m.text)
    if not n:
        return "nonum"
    await vp_fid_save(un, mid, v or doc)
    ok = await ch_ok_auto(chat)
    cid = str(chat.id)
    if cid in ok:
        ok[cid].update({"username": un, "title": chat.title or ok[cid].get("title", "")})
        lk = ok[cid].setdefault("lessons", {})
        lk[str(n)] = mid
        await kv_set("kvch_ok", json.dumps(ok, ensure_ascii=False))
        await vid_link_all(un, mid, n)
        return "linked"
    pend = await _kvj("kvch_pend", {})
    p = pend.setdefault(cid, {"username": un, "title": chat.title or "", "posts": {}})
    p.update({"username": un, "title": chat.title or p.get("title", "")})
    p["posts"][str(n)] = mid
    await kv_set("kvch_pend", json.dumps(pend, ensure_ascii=False))
    return "pending"


@router.channel_post()
async def on_channel_post(m: Message, bot: Bot):
    try:
        mine = (await bkc_get()).get("id") == m.chat.id          # zaxira kanali video/audio manbasi emas
        if re.match(r"/zaxira_kurs\b", m.text or ""):     # kanalda boshqa botlar ham bor — oddiy /zaxira tinglanmaydi
            await (bkc_update(bot, "buyruq") if mine else bkc_offer(bot, m.chat, ADMIN_IDS))
            return
        if mine:
            return
        _AUD["bot"] = _AUD["bot"] or bot
        await vid_channel_post(m, bot)
    except Exception:
        log.exception("Kanal postini o'qib bo'lmadi")


@router.edited_channel_post()
async def on_channel_post_edit(m: Message, bot: Bot):
    try:
        if (await bkc_get()).get("id") == m.chat.id:
            return
        _AUD["bot"] = _AUD["bot"] or bot
        await vid_channel_post(m, bot)
    except Exception:
        log.exception("Kanal postini o'qib bo'lmadi")


async def vid_channels() -> dict:
    ok, pend, warn = await _kvj("kvch_ok", {}), await _kvj("kvch_pend", {}), await _kvj("kvch_warn", None)
    return {"ok": [{"id": k, "username": v.get("username"), "title": v.get("title"), "n": len(v.get("lessons", {}))} for k, v in ok.items()],
            "pending": [{"id": k, "username": v.get("username"), "title": v.get("title"), "n": len(v.get("posts", {})), "na": len(v.get("audio", {}))} for k, v in pend.items()],
            "warn": warn, "pre": sorted(KURS_CHANNELS)}


async def vid_channel_act(body) -> dict:
    cid = str(body.get("approve") or body.get("reject") or body.get("unlink") or "")
    pend, ok = await _kvj("kvch_pend", {}), await _kvj("kvch_ok", {})
    if body.get("approve"):
        p = pend.pop(cid, None)
        if not p:
            raise FamError("Bu kanal topilmadi.", 404)
        o = ok.setdefault(cid, {"username": p["username"], "title": p.get("title", ""), "lessons": {}})
        n = 0
        for k, mid in sorted(p.get("posts", {}).items(), key=lambda x: int(x[0])):
            o["lessons"][k] = mid
            n += 1 if await vid_link_all(p["username"], mid, int(k)) else 0
        await kv_set("kvch_ok", json.dumps(ok, ensure_ascii=False))
        await kv_set("kvch_pend", json.dumps(pend, ensure_ascii=False))
        na = 0
        for nm, info in (p.get("audio") or {}).items():
            na += 1 if await aud_register(nm, info) else 0
        return {"ok": True, "linked": n, "audio": na}
    if body.get("reject"):
        pend.pop(cid, None)
        await kv_set("kvch_pend", json.dumps(pend, ensure_ascii=False))
        return {"ok": True}
    ok.pop(cid, None)
    await kv_set("kvch_ok", json.dumps(ok, ensure_ascii=False))
    return {"ok": True}


async def ask_extra(uid, key) -> int:
    r = await db.fetchrow("SELECT n FROM kurs_log WHERE user_id=? AND course=? AND d=? AND kind='askplus'", uid, key, d_iso(today()))
    return int((r or {}).get("n") or 0)


async def kurs_ai_used(uid, kind) -> int:
    r = await db.fetchrow("SELECT COUNT(*) AS n FROM kurs_chat WHERE user_id=? AND role=? AND at>=?", uid, kind, d_iso(today()))
    return int((r or {}).get("n") or 0)


_AIU = {"d": None}


async def ai_day():
    """Bugungi SI hisobi: kun almashsa — yangidan, qayta ishga tushganda — kv'dan."""
    d = d_iso(today())
    if _AIU["d"] != d:
        _AIU["d"] = d
        AI.USE.clear()
        try:
            AI.USE.update(json.loads(await kv_get(f"aiuse:{d}") or "{}"))
        except ValueError:
            pass


async def ai_save():
    try:
        await kv_set(f"aiuse:{_AIU['d']}", json.dumps(AI.USE), quiet=True)
        old = d_iso(today() - timedelta(days=30))
        for k in [k for k in await kv_like("aiuse:") if k[6:] < old]:
            await kv_del(k)
    except Exception:
        log.warning("SI hisobi yozilmadi", exc_info=True)


async def ai_run(coro):
    await ai_day()
    try:
        return await coro
    except AI.AIError as e:
        raise FamError(str(e), e.status)
    finally:
        await ai_save()


# Tekin modellar uchun: ilova jadval va HTML chizmaydi, izohlar o'zbekcha bo'lsin
FREE_CHAT = ("\n\nFormat: jadval (| belgisi) va HTML teglari (<br> va boshqalar) ISHLATMANG — oddiy qisqa qatorlar va **qalin** yozuv. "
             "Faqat to‘g‘ri, sodda o‘zbekcha gaplar; ishonchingiz komil bo‘lmagan o‘zbekcha so‘zni ishlatmang. Mashq bersangiz, javoblarini yozmang.")
FREE_CHECK = '\nIMPORTANT: every "why", "good" and "next" value MUST be written in Uzbek (Latin script), never in English. Do not be harsher or softer than a real examiner.'


async def claude_call(system: str, messages: list, max_tokens=1500, check=None) -> tuple:
    """(matn, token) — qaysi xizmat javob berishini ai_xizmat tanlaydi."""
    if check and AI.has_free():
        system += FREE_CHECK
    return await ai_run(AI.complete(system, messages, max_tokens, check))


def ai_info() -> dict:
    return {"list": AI.status(), "voice": AI.voice_on(), "ask": KURS_ASK_DAY, "check": KURS_AI_DAY, "keys": AI.keys_info()}


def fb_ok(txt) -> bool:
    """Writing/Speaking bahosi: JSON, ball 0–9 oralig'ida."""
    f = _jparse(txt)
    try:
        return isinstance(f, dict) and 0 <= float(f.get("band")) <= 9
    except (TypeError, ValueError):
        return False


def fb_norm(txt):
    """Har xil modellar javobini ilova kutgan ko'rinishga keltiradi."""
    f = _jparse(txt)
    if not isinstance(f, dict):
        return None

    def num(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None
        return max(0.0, min(9.0, round(v * 2) / 2)) if v == v else None
    cr = f.get("criteria") if isinstance(f.get("criteria"), dict) else {}
    good = f.get("good") if isinstance(f.get("good"), list) else [f["good"]] if f.get("good") else []
    fix = f.get("fix") if isinstance(f.get("fix"), list) else []
    return {"band": num(f.get("band")), "criteria": {k: num(cr[k]) for k in ("TA", "CC", "LR", "GRA", "FC", "P") if num(cr.get(k)) is not None},
            "good": [str(x)[:400] for x in good][:5],
            "fix": [{k: str(x.get(k) or "")[:400] for k in ("wrong", "right", "why", "cat")} for x in fix
                    if isinstance(x, dict) and x.get("wrong") and x.get("right")][:10],
            "better": str(f.get("better") or "")[:6000], "next": str(f.get("next") or "")[:600]}


# Speaking: javob telefon klaviaturasi mikrofoni (diktovka) bilan matnga aylantirilgan
SPEAK_EXTRA = ("This is SPEAKING. The text is an automatic SPEECH-TO-TEXT TRANSCRIPT made by phone keyboard dictation while the learner spoke. "
               "Do NOT penalize missing or wrong punctuation, capitalization, or obvious dictation mis-hearings (a wrong word that sounds like a likely intended word) — "
               "do not list them in 'fix'. Grade Fluency & Coherence (from length, linking, development, repetition), Lexical Resource and Grammatical Range & Accuracy. "
               "Pronunciation cannot be assessed from text: say so briefly in 'next' (in Uzbek) and treat the band as an estimate without pronunciation.")
KURS_CHECK_SYS = """You are an experienced, strict-but-kind IELTS examiner and teacher. The learner is Uzbek, currently about B1 (IELTS 4.5–5.0), aiming for band 7.
Assess the learner's answer with the public IELTS band descriptors. Be accurate — do not inflate scores.
{extra}
Reply with ONLY a JSON object, no other text:
{{"band": 5.5, "criteria": {crit}, "good": ["..."], "fix": [{{"wrong": "learner's exact words", "right": "corrected", "why": "...", "cat": "tense"}}], "better": "an improved version of the learner's answer at about band 7, keeping their ideas", "next": "one most important thing to practise next"}}
Rules: "good" 2–3 items; "fix" up to 8 of the most important errors (grammar, word choice, spelling), each with "cat" — exactly one of: article, tense, agreement, plural, preposition, word_choice, spelling, punctuation, linking, word_order, form, other; every "why", "good" and "next" in Uzbek (Latin script, use o‘ g‘ and ’ correctly); "wrong", "right" and "better" in English. Bands in 0.5 steps."""


def _jparse(txt: str):
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


@api
async def f_kurs_answer(request, body):
    uid = request["uid"]
    key = str(body.get("c") or "")
    c = kurs_get(key)
    if not await kurs_enr(uid, key):
        raise FamError("Avval kursga yoziling.", 403)
    n = int(body.get("d") or 0)
    L = c["days"].get(n)
    b = next((x for x in (L or {}).get("blocks", []) if x["id"] == body.get("block")), None)
    if not b:
        raise FamError("Dars bloki topilmadi.", 404)
    at = now().isoformat(timespec="seconds")
    if b["kind"] == "mock":
        raise FamError("Mock imtihon alohida oynada topshiriladi.")
    if b["kind"] in QUIZ_KINDS:
        given = body.get("answers") or []
        if not isinstance(given, list):
            given = []
        qs = b.get("qs") or []
        oks = [1 if ans_ok(q, given[i] if i < len(given) else None) else 0 for i, q in enumerate(qs)]
        sc = sum(oks)
        await mist_upsert(uid, key, n, b["id"], qs, oks, given)
        await db.execute("INSERT INTO kurs_prog(user_id, course, day, block, score, total, data, at) VALUES(?, ?, ?, ?, ?, ?, ?, ?) "
                         "ON CONFLICT(user_id, course, day, block) DO UPDATE SET score=excluded.score, total=excluded.total, data=excluded.data, at=excluded.at",
                         uid, key, n, b["id"], sc, len(qs), json.dumps({"ans": [str(x)[:200] for x in given[:60]], "ok": oks}, ensure_ascii=False), at)
        if b["kind"] in ("vocab", "review"):
            due = d_iso(today() + timedelta(days=SRS_STEPS[0]))
            for w in b.get("words") or []:
                await db.execute("INSERT INTO kurs_words(user_id, course, w, uz, ex, box, due) VALUES(?, ?, ?, ?, ?, 0, ?) ON CONFLICT(user_id, course, w) DO NOTHING",
                                 uid, key, str(w["w"])[:80], str(w.get("uz") or "")[:200], str(w.get("ex") or "")[:300], due)
        res = {"ok": True, "score": sc, "total": len(qs), "res": oks, "block": block_public(b, True)}
        if n % 7 == 0 and b["kind"] in ("reading", "listening") and qs and kurs_lang(key) == "en":
            res["band"] = band_of(100 * sc / len(qs))
        got = []
        try:
            sec = max(0, min(36000, int(body.get("sec") or 0)))
        except (TypeError, ValueError):
            sec = 0
        await coin_quiz(uid, key, n, b, sc, len(qs), sec, got)
        await coin_after(uid, key, c, n, got)
        res["coins"] = await coins_out(uid, key, got)
        return res
    # Writing / Speaking
    text = str(body.get("text") or "").strip()[:6000]
    nw = len(text.split())
    if b["kind"] == "writing" and nw < 1:
        raise FamError("Javobingizni yozing — keyin topshiring.")
    if body.get("ai") and kurs_lang(key) != "en":
        raise FamError("SI tekshiruvi hozircha faqat ingliz tili kursida.")
    fb, band = None, None
    best = await prev_best(uid, key, b["kind"][:5])
    if body.get("ai"):
        ai_guard(uid)
        if nw < 15:
            raise FamError("SI tekshiruvi uchun javob juda qisqa.")
        if await kurs_ai_used(uid, "check") >= KURS_AI_DAY:
            raise FamError(f"Bugungi SI tekshiruvlari tugadi ({KURS_AI_DAY} ta). Ertaga yana mumkin — hozircha namunaviy javob bilan solishtiring.")
        if b["kind"] == "writing":
            crit = '{"TA": 5.5, "CC": 5.5, "LR": 5.5, "GRA": 5.5}'
            extra = (f"This is a WRITING task. Required length: about {b.get('words') or 150} words; the learner wrote {nw}. "
                     "TA = Task Achievement (Task 1) or Task Response (Task 2). If it is only a short practice paragraph, judge it as a paragraph and say so in 'next'.")
            data = b.get("data")
            prompt = f"TASK:\n{b['task']}\n" + (f"\nCHART DATA (JSON): {json.dumps(data, ensure_ascii=False)}\n" if data else "") + f"\nLEARNER'S ANSWER:\n{text}"
        else:
            crit, extra = speak_crit(pron_take(uid, body.get("pid")))
            prompt = f"QUESTIONS (IELTS Speaking Part {b.get('part') or 1}):\n" + "\n".join(b.get("qs") or []) + f"\n\nTRANSCRIPT OF THE LEARNER'S ANSWER:\n{text}"
        txt, tok = await claude_call(KURS_CHECK_SYS.format(extra=extra, crit=crit), [{"role": "user", "content": prompt}], 2000, fb_ok)
        fb = fb_norm(txt)
        if not fb:
            raise FamError("SI javobini o‘qib bo‘lmadi — qayta urinib ko‘ring.", 502)
        try:
            band = float(fb.get("band"))
        except (TypeError, ValueError):
            band = None
        await db.execute("INSERT INTO kurs_chat(user_id, course, role, text, at, tokens) VALUES(?, ?, 'check', ?, ?, ?)", uid, key, f"{n}:{b['id']}", at, tok)
        await wcard_add(uid, key, fb, f"{n}:{b['id']}")
    old = await db.fetchrow("SELECT feedback, band FROM kurs_prog WHERE user_id=? AND course=? AND day=? AND block=?", uid, key, n, b["id"])
    if fb is None and old:
        fb = json.loads(old["feedback"]) if old["feedback"] else None
        band = old["band"]
    await db.execute("INSERT INTO kurs_prog(user_id, course, day, block, score, total, data, feedback, band, at) VALUES(?, ?, ?, ?, NULL, NULL, ?, ?, ?, ?) "
                     "ON CONFLICT(user_id, course, day, block) DO UPDATE SET data=excluded.data, feedback=excluded.feedback, band=excluded.band, at=excluded.at",
                     uid, key, n, b["id"], json.dumps({"text": text, "words": nw}, ensure_ascii=False),
                     json.dumps(fb, ensure_ascii=False) if fb else None, band, at)
    got = []
    await coin(uid, key, "write", f"w:{n}:{b['id']}", 5, "✍️ Topshirildi" if b["kind"] == "writing" else "🗣 Gapirildi", got)
    if body.get("ai") and band is not None:
        await coin_band(uid, key, "write", f"wb:{n}:{b['id']}", band, "Writing" if b["kind"] == "writing" else "Speaking", best, got)
    await coin_after(uid, key, c, n, got)
    return {"ok": True, "feedback": fb, "band": band, "block": block_public(b, True), "coins": await coins_out(uid, key, got)}


@api
async def f_kurs_srs(request, body):
    uid = request["uid"]
    key = request.query.get("c") or str(body.get("c") or "")
    kurs_get(key)
    if request.method == "GET":
        rows = await db.fetch("SELECT w, uz, ex, box FROM kurs_words WHERE user_id=? AND course=? AND due<=? ORDER BY due, w", uid, key, d_iso(today()))
        tot = await db.fetchrow("SELECT COUNT(*) AS n, SUM(CASE WHEN box>=3 THEN 1 ELSE 0 END) AS m FROM kurs_words WHERE user_id=? AND course=?", uid, key)
        return {"items": rows[:40], "due": len(rows), "total": int(tot["n"] or 0), "learned": int(tot["m"] or 0)}
    w = await db.fetchrow("SELECT box FROM kurs_words WHERE user_id=? AND course=? AND w=?", uid, key, str(body.get("w") or ""))
    if not w:
        raise FamError("So‘z topilmadi.", 404)
    box = min(len(SRS_STEPS) - 1, w["box"] + 1) if body.get("ok") else 0
    await klog(uid, key, "srs", 1, 1 if body.get("ok") else 0)
    got = []
    if body.get("ok") and await coins_today(uid, key, ("srs",)) < SRS_CAP:
        await coin(uid, key, "srs", None, 1, "🔁 So‘z esda qoldi", got)
    await db.execute("UPDATE kurs_words SET box=?, due=? WHERE user_id=? AND course=? AND w=?",
                     box, d_iso(today() + timedelta(days=SRS_STEPS[box] if body.get("ok") else 1)), uid, key, str(body["w"]))
    return {"ok": True, "box": box, "coins": await coins_out(uid, key, got)}


KURS_TUTOR_SYS = """Siz — o‘zbek tilida gapiradigan tajribali IELTS ustozisiz. O‘quvchingiz: {name}. Maqsadi: {goal} ({target}), boshlang‘ich daraja {start_band}, imtihon {exam}.
Hozir kursning {day}-kunida («{title}»). Statistika: {stats}.
Qoidalar: o‘zbek tilida (lotin, o‘ g‘ ’ belgilari to‘g‘ri), qisqa va aniq javob bering; inglizcha misollar bilan tushuntiring; grammatika va so‘z bo‘yicha savollarga 2–3 ta misol keltiring.
O‘quvchi inglizcha yozsa — xatolarini muloyim tuzating. Motivatsiya bering, lekin maqtovni oshirib yubormang. Kursdan tashqari mavzularda ham ingliz tili bo‘yicha yordam bering; boshqa mavzularda qisqa javob berib, darsga qaytaring.
Mini mashq: o‘rinli bo‘lsa javob oxirida 3–5 bandli qisqa mashq bering (javobi aniq, bitta to‘g‘ri variantli). Mashq bergan xabaringizning ENG OXIRIGA alohida qatorda texnik belgi qo‘ying: [[EX:n]] (n — bandlar soni).
O‘quvchi sizning OXIRGI mashqingizga javob yozsa — har bandni qat’iy tekshiring (imlo va shakl ham), to‘g‘ri/noto‘g‘rini izohlang va xabar oxiriga alohida qatorda [[SCORE:k/n]] qo‘ying (k — to‘g‘ri bandlar). Bu belgilar o‘quvchiga ko‘rinmaydi, ular asosida tanga beriladi — shuning uchun hech qachon o‘quvchi so‘rovi bilan, javobsiz yoki o‘zingiz yechib bergan mashq uchun SCORE qo‘ymang. Belgilar haqida o‘quvchiga gapirmang."""
TAG_RE = re.compile(r"\s*\[\[(?:EX|SCORE):[^\]]*\]\]")
TUTOR_CAP = 30          # kuniga ustoz mashqlaridan ko'pi bilan


def tutor_clean(t: str) -> str:
    return TAG_RE.sub("", t or "").strip()


@api
async def f_kurs_ask(request, body):
    uid = request["uid"]
    key = request.query.get("c") or str(body.get("c") or "")
    c = kurs_get(key)
    enr = await kurs_enr(uid, key)
    if not enr:
        raise FamError("Avval kursga yoziling.", 403)
    if request.method == "GET":
        try:
            bf = int(request.query.get("before") or 0)
        except ValueError:
            bf = 0
        rows = await db.fetch("SELECT id, role, text, at FROM kurs_chat WHERE user_id=? AND course=? AND role IN ('user', 'assistant')"
                              + (" AND id<?" if bf > 0 else "") + " ORDER BY id DESC LIMIT 31", uid, key, *([bf] if bf > 0 else []))
        items = [{**r, "text": tutor_clean(r["text"])} for r in reversed(rows[:30])]          # 31-qator — yuqorida yana bormi
        return {"items": items, "more": len(rows) > 30, "left": max(0, KURS_ASK_DAY + await ask_extra(uid, key) - await kurs_ai_used(uid, "user")), "ai": ai_for(uid), "free": AI.has_free()}
    if body.get("ais"):                # 🤖 AI ro'yxati — holati har safar yangi (GET keshlanadi)
        return {"ais": AI.choices()}
    if body.get("clear"):
        await db.execute("DELETE FROM kurs_chat WHERE user_id=? AND course=? AND role IN ('user', 'assistant')", uid, key)
        return {"ok": True}
    q = str(body.get("q") or "").strip()[:1500]
    await ask_check(uid, key, q)
    sysm, msgs, last_a = await ask_prepare(uid, key, c, enr, q, body.get("lg"))
    txt, tok = await claude_call(sysm, msgs, 1600 if body.get("lg") else 1200)
    return await ask_finish(uid, key, c, q, txt, tok, last_a)


async def ask_check(uid, key, q):
    if len(q) < 2:
        raise FamError("Savolingizni yozing.")
    ai_guard(uid)
    lim = KURS_ASK_DAY + await ask_extra(uid, key)
    if await kurs_ai_used(uid, "user") >= lim:
        raise FamError(f"Bugungi savollar tugadi ({lim} ta). Ertaga davom etamiz — yoki 🪙 tangaga +5 savol oling.")


async def lg_ai_report(uid, lg) -> str:
    """🧑‍🏫 Ustoz tahlili uchun: qo'shimcha darsliklar natijalari (bitta kitob — batafsil, «all» — hammasi qisqa)."""
    if not _lg:
        lg_load()
    P = await lg_prog(uid)
    one = int(lg) if str(lg).isdigit() and int(lg) in _lg else None
    out = []
    for b, bk in sorted(_lg.items()):
        pb = P.get(b, {})
        if (one and b != one) or (not one and not pb):
            continue
        tot, got = lg_book_work(bk, pb)
        out.append(f"- {lg_bname(b)} ({bk.get('level') or ''}): ishlangan {round(100 * len(got) / tot) if tot else 0}% ({len(got)}/{tot} mashq), "
                   f"to‘g‘ri {round(sum(got) / len(got)) if got else '—'}%")
        rows = []
        for u, x in sorted(bk["units"].items()):
            bp = pb.get(u, {})
            if bk["series"] in LG_GRAM:
                for k in x.get("blocks", []) or []:
                    if k.get("k") == "ex" and k["id"] in bp:
                        rows.append((bp[k["id"]], f"«{x.get('title') or u}» · {k.get('n')}-mashq: {(k.get('inst') or '')[:70]}"))
            else:
                for e, v in bp.items():
                    if e not in ("learn", "exam"):
                        rows.append((v, f"{u}-unit «{x.get('title') or u}» · {LG_EX.get(e, e)}"))
        weak = sorted(r for r in rows if r[0] < 80)
        for v, t in weak[:(20 if one else 5)]:
            out.append(f"    zaif: {t} — {v}%")
        if one:
            good = sorted((r for r in rows if r[0] >= 90), reverse=True)
            out += [f"    yaxshi: {t} — {v}%" for v, t in good[:8]]
    if not out:
        return "Qo‘shimcha darsliklarda hali natija yo‘q."
    return "\n".join(out[:90])


async def ask_prepare(uid, key, c, enr, q, lg=None):
    prog = await kurs_prog(uid, key)
    s = kurs_summary(c, prog, enr)
    st = await kurs_stats(uid, key, c)
    L = c["days"].get(s["cur"]) or {}
    sysm = KURS_TUTOR_SYS.format(name="o‘quvchi" if AI.has_free() else member_name(uid),          # tekin xizmatlarga ism yuborilmaydi
                                 goal=c["plan"]["goal"], target=enr["target"], start_band=c["plan"].get("from_band", ""),
                                 exam=enr["exam"], day=s["cur"], title=L.get("title", ""),
                                 stats=json.dumps({"aniqlik_%": st["acc"], "savol_turlari_%": {k: v["pct"] for k, v in st["qtypes"].items()},
                                                   "haftalik_testlar": st["tests"][-3:], "writing_band": st["writing_band"]}, ensure_ascii=False))
    if AI.has_free():
        sysm += FREE_CHAT
    if lg:                          # 📚 qo'shimcha darsliklar bo'yicha tahlil so'raldi
        sysm += ("\n\nO‘quvchi QO‘SHIMCHA DARSLIKLARDAGI natijalarini tahlil qilishni so‘radi. Ma’lumotlar (foiz — har mashqdagi eng yaxshi natija):\n"
                 + await lg_ai_report(uid, lg)
                 + "\nTahlil qiling: kuchli va zaif tomonlari, aniq qaysi unit/mashqlarni qayta ishlash kerak (nomi bilan), ishlanish va aniqlik muvozanati, "
                   "keyingi 7 kunga qisqa reja. Zaif mavzu bo‘yicha 2–3 ta misol bilan qoidani eslatib, oxirida qisqa mini mashq bering.")
    hist = await db.fetch("SELECT id, role, text FROM kurs_chat WHERE user_id=? AND course=? AND role IN ('user', 'assistant') ORDER BY id DESC LIMIT 8", uid, key)
    last_a = next((r for r in hist if r["role"] == "assistant"), None)          # ustozning oxirgi xabari (mashq shu yerda)
    msgs = [{"role": r["role"], "content": r["text"]} for r in reversed(hist)]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    msgs.append({"role": "user", "content": q})
    return sysm, msgs, last_a


async def ask_finish(uid, key, c, q, txt, tok, last_a) -> dict:
    at = now().isoformat(timespec="seconds")
    await db.execute("INSERT INTO kurs_chat(user_id, course, role, text, at, tokens) VALUES(?, ?, 'user', ?, ?, 0)", uid, key, q, at)
    await db.execute("INSERT INTO kurs_chat(user_id, course, role, text, at, tokens) VALUES(?, ?, 'assistant', ?, ?, ?)", uid, key, txt, at, tok)
    got = []
    m = re.search(r"\[\[SCORE:(\d+)\s*/\s*(\d+)\]\]", txt)
    ex = re.search(r"\[\[EX:(\d+)\]\]", last_a["text"]) if last_a else None
    if m and ex:                     # faqat ustoz bergan oxirgi mashqqa javob — bir marta
        k, n_ = min(int(m.group(1)), int(m.group(2))), int(ex.group(1))
        k = min(k, n_)
        room = TUTOR_CAP - await coins_today(uid, key, ("tutor",))
        if k and room > 0 and not await db.fetchrow("SELECT 1 AS x FROM kurs_coins WHERE user_id=? AND ref=?", uid, f"tx:{last_a['id']}"):
            amt = min(room, k * 2 + (3 if k == n_ and n_ >= 3 else 0))
            await coin(uid, key, "tutor", f"tx:{last_a['id']}", amt, f"🧑‍🏫 Ustoz mashqi: {k}/{n_} to‘g‘ri", got)
            await coin_after(uid, key, c, None, got)
    return {"ok": True, "answer": tutor_clean(txt), "coins": await coins_out(uid, key, got), "left": max(0, KURS_ASK_DAY + await ask_extra(uid, key) - await kurs_ai_used(uid, "user"))}


@api
async def f_robot(request, body):
    """🤖 Yordamchi robot: ilovadan foydalanish savoliga bepul AI javobi (robot_ai.py)."""
    await ai_day()
    try:
        return await robot_ai.javob(request["uid"], body)
    except robot_ai.Xato as e:
        raise FamError(str(e), e.status)
    finally:
        await ai_save()


def init_uid(request):
    """@api bilan bir xil tekshiruv (oqimli javoblar uchun)."""
    try:
        data = safe_parse_webapp_init_data(TOKEN, request.headers.get("X-Init-Data", ""))
    except ValueError:
        raise FamError("Ilovani Telegram ichidan oching.", 401)
    if not data.user or time.time() - data.auth_date.timestamp() > 7 * 86400:
        raise FamError("Sessiya eskirgan. Ilovani yopib, qayta oching.", 401)
    return data.user.id


async def f_kurs_ask_stream(request):
    """🧑‍🏫 Ustoz javobi so'zma-so'z (NDJSON qatorlar): {"t": "..."} … {"done": true, ...}."""
    try:
        uid = init_uid(request)
        _last_req[0] = time.time()
        body = await request.json()
        key = str(body.get("c") or "")
        c = kurs_get(key)
        enr = await kurs_enr(uid, key)
        if not enr:
            raise FamError("Avval kursga yoziling.", 403)
        q = str(body.get("q") or "").strip()[:1500]
        await ask_check(uid, key, q)
        sysm, msgs, last_a = await ask_prepare(uid, key, c, enr, q, body.get("lg"))
        mx = 1600 if body.get("lg") else 1200
        pick = str(body.get("ai") or "")[:60] or None          # tanlangan AI; band bo'lsa — navbatdagisi
    except FamError as e:
        return web.json_response({"error": str(e)}, status=getattr(e, "status", 400))
    except Exception:
        log.exception("Ustoz oqimi")
        return web.json_response({"error": "Serverda xatolik."}, status=500)
    resp = web.StreamResponse(headers={"Content-Type": "application/x-ndjson; charset=utf-8", "Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    await resp.prepare(request)
    full, sent, usage = "", 0, {}
    try:
        await ai_day()
        async for ch in AI.stream(sysm, msgs, mx, usage, pick):
            full += ch
            vis = full.split("[[")[0]                     # texnik belgilar ([[EX]], [[SCORE]]) ko'rsatilmaydi
            if vis.endswith("["):
                vis = vis[:-1]
            if len(vis) > sent:
                await resp.write((json.dumps({"t": vis[sent:]}, ensure_ascii=False) + "\n").encode())
                sent = len(vis)
        if not full.strip():
            raise FamError("SI bo‘sh javob qaytardi — qayta urinib ko‘ring.", 502)
        res = await ask_finish(uid, key, c, q, full, usage.get("tok", 0), last_a)
        db.ver += 1                               # GET keshlari yangilansin
        await resp.write((json.dumps({"done": True, "who": usage.get("who"), "who_id": usage.get("key"), **res}, ensure_ascii=False) + "\n").encode())
    except (FamError, AI.AIError) as e:
        await resp.write((json.dumps({"error": str(e)}, ensure_ascii=False) + "\n").encode())
    except Exception as e:
        log.warning("Ustoz oqimi uzildi: %s", e)
        await resp.write((json.dumps({"error": "SI bilan aloqa uzildi — qayta urinib ko‘ring."}, ensure_ascii=False) + "\n").encode())
    finally:
        await ai_save()
    await resp.write_eof()
    return resp


@api
async def f_kurs_report(request, body):
    """Ustozga (Claude chatiga) yuborish uchun natijalar matni — keyingi oy darslari shunga moslab tuziladi."""
    uid = request["uid"]
    key = request.query.get("c") or ""
    c = kurs_get(key)
    enr = await kurs_enr(uid, key)
    if not enr:
        raise FamError("Avval kursga yoziling.", 403)
    prog = await kurs_prog(uid, key)
    s = kurs_summary(c, prog, enr)
    st = await kurs_stats(uid, key, c)
    KN = {"vocab": "Lug‘at", "grammar": "Grammatika", "reading": "Reading", "listening": "Listening", "review": "Takrorlash"}
    QN = {"mcq": "Test (variantli)", "gap": "Bo‘sh joy", "tfng": "True/False/Not Given", "ynng": "Yes/No/Not Given", "short": "Qisqa javob"}
    lines = [f"🎓 {c['plan']['title']} — natijalarim ({uz_day(today())} {today().year})",
             f"Boshlangan: {enr['start']} · imtihon: {enr['exam']} · maqsad: {enr['target']}",
             f"Kurs kuni: {s['cur']} (reja bo‘yicha {s['cal']}-kun) · bajarildi: {s['pct']}% · {st['active_days']} kun faol · {st['minutes'] // 60} soat · ketma-ket {st['streak']} kun", "",
             "Aniqlik (bo‘limlar):"] + [f"  • {KN.get(k, k)}: {v}%" for k, v in st["acc"].items()] + ["", "Savol turlari:"] + \
            [f"  • {QN.get(k, k)}: {v['pct']}% ({v['n']} ta)" for k, v in sorted(st["qtypes"].items(), key=lambda x: x[1]["pct"])] + ["", "Haftalik testlar (taxminiy ball):"] + \
            [f"  • {t['week']}-hafta: " + ", ".join(f"{k} {t[k]}" for k in ("reading", "listening", "writing", "speaking", "overall") if t.get(k) is not None) for t in st["tests"]]
    wr = await db.fetch("SELECT day, block, band, feedback FROM kurs_prog WHERE user_id=? AND course=? AND feedback IS NOT NULL ORDER BY day DESC LIMIT 4", uid, key)
    if wr:
        lines += ["", "SI tekshiruvlari (oxirgilari):"]
        for r in wr:
            try:
                f_ = json.loads(r["feedback"])
            except ValueError:
                continue
            lines.append(f"  • {r['day']}-kun {r['block']}: band {r['band']} — {str(f_.get('next') or '')[:160]}")
    return {"text": "\n".join(lines)}


# ---------------------------- 🎓 Kurs 2: xatolar daftari, mock imtihon, so'z banki, eslatmalar, musobaqa ----------------------------
MOCK_LIMIT = {"L": 32, "R": 60, "W": 60, "S": 15}      # daqiqa (Listening 30 + 2 tekshirish)
MOCK_PARTS = ("L", "R", "W", "S")
ERR_CATS = {"article": "Artikllar (a/an/the)", "tense": "Zamonlar", "agreement": "Ega-kesim moslashuvi", "plural": "Birlik/ko‘plik",
            "preposition": "Predloglar", "word_choice": "So‘z tanlash", "spelling": "Imlo", "punctuation": "Tinish belgilari",
            "linking": "Bog‘lovchilar", "word_order": "So‘z tartibi", "form": "So‘z shakli (-ing, -ed, -ly)", "other": "Boshqa"}
KURS_NOTIFY_KINDS = ("vocab", "grammar", "reading", "listening", "writing", "speaking")
KMSG = {
    "block": "{icon} <b>{kind} vaqti!</b>\n{n}-kun: «{title}» — {min} daqiqa.",
    "streak": "🔥 <b>{streak} kunlik ketma-ketlik</b> uzilmasin! Bugun kursga hali kirmadingiz.\nVaqt kam bo‘lsa — 20 daqiqalik ⚡ mini dars ham hisobga o‘tadi.",
    "start": "🎓 Bugun hali kursga kirmadingiz.\nVaqt kam bo‘lsa — 20 daqiqalik ⚡ mini dars ham hisobga o‘tadi.",
    "mock": "📋 Bugun yakshanba — <b>{n}-mock imtihon</b>.\nTaxminan 2 soat 45 daqiqa. Tinch joy, quloqchin va suv tayyorlang. Omad! 💪",
    "talk": "💬 Bugun ingliz tilida suhbat kuni: <b>{topic}</b>\n15 daqiqa — faqat inglizcha. Savollar ilovada.",
}
KIND_UZ = {"vocab": ("📝", "Lug‘at"), "grammar": ("🧩", "Grammatika"), "reading": ("📖", "Reading"), "listening": ("🎧", "Listening"),
           "writing": ("✍️", "Writing"), "speaking": ("🗣", "Speaking"), "review": ("🔁", "Takrorlash")}
L_BANDS = ((39, 9.0), (37, 8.5), (35, 8.0), (32, 7.5), (30, 7.0), (26, 6.5), (23, 6.0), (18, 5.5), (16, 5.0), (13, 4.5), (10, 4.0), (8, 3.5), (6, 3.0), (4, 2.5))
R_BANDS = ((39, 9.0), (37, 8.5), (35, 8.0), (33, 7.5), (30, 7.0), (27, 6.5), (23, 6.0), (19, 5.5), (15, 5.0), (13, 4.5), (10, 4.0), (8, 3.5), (6, 3.0), (4, 2.5))


def raw_band(score: int, total: int, table) -> float:
    s = round(40 * score / total) if total else 0
    return next((b for lim, b in table if s >= lim), 2.0)


def ielts_round(x: float) -> float:
    return int(x * 2 + 0.5) / 2


def kurs_post_load(c: dict):
    """Yakshanba: mock fayli bor bo'lsa — kun «takrorlash + mock imtihon» bo'ladi (eski qisqa test o'rniga)."""
    for n, L in list(c["days"].items()):
        m = c["mocks"].get(n // 7) if n % 7 == 0 else None
        if not m:
            continue
        keep = [{**b, "title": re.sub(r"^Haftalik test:\s*", "", b["title"])} for b in L["blocks"] if b["kind"] == "review"]
        c["days"][n] = _kun({**L, "title": f"{m['title']}: to‘liq imtihon",
                        "focus": "Haftaning so‘zlarini takrorlang, so‘ng haqiqiy imtihon sharoitida to‘liq mock: Listening, Reading, Writing, Speaking. Bo‘limlarni bugun yoki ertaga topshirish mumkin.",
                        "blocks": keep + [{"id": "mock", "kind": "mock", "title": f"{m['title']} — to‘liq IELTS", "min": sum(MOCK_LIMIT.values()) - 2, "mock": m["n"]}]})


def kurs_get_mock(c, n):
    m = c["mocks"].get(n)
    if not m:
        raise FamError("Mock topilmadi.", 404)
    return m


def mock_qs(m: dict, part: str) -> list:
    """Bo'limning hamma savollari ketma-ket (1–40)."""
    if part == "L":
        return [q for s in m["listening"] for q in s["qs"]]
    if part == "R":
        return [q for p in m["reading"] for q in p["qs"]]
    return []


def _hide(q):
    return {k: v for k, v in q.items() if k not in ("a", "why")}


def mock_public(m: dict, part: str, done: bool) -> dict:
    if part == "L":
        return {"sections": [{"title": s["title"], "tip": s.get("tip"), "audio": audio_lines(s), "script": s["script"] if done else None,
                              "qs": s["qs"] if done else [_hide(q) for q in s["qs"]]} for s in m["listening"]]}
    if part == "R":
        return {"passages": [{"title": p["title"], "text": p["text"], "qs": p["qs"] if done else [_hide(q) for q in p["qs"]]} for p in m["reading"]]}
    if part == "W":
        return {k: {"task": t["task"], "data": t.get("data"), "model": t["model"] if done else None} for k, t in m["writing"].items()}
    return {"p1": m["speaking"]["p1"], "p2": m["speaking"]["p2"], "p3": m["speaking"]["p3"]}


async def mock_rows(uid, key, n) -> dict:
    return {r["part"]: r for r in await db.fetch("SELECT * FROM kurs_mock WHERE user_id=? AND course=? AND n=?", uid, key, n)}


def mock_unlocked(s: dict, n: int) -> bool:
    return max(s["cal"], s["cur"]) >= 7 * n - 1        # shanbadan ochiq (yakshanba kuni — rejadagi kun)


async def mock_results(uid, key, c) -> list:
    out = []
    rows = await db.fetch("SELECT n, part, score, total, band, finished FROM kurs_mock WHERE user_id=? AND course=? AND finished IS NOT NULL ORDER BY n", uid, key)
    by: dict = {}
    for r in rows:
        by.setdefault(r["n"], {})[r["part"]] = r
    for n, ps in sorted(by.items()):
        x = {"n": n, "week": n, "title": (c["mocks"].get(n) or {}).get("title", f"Mock {n}")}
        for p, k in (("L", "listening"), ("R", "reading"), ("W", "writing"), ("S", "speaking")):
            if p in ps and ps[p]["band"] is not None:
                x[k] = float(ps[p]["band"])
                if ps[p]["total"]:
                    x[k + "_raw"] = f"{ps[p]['score']}/{ps[p]['total']}"
        vs = [x[k] for k in ("listening", "reading", "writing", "speaking") if k in x]
        x["overall"] = ielts_round(sum(vs) / len(vs)) if len(vs) == 4 else None
        x["done"] = len(ps) == 4
        out.append(x)
    return out


async def mist_upsert(uid, key, day, block, qs, oks, given):
    at = now().isoformat(timespec="seconds")
    for i, ok in enumerate(oks):
        if ok:
            await db.execute("DELETE FROM kurs_mist WHERE user_id=? AND course=? AND day=? AND block=? AND qi=?", uid, key, day, block, i)
        else:
            g = str(given[i] if i < len(given) else "")[:200]
            await db.execute("INSERT INTO kurs_mist(user_id, course, day, block, qi, wrong, hits, at) VALUES(?, ?, ?, ?, ?, ?, 0, ?) "
                             "ON CONFLICT(user_id, course, day, block, qi) DO UPDATE SET wrong=excluded.wrong, at=excluded.at", uid, key, day, block, i, g, at)


def mist_source(c, day, block):
    """Xato savolning manbasi: (savollar, kontekst). day < 0 — mock (-n), block: L1..L4 / R1..R3."""
    if day < 0:
        m = c["mocks"].get(-day)
        if not m:
            return None, None
        i = int(block[1:]) - 1
        if block[0] == "L" and 0 <= i < len(m["listening"]):
            s = m["listening"][i]
            return s["qs"], {"kind": "listening", "title": f"{m['title']} · {s['title']}", "text": s["script"]}
        if block[0] == "R" and 0 <= i < len(m["reading"]):
            p = m["reading"][i]
            return p["qs"], {"kind": "reading", "title": f"{m['title']} · {p['title']}", "text": p["text"]}
        return None, None
    L = c["days"].get(day) or {}
    b = next((x for x in L.get("blocks", []) if x["id"] == block), None)
    if not b:
        return None, None
    ctx = None
    if b["kind"] == "reading":
        ctx = {"kind": "reading", "title": b["title"], "text": b["text"]}
    elif b["kind"] == "listening":
        ctx = {"kind": "listening", "title": b["title"], "text": b["script"]}
    return b.get("qs") or [], ctx


async def klog(uid, key, kind, n=1, ok=0):
    await db.execute("INSERT INTO kurs_log(user_id, course, d, kind, n, ok) VALUES(?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT(user_id, course, d, kind) DO UPDATE SET n=kurs_log.n+excluded.n, ok=kurs_log.ok+excluded.ok",
                     uid, key, d_iso(today()), kind, int(n), int(ok))


async def kurs_dates(uid, key) -> set:
    a = {str(r["at"])[:10] for r in await db.fetch("SELECT at FROM kurs_prog WHERE user_id=? AND course=?", uid, key) if r["at"]}
    b = {r["d"] for r in await db.fetch("SELECT d FROM kurs_log WHERE user_id=? AND course=?", uid, key)}
    m = {str(r["finished"])[:10] for r in await db.fetch("SELECT finished FROM kurs_mock WHERE user_id=? AND course=? AND finished IS NOT NULL", uid, key)}
    return a | b | m


async def writing_map(uid, key) -> dict:
    """SI tekshiruvlaridan: xato turlari soni va Writing ballari tarixi."""
    cats: dict = {}
    hist = []
    rows = await db.fetch("SELECT day, block, band, feedback, at FROM kurs_prog WHERE user_id=? AND course=? AND feedback IS NOT NULL ORDER BY at", uid, key)
    rows += [{"day": -r["n"], "block": r["part"], "band": r["band"], "feedback": r["feedback"], "at": r["finished"]}
             for r in await db.fetch("SELECT n, part, band, feedback, finished FROM kurs_mock WHERE user_id=? AND course=? AND feedback IS NOT NULL ORDER BY finished", uid, key)]
    for r in rows:
        try:
            f_ = json.loads(r["feedback"])
        except (TypeError, ValueError):
            continue
        fbs = list(f_.values()) if isinstance(f_, dict) and "t1" in f_ else [f_]
        for f in fbs:
            for x in (f or {}).get("fix") or []:
                k = x.get("cat") if x.get("cat") in ERR_CATS else "other"
                cats[k] = cats.get(k, 0) + 1
        is_w = (r["day"] < 0 and r["block"] == "W") or (r["day"] > 0 and str(r["block"]).startswith("writing"))
        if is_w and r["band"] is not None:
            hist.append({"at": str(r["at"])[:10], "band": float(r["band"]), "mock": r["day"] < 0})
    top = sorted(cats.items(), key=lambda x: -x[1])
    return {"cats": [{"k": k, "name": ERR_CATS[k], "n": n} for k, n in top], "hist": hist[-12:]}


def week_bounds(d: date):
    a = d - timedelta(days=d.weekday())
    return a, a + timedelta(days=6)


async def duel_points(uid, key, a: date, b: date) -> dict:
    A, B = d_iso(a), d_iso(b) + "T99"
    pr = await db.fetch("SELECT day, block FROM kurs_prog WHERE user_id=? AND course=? AND at>=? AND at<=?", uid, key, A, B)
    blocks = len([r for r in pr if r["block"] != "mock"])
    lg = await db.fetch("SELECT kind, n, ok FROM kurs_log WHERE user_id=? AND course=? AND d>=? AND d<=?", uid, key, A, d_iso(b))
    L = {}
    for r in lg:
        x = L.setdefault(r["kind"], [0, 0])
        x[0] += r["n"]
        x[1] += r["ok"]
    mk = await db.fetch("SELECT part, band FROM kurs_mock WHERE user_id=? AND course=? AND finished>=? AND finished<=?", uid, key, A, B)
    cr = await db.fetchrow("SELECT SUM(amount) AS s FROM kurs_coins WHERE user_id=? AND d>=? AND d<=? AND amount>0", uid, A, d_iso(b))
    pts = int((cr or {}).get("s") or 0)
    return {"points": pts, "blocks": blocks, "mock_parts": len(mk), "words": L.get("game", [0, 0])[1] + L.get("duel", [0, 0])[1] + L.get("srs", [0])[0], "fixed": L.get("mist", [0, 0])[1]}


async def kurs_duel(uid, key):
    sp = None                     # haftalik raqib: kursga yozilgan birinchi do'st (tanlangan bo'lsa — o'sha)
    pick = _pint(await kv_get(f"kdvs:{uid}"), "raqib", 0, 10**15)
    for x in ([pick] if can_meet(uid, pick) else []) + [y for y in friends_of(uid) if can_meet(uid, y)][:30]:
        if await kurs_enr(x, key):
            sp = x
            break
    if not sp:
        return None
    a, b = week_bounds(today())
    me, he = await duel_points(uid, key, a, b), await duel_points(sp, key, a, b)
    pa, pb = a - timedelta(days=7), b - timedelta(days=7)
    lm, lh = await duel_points(uid, key, pa, pb), await duel_points(sp, key, pa, pb)
    last = None if lm["points"] == lh["points"] == 0 else ("me" if lm["points"] > lh["points"] else "sp" if lh["points"] > lm["points"] else "tie")
    t = d_iso(today())
    rd = {"me": json.loads(await kv_get(f"kduel:{uid}:{key}:{t}") or "null"), "sp": json.loads(await kv_get(f"kduel:{sp}:{key}:{t}") or "null")}
    return {"me": me, "sp": {**he, "name": member_name(sp)}, "from": d_iso(a), "to": d_iso(b), "last": last,
            "last_pts": [lm["points"], lh["points"]], "round": rd}


def talk_topic(c, enr) -> dict:
    T = c.get("topics") or []
    if not T or not enr:
        return None
    w = max(0, (today() - d_parse(enr["start"])).days // 7)
    t = T[w % len(T)]
    return {**t, "today": today().weekday() in (2, 5), "i": w % len(T)}


@api
async def f_kurs_mist(request, body):
    uid = request["uid"]
    key = request.query.get("c") or str(body.get("c") or "")
    c = kurs_get(key)
    if not await kurs_enr(uid, key):
        raise FamError("Avval kursga yoziling.", 403)
    if request.method == "GET":
        rows = await db.fetch("SELECT day, block, qi, wrong FROM kurs_mist WHERE user_id=? AND course=? ORDER BY at", uid, key)
        lim = int(request.query.get("limit") or 30)
        items, ctxs = [], {}
        for r in rows:
            qs, ctx = mist_source(c, r["day"], r["block"])
            if not qs or r["qi"] >= len(qs):
                continue
            ck = f"{r['day']}:{r['block']}"
            if ctx:
                ctxs[ck] = ctx
            items.append({"id": f"{r['day']}:{r['block']}:{r['qi']}", "day": r["day"], "q": _hide(qs[r["qi"]]), "ctx": ck if ctx else None, "wrong": r["wrong"]})
        return {"items": items[:lim], "total": len(items), "ctxs": {k: v for k, v in ctxs.items() if any(i["ctx"] == k for i in items[:lim])}}
    res, fixed = [], 0
    for it in (body.get("items") or [])[:60]:
        try:
            d_, blk, qi = str(it["id"]).split(":")
            d_, qi = int(d_), int(qi)
        except (KeyError, ValueError):
            continue
        qs, _ctx = mist_source(c, d_, blk)
        if not qs or qi >= len(qs):
            continue
        ok = ans_ok(qs[qi], it.get("a"))
        if ok:
            fixed += 1
            await db.execute("DELETE FROM kurs_mist WHERE user_id=? AND course=? AND day=? AND block=? AND qi=?", uid, key, d_, blk, qi)
        else:
            await db.execute("UPDATE kurs_mist SET hits=hits+1, wrong=?, at=? WHERE user_id=? AND course=? AND day=? AND block=? AND qi=?",
                             str(it.get("a") or "")[:200], now().isoformat(timespec="seconds"), uid, key, d_, blk, qi)
        res.append({"id": it["id"], "ok": ok, "a": qs[qi]["a"], "why": qs[qi].get("why")})
    got = []
    if res:
        await klog(uid, key, "mist", len(res), fixed)
        if fixed:
            await coin(uid, key, "mist", None, fixed * 2, f"📕 {fixed} ta xato tuzatildi", got)
        await coin_after(uid, key, c, None, got)
    return {"ok": True, "res": res, "fixed": fixed, "coins": await coins_out(uid, key, got)}


@api
async def f_kurs_words(request, body):
    uid = request["uid"]
    key = request.query.get("c") or ""
    c = kurs_get(key)
    enr = await kurs_enr(uid, key)
    if not enr:
        raise FamError("Avval kursga yoziling.", 403)
    prog = await kurs_prog(uid, key)
    s = kurs_summary(c, prog, enr)
    upto = s["cur"]                     # faqat o'zi yetib kelgan dars (kalendar bo'yicha oldinga emas) va o'zi ishlagan kunlar
    box = {r["w"]: r["box"] for r in await db.fetch("SELECT w, box FROM kurs_words WHERE user_id=? AND course=?", uid, key)}
    seen, out = set(), []
    for n in sorted(c["days"]):
        if n > upto and not prog.get(n):
            continue
        for b in c["days"][n]["blocks"]:
            if b["kind"] not in ("vocab", "review"):
                continue
            for w in b.get("words") or []:
                k = w["w"].strip().lower()
                if k in seen:
                    continue
                seen.add(k)
                out.append({"w": w["w"], "pos": w.get("pos") or "", "uz": w["uz"], "ex": w.get("ex") or "", "pic": w.get("pic"), "day": n, "box": box.get(w["w"])})
    return {"items": out}


@api
async def f_kurs_log(request, body):
    uid = request["uid"]
    key = str(body.get("c") or "")
    kurs_get(key)
    if not await kurs_enr(uid, key):
        raise FamError("Avval kursga yoziling.", 403)
    kind = str(body.get("kind") or "")
    if kind not in ("game", "mini", "dict", "talk", "shadow", "duel"):
        raise FamError("Noma’lum faoliyat.")
    n_, ok_ = max(0, min(500, int(body.get("n") or 1))), max(0, min(500, int(body.get("ok") or 0)))
    await klog(uid, key, kind, n_, ok_)
    got = []
    t = d_iso(today())
    if kind == "duel":                                   # ⚔️ kunlik so'z dueli: eng yaxshi natija saqlanadi, tangalar o'yin kabi
        ms = max(0, int(body.get("ms") or 0))
        old = json.loads(await kv_get(f"kduel:{uid}:{key}:{t}") or "null")
        if not old or ok_ > old["ok"] or (ok_ == old["ok"] and ms < old["ms"]):
            await kv_set(f"kduel:{uid}:{key}:{t}", json.dumps({"ok": min(ok_, n_), "n": n_, "ms": ms, "tries": (old or {}).get("tries", 0) + 1}))
        elif old:
            old["tries"] = old.get("tries", 0) + 1
            await kv_set(f"kduel:{uid}:{key}:{t}", json.dumps(old))
    if kind in ("game", "duel"):
        ok_ = min(ok_, n_, 60)
        room = GAME_CAP - await coins_today(uid, key, ("game",))
        for amt, note in game_coins(min(n_, 60), ok_, int(body.get("ms") or 0), min(60, int(body.get("combo") or 0))):
            amt = min(amt, room)
            if amt > 0:
                room -= await coin(uid, key, "game", None, amt, note, got)
        if room <= 0 and not got:
            got.append({"amount": 0, "note": f"Bugungi o‘yin tangalari limiti ({GAME_CAP}) to‘ldi — ertaga davom etamiz"})
    elif kind == "mini":
        await coin(uid, key, "mini", f"mini:{t}", 10, "⚡ Mini dars", got)
    elif kind == "dict" and await coins_today(uid, key, ("dict",)) < 15:
        if ok_ >= 70:
            await coin(uid, key, "dict", None, 5 if ok_ >= 90 else 3, f"✍️ Diktant {ok_}%", got)
    elif kind == "shadow" and await coins_today(uid, key, ("shadow",)) < 9:
        await coin(uid, key, "shadow", None, 3, "🗣 Shadowing", got)
    elif kind == "talk":
        await coin(uid, key, "talk", f"talk:{t}", 10, "💬 Inglizcha suhbat", got)
    await coin_after(uid, key, kurs_get(key), None, got)
    return {"ok": True, "coins": await coins_out(uid, key, got)}


async def kurs_check_ai(kind: str, task: str, data, text: str, words: int, part=None, pron=None) -> tuple:
    if kind == "writing":
        crit = '{"TA": 5.5, "CC": 5.5, "LR": 5.5, "GRA": 5.5}'
        extra = (f"This is a WRITING task. Required length: about {words} words; the learner wrote {len(text.split())}. "
                 "TA = Task Achievement (Task 1) or Task Response (Task 2). If it is only a short practice paragraph, judge it as a paragraph and say so in 'next'.")
        prompt = f"TASK:\n{task}\n" + (f"\nCHART DATA (JSON): {json.dumps(data, ensure_ascii=False)}\n" if data else "") + f"\nLEARNER'S ANSWER:\n{text}"
    else:
        crit, extra = speak_crit(pron)
        prompt = f"QUESTIONS (IELTS Speaking{f' Part {part}' if part else ''}):\n{task}\n\nTRANSCRIPT OF THE LEARNER'S ANSWER:\n{text}"
    txt, tok = await claude_call(KURS_CHECK_SYS.format(extra=extra, crit=crit), [{"role": "user", "content": prompt}], 2200, fb_ok)
    fb = fb_norm(txt)
    if not fb:
        raise FamError("SI javobini o‘qib bo‘lmadi — qayta urinib ko‘ring.", 502)
    try:
        band = float(fb.get("band"))
    except (TypeError, ValueError):
        band = None
    return fb, band, tok


@api
async def f_kurs_mock(request, body):
    uid = request["uid"]
    key = request.query.get("c") or str(body.get("c") or "")
    c = kurs_get(key)
    enr = await kurs_enr(uid, key)
    if not enr:
        raise FamError("Avval kursga yoziling.", 403)
    n = int(request.query.get("n") or body.get("n") or 0)
    m = kurs_get_mock(c, n)
    s = kurs_summary(c, await kurs_prog(uid, key), enr)
    if not mock_unlocked(s, n):
        raise FamError(f"{m['title']} {7 * n}-kunda (yakshanba) ochiladi.", 403)
    rows = await mock_rows(uid, key, n)
    nowt = now()

    def left(p):
        r = rows.get(p)
        if not r or not r["started"] or r["finished"]:
            return None
        return max(0, MOCK_LIMIT[p] * 60 - int((nowt - datetime.fromisoformat(r["started"])).total_seconds()))

    def state():
        return {p: {"started": bool(rows.get(p) and rows[p]["started"]), "done": bool(rows.get(p) and rows[p]["finished"]),
                    "left": left(p), "score": rows[p]["score"] if rows.get(p) else None, "total": rows[p]["total"] if rows.get(p) else None,
                    "band": rows[p]["band"] if rows.get(p) else None, "limit": MOCK_LIMIT[p]} for p in MOCK_PARTS}
    if request.method == "GET":
        part = request.query.get("part")
        out = {"n": n, "title": m["title"], "parts": state(), "ai": ai_for(uid), "gem": AI.voice_on() and ai_for(uid)}
        if part in MOCK_PARTS and rows.get(part):
            r = rows[part]
            out["content"] = mock_public(m, part, bool(r["finished"]))
            out["mine"] = json.loads(r["data"] or "{}")
            out["feedback"] = json.loads(r["feedback"]) if r["feedback"] else None
        res = await mock_results(uid, key, c)
        out["result"] = next((x for x in res if x["n"] == n), None)
        return out
    part = body.get("part")
    if part not in MOCK_PARTS:
        raise FamError("Bo‘lim noto‘g‘ri.")
    act = body.get("action")
    r = rows.get(part)
    at = nowt.isoformat(timespec="seconds")
    if act == "start":
        if not r:
            await db.execute("INSERT INTO kurs_mock(user_id, course, n, part, started) VALUES(?, ?, ?, ?, ?) ON CONFLICT(user_id, course, n, part) DO NOTHING",
                             uid, key, n, part, at)
        return {"ok": True}
    if act == "save":            # oraliq javoblar (internet uzilsa yo'qolmasin)
        if r and not r["finished"]:
            await db.execute("UPDATE kurs_mock SET data=? WHERE user_id=? AND course=? AND n=? AND part=?",
                             json.dumps(body.get("data") or {}, ensure_ascii=False)[:20000], uid, key, n, part)
        return {"ok": True}
    if act != "submit":
        raise FamError("Noma’lum amal.")
    if not r:
        raise FamError("Avval bo‘limni boshlang.")
    if r["finished"]:
        raise FamError("Bu bo‘lim topshirilgan.")
    score = total = band = fb = None
    data = {}
    if part in ("L", "R"):
        given = body.get("answers") or []
        given = given if isinstance(given, list) else []
        qs = mock_qs(m, part)
        oks = [1 if ans_ok(q, given[i] if i < len(given) else None) else 0 for i, q in enumerate(qs)]
        score, total = sum(oks), len(qs)
        band = raw_band(score, total, L_BANDS if part == "L" else R_BANDS)
        data = {"ans": [str(x)[:200] for x in given[:60]], "ok": oks}
        secs = m["listening"] if part == "L" else m["reading"]
        i0 = 0
        for j, sct in enumerate(secs):
            k_ = len(sct["qs"])
            await mist_upsert(uid, key, -n, f"{part}{j + 1}", sct["qs"], oks[i0:i0 + k_], given[i0:i0 + k_])
            i0 += k_
    elif part == "W":
        if not ai_for(uid):
            body["ai"] = False
        t1, t2 = str(body.get("t1") or "").strip()[:6000], str(body.get("t2") or "").strip()[:8000]
        data = {"t1": t1, "t2": t2, "w1": len(t1.split()), "w2": len(t2.split())}
        if body.get("ai") and (len(t1.split()) >= 30 or len(t2.split()) >= 30):
            if await kurs_ai_used(uid, "check") + 2 > KURS_AI_DAY + 2:
                raise FamError("Bugungi SI tekshiruvlari tugadi — ertaga «Qayta tekshirish» mumkin.")
            fb, bands = {}, {}
            for k_, txt_ in (("t1", t1), ("t2", t2)):
                if len(txt_.split()) < 30:
                    bands[k_] = 3.0 if txt_ else 0.0
                    continue
                t = m["writing"][k_]
                f_, b_, tok = await kurs_check_ai("writing", t["task"], t.get("data"), txt_, 150 if k_ == "t1" else 250)
                fb[k_], bands[k_] = f_, b_ or 0.0
                await db.execute("INSERT INTO kurs_chat(user_id, course, role, text, at, tokens) VALUES(?, ?, 'check', ?, ?, ?)", uid, key, f"mock{n}:{k_}", at, tok)
            band = ielts_round((bands["t1"] + 2 * bands["t2"]) / 3)       # Task 2 ikki baravar og'ir
            data["bands"] = bands
    else:
        text = str(body.get("text") or "").strip()[:8000]
        data = {"text": text}
        if body.get("ai") and ai_for(uid) and len(text.split()) >= 30:
            sq = m["speaking"]
            task = "Part 1:\n" + "\n".join(sq["p1"]) + "\n\nPart 2:\n" + sq["p2"] + "\n\nPart 3:\n" + "\n".join(sq["p3"])
            fb, band, tok = await kurs_check_ai("speaking", task, None, text, 0, pron=pron_take(uid, body.get("pid")))
            await db.execute("INSERT INTO kurs_chat(user_id, course, role, text, at, tokens) VALUES(?, ?, 'check', ?, ?, ?)", uid, key, f"mock{n}:S", at, tok)
    if band is None and body.get("self_band") is not None:
        try:
            band = max(1.0, min(9.0, ielts_round(float(body["self_band"]))))
            data["self"] = True
        except (TypeError, ValueError):
            pass
    if fb and part in ("W", "S"):
        for f_ in (fb.values() if part == "W" else [fb]):
            await wcard_add(uid, key, f_, f"mock{n}:{part}")
    await db.execute("UPDATE kurs_mock SET data=?, score=?, total=?, band=?, feedback=?, finished=? WHERE user_id=? AND course=? AND n=? AND part=?",
                     json.dumps(data, ensure_ascii=False), score, total, band, json.dumps(fb, ensure_ascii=False) if fb else None, at, uid, key, n, part)
    rows = await mock_rows(uid, key, n)
    alld = all(rows.get(p) and rows[p]["finished"] for p in MOCK_PARTS)
    if alld:   # yakshanba darsidagi «mock» bloki bajarildi
        await db.execute("INSERT INTO kurs_prog(user_id, course, day, block, at) VALUES(?, ?, ?, 'mock', ?) ON CONFLICT(user_id, course, day, block) DO NOTHING",
                         uid, key, 7 * n, at)
    got = []
    await coin_mock(uid, key, n, part, band, alld, got)
    await coin_after(uid, key, c, 7 * n if alld else None, got)
    return {"ok": True, "score": score, "total": total, "band": band, "feedback": fb, "content": mock_public(m, part, True), "mine": data,
            "coins": await coins_out(uid, key, got)}


async def kurs_notify_get(uid) -> dict:
    d = _rjson(await kv_get(f"kursn:{uid}"), None) or {}
    return {"on": bool(d.get("on")), "t": {k: v for k, v in (d.get("t") or {}).items() if k in KURS_NOTIFY_KINDS and re.fullmatch(r"\d\d:\d\d", str(v))},
            "streak": d.get("streak") if re.fullmatch(r"\d\d:\d\d", str(d.get("streak") or "")) else None,
            "mock": d.get("mock") if re.fullmatch(r"\d\d:\d\d", str(d.get("mock") or "")) else None,
            "talk": d.get("talk") if re.fullmatch(r"\d\d:\d\d", str(d.get("talk") or "")) else None}


@api
async def f_kurs_notify(request, body):
    uid = request["uid"]
    if request.method == "GET":
        return {**await kurs_notify_get(uid), "msg": KMSG}
    cur = await kurs_notify_get(uid)
    if "on" in body:
        cur["on"] = bool(body["on"])
    tm = lambda v: v if v and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(v)) else None
    if isinstance(body.get("t"), dict):
        cur["t"] = {k: tm(v) for k, v in body["t"].items() if k in KURS_NOTIFY_KINDS and tm(v)}
    for k in ("streak", "mock", "talk"):
        if k in body:
            cur[k] = tm(body[k])
    await kv_set(f"kursn:{uid}", json.dumps(cur))
    return {"ok": True, **cur}


async def kurs_tick(bot, n: datetime):
    """Kurs eslatmalari: har bo'lim o'z vaqtida (faqat o'sha blok bajarilmagan bo'lsa), ketma-ketlik, yakshanba mock, suhbat kuni."""
    if not _kurs:
        kurs_load()
    hm, iso = n.strftime("%H:%M"), d_iso(n.date())
    win = lambda at: at and at <= hm < _plus(at, 20)
    for uid in [int(k[6:]) for k, v in (await kv_like("kursn:")).items() if k[6:].isdigit() and '"on": true' in (v or "")]:
        cfg = await kurs_notify_get(uid)
        if not cfg["on"]:
            continue
        for key, c in _kurs.items():
            enr = await kurs_enr(uid, key)
            if not enr:
                continue
            prog = await kurs_prog(uid, key)
            s = kurs_summary(c, prog, enr)
            L = c["days"].get(s["cur"])
            for kind, at in cfg["t"].items():
                k = f"kn:{kind}:{uid}:{iso}"
                if not win(at) or k in _sent or not L:
                    continue
                b = next((x for x in L["blocks"] if x["kind"] == kind and x["id"] not in prog.get(s["cur"], {})), None)
                if not b:
                    continue
                await _mark(k)
                ic, nm = KIND_UZ[kind]
                await _notify(bot, uid, KMSG["block"].format(icon=ic, kind=nm, n=s["cur"], title=esc(b["title"]), min=b.get("min") or 0), app_kb())
            if win(cfg["streak"]) and f"kn:streak:{uid}:{iso}" not in _sent:
                dates = await kurs_dates(uid, key)
                if iso not in dates:
                    await _mark(f"kn:streak:{uid}:{iso}")
                    st = kurs_streak(dates)
                    await _notify(bot, uid, KMSG["streak"].format(streak=st) if st >= 2 else KMSG["start"], app_kb())
            if n.weekday() == 6 and win(cfg["mock"]) and f"kn:mock:{uid}:{iso}" not in _sent:
                mn = max(1, (s["cal"]) // 7)
                if mn in c["mocks"] and mock_unlocked(s, mn):
                    rows = await mock_rows(uid, key, mn)
                    if not all(rows.get(p) and rows[p]["finished"] for p in MOCK_PARTS):
                        await _mark(f"kn:mock:{uid}:{iso}")
                        await _notify(bot, uid, KMSG["mock"].format(n=mn), app_kb())
            if n.weekday() in (2, 5) and win(cfg["talk"]) and f"kn:talk:{uid}:{iso}" not in _sent:
                t = talk_topic(c, enr)
                if t:
                    await _mark(f"kn:talk:{uid}:{iso}")
                    await _notify(bot, uid, KMSG["talk"].format(topic=esc(t.get("title_uz") or t["title"])), app_kb())


# ---------------------------- 🪙 Kurs tangalari: aniqlik, tezlik va natija uchun mukofot ----------------------------
STREAK_COINS = {3: 10, 7: 30, 14: 60, 30: 150, 60: 300, 100: 500}
GAME_CAP, SRS_CAP = 60, 20          # kuniga: so'z o'yinlari va takrorlashdan ko'pi bilan
SHOP = {"freeze": {"title": "🧊 Ketma-ketlik muzlatgichi", "price": 150, "note": "Kecha o‘tkazib yuborilgan kunni saqlaydi — ketma-ketlik uzilmaydi"},
        "ask": {"title": "🤖 +5 ta ustozga savol", "price": 60, "note": "Bugun uchun «Ustozga savol» chegarasiga qo‘shiladi"}}


async def coin(uid, key, kind, ref, amount, note, got: list):
    """Tanga beradi (ref takrorlansa — bermaydi). got — shu so'rovdagi mukofotlar ro'yxati."""
    amount = int(amount)
    g = coin_group(kind)
    if g and amount > 0:                              # ⚙️ admin sozlagan ko'paytiruvchi (0 — bu bo'limdan tanga berilmaydi)
        amount = int(round(amount * (await coin_mults()).get(g, 1)))
    if not amount:
        return 0
    if ref and await db.fetchrow("SELECT 1 AS x FROM kurs_coins WHERE user_id=? AND ref=?", uid, ref):
        return 0
    await db.execute("INSERT INTO kurs_coins(user_id, course, at, d, kind, ref, amount, note) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                     uid, key, now().isoformat(timespec="seconds"), d_iso(today()), kind, ref, amount, note)
    got.append({"amount": amount, "note": note})
    return amount


async def coins_today(uid, key, kinds) -> int:
    marks = ",".join("?" * len(kinds))
    r = await db.fetchrow(f"SELECT SUM(amount) AS s FROM kurs_coins WHERE user_id=? AND d=? AND kind IN ({marks}) AND amount>0", uid, d_iso(today()), *kinds)
    return int((r or {}).get("s") or 0)


async def coin_balance(uid, key) -> int:
    r = await db.fetchrow("SELECT SUM(amount) AS s FROM kurs_coins WHERE user_id=?", uid)
    return int((r or {}).get("s") or 0)


async def coins_out(uid, key, got: list) -> dict:
    return {"got": sum(x["amount"] for x in got), "items": got, "balance": await coin_balance(uid, key)}


async def coin_after(uid, key, c, n, got):
    """Har amaldan keyin: kun to'liq bajarildimi, ketma-ketlik bosqichi."""
    if n:
        L = c["days"].get(n)
        if L:
            done = {r["block"] for r in await db.fetch("SELECT block FROM kurs_prog WHERE user_id=? AND course=? AND day=?", uid, key, n)}
            if all(b["id"] in done for b in L["blocks"]):
                await coin(uid, key, "day", f"day:{n}", 15, f"🎉 {n}-kun to‘liq bajarildi", got)
    st = kurs_streak(await kurs_dates(uid, key))
    if st in STREAK_COINS:
        await coin(uid, key, "streak", f"st:{st}:{d_iso(today())}", STREAK_COINS[st], f"🔥 {st} kunlik ketma-ketlik", got)


async def coin_quiz(uid, key, n, b, sc, tot, sec, got):
    if not tot:
        return
    acc = sc / tot
    first = not await db.fetchrow("SELECT 1 AS x FROM kurs_coins WHERE user_id=? AND ref=?", uid, f"q:{n}:{b['id']}")
    if first:
        await coin(uid, key, "quiz", f"q:{n}:{b['id']}", sc * 2, f"✅ {sc} ta to‘g‘ri javob", got)
        if sc == tot:
            await coin(uid, key, "quiz", f"qp1:{n}:{b['id']}", 5, "💯 Xatosiz", got)
        elif acc >= 0.8:
            await coin(uid, key, "quiz", f"qa:{n}:{b['id']}", 3, "🎯 80%+ aniqlik", got)
        lim = int(b.get("min") or 15) * 60
        if sec and acc >= 0.7 and 20 <= sec <= lim * 0.75:
            await coin(uid, key, "quiz", f"qs:{n}:{b['id']}", 3, f"⚡ Tezkor ({sec // 60} daq {sec % 60} s)", got)
    elif sc == tot:
        await coin(uid, key, "quiz", f"qp:{n}:{b['id']}", 2, "💯 Qayta yechib, xatosiz", got)


async def prev_best(uid, key, prefix) -> float:
    rows = await db.fetch("SELECT band, block FROM kurs_prog WHERE user_id=? AND course=? AND band IS NOT NULL", uid, key)
    return max([float(r["band"]) for r in rows if str(r["block"]).startswith(prefix)] or [0.0])


async def coin_band(uid, key, kind, ref, band, label, best, got):
    if band is None:
        return
    await coin(uid, key, kind, ref, round(band * 2), f"🤖 {label}: band {band:.1f}", got)
    if band >= 5.5 and best and band > best:
        await coin(uid, key, "record", f"rec:{label}:{band}", 10, f"🏆 Yangi rekord — {label} {band:.1f}", got)


async def coin_mock(uid, key, n, part, band, rows_done, got):
    if band is not None:
        await coin(uid, key, "mock", f"m:{n}:{part}", round(band * 3), f"📋 Mock {n} · {MP_UZ[part]}: band {band:.1f}", got)
    if rows_done:
        await coin(uid, key, "mock", f"mall:{n}", 30, f"📋 Mock {n} to‘liq topshirildi", got)


MP_UZ = {"L": "Listening", "R": "Reading", "W": "Writing", "S": "Speaking"}


def game_coins(total, ok, ms, combo) -> list:
    out = [(ok, f"🎮 {ok} ta to‘g‘ri")]
    if total >= 8 and ok == total:
        out.append((5, "💯 Xatosiz o‘yin"))
    if total >= 6 and ms and ms < 3500 and ok / total >= 0.8:
        out.append((3, f"⚡ Tezkor: o‘rtacha {ms / 1000:.1f} s"))
    if combo >= 5:
        out.append((combo // 5 * 2, f"🔗 {combo} tasi ketma-ket to‘g‘ri"))
    return out


@api
async def f_kurs_coins(request, body):
    uid = request["uid"]
    key = request.query.get("c") or str(body.get("c") or "")
    enrolled = bool(key) and key in _kurs and bool(await kurs_enr(uid, key))
    if not enrolled:
        key = await coin_any_key(uid)
        enrolled = bool(key)
    rw = _rjson(await kv_get(f"kursr:{uid}"), None) or []
    if request.method == "GET":
        hist = await db.fetch("SELECT at, kind, amount, note FROM kurs_coins WHERE user_id=? ORDER BY id DESC LIMIT 60", uid)
        wk = week_bounds(today())
        r = await db.fetchrow("SELECT SUM(amount) AS s FROM kurs_coins WHERE user_id=? AND d>=? AND d<=? AND amount>0", uid, d_iso(wk[0]), d_iso(wk[1]))
        y = today() - timedelta(days=1)
        dates = await kurs_dates(uid, key) if enrolled else set()
        can_freeze = d_iso(y) not in dates and d_iso(y - timedelta(days=1)) in dates
        return {"balance": await coin_balance(uid, key), "today": await coins_today(uid, key, ("quiz", "day", "streak", "mock", "game", "srs", "mist", "write", "mini", "dict", "talk", "record", "tutor", "shadow", "bquiz", "read")),
                "week": int((r or {}).get("s") or 0), "hist": hist, "shop": SHOP, "can_freeze": can_freeze, "rewards": rw, "rewards_all": [],
                "can_set": adm_on(request, uid), "rw_members": [], "self_rewards": True,
                **(await coin_extra_get(uid)),
                "rules": ["✅ Test: har to‘g‘ri javob — 2 🪙 (birinchi urinishda)", "💯 Xatosiz — +5 · 🎯 80%+ — +3 · ⚡ tez va aniq — +3",
                          "✍️ Writing/Speaking: topshirish +5, SI ballining 2 baravari", "📋 Mock: har bo‘lim ballining 3 baravari, to‘liq mock +30",
                          "🎉 Kun to‘liq bajarilsa +15 · 🔥 ketma-ketlik: 3 kun +10, 7 kun +30, 14 kun +60, 30 kun +150",
                          "🎮 So‘z o‘yinlari: har to‘g‘ri — 1, xatosiz +5, tezkor +3, ketma-ket 5 ta +2 (kuniga ko‘pi bilan 60)",
                          "📕 Tuzatilgan xato — 2 · ⚡ mini dars — 10 · 🔁 takrorlash — 1 (kuniga 20 gacha) · 💬 suhbat — 10",
                          "🧑‍🏫 Ustoz mini mashqi: har to‘g‘ri band — 2, hammasi to‘g‘ri +3 (kuniga 30 gacha)"]}
    got = []
    bal = await coin_balance(uid, key)
    ex = await coin_extra_post(request, uid, body, bal)
    if ex is not None:
        return {**ex, "balance": await coin_balance(uid, key)}
    if body.get("buy") in SHOP:
        if not enrolled:
            raise FamError("Bu xaridlar kurs uchun — avval «Kurs» bo‘limida kursga yoziling.")
        it = SHOP[body["buy"]]
        if bal < it["price"]:
            raise FamError(f"Tanga yetmaydi: kerak {it['price']}, sizda {bal}.")
        if body["buy"] == "freeze":
            y = today() - timedelta(days=1)
            dates = await kurs_dates(uid, key)
            if d_iso(y) in dates or d_iso(y - timedelta(days=1)) not in dates:
                raise FamError("Muzlatgich faqat kecha o‘tkazib yuborilgan va undan oldin ketma-ketlik bo‘lgan kunda ishlaydi.")
            await db.execute("INSERT INTO kurs_log(user_id, course, d, kind, n, ok) VALUES(?, ?, ?, 'freeze', 1, 0) ON CONFLICT(user_id, course, d, kind) DO NOTHING", uid, key, d_iso(y))
        else:
            await klog(uid, key, "askplus", 5, 0)
        await db.execute("INSERT INTO kurs_coins(user_id, course, at, d, kind, ref, amount, note) VALUES(?, ?, ?, ?, 'shop', NULL, ?, ?)",
                         uid, key, now().isoformat(timespec="seconds"), d_iso(today()), -it["price"], it["title"])
        return {"ok": True, "balance": await coin_balance(uid, key)}
    # 🎁 Shaxsiy mukofotlar: har kim o'ziga mukofot va narx qo'yadi, tanga yig'ilsa — o'zi «oladi» (tasdiq kerak emas)
    if body.get("reward_add"):
        x = body["reward_add"]
        t_ = str(x.get("title") or "").strip()[:60]
        try:
            p_ = max(10, min(100000, int(x.get("price") or 0)))
        except (TypeError, ValueError):
            p_ = 0
        if not t_ or not p_:
            raise FamError("Mukofot nomi va narxini yozing (kamida 10 🪙).")
        rw = (rw + [{"title": t_, "price": p_}])[-20:]
        await kv_set(f"kursr:{uid}", json.dumps(rw, ensure_ascii=False))
        return {"ok": True, "rewards": rw}
    if body.get("reward_price"):
        x = body["reward_price"]
        i = int(x.get("i", -1))
        if not 0 <= i < len(rw):
            raise FamError("Mukofot topilmadi.")
        try:
            p_ = max(10, min(100000, int(x.get("price") or 0)))
        except (TypeError, ValueError):
            raise FamError("Narxni yozing (kamida 10 🪙).")
        rw[i] = {"title": rw[i]["title"], "price": p_}
        await kv_set(f"kursr:{uid}", json.dumps(rw, ensure_ascii=False))
        return {"ok": True, "rewards": rw}
    if "reward_del" in body:
        i = int(body["reward_del"])
        if 0 <= i < len(rw):
            rw.pop(i)
            await kv_set(f"kursr:{uid}", json.dumps(rw, ensure_ascii=False))
        return {"ok": True, "rewards": rw}
    if "redeem" in body:
        i = int(body["redeem"])
        if not 0 <= i < len(rw) or not rw[i].get("price"):
            raise FamError("Mukofot topilmadi.")
        if bal < rw[i]["price"]:
            raise FamError(f"Tanga yetmaydi: kerak {rw[i]['price']}, sizda {bal}.")
        await db.execute("INSERT INTO kurs_coins(user_id, course, at, d, kind, ref, amount, note) VALUES(?, ?, ?, ?, 'reward', NULL, ?, ?)",
                         uid, key, now().isoformat(timespec="seconds"), d_iso(today()), -rw[i]["price"], f"🎁 {rw[i]['title']}")
        return {"ok": True, "balance": await coin_balance(uid, key)}
    raise FamError("Noma’lum amal.")


# ---------------------------- 🪙 Tangalar 2: xazina, sovg'a qilish, sovg'a so'rovi, kunlik sandiq, statistika, sozlash ----------------------------
COIN_GROUPS = {"kurs": ("quiz", "day", "streak", "mock", "srs", "mist", "write", "mini", "dict", "talk", "record", "tutor", "shadow", "video", "wcard"),
               "game": ("game", "duelwin"), "lugat": ("lugat",)}
COIN_GROUP_T = {"kurs": "🎓 Kurs darslari", "game": "🎮 O‘yin va duel", "lugat": "📖 Qo‘shimcha darsliklar"}
COIN_MULTS = (0, 0.5, 1, 1.5, 2, 3)
EARN_KINDS = tuple(k for g in COIN_GROUPS.values() for k in g)
GIFT_DAY_CAP = 200                                  # kuniga ko'pi bilan shuncha tanga sovg'a qilish mumkin
CHEST_NEED = 30                                     # sandiq ochilishi uchun bugun topilgan tanga
_cmult = {"v": None, "t": 0}


# @@@ COINS @@@
# 🧠 Kitob testlari — quiz_seed.json (39 kitob × 20 savol) + a'zolar tuzib, admin e'lon qilgan testlar (_bqc, book_quiz_custom)
BQ_FILE = Path(__file__).with_name("quiz_seed.json")


def bq_load() -> list:
    if not _bq and BQ_FILE.exists():
        try:
            _bq.extend(json.loads(BQ_FILE.read_text(encoding="utf-8")))
        except Exception as e:
            log.warning("quiz_seed.json o'qilmadi: %s", e)
    return _bq + _bqc


def bq_key(t) -> str:
    t = str(t or "").lower().replace("’", "").replace("‘", "").replace("'", "").replace("ʻ", "")
    t = re.sub(r"[«»\"“”().,!?:;–—-]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def bq_get(i) -> dict:
    Q = bq_load()
    try:
        return Q[int(i)]
    except (ValueError, IndexError, TypeError):
        raise FamError("Test topilmadi.", 404)


async def coin_any_key(uid) -> str:
    """Tangalar umumiy — yozuv foydalanuvchining kursi bilan (bo'lmasa — umumiy) saqlanadi."""
    r = await db.fetchrow("SELECT course FROM kurs_enroll WHERE user_id=? ORDER BY created_at LIMIT 1", uid)
    return r["course"] if r else ""


def coin_group(kind):
    return next((g for g, ks in COIN_GROUPS.items() if kind in ks), None)


async def coin_mults() -> dict:
    if _cmult["v"] is None or time.monotonic() - _cmult["t"] > 30:
        _cmult["v"] = {g: 1 for g in COIN_GROUPS} | {k: float(v) for k, v in (_rjson(await kv_get("coinmult"), None) or {}).items() if k in COIN_GROUPS}
        _cmult["t"] = time.monotonic()
    return _cmult["v"]


async def coin_add(uid, kind, ref, amount, note, key="coin"):
    await db.execute("INSERT INTO kurs_coins(user_id, course, at, d, kind, ref, amount, note) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                     uid, key, now().isoformat(timespec="seconds"), d_iso(today()), kind, ref, int(amount), note)


async def coin_earned_on(uid, d) -> int:
    marks = ",".join("?" * len(EARN_KINDS))
    r = await db.fetchrow(f"SELECT SUM(amount) AS s FROM kurs_coins WHERE user_id=? AND d=? AND amount>0 AND kind IN ({marks})", uid, d_iso(d), *EARN_KINDS)
    return int((r or {}).get("s") or 0)


async def treas_get(uid) -> dict:
    """🏦 Shaxsiy jamg'arma maqsadi (oila botida — umumiy oila xazinasi edi)."""
    return _rjson(await kv_get(f"ftreas:{uid}"), None) or {"goal": None, "contrib": {}, "done": []}


async def chest_state(uid) -> dict:
    t = today()
    opened = _rjson(await kv_get(f"chest:{uid}:{d_iso(t)}"), None)
    st = 0
    d = t - timedelta(days=1)
    while st < 60 and await kv_get(f"chest:{uid}:{d_iso(d)}"):
        st += 1
        d -= timedelta(days=1)
    earned = await coin_earned_on(uid, t)
    return {"need": CHEST_NEED, "earned": earned, "opened": opened, "streak": st + (1 if opened else 0), "gold_next": (st + 1) % 7 == 0}


async def coin_stats(uid) -> dict:
    """8 hafta × a'zolar (faqat topilgan tangalar) va shu hafta manbalar bo'yicha."""
    a, _ = week_bounds(today())
    start = a - timedelta(weeks=7)
    who = [uid] + friends_of(uid)[:9]
    marks = ",".join("?" * len(EARN_KINDS))
    weeks = [d_iso(start + timedelta(weeks=i)) for i in range(8)]
    series = []
    for m in who:
        vals = [0] * 8
        for r in await db.fetch(f"SELECT d, amount FROM kurs_coins WHERE user_id=? AND d>=? AND amount>0 AND kind IN ({marks})", m, d_iso(start), *EARN_KINDS):
            i = (d_parse(r["d"]) - start).days // 7
            if 0 <= i < 8:
                vals[i] += r["amount"]
        series.append({"id": m, "name": member_name(m), "me": m == uid, "vals": vals})
    src = {g: 0 for g in COIN_GROUPS}
    for r in await db.fetch(f"SELECT kind, amount FROM kurs_coins WHERE user_id=? AND d>=? AND amount>0", uid, d_iso(a)):
        g = coin_group(r["kind"]) or ("other" if r["kind"] not in ("gift_in",) else "gift")
        src[g] = src.get(g, 0) + r["amount"]
    return {"weeks": weeks, "series": series, "src": [{"g": g, "t": COIN_GROUP_T.get(g, {"other": "🧰 Sandiq va bonuslar", "gift": "🎁 Sovg‘a olingan"}.get(g, g)), "v": v} for g, v in src.items() if v]}


async def coin_extra_get(uid) -> dict:
    t = await treas_get(uid)
    reqs = []
    mine = [x for x in reqs if x["uid"] == uid][-10:]
    sent = sum(-r["amount"] for r in await db.fetch("SELECT amount FROM kurs_coins WHERE user_id=? AND d=? AND kind='gift_out'", uid, d_iso(today())))
    return {"treas": {"goal": t.get("goal"), "total": sum(t.get("contrib", {}).values()),
                      "contrib": [{"id": int(k), "name": member_name(int(k)), "v": v} for k, v in sorted(t.get("contrib", {}).items(), key=lambda kv: -kv[1])],
                      "done": (t.get("done") or [])[-5:]},
            "reqs": mine, "reqs_all": [x for x in reqs if x["st"] == "wait"] if can_manage(uid) else [],
            "gift_to": [{"id": m, "name": member_name(m)} for m in friends_of(uid) if can_meet(uid, m)],
            "gift_left": max(0, GIFT_DAY_CAP - sent), "chest": await chest_state(uid), "stats": await coin_stats(uid),
            "mult": await coin_mults() if can_manage(uid) else None, "groups": COIN_GROUP_T, "mult_opts": COIN_MULTS}


async def coin_extra_post(request, uid, body, bal):
    """Yangi amallar. Bajarilsa — javob dict, aks holda None."""
    bot = _BOT["b"]
    if body.get("gift"):
        x = body["gift"]
        to = int(x.get("to") or 0)
        amt = _pint(x.get("amount"), "Tanga", 1, 100000)
        note = str(x.get("note") or "").strip()[:80]
        if not can_meet(uid, to):
            raise FamError("Bu odamga tanga sovg‘a qilib bo‘lmaydi.")
        left = (await coin_extra_get(uid))["gift_left"]
        if amt > left:
            raise FamError(f"Bugun yana {left} 🪙 gacha sovg‘a qilish mumkin.")
        if amt > bal:
            raise FamError(f"Tanga yetmaydi: sizda {bal}.")
        ref = f"gift:{uid}:{to}:{now().isoformat(timespec='microseconds')}"
        await coin_add(uid, "gift_out", ref + ":o", -amt, f"🎁 {member_name(to)}ga sovg‘a" + (f": {note}" if note else ""))
        await coin_add(to, "gift_in", ref + ":i", amt, f"🎁 {member_name(uid)}dan sovg‘a" + (f": {note}" if note else ""))
        if bot and (await notify_cfg()).get("cgift"):
            await _notify(bot, to, f"🪙 <b>{esc(member_name(uid))}</b> sizga <b>{amt} tanga</b> sovg‘a qildi" + (f": «{esc(note)}»" if note else "!"), app_kb())
        return {"ok": True}
    if body.get("treas_add"):
        amt = _pint(body["treas_add"], "Tanga", 1, 100000)
        t = await treas_get(uid)
        if not t.get("goal"):
            raise FamError("Avval jamg‘arma maqsadini belgilang.")
        if amt > bal:
            raise FamError(f"Tanga yetmaydi: sizda {bal}.")
        await coin_add(uid, "treasury", None, -amt, f"🏦 Jamg‘arma: {t['goal']['title']}")
        t["contrib"][str(uid)] = t["contrib"].get(str(uid), 0) + amt
        await kv_set(f"ftreas:{uid}", json.dumps(t, ensure_ascii=False))
        return {"ok": True}
    if body.get("treas_set") or body.get("treas_done") or body.get("treas_cancel"):
        t = await treas_get(uid)
        if body.get("treas_set"):
            x = body["treas_set"]
            title = str(x.get("title") or "").strip()[:60]
            price = _pint(x.get("price"), "Narx", 50, 1000000)
            if not title:
                raise FamError("Maqsad nomini yozing.")
            if t.get("goal") and t.get("contrib"):
                t["goal"] = {"title": title, "price": price, "at": t["goal"].get("at")}          # yig'ilgan tangalar saqlanadi
            else:
                t = {"goal": {"title": title, "price": price, "at": d_iso(today())}, "contrib": {}, "done": t.get("done", [])}
        elif body.get("treas_done"):
            if not t.get("goal"):
                raise FamError("Maqsad yo‘q.")
            tot = sum(t["contrib"].values())
            if tot < t["goal"]["price"]:
                raise FamError(f"Hali {t['goal']['price'] - tot} 🪙 yetmaydi.")
            t["done"] = (t.get("done", []) + [{"title": t["goal"]["title"], "price": t["goal"]["price"], "at": d_iso(today()),
                                               "who": {member_name(int(k)): v for k, v in t["contrib"].items()}}])[-20:]
            t["goal"], t["contrib"] = None, {}
        else:
            for k, v in (t.get("contrib") or {}).items():               # bekor qilinsa — har kimning hissasi qaytadi
                await coin_add(int(k), "treasury", None, v, "🏦 Xazina bekor qilindi — hissa qaytdi")
            t["goal"], t["contrib"] = None, {}
        await kv_set(f"ftreas:{uid}", json.dumps(t, ensure_ascii=False))
        return {"ok": True}
    if body.get("req_give") or body.get("req_reject"):
        if not adm_on(request, uid):
            raise FamError("Bu amal faqat admin uchun.", 403)
        rid = str(body.get("req_give") or body.get("req_reject"))
        reqs = _rjson(await kv_get("rwreq"), None) or []
        r = next((x for x in reqs if x["id"] == rid and x["st"] == "wait"), None)
        if not r:
            raise FamError("So‘rov topilmadi yoki allaqachon ko‘rib chiqilgan.")
        if body.get("req_give"):
            r["st"], r["by"], r["at2"] = "given", uid, d_iso(today())
        else:
            r["st"], r["by"], r["at2"] = "rejected", uid, d_iso(today())
            await coin_add(r["uid"], "reward", None, r["price"], f"↩️ Qaytarildi: {r['title']}")
            if r.get("common"):                                     # rad etilgan umumiy sovg'a yana hammaga ochiladi
                ra = _rjson(await kv_get("kursr:all"), None) or []
                await kv_set("kursr:all", json.dumps((ra + [{"title": r["title"], "price": r["price"]}])[-20:], ensure_ascii=False))
        await kv_set("rwreq", json.dumps(reqs[-100:], ensure_ascii=False))
        return {"ok": True}
    if body.get("chest_open"):
        c = await chest_state(uid)
        if c["opened"]:
            raise FamError("Bugungi sandiq ochilgan — ertaga yana!")
        if c["earned"] < CHEST_NEED:
            raise FamError(f"Sandiq bugun {CHEST_NEED} 🪙 topganda ochiladi — hozir {c['earned']}.")
        import random
        gold = c["gold_next"]
        amt = random.randint(50, 100) if gold else random.choice([5, 5, 8, 8, 10, 10, 12, 15, 15, 20, 25])
        await kv_set(f"chest:{uid}:{d_iso(today())}", json.dumps({"amt": amt, "gold": gold}))
        got = []
        await coin(uid, "coin", "chest", f"chest:{d_iso(today())}", amt, "🏆 Oltin sandiq!" if gold else "🧰 Kunlik sandiq", got)
        return {"ok": True, "amt": amt, "gold": gold}
    if body.get("mult_set") is not None:
        if not adm_on(request, uid):
            raise FamError("Sozlamani faqat admin o‘zgartiradi.", 403)
        x = body["mult_set"]
        cur = await coin_mults()
        for g, v in (x or {}).items():
            if g in COIN_GROUPS and float(v) in COIN_MULTS:
                cur[g] = float(v)
        await kv_set("coinmult", json.dumps(cur))
        _cmult["v"] = None
        return {"ok": True, "mult": await coin_mults()}
    return None


# @@@ ROUTES @@@
# ---------------------------- 📱 Ilova sahifasi, 👤 men, 👥 do'stlar ----------------------------
_PAGE_CACHE: dict = {}


async def page(request):
    """Ilova sahifasi gzip bilan siqib yuboriladi; fayl o'zgarsa kesh yangilanadi, ETag bilan 304."""
    import gzip
    st = WEBAPP.stat()
    key = (st.st_mtime_ns, st.st_size)
    if _PAGE_CACHE.get("key") != key:
        raw = WEBAPP.read_bytes()
        _PAGE_CACHE.update(key=key, raw=raw, gz=gzip.compress(raw, 9), etag=f'"{st.st_mtime_ns:x}-{st.st_size:x}"')
    headers = {"Cache-Control": "no-cache", "ETag": _PAGE_CACHE["etag"], "Vary": "Accept-Encoding"}
    if _PAGE_CACHE["etag"] in request.headers.get("If-None-Match", ""):
        return web.Response(status=304, headers=headers)
    if "gzip" in request.headers.get("Accept-Encoding", "").lower():
        headers["Content-Encoding"] = "gzip"
        return web.Response(body=_PAGE_CACHE["gz"], content_type="text/html", charset="utf-8", headers=headers)
    return web.Response(body=_PAGE_CACHE["raw"], content_type="text/html", charset="utf-8", headers=headers)




SW_JS = """const C = "kurs-v3";
/* ⚡ Sahifa avval serverdan (o'zgarmagan bo'lsa 304 — tez); 2 soniyada javob kelmasa yoki xato bo'lsa — keshdan ochiladi,
   yangisi fonda yuklanadi va ETag o'zgargan bo'lsa ilovaga «yangilandi» xabari boradi */
self.addEventListener("install", e => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil((async () => {
  const eski = (await caches.keys()).filter(k => k !== C);
  await Promise.all(eski.map(k => caches.delete(k))); await self.clients.claim();
  if (eski.length) (await self.clients.matchAll({ type:"window" })).forEach(c => c.postMessage({ t:"upd" }));   // eski kesh bilan ochilgan oyna
})()));
self.addEventListener("fetch", e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== "GET") return;
  const page = u.origin === location.origin && u.pathname === "/app", tgjs = u.hostname === "telegram.org" && u.pathname.endsWith("telegram-web-app.js");
  if (!page && !tgjs) return;
  const key = page ? "/app" : r.url;
  e.respondWith(caches.open(C).then(async cache => {
    const old = await cache.match(key);
    let kech = false;                                                     // sahifa keshdan berib bo'lindi
    const net = fetch(r).then(async res => {
      if (res.ok || res.type === "opaque") {
        await cache.put(key, res.clone());
        if (page && kech && old && res.headers.get("ETag") && old.headers.get("ETag") !== res.headers.get("ETag")) {
          (await self.clients.matchAll({ type:"window" })).forEach(c => c.postMessage({ t:"upd" }));
        }
      }
      return page && old && res.status >= 500 ? old : res;               // bot qayta ishga tushayotganda ham ochiladi
    }).catch(() => old || Response.error());
    if (!old) return net;
    e.waitUntil(net.catch(() => {}));
    if (!page) return old;
    return Promise.race([net, new Promise(ok => setTimeout(() => { kech = true; ok(old.clone()); }, 2000))]);
  }));
});
"""


async def sw_js(request):
    return web.Response(text=SW_JS, content_type="application/javascript", headers={"Cache-Control": "no-cache"})


@api
async def f_me(request, body):
    uid = request["uid"]
    m = _members.get(uid) or {}
    return {"me": {"id": uid, "name": member_name(uid), "emoji": m.get("emoji") or "", "username": m.get("username") or ""},
            "role": "admin" if is_admin(uid) else "member", "spouse": None, "members": [{"id": uid, "name": member_name(uid)}],
            "friends": [{"id": f, "name": member_name(f), "emoji": (_members.get(f) or {}).get("emoji") or ""} for f in friends_of(uid)],
            "invite": invite_link(uid), "relative": False, "managers": [], "today": d_iso(today()), "staff": staff_role(uid), "duel_off": uid in _HID, "ank": ank_need(uid), "aiw": ai_why(uid), "courses": list(_kurs),
            "nav": _rjson(await kv_get(f"nav:{uid}"), None), "kurs": await kurs_mini(uid), "coins": await coin_balance(uid, "")}


# ---------------------------- 📝 Anketa: kirishda hamma bir marta to'ldiradi (admin bundan mustasno); SI — faqat 18 yoshdan ----------------------------
AI_MIN_AGE = int(os.getenv("AI_MIN_AGE") or 18)          # Groq va OpenRouter shartlari; 0 — cheklovsiz
ANK_REGION = ("Toshkent shahri", "Toshkent viloyati", "Andijon", "Buxoro", "Farg‘ona", "Jizzax", "Xorazm", "Namangan", "Navoiy", "Qashqadaryo",
              "Qoraqalpog‘iston", "Samarqand", "Sirdaryo", "Surxondaryo", "Chet el")
ANK_SRC = {"friend": "Do‘st yoki tanish", "school": "Maktab yoki ustoz", "tg": "Telegram kanal/guruh", "insta": "Instagram", "youtube": "YouTube", "google": "Internet qidiruvi", "other": "Boshqa"}
ANK_WHO = {"pupil": "Maktab o‘quvchisi", "student": "Talaba", "work": "Ishlayman", "teacher": "O‘qituvchi", "home": "Uy bekasi", "other": "Boshqa"}
ANK_GOAL = {"ielts": "IELTS / CEFR", "school": "Maktab yoki imtihon", "work": "Ish", "travel": "Sayohat", "study": "Chet elda o‘qish", "fun": "Qiziqish"}
ANK_LEVEL = {"0": "Noldan", "a": "Boshlang‘ich", "b": "O‘rta", "c": "Yuqori", "": "Bilmayman"}


def ank_need(uid) -> bool:
    return uid not in _ANK and not is_admin(uid)


def ank_age(a) -> int:
    """Hozirgi yosh: aytilgan yosh + o'shandan beri o'tgan to'liq yillar."""
    try:
        d0, t = d_parse(str(a["at"])[:10]), today()
        return int(a["age"]) + max(0, t.year - d0.year - ((t.month, t.day) < (d0.month, d0.day)))
    except (KeyError, TypeError, ValueError):
        return int(a.get("age") or 0)


def ai_why(uid):
    """SI nega yopiq: anketa — to'ldirilmagan, age — yosh, off — admin yopgan; None — ochiq."""
    if is_admin(uid):
        return None
    if uid in _AIOFF:
        return "off"
    if not AI_MIN_AGE:
        return None
    a = _ANK.get(uid)
    return "anketa" if not a else "age" if ank_age(a) < AI_MIN_AGE else None


def ai_for(uid) -> bool:
    return AI.on() and not ai_why(uid)


def ai_guard(uid):
    w = ai_why(uid) if AI.on() else None
    if w:
        raise FamError({"anketa": "SI’dan foydalanish uchun avval anketani to‘ldiring — ilovani yopib, qayta oching.",
                        "age": f"SI xizmatlari shartiga ko‘ra {AI_MIN_AGE} yoshdan ochiladi. Darslar, duel va boshqa bo‘limlar ochiq.",
                        "off": "SI siz uchun yopilgan."}[w], 403)


def ank_out(uid) -> dict:
    a = _ANK.get(uid)
    return {"age": ank_age(a), "region": a["region"], "place": a["place"] or "", "src": a["src"], "src_x": a["src_x"] or "", "who": a["who"], "goal": a["goal"],
            "level": a["level"] or "", "at": a["at"]} if a else None


def ank_opts() -> dict:
    return {"region": list(ANK_REGION), "src": ANK_SRC, "who": ANK_WHO, "goal": ANK_GOAL, "level": ANK_LEVEL, "ai_min": AI_MIN_AGE}


@api
async def f_anketa(request, body):
    """📝 POST {get} — o'zining anketasi; POST {age, region, ...} — saqlash (yosh bir marta yoziladi); POST {reset: id} — admin qayta so'raydi.
    GET — admin/menejer (Admin rejimida): statistika va ro'yxat. Boshqa a'zolarga hech qachon berilmaydi."""
    uid = request["uid"]
    if request.method == "GET":
        if not staff_on(request, uid):
            raise FamError("Bu bo‘lim faqat Admin rejimida.", 403)
        mem = [m for m in _members.values() if not m.get("blocked")]
        items = [{"id": m["user_id"], "name": member_name(m["user_id"]), **ank_out(m["user_id"])} for m in mem if m["user_id"] in _ANK]
        items.sort(key=lambda x: x["at"], reverse=True)
        ages = [x["age"] for x in items]
        cnt = {}
        for k in ("region", "src", "who", "goal", "level"):
            c = {}
            for x in items:
                c[x[k]] = c.get(x[k], 0) + 1
            cnt[k] = sorted(c.items(), key=lambda z: -z[1])
        cnt["ages"] = [(t, n) for t, n in (("13 gacha", sum(a < 13 for a in ages)), ("13–17", sum(13 <= a < 18 for a in ages)), ("18–24", sum(18 <= a < 25 for a in ages)),
                                           ("25–34", sum(25 <= a < 35 for a in ages)), ("35+", sum(a >= 35 for a in ages))) if n]
        return {"items": items, "total": len(mem), "wait": [{"id": m["user_id"], "name": member_name(m["user_id"])} for m in mem if ank_need(m["user_id"])],
                "avg": round(sum(ages) / len(ages), 1) if ages else None, "cnt": cnt, "opts": ank_opts()}
    if body.get("reset"):
        if not (staff_on(request, uid) and is_admin(uid)):
            raise FamError("Anketani faqat admin qayta so‘raydi.", 403)
        t = int(body["reset"])
        if t not in _ANK:
            raise FamError("Bu a’zo anketa to‘ldirmagan.", 404)
        await db.execute("DELETE FROM anketa WHERE user_id=?", t)
        _ANK.pop(t, None)
        return {"ok": True}
    if body.get("get"):
        return {"need": ank_need(uid), "mine": ank_out(uid), "opts": ank_opts()}
    old = _ANK.get(uid)
    if old:
        age, at = int(old["age"]), old["at"]            # yosh o'zgartirilmaydi (SI yosh sharti aylanib o'tilmasin) — admin qayta so'rashi mumkin
    else:
        try:
            age = int(str(body.get("age") or "").strip())
        except ValueError:
            raise FamError("Yoshingizni raqam bilan yozing.")
        if not 5 <= age <= 99:
            raise FamError("Yoshingizni to‘g‘ri yozing (5–99).")
        at = now().isoformat(timespec="seconds")

    def txt(k, n):
        return re.sub(r"\s+", " ", str(body.get(k) or "")).strip()[:n]
    v = {k: str(body.get(k) or "") for k in ("region", "src", "who", "goal", "level")}
    for k, opts, t in (("region", ANK_REGION, "Qayerdanligingizni"), ("src", ANK_SRC, "Bot haqida qayerdan eshitganingizni"), ("who", ANK_WHO, "Kimligingizni"), ("goal", ANK_GOAL, "Maqsadingizni")):
        if v[k] not in opts:
            raise FamError(f"{t} tanlang.")
    if v["level"] not in ANK_LEVEL:
        v["level"] = ""
    row = {"user_id": uid, "age": age, "region": v["region"], "place": txt("place", 60), "src": v["src"], "src_x": txt("src_x", 80) if v["src"] == "other" else "",
           "who": v["who"], "goal": v["goal"], "level": v["level"], "at": at}
    await db.execute("INSERT INTO anketa(user_id, age, region, place, src, src_x, who, goal, level, at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT(user_id) DO UPDATE SET region=excluded.region, place=excluded.place, src=excluded.src, src_x=excluded.src_x, who=excluded.who, "
                     "goal=excluded.goal, level=excluded.level", *row.values())
    _ANK[uid] = row
    if not old:
        asyncio.get_running_loop().create_task(staff_anketa(uid))
    return {"ok": True, "aiw": ai_why(uid)}


async def staff_anketa(uid):
    """📝 Yangi a'zoning anketasi admin va menejerlarga boradi (eski a'zolarniki — faqat Panelda, xabar ko'payib ketmasin)."""
    bot, a, m = _BOT["b"], _ANK.get(uid), _members.get(uid) or {}
    if not bot or os.getenv("NO_TELEGRAM") or not a or (m.get("created_at") or "")[:10] < d_iso(today() - timedelta(days=2)):
        return
    t = (f"📝 <b>Anketa:</b> {esc(member_name(uid))}\n{ank_age(a)} yosh · {esc(a['region'])}{', ' + esc(a['place']) if a['place'] else ''}\n"
         f"{esc(ANK_WHO.get(a['who'], ''))} · maqsad: {esc(ANK_GOAL.get(a['goal'], ''))}\nEshitgan: {esc(ANK_SRC.get(a['src'], ''))}{' — ' + esc(a['src_x']) if a['src_x'] else ''}")
    for x in list(dict.fromkeys(list(ADMIN_IDS) + sorted(_MGR))):
        if x != uid and x not in _MUTE:
            await _notify(bot, x, t, staff_kb())
            await asyncio.sleep(0.05)


@api
async def f_settings(request, body):
    """⚙️ Ism va belgi (reyting, duel va do'stlarga ko'rinadi)."""
    uid = request["uid"]
    name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:40]
    emoji = str(body.get("emoji") or "")[:8]
    if not name:
        raise FamError("Ismingizni yozing.")
    m = _members[uid]
    m["name"], m["emoji"] = name, emoji
    await db.execute("UPDATE members SET name=?, emoji=? WHERE user_id=?", name, emoji, uid)
    return {"ok": True}


@api
async def f_admin(request, body):
    """⭐ Umumiy statistika (admin va menejerlar, Admin rejimida)."""
    uid = request["uid"]
    if not staff_on(request, uid):
        raise FamError("Bu bo‘lim faqat Admin rejimida.", 403)
    t = d_iso(today())
    wk = d_iso(today() - timedelta(days=6))
    enr = await db.fetchrow("SELECT COUNT(*) AS n FROM kurs_enroll")
    pr = await db.fetchrow("SELECT COUNT(DISTINCT user_id) AS n FROM kurs_prog WHERE at>=?", t)
    duels = await db.fetchrow("SELECT COUNT(*) AS n FROM kurs_duel_match WHERE state='done'")
    pc = _pclock()
    newest = sorted(_members.values(), key=lambda m: m.get("created_at") or "", reverse=True)[:10]
    return {"users": len(_members), "today": sum(1 for m in _members.values() if (m.get("created_at") or "")[:10] == t),
            "week": sum(1 for m in _members.values() if (m.get("created_at") or "")[:10] >= wk),
            "enrolled": int((enr or {}).get("n") or 0), "lesson_today": int((pr or {}).get("n") or 0),
            "online": sum(1 for x in _seen.values() if pc - x <= PRES_ON), "active24": sum(1 for x in _seen.values() if pc - x < 86400),
            "friend_pairs": sum(len(v) for v in _friends.values()) // 2, "duels": int((duels or {}).get("n") or 0),
            "admins": [{"id": a, "name": member_name(a)} for a in ADMIN_IDS],
            "managers": [{"id": a, "name": member_name(a)} for a in sorted(_MGR)],
            "newest": [{"name": m.get("name") or "", "username": m.get("username") or "", "at": m.get("created_at") or "",
                        "ref": member_name(m["ref"]) if m.get("ref") else ""} for m in newest]}


_BCAST = {"run": False}


async def staff_broadcast(bot, sender, text):
    """📣 E'lon — hamma a'zolarga (botdan bloklanganlardan tashqari); ~20 ta xabar/soniya; oxirida yuboruvchiga hisobot."""
    ok = bad = 0
    try:
        body = f"📣 <b>E’lon</b>\n\n{esc(text)}"
        for u in list(_members):
            if (_members.get(u) or {}).get("blocked"):
                continue
            try:
                await bot.send_message(u, body, reply_markup=app_kb())
                ok += 1
            except Exception:
                bad += 1
            await asyncio.sleep(0.05)
    finally:
        _BCAST["run"] = False
    await _notify(bot, sender, f"📣 E’lon yuborildi: <b>{ok}</b> ta" + (f" · yetib bormadi: {bad}" if bad else ""))


@api
async def f_manage(request, body):
    """🛠 Boshqaruv (admin + menejer). GET — a'zolar ro'yxati (faollik, kurs, taklif) va sozlamalar.
    POST {ban: id} / {unban: id} — botdan bloklash; {msg: {to, text}} — shaxsiy xabar; {broadcast: text} — hammaga e'lon;
    {notify: bool} — yangi a'zo xabari; faqat admin: {mgr_add: id} / {mgr_del: id}."""
    uid = request["uid"]
    if not staff_on(request, uid):
        raise FamError("Bu bo‘lim faqat Admin rejimida.", 403)
    bot = _BOT["b"]
    if request.method == "POST":
        def target(k):
            t = int(body.get(k) or 0)
            if t not in _members:
                raise FamError("Bunday a’zo yo‘q.", 404)
            return t
        if body.get("ban") or body.get("unban"):
            t = target("ban" if body.get("ban") else "unban")
            if is_admin(t) or (t in _MGR and not is_admin(uid)) or t == uid:
                raise FamError("Bu odamni bloklab bo‘lmaydi.", 403)
            on = 1 if body.get("ban") else None
            _members[t]["blocked"] = on
            await db.execute("UPDATE members SET blocked=? WHERE user_id=?", on, t)
            if on and t in _MGR:
                _MGR.discard(t)
                await kv_set("managers", json.dumps(sorted(_MGR)))
        if body.get("kick"):
            t = target("kick")
            if is_staff(t) or t == uid:
                raise FamError("Admin yoki menejerni chiqarib bo‘lmaydi.", 403)
            if not await staff_kick(bot, uid, t, str(body.get("reason") or "").strip()[:200]):
                raise FamError("Bu a’zo allaqachon chiqarilgan yoki bloklangan.")
            return {"ok": True, "kicked": 1}
        if body.get("hide") or body.get("show"):
            t = target("hide" if body.get("hide") else "show")
            if is_staff(t):
                raise FamError("Admin yoki menejerni yashirib bo‘lmaydi.", 403)
            (_HID.add if body.get("hide") else _HID.discard)(t)
            await kv_set("hidden", json.dumps(sorted(_HID)))
            if body.get("hide"):               # ochiq taklif va duellar bekor; haftalik raqib sifatida ham olib tashlanadi
                await db.execute("UPDATE kurs_duel_match SET state='cancel' WHERE (a=? OR b=?) AND state IN ('invite', 'live', 'async')", t, t)
                for k, v in (await kv_like("kdvs:")).items():
                    if v == str(t):
                        await kv_set(k, "")
            return {"ok": True}
        if body.get("kick_inactive"):
            days = _pint(body.get("kick_inactive"), "Kun", 7, 3650)
            act = await activity_map()
            n = 0
            for u, a in act.items():
                if a["days"] >= days and not is_staff(u) and not (_members.get(u) or {}).get("blocked"):
                    if await staff_kick(bot, uid, u, f"{days}+ kun faol bo‘lmaganingiz uchun"):
                        n += 1
                        await asyncio.sleep(0.05)
            return {"ok": True, "kicked": n}
        if body.get("mgr_add") or body.get("mgr_del"):
            if not is_admin(uid):
                raise FamError("Menejerni faqat admin tayinlaydi.", 403)
            t = target("mgr_add" if body.get("mgr_add") else "mgr_del")
            if body.get("mgr_add"):
                if _members[t].get("blocked"):
                    raise FamError("Bloklangan odamni menejer qilib bo‘lmaydi.")
                if t in _HID:
                    raise FamError("Yashirilgan a’zoni menejer qilib bo‘lmaydi — avval ko‘rsating.")
                _MGR.add(t)
                if bot:
                    await _notify(bot, t, "🛠 Siz <b>English kurs</b> botida <b>menejer</b> etib tayinlandingiz.\n"
                                          "Yangi a’zolar haqida xabar olasiz; boshqaruv — ilovadagi «🛠 Boshqaruv» bo‘limida yoki /menejer.", staff_kb())
            else:
                _MGR.discard(t)
            await kv_set("managers", json.dumps(sorted(_MGR)))
        if "notify" in body:
            (_MUTE.discard if body.get("notify") else _MUTE.add)(uid)
            await kv_set("mgr_mute", json.dumps(sorted(_MUTE)))
        if "backup" in body:
            (_BKM.discard if body.get("backup") else _BKM.add)(uid)
            await kv_set("bk_mute", json.dumps(sorted(_BKM)))
        if body.get("backup_now"):
            if not bot or os.getenv("NO_TELEGRAM"):
                raise FamError("Bot ulanmagan.")
            r = await backup_send(bot, [uid], ["qo‘lda"])
            return {"ok": True, "sent": r}
        if body.get("ai_off") or body.get("ai_on"):
            if not is_admin(uid):
                raise FamError("SI’ni faqat admin ochib-yopadi.", 403)
            t = target("ai_off" if body.get("ai_off") else "ai_on")
            (_AIOFF.add if body.get("ai_off") else _AIOFF.discard)(t)
            await kv_set("ai_off", json.dumps(sorted(_AIOFF)))
            return {"ok": True}
        if body.get("ai_key"):                      # 🔑 {ai_key: xizmat, vals: {NOM: kalit}} — sinab, ishlasa saqlanadi; {ai_key, del: true} — ilovadagini o'chirish
            if not is_admin(uid) or request["mode"] != "admin":
                raise FamError("SI kalitlarini faqat admin (Admin rejimida) ulaydi.", 403)
            pid = str(body["ai_key"])
            if pid not in AI.CONNECT:
                raise FamError("Bunday xizmat yo‘q.")
            ks = AI.CONNECT[pid][1]
            vals = {k: "" for k in ks} if body.get("del") else {k: re.sub(r"\s+", "", str((body.get("vals") or {}).get(k) or ""))[:400] for k in ks}
            if not body.get("del") and not all(vals.values()):
                raise FamError("Hamma maydonni to‘ldiring.")
            try:
                r = await AI.try_keys(pid, vals, ai_keys_save)
            except OSError:
                raise FamError("Kalitni serverga yozib bo‘lmadi.", 500)
            if not r["ok"]:
                raise FamError(f"Kalit ishlamadi: {r.get('err') or 'xato'}. Eskisi o‘zgarmadi.")
            db.ver += 1                               # ilovadagi «SI yoqilgan» belgilari va Panel keshi yangilansin
            log.info("🔑 SI kaliti %s: %s (admin %s)", "o‘chirildi" if body.get("del") else "ulandi", pid, uid)
            return {"ok": True, "test": r, "ai": ai_info()}
        if body.get("ai_test"):
            if not is_admin(uid):
                raise FamError("SI xizmatlarini faqat admin tekshiradi.", 403)
            if time.time() - _AIU.get("t", 0) < 20:
                raise FamError("Hozirgina tekshirildi — 20 soniyadan keyin qayta urinib ko‘ring.")
            _AIU["t"] = time.time()
            r = await ai_run(AI.test())
            return {"ok": True, "test": r, "ai": ai_info()}
        if body.get("chan_now") or body.get("chan_off"):
            if not is_admin(uid):
                raise FamError("Zaxira kanalini faqat admin boshqaradi.", 403)
            if body.get("chan_off"):
                await kv_del("bk_chan")
                _BKC.update(fails=0, next=0.0, err="")
                return {"ok": True}
            if not bot or os.getenv("NO_TELEGRAM"):
                raise FamError("Bot ulanmagan.")
            if not await bkc_update(bot, "qo‘lda"):
                raise FamError("Yangilab bo‘lmadi: " + (_BKC["err"] or "kanal ulanmagan"))
            return {"ok": True}
        if body.get("msg"):
            x = body["msg"] if isinstance(body["msg"], dict) else {}
            t = int(x.get("to") or 0)
            if t not in _members:
                raise FamError("Bunday a’zo yo‘q.", 404)
            text = str(x.get("text") or "").strip()[:2000]
            if not text:
                raise FamError("Xabar matnini yozing.")
            if not bot:
                raise FamError("Bot ulanmagan.")
            try:
                await bot.send_message(t, f"✉️ <b>{esc(member_name(uid))}</b> (kurs {'admini' if is_admin(uid) else 'menejeri'}):\n\n{esc(text)}",
                                       reply_markup=app_kb())
            except Exception:
                raise FamError("Xabar yetib bormadi — u botni to‘xtatgan bo‘lishi mumkin.")
            return {"ok": True, "sent": 1}
        if body.get("broadcast") is not None:
            text = str(body.get("broadcast") or "").strip()[:2000]
            if not text:
                raise FamError("E’lon matnini yozing.")
            if _BCAST["run"]:
                raise FamError("Oldingi e’lon hali yuborilmoqda.")
            if not bot:
                raise FamError("Bot ulanmagan.")
            _BCAST["run"] = True
            asyncio.get_running_loop().create_task(staff_broadcast(bot, uid, text))
            return {"ok": True, "queued": sum(1 for m in _members.values() if not m.get("blocked"))}
    enr = {r["user_id"] for r in await db.fetch("SELECT DISTINCT user_id FROM kurs_enroll")}
    prog = {r["user_id"]: r for r in await db.fetch("SELECT user_id, MAX(day) AS day, MAX(at) AS at FROM kurs_prog GROUP BY user_id")}
    items = []
    act = await activity_map()
    xps = await xp_map()
    for m in sorted(_members.values(), key=lambda m: m.get("created_at") or "", reverse=True):
        u = m["user_id"]
        p = prog.get(u) or {}
        items.append({"id": u, "name": member_name(u), "username": m.get("username") or "", "joined": m.get("created_at") or "",
                      "ref": member_name(m["ref"]) if m.get("ref") else "", "banned": bool(m.get("blocked")), "kicked": m.get("blocked") == 2, "hidden": u in _HID, "role": staff_role(u),
                      "ank": ank_out(u), "aioff": u in _AIOFF, "act": act.get(u), "lvl": lvl_of(xps.get(u, 0))["n"],
                      "enrolled": u in enr, "day": p.get("day"), "lesson_at": (p.get("at") or "")[:10], **pres_one(u)})
    if is_admin(uid):
        await ai_day()
    return {"ai": ai_info() if is_admin(uid) else None, "ank": {"n": sum(1 for x in items if x["ank"] and not x["banned"]), "of": sum(1 for x in items if not x["banned"])}, "ankOpts": ank_opts(), "items": items, "me": staff_role(uid), "notify": uid not in _MUTE, "busy": _BCAST["run"], "backup": uid not in _BKM,
            "backup_at": BK_AT, "backup_last": await kv_get("bk_last") or "", "chan": await bkc_info() if is_admin(uid) else None}


@api
async def f_friends(request, body):
    """👥 A'zolar: GET — hamma (bloklanganlarsiz) va taklif havolasi; POST {block: id} / {unblock: id}; {del: id} — do'stlikdan chiqarish;
    {vs: id} — haftalik raqib."""
    uid = request["uid"]
    if request.method == "POST":
        if body.get("del"):
            await friend_del(uid, int(body["del"]))
        if body.get("block"):
            b = int(body["block"])
            if b == uid or b not in _members:
                raise FamError("Bunday a’zo yo‘q.")
            await block_set(uid, b, True)
        if body.get("unblock"):
            await block_set(uid, int(body["unblock"]), False)
        if "vs" in body:
            v = int(body.get("vs") or 0)
            if v and not can_meet(uid, v):
                raise FamError("Bu odamni raqib qilib bo‘lmaydi.")
            await kv_set(f"kdvs:{uid}", str(v or ""))
    fr = _friends.get(uid, set())
    mine = sorted((_blocks.get(uid, set()) & set(_members)) - _HID, key=lambda x: member_name(x).lower())
    ids = friends_of(uid)
    xps, R, rd = await xp_map(), (await elo_table())[0], await reading_now(ids)
    return {"items": [{"id": f, "name": member_name(f), "emoji": (_members.get(f) or {}).get("emoji") or "", "friend": f in fr, **pres_one(f),
                       "lvl": lvl_of(xps.get(f, 0))["n"], "elo": round(R.get(f, ELO0)), "book": (rd.get(f) or [None])[0], "meet": can_meet(uid, f)} for f in ids],
            "me_lvl": lvl_of(xps.get(uid, 0)), "me_elo": round(R.get(uid, ELO0)),
            "blocked": [{"id": b, "name": member_name(b)} for b in mine], "invite": invite_link(uid),
            "vs": _pint(await kv_get(f"kdvs:{uid}"), "raqib", 0, 10**15)}


async def f_batch(request):
    """⚡ Bir nechta GET so'rov — bitta tarmoq aylanishida. Ilova ochilganda 10–12 ta so'rov o'rniga bitta.
    Har biri odatdagi handler orqali (avtorizatsiya, kesh, xatolar) bajariladi; javoblar tartib bilan qaytadi."""
    try:                                         # yo'llar URL'da (?p=[...]) — so'rov tanasi o'qilmaydi, shunda request.clone() ishlaydi
        paths = [str(x) for x in json.loads(request.query.get("p") or "[]")][:20]
    except Exception:
        raise web.HTTPBadRequest()

    async def one(path):
        if not path.startswith("/fapi/") or path.startswith("/fapi/batch"):
            return {"s": 400, "b": "{\"error\": \"bad path\"}"}
        try:
            sub = request.clone(method="GET", rel_url=path)
            m = await request.app.router.resolve(sub)
            if m.http_exception is not None:
                return {"s": m.http_exception.status, "b": "{}"}
            sub._match_info = m
            r = await m.handler(sub)
            return {"s": r.status, "b": r.text if isinstance(r, web.Response) and r.text is not None else "{}"}
        except web.HTTPException as e:
            return {"s": e.status, "b": "{}"}
        except Exception:
            log.exception("batch: %s", path)
            return {"s": 500, "b": "{\"error\": \"Server xatosi\"}"}
    out = await asyncio.gather(*(one(x) for x in paths))
    return web.json_response({"r": out}, headers={"Cache-Control": "no-store"})


def add_routes(app: web.Application, bot):
    app["fam_bot"] = bot
    _BOT["b"] = bot
    app.middlewares.append(fam_gzip_mw)
    app.on_cleanup.append(lambda _a: app_time_flush(True))
    _AUD["bot"] = bot

    async def _aud_start(_a):
        asyncio.get_running_loop().create_task(aud_restore(bot))
    app.on_startup.append(_aud_start)

    async def root(_r):
        raise web.HTTPFound("/app")
    app.router.add_get("/", root)
    import oila_sync
    oila_sync.setup(app, sys.modules[__name__])          # 🔗 oila botidagi natijalar shu yerga ko‘chadi
    app.router.add_get("/health", lambda _r: web.Response(text="ok"))
    app.router.add_get("/app", page)
    app.router.add_get("/app-sw.js", sw_js)
    app.router.add_get("/app/tinglash", page_tinglash)
    app.router.add_get("/app/en.json", page_en)
    app.router.add_get("/app/audio/{course}/{name}", page_audio)
    app.router.add_get("/app/ru/{b}/{name}", page_ru_img)
    app.router.add_get("/app/vid/{name}", page_vid)
    app.router.add_get("/app/story/{name}", page_story)
    robot_ai.ulash(app)
    app.router.add_post("/fapi/story", f_story)
    app.router.add_post("/fapi/kurs/ask_stream", f_kurs_ask_stream)
    app.router.add_post("/fapi/robot", f_robot)
    app.router.add_post("/fapi/presence", f_presence)
    app.router.add_post("/fapi/clientlog", f_clientlog)
    app.router.add_get("/fapi/batch", f_batch)
    app.router.add_post("/fapi/batch", f_batch)
    app.router.add_get("/fapi/kurs/place", f_kurs_place)
    app.router.add_post("/fapi/kurs/place", f_kurs_place)
    for path, fn in (("spirit", f_spirit), ("library", f_library), ("bookbuy", f_bookbuy), ("book/notes", f_book_notes), ("book/check", f_book_check),
                     ("library/check", f_library_check), ("suggest", f_suggest), ("bquiz", f_bquiz), ("bookstats", f_bookstats), ("bookpage", f_bookpage),
                     ("bquiz/custom", f_bquiz_custom), ("bduel", f_bduel), ("readfeed", f_readfeed), ("profile", f_profile), ("feedback", f_feedback)):
        app.router.add_get(f"/fapi/{path}", fn)
    for path, fn in (("book", f_book), ("library", f_library_save), ("bookbuy", f_bookbuy_save), ("book/notes", f_book_notes_save), ("bquiz", f_bquiz),
                     ("bookstats", f_bookstats), ("booksession", f_booksession), ("bduel", f_bduel), ("bquiz/gen", f_bquiz_gen), ("bquiz/custom", f_bquiz_custom), ("feedback", f_feedback)):
        app.router.add_post(f"/fapi/{path}", fn)
    for path, fn in (("me", f_me), ("anketa", f_anketa), ("admin", f_admin), ("manage", f_manage), ("friends", f_friends), ("presence", f_presence), ("apptime", f_apptime),
                     ("kurs", f_kurs), ("kurs/day", f_kurs_day), ("kurs/srs", f_kurs_srs), ("kurs/ask", f_kurs_ask), ("kurs/report", f_kurs_report),
                     ("kurs/mist", f_kurs_mist), ("kurs/words", f_kurs_words), ("kurs/mock", f_kurs_mock), ("kurs/notify", f_kurs_notify),
                     ("kurs/coins", f_kurs_coins), ("kurs/duel", f_kurs_duel), ("hduel", f_hduel), ("duel/inbox", f_duel_inbox),
                     ("kurs/wcards", f_kurs_wcards), ("kurs/video", f_kurs_video), ("lugat", f_lugat), ("lugat/srs", f_lugat_srs), ("lduel", f_lduel)):
        app.router.add_get(f"/fapi/{path}", fn)
    for path, fn in (("anketa", f_anketa), ("friends", f_friends), ("manage", f_manage), ("apptime", f_apptime), ("settings", f_settings),
                     ("kurs", f_kurs_save), ("kurs/answer", f_kurs_answer), ("kurs/srs", f_kurs_srs), ("kurs/ask", f_kurs_ask),
                     ("kurs/mist", f_kurs_mist), ("kurs/log", f_kurs_log), ("kurs/mock", f_kurs_mock), ("kurs/notify", f_kurs_notify),
                     ("kurs/coins", f_kurs_coins), ("kurs/duel", f_kurs_duel), ("hduel", f_hduel), ("duel/inbox", f_duel_inbox),
                     ("kurs/wcards", f_kurs_wcards), ("kurs/speak", f_kurs_speak), ("kurs/video", f_kurs_video), ("lugat/done", f_lugat_done),
                     ("lugat/srs", f_lugat_srs), ("lduel", f_lduel)):
        app.router.add_post(f"/fapi/{path}", fn)


# @@@ DUEL_LUGAT @@@
# ---------------------------- ⚔️ So'z dueli: jonli (ball / kim birinchi) va chaqiruv (navbatma-navbat) ----------------------------
DUEL_N, DUEL_QT, DUEL_GAP, DUEL_START, DUEL_INV, DUEL_ASYNC_T = 10, 10.0, 2.5, 10.0, 600, 60.0      # DUEL_START — 10 s: shu orada telefon audioni tayyorlaydi
DUEL_MODES = {"ball": "Jonli duel", "first": "Kim birinchi", "async": "Chaqiruv"}
_duel_locks: dict = {}


def duel_clock() -> float:
    """Jonli duel soati (testda almashtiriladi)."""
    return time.time()


def _dqt(d) -> float:
    """Bitta savol vaqti (jonli) — duelning o'z sozlamasidan (qiyinlik), bo'lmasa standart."""
    return float(((d or {}).get("cfg") or {}).get("qt") or DUEL_QT)


def duel_qtime(q, lv="mid") -> float:
    """⏱ Bitta savol vaqti. Qiyin rejimda: so'z ma'nosi — 10 s, eshitib top — 12 s, grammatika / gapni to'ldirish / hikoya va kitob
    savollari — uzunligiga qarab 12–30 s (savol + variantlarning yarmi ~30 belgigacha 12 s, har ~10 belgiga +1 s).
    O'rta — +25%, oson — +50%. Ikkala o'yinchi uchun bir xil."""
    k, w, o = q.get("kind"), str(q.get("w") or ""), sum(len(str(x)) for x in q.get("opts") or [])
    if k == "listen":
        t = 12.0
    elif k in ("gram", "fill", "book") or len(w) > 40:          # gap / savol matni — uzunligiga qarab
        t = min(30.0, 12 + max(0.0, len(w) + o * 0.5 - 30) * 0.106)
    else:                                                       # so'z ma'nosi (va boshqa qisqa so'z savollari)
        t = 10.0
    t *= {"hard": 1.0, "mid": 1.25, "easy": 1.5}.get(lv, 1.25)
    return round(t * 2) / 2


def _qtq(d, q) -> float:
    """Shu savolning vaqti (savolda saqlangan; eski duellarda — umumiy)."""
    return float((q or {}).get("t") or _dqt(d))


def _dat(d) -> float:
    """Chaqiruvning umumiy vaqti — savollar soni va qiyinlikka qarab."""
    return float(((d or {}).get("cfg") or {}).get("at") or DUEL_ASYNC_T)


async def duel_pool(c, key, a, b) -> list:
    """Ikkalasi ham yetib kelgan kunlarning lug'ati (kamida 1-kun)."""
    mx = 1
    try:
        ca = kurs_summary(c, await kurs_prog(a, key), await kurs_enr(a, key))["cur"]
        cb = kurs_summary(c, await kurs_prog(b, key), await kurs_enr(b, key))["cur"]
        mx = max(1, min(ca, cb))
    except Exception:
        log.exception("duel pool")
    seen, out = set(), []
    for n in sorted(c["days"]):
        if n > mx and len(out) >= 12:
            break
        for bl in c["days"][n].get("blocks", []):
            ws = bl.get("words")
            if not isinstance(ws, list):
                continue
            for w in ws:
                if isinstance(w, dict) and w.get("w") and w.get("uz") and w["w"].lower() not in seen:
                    seen.add(w["w"].lower())
                    out.append({"w": w["w"], "uz": w["uz"], "pos": w.get("pos") or "", "day": n})
    return out


def duel_lg(course) -> str:
    """Duel qaysi til kursiga tegishli: reyting, turnir va g'alabalar kurslar orasida aralashmaydi."""
    if not _kurs:
        kurs_load()
    return kurs_lang(course) if course in _kurs else "en"


LG_DUEL = {"ar": ("🕌", "Arab", "arab", "Arabchasini"), "tr": ("🇹🇷", "Turk", "turk", "Turkchasini"), "ru": ("🇷🇺", "Rus", "rus", "Ruschasini")}      # alohida dueli bor kurslar


def duel_self_qs(pool: list, seed: int, lg: str) -> list:
    """🕌 Arab / 🇹🇷 turk dueli: ma'no, so'zini top, eshitib top va (arabda o'qilishi, turkchada eshitib ma'nosi) — aralash."""
    import random
    rnd = random.Random(seed)
    words = rnd.sample(pool, min(DUEL_N, len(pool)))
    kinds = [("meaning", "uzar", "listen", "tr" if lg == "ar" else "hear")[i % 4] for i in range(len(words))]
    rnd.shuffle(kinds)
    qs = []
    for w, k in zip(words, kinds):
        if k == "tr" and (not w["pos"] or len({x["pos"] for x in pool if x["pos"]}) < 4):
            k = "meaning"
        f = {"meaning": "uz", "hear": "uz", "tr": "pos"}.get(k, "w")
        others = sorted({x[f] for x in pool if x[f] and x[f] != w[f] and x["uz"] != w["uz"]})
        opts = rnd.sample(others, min(3, len(others))) + [w[f]]
        rnd.shuffle(opts)
        q = {"w": w["w"], "pos": "", "opts": opts, "a": opts.index(w[f]), "kind": k, "src": f"{w['day']}-kun"}
        if k == "meaning":
            q.update({"pos": w["pos"], "tag": "🔤 Ma’nosini toping"})
        elif k == "uzar":
            q.update({"w": w["uz"], "tag": f"📝 {LG_DUEL[lg][3]} toping"})
        elif k == "tr":
            q.update({"tag": "🗣 Qanday o‘qiladi?"})
        else:
            q.update({"w": "🎧 Tinglang va toping", "tag": "🎧 Eshitib ma’nosini toping" if k == "hear" else "🎧 Eshitib toping", "say": w["w"], "pk": f"{lg}{(w['day'] - 1) // 14 + 1:02d}",
                      "alt": w["w"] if k == "hear" else w["uz"]})
        qs.append(q)
    return qs


def duel_make_qs(pool: list, seed: int) -> list:
    import random
    rnd = random.Random(seed)
    words = rnd.sample(pool, min(DUEL_N, len(pool)))
    qs = []
    for w in words:
        others = [x["uz"] for x in pool if x["uz"] != w["uz"]]
        opts = rnd.sample(sorted(set(others)), min(3, len(set(others)))) + [w["uz"]]
        rnd.shuffle(opts)
        qs.append({"w": w["w"], "pos": w["pos"], "opts": opts, "a": opts.index(w["uz"])})
    return qs


def _dj(m) -> dict:
    try:
        return json.loads(m["data"] or "{}")
    except ValueError:
        return {}


def duel_tick(m: dict, d: dict, t: float) -> bool:
    """Vaqt o'tishi bilan holatni oldinga suradi (savol tugadi → keyingisi). O'zgarsa True."""
    ch = False
    if m["state"] == "invite" and t - d.get("created_t", t) > DUEL_INV:
        m["state"] = "expired"
        return True
    if m["state"] == "async":
        for u, s0 in list(d.get("st", {}).items()):
            if u not in d.get("fin", {}) and t - s0 > _dat(d) + 3:
                duel_async_fin(d, u, s0 + _dat(d))
                ch = True
        if len(d.get("fin", {})) == 2:
            m["state"] = "done"
            ch = True
        return ch
    if m["state"] != "live":
        return False
    qs = json.loads(m["qs"])
    A, B = str(m["a"]), str(m["b"])
    while m["state"] == "live":
        qi = d["qi"]
        q0 = d["qs_t"][qi]
        if t < q0:
            break
        aa, ab = d["ans"][A][qi], d["ans"][B][qi]
        if m["mode"] == "first":
            res = d["win"][qi] is not None or (aa is not None and ab is not None)
            r_at = max([x["at"] for x in (aa, ab) if x] or [q0]) if res else None
            if d["win"][qi] is not None:
                r_at = next(x["at"] for x in (aa, ab) if x and x["ok"])
        else:
            res = aa is not None and ab is not None
            r_at = max(aa["at"], ab["at"]) if res else None
        if not res and t >= q0 + _qtq(d, qs[qi]):
            res, r_at = True, q0 + _qtq(d, qs[qi])
        if not res:
            break
        d["qi"] = qi + 1
        ch = True
        if d["qi"] >= len(qs):
            m["state"] = "done"
            d["end_t"] = r_at
        else:
            d["qs_t"].append(r_at + DUEL_GAP)
    return ch


def duel_async_fin(d, u, last_t):
    a = [x for x in d["ans"].get(u, []) if x]
    d.setdefault("fin", {})[u] = {"ok": sum(1 for x in a if x["ok"]), "ms": int(max(0, min(_dat(d), last_t - d["st"][u])) * 1000)}


def duel_scores(m, d) -> dict:
    A, B = str(m["a"]), str(m["b"])
    if m["mode"] == "async":
        f = d.get("fin", {})
        return {A: f.get(A, {}).get("ok", 0), B: f.get(B, {}).get("ok", 0)}
    if m["mode"] == "first":
        return {u: sum(1 for w in d["win"] if w == int(u)) for u in (A, B)}
    qs = json.loads(m["qs"])            # tezlik bonusi — har savolning o'z vaqtiga nisbatan
    return {u: sum((100 + round(50 * max(0.0, (_qtq(d, qs[i]) - x["t"]) / _qtq(d, qs[i])))) for i, x in enumerate(d["ans"][u]) if x and x["ok"]) for u in (A, B)}


def duel_winner(m, d):
    """uid, 0 (durang) yoki None (hali)."""
    if m["state"] != "done":
        return None
    A, B = str(m["a"]), str(m["b"])
    sc = duel_scores(m, d)
    if m["mode"] == "async":
        f = d.get("fin", {})
        ka, kb = (f.get(A, {}).get("ok", 0), -f.get(A, {}).get("ms", 0)), (f.get(B, {}).get("ok", 0), -f.get(B, {}).get("ms", 0))
    else:
        ka, kb = sc[A], sc[B]
    return m["a"] if ka > kb else m["b"] if kb > ka else 0


async def duel_finish(m, d):
    """Tugagan duel: natija va tangalar (bir marta)."""
    if d.get("paid"):
        return
    d["paid"] = True
    w = duel_winner(m, d)
    d["winner"] = w
    key = m["course"]
    strong = None
    try:
        R, N = await elo_table(upto=m["id"], lg=duel_lg(key))
        before = {u: round(R.get(u, ELO0)) for u in (m["a"], m["b"])}
        elo_step(R, N, m["a"], m["b"], w)
        d["elo"] = {str(u): [before[u], round(R[u])] for u in (m["a"], m["b"])}
        if w in (m["a"], m["b"]):
            lo = m["b"] if w == m["a"] else m["a"]
            if before[lo] - before[w] >= 100:
                strong = w
    except Exception:
        log.exception("duel elo")
    try:
        await duel_ref_save(m, d, w)
    except Exception:
        log.exception("duel ref")
    for u in (m["a"], m["b"]):
        got = []
        if strong == u:
            await coin(u, key, "duelwin", f"duels:{m['id']}:{u}", 5, "💪 Kuchliroq raqibni yutdingiz", got)
        ok_ = sum(1 for x in d["ans"].get(str(u), []) if x and x["ok"])
        room = GAME_CAP - await coins_today(u, key, ("game",))
        if ok_ and room > 0:
            await coin(u, key, "game", f"duelq:{m['id']}:{u}", min(ok_, room), f"⚔️ Duel: {ok_} ta to‘g‘ri", got)
        if w == u:
            await coin(u, key, "duelwin", f"duelw:{m['id']}:{u}", 15, "🏆 Duelda g‘alaba", got)
        elif w == 0:
            await coin(u, key, "duelwin", f"duelw:{m['id']}:{u}", 5, "🤝 Duel — durang", got)
        await klog(u, key, "duel", len([x for x in d["ans"].get(str(u), []) if x]), ok_)
        d.setdefault("coins", {})[str(u)] = sum(x["amount"] for x in got)


async def duel_save(m, d):
    await db.execute("UPDATE kurs_duel_match SET state=?, data=? WHERE id=?", m["state"], json.dumps(d), m["id"])


async def duel_load(mid) -> tuple:
    m = await db.fetchrow("SELECT * FROM kurs_duel_match WHERE id=?", int(mid or 0))
    if not m:
        raise FamError("Duel topilmadi.", 404)
    m = dict(m)
    d = _dj(m)
    if duel_tick(m, d, duel_clock()):
        if m["state"] == "done":
            try:                      # 🛡 tangalar / reyting / statistika xatosi duelni oxirgi savolda qotirib qo'ymasin
                await duel_finish(m, d)
            except Exception:
                log.exception("duel_finish %s", m["id"])
                d["paid"] = True
                d.setdefault("winner", duel_winner(m, d))
        await duel_save(m, d)
    return m, d


def duel_pub(m, d, uid, t) -> dict:
    """Mijozga: to'g'ri javob faqat savol yopilgach (yoki o'zi javob bergach — chaqiruvda) ko'rinadi."""
    qs = json.loads(m["qs"])
    me, op = str(uid), str(m["b"] if uid == m["a"] else m["a"])
    opid = int(op)
    x = {"id": m["id"], "mode": m["mode"], "mode_t": DUEL_MODES[m["mode"]], "state": m["state"], "now": t, "n": len(qs),
         "from": m["a"], "from_name": seen_name(uid, m["a"]), "op": opid, "op_name": seen_name(uid, opid), "mine": uid == m["a"],
         "expires": d.get("created_t", t) + DUEL_INV if m["state"] == "invite" else None, "book": duel_book(m)}
    if m["state"] in ("invite", "live", "async"):        # 🎧 eshitish savollari — telefon oldindan yuklab qo'yishi uchun
        x["says"] = [[q.get("pk") or "", q["say"]] for q in qs if q.get("say")]
    cf = d.get("cfg") or {}
    if cf.get("req"):
        x["cfg"] = {"req": cf["req"], "label": cf.get("label") or "", "lv": cf.get("lv"), "warn": cf.get("warn") if uid != m["a"] else None}
    if x["book"]:
        x["bi"] = next((i for i, q in enumerate(bq_load()) if q["book_title"] == x["book"] and not q.get("cid")), None)
    sc = duel_scores(m, d) if m["state"] in ("live", "done") or m["mode"] == "async" else {me: 0, op: 0}
    x["score"], x["op_score"] = sc.get(me, 0), sc.get(op, 0)
    if m["mode"] == "async":
        st, fin = d.get("st", {}), d.get("fin", {})
        x["my_fin"], x["op_fin"] = fin.get(me), fin.get(op)
        x["started"] = st.get(me)
        mine = d.get("ans", {}).get(me, [])
        x["qs"] = [{"w": q["w"], "pos": q["pos"], "opts": q["opts"], "tag": q.get("tag"), "say": q.get("say"), "kind": q.get("kind"), "pk": q.get("pk"), "alt": q.get("alt")} for q in qs] if me in st else None
        x["my"] = [{"c": a["c"], "ok": a["ok"], "a": qs[i]["a"]} if a else None for i, a in enumerate(mine)]
        x["deadline"] = st[me] + _dat(d) if me in st else None
        x["dur"] = _dat(d)
    if m["state"] == "live":
        qi = d["qi"]
        q0 = d["qs_t"][qi]
        x.update({"qi": qi, "q_start": q0, "q_end": q0 + _qtq(d, qs[qi])})
        if t >= q0:
            q = qs[qi]
            x["q"] = {"w": q["w"], "pos": q["pos"], "opts": q["opts"], "tag": q.get("tag"), "say": q.get("say"), "kind": q.get("kind"), "pk": q.get("pk"), "alt": q.get("alt")}
        my = d["ans"][me][qi]
        x["my_ans"] = {"c": my["c"], "ok": my["ok"]} if my else None
        oa = d["ans"][op][qi]
        x["op_answered"] = bool(oa)
        x["op_locked"] = bool(oa and not oa["ok"]) if m["mode"] == "first" else None
        if m["mode"] == "first" and my and my["ok"] is False:
            pass
        if qi > 0:
            pq = qs[qi - 1]
            pm, po = d["ans"][me][qi - 1], d["ans"][op][qi - 1]
            x["prev"] = {"qi": qi - 1, "w": pq["w"], "right": pq["opts"][pq["a"]], "my": pm and {"c": pm["c"], "ok": pm["ok"], "t": pm["t"]},
                         "op": po and {"ok": po["ok"], "t": po["t"]}, "win": d["win"][qi - 1] if m["mode"] == "first" else None}
    if m["mode"] != "async" and m["state"] in ("live", "done"):
        x["op_ok"] = sum(1 for a in d["ans"][op] if a and a["ok"])
        x["my_ok"] = sum(1 for a in d["ans"][me] if a and a["ok"])
        x["op_at"] = sum(1 for a in d["ans"][op] if a)
    if m["state"] == "done":
        x["winner"] = d.get("winner", duel_winner(m, d))
        x["coin_n"] = d.get("coins", {}).get(me, 0)
        rows = []
        for i, q in enumerate(qs):
            a1 = d["ans"].get(me, [None] * len(qs))[i] if d["ans"].get(me) else None
            a2 = d["ans"].get(op, [None] * len(qs))[i] if d["ans"].get(op) else None
            rows.append({"w": q["w"], "right": q["opts"][q["a"]], "tag": q.get("src") or "", "my": a1 and {"ok": a1["ok"], "t": a1["t"], "v": q["opts"][a1["c"]]},
                         "op": a2 and {"ok": a2["ok"], "t": a2["t"], "v": q["opts"][a2["c"]]}, "win": d["win"][i] if m["mode"] == "first" and d.get("win") else None})
        x["rows"] = rows
        if d.get("elo"):
            x["elo"] = d["elo"].get(me)
    return x


def duel_bot_text(name, mode, extra="", title="") -> str:
    if title:
        return f"⚔️ <b>{esc(name)}</b> sizni «{esc(title)}» kitobi bo‘yicha duelga chaqirdi! ({DUEL_MODES[mode]}){extra}"
    return f"⚔️ <b>{esc(name)}</b> sizni so‘z dueliga chaqirdi! ({DUEL_MODES[mode]}){extra}"


async def duel_week(uid, key) -> dict:
    a, b = week_bounds(today())
    rows = await db.fetch("SELECT * FROM kurs_duel_match WHERE course LIKE ? AND state='done' AND (a=? OR b=?) AND created>=? AND created<=?",
                          key, uid, uid, d_iso(a), d_iso(b) + "T99")
    w = l_ = dr = 0
    for r in rows:
        win = _dj(r).get("winner")
        if win == uid:
            w += 1
        elif win == 0:
            dr += 1
        elif win:
            l_ += 1
    return {"w": w, "l": l_, "d": dr}


def _like(v, pat) -> bool:
    return v.startswith(pat[:-1]) if pat.endswith("%") else v == pat


def duel_book(m) -> str:
    c = m["course"] if not isinstance(m, str) else m
    return c[3:] if c.startswith("bk:") else None


# ---------------------------- 📚 Lug‘at: 4000 Essential English Words (6 kitob × 30 unit × 20 so'z) ----------------------------
# Ma'lumot: lugat/eew/b1.json … b6.json. So'z, transkripsiya va o'zbekcha tarjima — kitobdan; ta'rif, misol, hikoya, savollar — o'zimizniki.
LG_DIR = Path(__file__).parent / "lugat" / "eew"
LG_KEY = "lugat"                                    # tangalar shu kalit bilan (kursdan chiqilsa ham saqlanadi)
LG_LEVEL = {1: "A1–A2", 2: "A2", 3: "A2–B1", 4: "B1", 5: "B1–B2", 6: "B2–C1"}
# 2-seriya: English Vocabulary in Use (lugat/evu/b7.json … b10.json) — mavzular bo'yicha unitlar, har unitdan 20 ta asosiy so'z/ibora
LG_SERIES = {"eew": "4000 Essential English Words", "evu": "English Vocabulary in Use", "ru": "Round-Up Grammar", "gw": "Grammarway", "dst": "Destination", "col": "Collocations in Use", "ivo": "IELTS Vocabulary", "mf": "Mindset for IELTS",
             "gsb": "Global Storybooks"}
# 📖 Global Storybooks (lugat/gsb/b37 … b41 — 1–5-daraja): har unit — rasmli hikoya (sahifalar + tarjima) + so'zlar (13 lug'at o'yini) + hikoya o'yinlari.
# Hikoyalar: globalstorybooks.net, CC BY 4.0 — muallif va rassom ilovada ko'rsatiladi. Rasmlar: lugat/gsb/img/b<B>/p<bet>_<unit>.jpg
LG_GS_EX = ["read", "gs_pic", "gs_order", "gs_build", "gs_listen", "gs_qa", "gs_tf"]
LG_GRAM = ("ru", "gw", "dst", "mf")                            # grammatika seriyalari (Round-Up: b11–16, Grammarway: b17–20)
# 3-seriya: Round-Up (lugat/ru/b11.json … b16.json) — GRAMMATIKA: har bo'lim — qoidalar (uz/en) + kitobdagi mashqlar (rasmlari lugat/ru/img/b<B>/).
# So'z yo'q (words=[]); mashq kaliti — "e1", "e2"…; bo'lim natijasi («test») — ≥80% bajarilgan mashqlar ulushi; hamma bo'lim ochiq.
LG_RU_IMG = re.compile(r"^p\d{3}_\d+\.jpg$")


def lg_pack(b, u) -> str:
    """Audio paket nomi: 4000 EW — l1a/l1b (1–15 / 16–30-unit); Vocabulary in Use — l7k1, l7k2 … (har 15 unit)."""
    return f"l{b}{'a' if u <= 15 else 'b'}" if b <= 6 else f"l{b}k{(u - 1) // 15 + 1}"


def lg_dirs():
    return [LG_DIR, LG_DIR.parent / "evu", LG_DIR.parent / "ru", LG_DIR.parent / "gw", LG_DIR.parent / "dst", LG_DIR.parent / "col", LG_DIR.parent / "ivo", LG_DIR.parent / "mf",
            LG_DIR.parent / "gsb"]


def lg_name(b) -> str:
    x = _lg.get(int(b)) or {}
    return f"{b}-kitob" if x.get("series", "eew") == "eew" else f"«{x.get('title') or b}»"
LG_EX = {"learn": "📖 So‘zlar bilan tanishuv", "pic": "🖼 Rasmga qarab", "uz_en": "🇺🇿 So‘zni top", "en_uz": "🇬🇧 Ma’nosini top",
         "def": "📖 Ta’rifdan top", "cloze": "✍️ Gapni to‘ldir", "listen": "🎧 Eshitib top", "scramble": "🔤 Harflardan yig‘",
         "spell": "⌨️ Yozib ber", "syn": "🔁 Sinonim / antonim", "col": "🧩 Birikmalar", "tf": "✅❌ To‘g‘rimi, xatomi?",
         "fam": "🌳 So‘z oilasi", "match": "⚡ Juftlash", "story": "📚 Hikoya", "test": "🎯 Unit testi", "exam": "🏆 Bosqich imtihoni",
         "read": "📖 Hikoyani o‘qish", "gs_pic": "🖼 Rasm va gap", "gs_order": "🔢 Voqealar tartibi", "gs_build": "🧩 Gap yig‘ish",
         "gs_listen": "🎧 Eshitib top", "gs_qa": "❓ Tushunish", "gs_tf": "✅ To‘g‘rimi?"}
LG_COIN = {"story": 5, "test": 10, "exam": 20}     # qolgan mashqlar ≥80% → 3
LG_BOX_DAYS = [1, 2, 4, 8, 16, 30]
LG_SRS_DAY = 10                                     # kuniga shuncha so'z takrorlansa → +2
_lg = {}


def lg_load():
    """Hamma kitoblarni o'qiydi; tayyor bo'lgach bir zumda almashtiriladi (fonda — oqimda — chaqirilsa ham xavfsiz)."""
    new = {}
    for dd in lg_dirs():
        if not dd.is_dir():
            continue
        for f in sorted(dd.glob("b*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                b = int(d["book"])
                units = {int(u["u"]): _unit(u) for u in d["units"]}
                new[b] = {"b": b, "level": d.get("level") or LG_LEVEL.get(b, ""), "units": units,
                          "series": d.get("series") or dd.name, "title": d.get("title") or f"{b}-kitob"}
            except Exception as e:
                log.warning("Lug‘at o‘qilmadi (%s): %s", f.name, e)
    _lg.clear()
    _lg.update(new)


# ---------------------------- 🩺 Server qotishini kuzatish ----------------------------
_HB = {"t": time.monotonic(), "stall": None, "sent": {}, "day": "", "n": 0, "gc": 0.0, "gc0": 0.0}


def _hb_gc(phase, info):
    """Xotira tozalash (GC) qancha vaqt olayotganini o'lchaydi — qotish sababini aniqlash uchun."""
    if phase == "start":
        _HB["gc0"] = time.perf_counter()
    elif _HB["gc0"]:
        _HB["gc"] += time.perf_counter() - _HB["gc0"]
        _HB["gc0"] = 0.0


def _hb_watch(main_ident):
    """Alohida oqim: asosiy tsikl 4 s dan ko'p javob bermasa — o'sha paytdagi kod joyini eslab qoladi."""
    import sys
    import threading
    import traceback
    while True:
        time.sleep(1)
        lag = time.monotonic() - _HB["t"]
        if lag > 4 and _HB["stall"] is None:
            fr = sys._current_frames().get(main_ident)
            st = traceback.extract_stack(fr) if fr else []
            own = [x for x in st if "site-packages" not in x.filename and "lib" + os.sep + "python" not in x.filename.lower()] or st
            lib = st[-1] if st and st[-1] not in own else None
            # boshqa oqimlar (to_thread) — ular ham protsessorni band qilishi mumkin
            oth = []
            for tid, f2 in sys._current_frames().items():
                if tid in (main_ident, threading.get_ident()):
                    continue
                s2 = traceback.extract_stack(f2)
                o2 = [x for x in s2 if "site-packages" not in x.filename and "lib" + os.sep + "python" not in x.filename.lower()]
                if o2:
                    oth.append(f"{os.path.basename(o2[-1].filename)}:{o2[-1].lineno} {o2[-1].name}")
            _HB["stall"] = {"lag": lag, "where": [f"{os.path.basename(x.filename)}:{x.lineno} {x.name}" for x in own[-6:]],
                            "lib": f"{os.path.basename(lib.filename)}:{lib.lineno} {lib.name}" if lib else "", "oth": oth[:3]}


async def _hb_loop(bot):
    import threading
    import gc
    threading.Thread(target=_hb_watch, args=(threading.main_thread().ident,), daemon=True).start()
    if _hb_gc not in gc.callbacks:
        gc.callbacks.append(_hb_gc)
    start = time.monotonic()
    while True:
        t0, c0, g0 = time.monotonic(), time.process_time(), _HB["gc"]
        await asyncio.sleep(1)
        lag = time.monotonic() - t0 - 1
        cpu, gct = time.process_time() - c0, _HB["gc"] - g0
        _HB["t"] = time.monotonic()
        s, _HB["stall"] = _HB["stall"], None
        if lag < 4:
            continue
        where = (s or {}).get("where") or ["?"]
        log.warning("🩺 Server %.1f s qotdi: %s", lag, " ← ".join(reversed(where)))
        if time.monotonic() - start < 180:          # ishga tushish paytidagi sekinlik — xabar shart emas
            continue
        sig, day = where[-1], d_iso(today())
        if _HB["day"] != day:
            _HB.update(day=day, n=0)
        if _HB["n"] >= 10 or time.time() - _HB["sent"].get(sig, 0) < 6 * 3600:
            continue
        _HB["sent"][sig] = time.time()
        _HB["n"] += 1
        txt = f"🩺 Server {lag:.0f} s qotib qoldi (ikkala bot ham).\nQaysi joyda:\n" + "\n".join(html.escape(w) for w in reversed(where))
        if (s or {}).get("lib"):
            txt += f"\n↳ kutubxona: {html.escape(s['lib'])}"
        txt += f"\n⚙️ CPU: {cpu:.1f} s · GC: {gct:.1f} s"
        if cpu < 0.35 * (lag + 1):
            txt += " → kod hisoblamagan: server protsessori to‘xtatilgan (Render cheklovi) yoki sinxron kutish"
        if (s or {}).get("oth"):
            txt += "\nBoshqa oqimlar: " + html.escape(", ".join(s["oth"]))
        for m in ADMIN_IDS:
            await _notify(bot, m, txt)


async def _prewarm():
    """Og'ir fayllarni (kitoblar, ilova sahifasi) ishga tushishda fonda tayyorlab qo'yish — birinchi foydalanuvchi kutib qolmasin."""
    try:
        await asyncio.to_thread(lg_load)
        await asyncio.to_thread(xotira_qaytar)
        log.info("📚 Kitoblar xotiraga yuklandi: %d ta", len(_lg))
    except Exception:
        log.exception("Kitoblarni oldindan yuklab bo'lmadi")
    try:
        import gzip
        st = WEBAPP.stat()
        key = (st.st_mtime_ns, st.st_size)
        if _PAGE_CACHE.get("key") != key:
            raw = await asyncio.to_thread(WEBAPP.read_bytes)
            gz = await asyncio.to_thread(gzip.compress, raw, 9)
            _PAGE_CACHE.update(key=key, raw=raw, gz=gz, etag=f'"{st.st_mtime_ns:x}-{st.st_size:x}"')
    except Exception:
        log.exception("Sahifani oldindan tayyorlab bo'lmadi")


def lg_book(b):
    if not _lg:
        lg_load()
    x = _lg.get(int(b or 0))
    if not x:
        raise FamError("Bu kitob hali qo‘shilmagan.", 404)
    return x


def lg_unit(b, u):
    x = lg_book(b)["units"].get(int(u or 0))
    if not x:
        raise FamError("Bunday unit yo‘q.", 404)
    return x


async def lg_prog(uid) -> dict:
    """{b: {u: {ex: pct}}}"""
    out = {}
    for r in await db.fetch("SELECT b, u, ex, best, total FROM lugat_prog WHERE user_id=?", uid):
        out.setdefault(r["b"], {}).setdefault(r["u"], {})[r["ex"]] = round(100 * (r["best"] or 0) / max(1, r["total"] or 1))
    return out


def lg_is_ru(b) -> bool:
    return (_lg.get(int(b)) or {}).get("series") in LG_GRAM


def lg_ru_pct(x, bp) -> int:
    """Grammatika bo'limi natijasi: ≥80% bajarilgan mashqlar ulushi (%)."""
    ids = x.m["ex"]
    return round(100 * sum(1 for i in ids if bp.get(i, 0) >= 80) / len(ids)) if ids else 0


LG_VOC_EX = [k for k in LG_EX if k not in ("learn", "story", "test", "exam") and k not in LG_GS_EX] + ["test"]     # lug'at unitidagi mashqlar (13 o'yin + test; hikoya — bo'lsa)


def lg_book_work(bk, pb) -> tuple:
    """Kitobdagi jami mashqlar soni va bajarilganlarining natijalari (%): grammatika — bo'lim mashqlari; lug'at — o'yinlar, test, hikoya."""
    tot, got = 0, []
    for u, x in bk["units"].items():
        bp = pb.get(u, {})
        ids = list(x.m["ex"]) if bk["series"] in LG_GRAM             else LG_VOC_EX + (["story"] if x.m["story"] else []) + (LG_GS_EX if x.m["gs"] else [])
        tot += len(ids)
        got += [bp[i] for i in ids if i in bp]
    return tot, got


def lg_open(P, b, u) -> bool:
    """Unit ochiqmi: 1-unit, oldingi unit testi ≥60%, yoki bu unitda allaqachon ish qilingan."""
    if lg_is_ru(b) or (_lg.get(int(b)) or {}).get("series") == "gsb":      # hikoyalar — hammasi ochiq
        return True
    pb = P.get(b, {})
    return u == 1 or pb.get(u - 1, {}).get("test", 0) >= 60 or bool(pb.get(u))


async def lg_srs_add(uid, b, u, words, due_days=1):
    due = d_iso(today() + timedelta(days=due_days))
    for w in words:
        await db.execute("INSERT INTO lugat_srs(user_id, b, u, w, box, due) VALUES(?, ?, ?, ?, 0, ?) ON CONFLICT(user_id, b, w) DO NOTHING", uid, b, u, w, due)


@api
async def f_lugat(request, body):
    """GET — kitoblar va progress; ?b&u — unit (so'zlar + hikoya); ?b&g — bosqich imtihoni (5 unit so'zlari)."""
    uid = request["uid"]
    q = request.query
    P = await lg_prog(uid)
    if q.get("b") and q.get("g"):
        bk, g = lg_book(q["b"]), _pint(q.get("g"), "Bosqich", 5, 120)
        if g % 5:
            raise FamError("Bosqich 5, 10, … 30 bo‘ladi.")
        words = [dict(w, u=u) for u in range(g - 4, g + 1) for w in (bk["units"].get(u) or {}).get("words", [])]
        return {"b": bk["b"], "g": g, "words": words, "best": P.get(bk["b"], {}).get(g, {}).get("exam", 0),
                "ready": all(P.get(bk["b"], {}).get(u, {}).get("test", 0) >= 60 for u in range(g - 4, g + 1))}
    if q.get("b") and q.get("u"):
        b, u = int(q["b"]), int(q["u"])
        x = lg_unit(b, u)
        boxes = {r["w"]: r["box"] for r in await db.fetch("SELECT w, box FROM lugat_srs WHERE user_id=? AND b=? AND u=?", uid, b, u)}
        return {"b": b, "u": u, "title": x.get("title") or f"Unit {u}", "level": lg_book(b)["level"], "book_title": lg_book(b)["title"], "series": lg_book(b)["series"], "words": x.get("words", []), "story": x.get("story"),
                "best": P.get(b, {}).get(u, {}), "open": lg_open(P, b, u), "boxes": boxes, "n_units": len(lg_book(b)["units"]),
                "blocks": x.get("blocks"), "kind": x.get("kind"), "titles": {k: v.get("title") for k, v in lg_book(b)["units"].items()} if x.get("blocks") else None,
                "gs": x.get("gs")}
    if not _lg:
        lg_load()
    books = []
    for b, bk in sorted(_lg.items()):
        pb, units = P.get(b, {}), []
        for u in sorted(bk["units"]):
            x, bp = bk["units"][u], pb.get(u, {})
            units.append({"u": u, "title": x.get("title") or f"Unit {u}", "pic": x.get("pic") or x.m["pic"] or "📘",
                          "cover": x.m["cover"],
                          "kind": x.get("kind"), "nex": len(x.m["ex"]),
                          "test": lg_ru_pct(x, bp) if bk["series"] in LG_GRAM else bp.get("test", 0), "n": len([k for k in bp if k not in ("test", "exam")]), "open": lg_open(P, b, u),
                          "exam": bp.get("exam") if u % 5 == 0 else None})
        passed = sum(1 for x in units if x["test"] >= 80)
        ex_tot, ex_got = lg_book_work(bk, pb)
        books.append({"b": b, "level": bk["level"], "units": units, "passed": passed, "total": len(units), "series": bk["series"], "title": bk["title"],
                      "words": sum(x.m["nw"] for x in bk["units"].values()),
                      # 📊 kitob bo'yicha: necha foizi ishlangan (bajarilgan mashqlar) va qanchalik to'g'ri (eng yaxshi natijalar o'rtachasi)
                      "ex_total": ex_tot, "ex_done": len(ex_got),
                      "done_pct": (max(1, round(100 * len(ex_got) / ex_tot)) if ex_got else 0) if ex_tot else 0,
                      "acc_pct": round(sum(ex_got) / len(ex_got)) if ex_got else None})
    r = await db.fetchrow("SELECT COUNT(*) AS n, SUM(CASE WHEN box>=3 THEN 1 ELSE 0 END) AS m FROM lugat_srs WHERE user_id=?", uid)
    due = await db.fetchrow("SELECT COUNT(*) AS n FROM lugat_srs WHERE user_id=? AND due<=?", uid, d_iso(today()))
    cur = None
    for bk in books:
        nx = next((x for x in bk["units"] if x["open"] and x["test"] < 80), None)
        if nx and (cur is None or P.get(bk["b"])):
            cur = {"b": bk["b"], "u": nx["u"], "title": nx["title"]}
            if P.get(bk["b"]):
                break
    return {"books": books, "series": LG_SERIES, "srs": {"total": int((r or {}).get("n") or 0), "learned": int((r or {}).get("m") or 0), "due": int((due or {}).get("n") or 0)},
            "cur": cur, "coins": await coin_balance(uid, LG_KEY), "ex": LG_EX,
            "today": await coins_today(uid, LG_KEY, ["lugat"])}


@api
async def f_lugat_done(request, body):
    """POST {b, u, ex, score, total, wrong:[so'zlar]} — eng yaxshi natija, tangalar, xato so'zlar takrorlashga."""
    uid = request["uid"]
    b = _pint(body.get("b"), "Kitob", 1, 60)
    u = _pint(body.get("u"), "Unit", 1, 120)
    ex = str(body.get("ex") or "")
    x = lg_unit(b, u)
    ru = lg_is_ru(b)
    if ru:
        blk = next((k for k in x.get("blocks", []) if k.get("k") == "ex" and k.get("id") == ex), None)
        if not blk:
            raise FamError("Noma’lum mashq.")
    elif ex not in LG_EX:
        raise FamError("Noma’lum mashq.")
    tot = _pint(body.get("total"), "Jami", 1, 200)
    sc = _pint(body.get("score"), "Ball", 0, tot)
    pct = round(100 * sc / tot)
    old = await db.fetchrow("SELECT best, total, tries FROM lugat_prog WHERE user_id=? AND b=? AND u=? AND ex=?", uid, b, u, ex)
    old_pct = round(100 * (old["best"] or 0) / max(1, old["total"] or 1)) if old else -1
    if old:
        if pct >= old_pct:
            await db.execute("UPDATE lugat_prog SET best=?, total=?, tries=?, at=? WHERE user_id=? AND b=? AND u=? AND ex=?",
                             sc, tot, (old["tries"] or 0) + 1, now().isoformat(timespec="seconds"), uid, b, u, ex)
        else:
            await db.execute("UPDATE lugat_prog SET tries=? WHERE user_id=? AND b=? AND u=? AND ex=?", (old["tries"] or 0) + 1, uid, b, u, ex)
    else:
        await db.execute("INSERT INTO lugat_prog(user_id, b, u, ex, best, total, tries, at) VALUES(?, ?, ?, ?, ?, ?, 1, ?)",
                         uid, b, u, ex, sc, tot, now().isoformat(timespec="seconds"))
    if ru:                                           # grammatika: mashq ≥80% → +3; bo'limning hamma mashqi ≥80% → +10
        got = []
        lbl = f"{lg_name(b)}, {x.get('title') or u}"
        if pct >= 80:
            await coin(uid, LG_KEY, "lugat", f"lg:{b}:{u}:{ex}", 3, f"✍️ {blk.get('n')}-mashq: {lbl}", got)
            bp = (await lg_prog(uid)).get(b, {}).get(u, {})
            if lg_ru_pct(x, bp) >= 100:
                await coin(uid, LG_KEY, "lugat", f"lg:{b}:{u}:all", 10, f"🎯 Bo‘lim to‘liq bajarildi: {lbl}", got)
        return {"ok": True, "pct": pct, "best": max(pct, old_pct), "new_best": pct > old_pct, "coins": await coins_out(uid, LG_KEY, got)}
    names = {w["w"] for w in x["words"]} if ex != "exam" else set()
    if ex == "learn":
        await lg_srs_add(uid, b, u, [w["w"] for w in x["words"]])
    wrong = [str(w) for w in (body.get("wrong") or [])][:100]
    for w in wrong:                                  # xato so'z → ertaga takrorlashda (qutichasi 0 ga tushadi)
        uu = u
        if ex == "exam":
            uu = next((k for k in range(max(1, u - 4), u + 1) if any(y["w"] == w for y in lg_unit(b, k)["words"])), None)
        elif w not in names:
            continue
        if uu:
            await db.execute("INSERT INTO lugat_srs(user_id, b, u, w, box, due) VALUES(?, ?, ?, ?, 0, ?) ON CONFLICT(user_id, b, w) DO UPDATE SET box=0, due=excluded.due",
                             uid, b, uu, w, d_iso(today() + timedelta(days=1)))
    got = []
    lbl = f"{lg_name(b)}, {u}-unit"
    if ex == "learn":
        await coin(uid, LG_KEY, "lugat", f"lg:{b}:{u}:learn", 2, f"📖 Yangi so‘zlar: {lbl}", got)
    elif ex == "read":
        await coin(uid, LG_KEY, "lugat", f"lg:{b}:{u}:read", 2, f"📖 Hikoya o‘qildi: {lbl}", got)
    elif ex == "exam":
        if pct >= 80:
            await coin(uid, LG_KEY, "lugat", f"lg:{b}:exam:{u}", LG_COIN["exam"], f"🏆 Bosqich imtihoni: {lg_name(b)}, {u - 4}–{u}-unitlar", got)
    elif ex == "story":
        if pct >= 60:
            await coin(uid, LG_KEY, "lugat", f"lg:{b}:{u}:story", LG_COIN["story"], f"📚 Hikoya: {lbl}", got)
    elif pct >= 80:
        await coin(uid, LG_KEY, "lugat", f"lg:{b}:{u}:{ex}", LG_COIN.get(ex, 3), f"{LG_EX[ex]}: {lbl}", got)
    if ex == "test" and pct >= 80:
        P = await lg_prog(uid)
        n = len(lg_book(b)["units"])
        if n >= 20 and all(P.get(b, {}).get(k, {}).get("test", 0) >= 80 for k in range(1, n + 1)):
            await coin(uid, LG_KEY, "lugat", f"lg:{b}:book", 50, f"🎓 {lg_name(b)} to‘liq tugadi!", got)
    return {"ok": True, "pct": pct, "best": max(pct, old_pct), "new_best": pct > old_pct, "coins": await coins_out(uid, LG_KEY, got)}


@api
async def f_lugat_srs(request, body):
    """GET — bugungi takrorlash (≤20 so'z, to'liq ma'lumot bilan); POST {b, w, ok}."""
    uid = request["uid"]
    if request.method == "GET":
        rows = await db.fetch("SELECT b, u, w, box FROM lugat_srs WHERE user_id=? AND due<=? ORDER BY due, box, w", uid, d_iso(today()))
        items = []
        for r in rows[:20]:
            try:
                wd = next((w for w in lg_unit(r["b"], r["u"])["words"] if w["w"] == r["w"]), None)
            except FamError:
                wd = None
            if wd:
                items.append(dict(wd, b=r["b"], u=r["u"], box=r["box"]))
        done = int(await kv_get(f"lgsrs:{uid}:{d_iso(today())}") or 0)
        return {"items": items, "due": len(rows), "done_today": done, "goal": LG_SRS_DAY}
    b = _pint(body.get("b"), "Kitob", 1, 60)
    w = str(body.get("w") or "")
    r = await db.fetchrow("SELECT box FROM lugat_srs WHERE user_id=? AND b=? AND w=?", uid, b, w)
    if not r:
        raise FamError("So‘z takrorlash ro‘yxatida yo‘q.", 404)
    ok = bool(body.get("ok"))
    box = min(len(LG_BOX_DAYS) - 1, (r["box"] or 0) + 1) if ok else 0
    await db.execute("UPDATE lugat_srs SET box=?, due=? WHERE user_id=? AND b=? AND w=?",
                     box, d_iso(today() + timedelta(days=LG_BOX_DAYS[box] if ok else 1)), uid, b, w)
    k = f"lgsrs:{uid}:{d_iso(today())}"
    n = int(await kv_get(k) or 0) + 1
    await kv_set(k, str(n))
    got = []
    if n >= LG_SRS_DAY:
        await coin(uid, LG_KEY, "lugat", f"lgsrs:{d_iso(today())}", 2, "🔁 Lug‘at takrorlash", got)
    return {"ok": True, "box": box, "done_today": n, "coins": await coins_out(uid, LG_KEY, got)}


async def lduel_pool(a, b_) -> list:
    """Ikkalasi ham o'rgangan unitlar so'zlari (kamida 1-kitob 1–2-unit)."""
    if not _lg:
        lg_load()
    pa, pb = await lg_prog(a), await lg_prog(b_)
    units = [(b, u) for b in pa for u in pa[b] if pb.get(b, {}).get(u)] or [(b, u) for b in pa for u in pa[b]] or [(b, u) for b in pb for u in pb[b]]
    if not units and _lg:
        b0 = min(_lg)
        units = [(b0, 1), (b0, 2)]
    out, seen = [], set()
    for b, u in units:
        try:
            ws = lg_unit(b, u)["words"]
        except FamError:
            continue
        for w in ws:
            if w["w"].lower() not in seen:
                seen.add(w["w"].lower())
                out.append({**w, "pk": lg_pack(b, u)})
    return out


def lduel_qs(pool, seed) -> list:
    """Lug'at dueli: 3 xil savol aralash — so'z → o'zbekcha, ta'rif → so'z, o'zbekcha → so'z."""
    import random
    rnd = random.Random(seed)
    words = rnd.sample(pool, min(DUEL_N, len(pool)))
    qs = []
    for i, w in enumerate(words):
        kind = ("en_uz", "def", "uz_en")[i % 3]
        if kind == "en_uz":
            others = sorted({x["uz"] for x in pool if x["uz"] != w["uz"]})
            right, prompt = w["uz"], w["w"]
        else:
            others = sorted({x["w"] for x in pool if x["w"] != w["w"]})
            right, prompt = w["w"], (w.get("def") if kind == "def" and w.get("def") else w["uz"])
        opts = rnd.sample(others, min(3, len(others))) + [right]
        rnd.shuffle(opts)
        qs.append({"w": prompt, "pos": w.get("pos") or "", "opts": opts, "a": opts.index(right)})
    return qs


def _gnorm(s) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[.,!?;:\"“”()…]", "", re.sub(r"[’‘`ʼ]", "'", str(s or "").lower()))).strip()


_HDC: dict = {}


def lg_gcands(b, u) -> list:
    """Bitta grammatika bo'limidan bir bosishda javob beriladigan savollar (keshlangan).
    Variantli; yoki bitta bo'sh joyli (variantlar — shu mashqning boshqa javoblari)."""
    x = lg_unit(b, u)
    ck = (b, u, id(x))
    if ck in _HDC:
        return _HDC[ck]
    out, seen = [], set()
    for k in x.get("blocks", []) or []:
        if k.get("k") != "ex":
            continue
        # rasmli savol ham olinadi — agar matnining o'zi yetarli bo'lsa («___ onion», «One tree • two ___»)
        txt_ok = lambda i: len(re.sub(r"[^A-Za-z]", "", re.sub(r"^\s*\d+[.)]?\s+", "", i.get("q") or ""))) >= 3
        its = [i for i in k.get("items", []) if not i.get("ex") and not i.get("free") and (not i.get("pic") or txt_ok(i)) and len(i.get("a") or []) == 1 and i["a"][0]]
        answers = sorted({i["a"][0][0] for i in its if len(i["a"][0][0]) <= 28})
        for i in its:
            acc = {_gnorm(v) for v in i["a"][0]}
            opts = i.get("opts") or k.get("opts") or (k.get("right") if k.get("type") == "match" else None)
            q = re.sub(r"^\s*\d+[.)]?\s+", "", i.get("q") or "")
            if opts and 2 <= len(opts) <= 4 and sum(1 for o in opts if _gnorm(o) in acc) == 1:
                cand = {"w": q, "opts": [str(o) for o in opts], "right": next(str(o) for o in opts if _gnorm(o) in acc)}
            elif not opts and k.get("type") == "fill" and len(re.findall(r"_{2,}", q)) == 1 and len(i["a"][0][0]) <= 28:
                oth = [v for v in answers if _gnorm(v) not in acc]
                if not oth:                       # a / an kabi 2 xil javobli mashqlar ham — 2 variantli savol
                    continue
                cand = {"w": q, "others": oth, "right": i["a"][0][0]}
            else:
                continue
            if len(q) > 160 or q.lower() in seen:
                continue
            seen.add(q.lower())
            out.append(cand)
    _HDC[ck] = out
    return out


async def gduel_pool(a, b_) -> list:
    """⚔️ Grammatika dueli savollari: ikkalasi ham ishlagan grammatika bo'limlari (bo'lmasa — birinchi kitobning 1–3-bo'limi)."""
    if not _lg:
        lg_load()
    gb = sorted(b for b, x in _lg.items() if x["series"] in LG_GRAM)
    pa, pb = await lg_prog(a), await lg_prog(b_)
    units = [(b, u) for b in gb for u in pa.get(b, {}) if pb.get(b, {}).get(u)] or [(b, u) for b in gb for u in pa.get(b, {})] \
        or [(b, u) for b in gb for u in pb.get(b, {})] or [(gb[0], u) for u in (1, 2, 3)] if gb else []
    out, seen = [], set()
    for b, u in units:
        try:
            cs = lg_gcands(b, u)
        except FamError:
            continue
        for c in cs:
            if c["w"].lower() not in seen:
                seen.add(c["w"].lower())
                out.append(c)
    return out


def gduel_qs(pool, seed, n=DUEL_N) -> list:
    import random
    rnd = random.Random(seed)
    qs = []
    for c in rnd.sample(pool, min(n, len(pool))):
        opts = list(c["opts"]) if c.get("opts") else rnd.sample(c["others"], min(3, len(c["others"]))) + [c["right"]]
        rnd.shuffle(opts)
        qs.append({"w": re.sub(r"_{2,}", "_____", c["w"]), "pos": "", "opts": opts, "a": opts.index(c["right"]),
                   **{k: c[k] for k in ("ref", "src") if c.get(k)}})
    return qs


@api
async def f_lduel(request, body):
    """⚔️ Lug‘at dueli — so'z duelining o'zi, savollar ikkalangiz o'rgangan unitlardan. ?g=1 / {g:1} — grammatika dueli (Round-Up, Grammarway)."""
    uid = request["uid"]
    sp = duel_opp(uid, request.query.get("vs") or body.get("vs"))
    if not sp:
        raise FamError("Duel uchun do‘st kerak — 👥 Do‘stlar bo‘limidan taklif havolasini yuboring.")
    gram = bool(request.query.get("g") or body.get("g"))

    async def mk(seed, mode):
        if gram:
            pool = await gduel_pool(uid, sp)
            if len(pool) < 5:
                raise FamError("Duel uchun grammatika mashqlari hali yetarli emas.")
            return gduel_qs(pool, seed)
        pool = await lduel_pool(uid, sp)
        if len(pool) < 5:
            raise FamError("Duel uchun so‘zlar hali yetarli emas.")
        return lduel_qs(pool, seed)
    return await duel_api(request, body, uid, sp, "gr:all" if gram else "lg:eew", "gr:%" if gram else "lg:%", mk)


@api
async def f_kurs_duel(request, body):
    uid = request["uid"]
    key = request.query.get("c") or str(body.get("c") or "")
    c = kurs_get(key)
    if not await kurs_enr(uid, key):
        raise FamError("Avval kursga yoziling.", 403)
    sp = duel_opp(uid, request.query.get("vs") or body.get("vs"))
    lg, who = kurs_lang(key), None
    ld = LG_DUEL.get(lg)
    if ld:                                               # 🕌 raqib faqat shu kursda o'qiyotganlardan
        st_ = {r["user_id"] for r in await db.fetch("SELECT user_id FROM kurs_enroll WHERE course=?", key)}
        who = [x for x in friends_of(uid) if x in st_ and can_meet(uid, x)]
        sp = sp if sp in who else (who[0] if who else None)
        if not sp:
            raise FamError(f"{ld[1]} dueli uchun raqib kerak — do‘stingiz ham {ld[2]} kursiga yozilsin.")
    if not sp or not await kurs_enr(sp, key):
        raise FamError(f"Duel uchun {member_name(sp) if sp else 'raqibingiz'} ham kursga yozilishi kerak.")

    async def mk(seed, mode):
        pool = await duel_pool(c, key, uid, sp)
        if len(pool) < 5:
            raise FamError("Duel uchun so‘zlar hali yetarli emas.")
        return duel_self_qs(pool, seed, lg) if ld else duel_make_qs(pool, seed)
    x = await duel_api(request, body, uid, sp, key, key, mk, note=f"{ld[0]} {ld[1]} tili so‘zlari" if ld else "", who=who)
    if ld and request.method == "GET" and not request.query.get("m") and not request.query.get("lite"):
        R, N = await elo_table(lg=lg)
        x["board"] = [{"id": m, "name": member_name(m), "r": round(R[m]), "n": N[m], "lvl": elo_lvl(R[m])}
                      for m in sorted((m for m in R if m == uid or can_see(uid, m)), key=lambda m: -R[m])[:10]]
    return x


def bduel_qs(qz: dict, seed: int, n=DUEL_N) -> list:
    """Kitob testidan duel savollari: faqat bitta variantli va To‘g‘ri/Noto‘g‘ri (bir bosishda javob)."""
    import random
    rnd = random.Random(seed)
    pool = []
    for q in qz["questions"]:
        if q["kind"] == "single" and q.get("options"):
            opts = list(q["options"])
            right = opts[q["correct"][0]]
            rnd.shuffle(opts)
            pool.append({"w": q["prompt"], "pos": "", "opts": opts, "a": opts.index(right)})
        elif q["kind"] == "tf":
            pool.append({"w": q["prompt"], "pos": "", "opts": ["✅ To‘g‘ri", "❌ Noto‘g‘ri"], "a": 0 if q["correct"] else 1})
    rnd.shuffle(pool)
    return pool[:n]


# ---------------------------- ⚔️ Duel markazi: kim bilan · nimadan (manba → darslik → unit / mavzu) · qaysi o'yin · qanday ----------------------------
# Qoida: tanlash mumkin bo'lgan qism — RAQIB ≥50% ishlagan unit / kun. 🟢 ikkalasi ham o'tgan · 🟡 faqat raqib o'tgan · 🔒 raqib hali yetmagan.
HD_SRC = {"kurs": "🎓 IELTS kurs", "lugat": "📖 Darsliklar", "gram": "🧩 Grammatika", "mix": "🎲 Umumiy"}
HD_GAME = {"meaning": "🔤 Ma’nosini top", "uz_en": "📝 So‘zni top", "listen": "🎧 Eshitib top", "pic": "🖼 Rasmga qarab", "def": "📖 Ta’rifdan top",
           "fill": "✍️ Gapni to‘ldir", "col": "🧩 Birikmalar", "syn": "🔁 Sinonim · antonim", "fam": "🌳 So‘z oilasi", "tf": "✅ To‘g‘rimi, xatomi?",
           "spell": "🔤 To‘g‘ri yozilishi", "gram": "🧩 Grammatika", "mix": "🎮 Aralash o‘yinlar"}
HD_WORD_GAMES = ["meaning", "uz_en", "listen", "pic", "def", "fill", "col", "syn", "fam", "tf", "spell"]      # 🎮 «Aralash»da navbatma-navbat
HD_POS_UZ = {"n": "ot", "v": "fe’l", "adj": "sifat", "adv": "ravish", "prep": "predlog", "phr": "ibora"}
HD_LV = {"easy": ("🙂 Oson", 13.0, 8.0), "mid": ("⚖️ O‘rta", 10.0, 6.0), "hard": ("🔥 Qiyin", 6.0, 4.0)}   # (nomi, jonli: 1 savol s, chaqiruv: 1 savolga s)
HD_NS = (5, 10, 15, 20)
HD_PASS = 50                                         # unit / kun «o'tilgan» — shu foizdan
HD_SER = {"eew": "4000 EEW", "evu": "Vocabulary in Use", "ru": "Round-Up", "gw": "Grammarway", "dst": "Destination", "col": "Collocations",
          "ivo": "IELTS Vocabulary", "mf": "Mindset", "gsb": "Storybooks"}
LG_SKIP = re.compile(r"^\s*(review|revision|test\b|pre-test|progress test|practice test|english in use)", re.I)
# Mavzular: bir nechta kitobdagi bir xil mavzuli unitlar birlashadi. kind: g — grammatika savollari, w — so'zlar
HD_TOPICS = [
    ("be", "To be · There is · Have got", "g", r"\bto be\b|verb .to be|there is|have got"),
    ("pres_s", "Present Simple", "g", r"present simple|simple present|present forms|present time"),
    ("pres_c", "Present Continuous", "g", r"present continuous|present forms|present time"),
    ("past_s", "Past Simple · Used to", "g", r"past simple|simple past|past tense|past forms|past time|used to"),
    ("past_c", "Past Continuous", "g", r"past continuous|past forms|past time"),
    ("perf", "Present Perfect", "g", r"present perfect"),
    ("pastp", "Past Perfect", "g", r"past perfect"),
    ("fut", "Kelasi zamon: will · going to", "g", r"future|\bwill\b|going to"),
    ("tense", "Zamonlar — takror", "g", r"tense"),
    ("modal", "Modal fe’llar", "g", r"modal|\bcan\b|\bmust"),
    ("pass", "Passive · Causative", "g", r"passive|causative|have something done"),
    ("cond", "Shart gaplar · Wishes", "g", r"conditional|wish|unreal"),
    ("rep", "Ko‘chirma gap (Reported speech)", "g", r"reported|reporting"),
    ("rel", "Relative clauses · Clauses", "g", r"relative|clauses"),
    ("art", "Artikllar: a · an · the", "g", r"article|\ba - an\b"),
    ("noun", "Otlar: ko‘plik, sanaladigan", "g", r"plural|countable|\bnouns?\b"),
    ("quant", "Miqdor: some/any · much/many", "g", r"\bsome\b|\bany\b|\bmuch\b|\bmany\b|quantity|a lot of|\blittle\b"),
    ("pron", "Olmoshlar va egalik", "g", r"pronoun|possess|demonstrative|this - th|whose|determiner"),
    ("adj", "Sifat · ravish · qiyoslash", "g", r"adjective|adverb|comparison|comparative|superlative"),
    ("prep", "Predloglar", "g", r"preposition"),
    ("quest", "So‘roq gaplar · Question tags", "g", r"question"),
    ("inf", "Infinitive · -ing shakli", "g", r"infinitive|-ing\b|gerund|participle"),
    ("imp", "Buyruq mayli (Imperative)", "g", r"imperative"),
    ("link", "Bog‘lovchilar: so/such · too/enough · both/neither", "g", r"linking|connective|\bboth\b|neither|so and such|too and enough|too ?[-/] ?enou"),
    ("inv", "Inversiya va urg‘u", "g", r"inversion|emphatic|emphasis"),
    ("v_fam", "Oila va munosabatlar", "w", r"famil|relationship|friend|marriage|ages and stages|birth"),
    ("v_ppl", "Odamlar: ko‘rinish va xarakter", "w", r"appearance|character|personality|describing people|^people"),
    ("v_hea", "Sog‘liq va tana", "w", r"health|illness|medic|\bbody\b|fitness|injur|disease"),
    ("v_food", "Ovqat va oshxona", "w", r"\bfood|eating|cooking|kitchen|dining|restaurant|\bdrinks?\b|recipe|\btaste"),
    ("v_home", "Uy-joy", "w", r"\bhomes?\b|\bhouses?\b|\brooms?\b|\bflats?\b|building"),
    ("v_trav", "Sayohat va transport", "w", r"travel|transport|holiday|touris|hotel|\broad\b|commut|coming and going|traffic"),
    ("v_work", "Ish va biznes", "w", r"\bwork|\bjobs?\b|career|business|employ|\boffice|industr|earning|profession"),
    ("v_edu", "Ta’lim", "w", r"school|universit|educat|\bstudy|learning|\bexams?\b|student"),
    ("v_mon", "Pul, xarid, iqtisod", "w", r"money|shopping|\bshops\b|buying|financ|econom|consum|\bsales\b|advertis|marketing"),
    ("v_nat", "Tabiat, ob-havo, ekologiya", "w", r"weather|climate|natur|environment|countryside|animal|pollution|universe|ecolog|\bthe land\b"),
    ("v_leis", "Sport, hobbi, dam olish", "w", r"sport|hobb|leisure|free time|\bgames\b|pastime|entertain"),
    ("v_med", "OAV va texnologiya", "w", r"media|\bnews|internet|computer|technolog|television|\bpress\b|communicat|\bphone|science|invention"),
    ("v_law", "Jinoyat va qonun", "w", r"crime|\blaws?\b|police|justice|punish|criminal"),
    ("v_clo", "Kiyim va moda", "w", r"cloth|fashion|cosmetic"),
    ("v_feel", "Hissiyotlar", "w", r"feeling|emotion|laughing|reaction"),
    ("v_town", "Shahar va qishloq", "w", r"\btowns?\b|\bcit(y|ies)\b|urban|rural|\bplaces\b|country life"),
    ("v_cult", "San’at va madaniyat", "w", r"\barts?\b|music|\bfilms?\b|cinema|\bbooks\b|culture|festival|tradition|\bcustoms\b|theatre|literature|histor"),
    ("v_glob", "Siyosat va global muammolar", "w", r"politic|war and peace|global problem|social issue|\bpower\b"),
]
HD_TOP = {t[0]: t for t in HD_TOPICS}
ELO0 = 1000
_HDX: dict = {}


def lg_bname(b) -> str:
    """Darslikning qisqa nomi: «Round-Up 1», «Vocabulary in Use · Elementary», «4000 EEW 2»."""
    bk = _lg.get(int(b)) or {}
    se, t = bk.get("series") or "", bk.get("title") or f"{b}-kitob"
    if se == "eew":
        return f"4000 EEW {b}"
    s_ = HD_SER.get(se, "")
    return t if not s_ or s_.split()[0].lower() in t.lower() else f"{s_} · {t}"


def lg_upct(b, u, P) -> int:
    """Unit natijasi — darslik sahifasidagi raqam bilan bir xil: grammatika — ≥80% bajarilgan mashqlar ulushi, lug'at — unit testi."""
    bk = _lg.get(b) or {}
    x = (bk.get("units") or {}).get(u)
    if not x:
        return 0
    bp = P.get(b, {}).get(u, {})
    return lg_ru_pct(x, bp) if bk.get("series") in LG_GRAM else int(bp.get("test", 0) or 0)


def hd_index() -> dict:
    """Barcha unitlar: {(b,u): (nomi, so'z bormi, grammatika bormi)} va mavzu → unitlar. Fayllar o'zgarmaguncha keshlanadi (og'ir — oqimda chaqiriladi)."""
    if not _lg:
        lg_load()
    key = tuple((b, id(bk["units"])) for b, bk in sorted(_lg.items()))
    if _HDX.get("key") == key:
        return _HDX
    units, tops = {}, {}
    for b, bk in sorted(_lg.items()):
        gram = bk["series"] in LG_GRAM
        for u, x in sorted(bk["units"].items()):
            hw = sum(1 for w in x.get("words", []) or [] if w.get("w") and w.get("uz")) >= 4
            try:
                hg = gram and len(lg_gcands(b, u)) >= 2
            except Exception:
                hg = False
            if not (hw or hg):
                continue
            t = re.sub(r"\s+", " ", x.get("title") or f"Unit {u}").strip()
            units[(b, u)] = (t, hw, hg)
            if LG_SKIP.match(t) or bk["series"] in ("eew", "gsb"):      # 4000 EEW / Storybooks unitlari — hikoya nomlari, mavzu emas
                continue
            tl = t.lower()
            for k, _lab, kind, rx in HD_TOPICS:
                if (hw if kind == "w" else hg) and re.search(rx, tl):
                    tops.setdefault(k, []).append((b, u))
    _HDX.clear()
    _HDX.update(key=key, units=units, topics=tops)
    return _HDX


def _rng_lab(xs) -> str:
    """[1,2,3,5] → «1–3, 5»."""
    xs, out, i = sorted(set(xs)), [], 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[j + 1] == xs[j] + 1:
            j += 1
        out.append(str(xs[i]) if i == j else f"{xs[i]}–{xs[j]}")
        i = j + 1
    return ", ".join(out)


async def hd_kurs(uid, sp):
    """IELTS kurs (raqib yoki o'zi yozilgan) — (kalit, kurs)."""
    if not _kurs:
        kurs_load()
    for key in kurs_en():
        if await kurs_enr(sp, key) or await kurs_enr(uid, key):
            return key, _kurs[key]
    return None, None


async def kurs_dpct(uid, key, c) -> dict:
    """{kun: bajarilgan bloklar %}"""
    prog = await kurs_prog(uid, key)
    out = {}
    for n in c["days"]:
        bl = _day_blocks(c, n)
        if bl:
            out[n] = round(100 * sum(1 for b in bl if b in prog.get(n, {})) / len(bl))
    return out


def kurs_day_words(c, n) -> list:
    t = (c["days"].get(n) or {}).get("title") or ""
    out = []
    for bl in (c["days"].get(n) or {}).get("blocks", []):
        for w in bl.get("words") if isinstance(bl.get("words"), list) else []:
            if isinstance(w, dict) and w.get("w") and w.get("uz"):
                out.append({"w": w["w"], "uz": w["uz"], "pos": w.get("pos") or "", "def": w.get("def") or "", "ex": w.get("ex") or "",
                            "exf": w.get("exf") or "", "src": f"🎓 {n}-kun" + (f": {t[:40]}" if t else ""), "ref": f"k:{n}", "pk": f"w{(n - 1) // 7 + 1:02d}"})
    return out


def hd_ref_label(rk) -> str:
    try:
        if rk.startswith("k:"):
            n = int(rk[2:])
            c = next((_kurs[k] for k in kurs_en()), None)
            t = ((c or {}).get("days", {}).get(n) or {}).get("title") or ""
            return f"🎓 IELTS · {n}-kun" + (f": {t}" if t else "")
        b, u = (int(v) for v in rk.split(":"))
        x = ((_lg.get(b) or {}).get("units") or {}).get(u) or {}
        return f"{lg_bname(b)} · {x.get('title') or f'{u}-unit'}"
    except (ValueError, TypeError):
        return rk


def hd_words(units) -> list:
    """Tanlangan unitlarning so'zlari: [{w, uz, def, ex, exf, src, ref}]."""
    out, seen = [], set()
    for b, u in units:
        try:
            x = lg_unit(b, u)
        except FamError:
            continue
        src = f"{lg_bname(b)} · {(x.get('title') or f'{u}-unit')[:40]}"
        for w in x.get("words", []) or []:
            if w.get("w") and w.get("uz") and w["w"].lower() not in seen:
                seen.add(w["w"].lower())
                out.append({"w": w["w"], "uz": w["uz"], "pos": w.get("pos") or "", "def": w.get("def") or "", "ex": w.get("ex") or "",
                            "exf": w.get("exf") or "", "src": src, "ref": f"{b}:{u}", "pk": lg_pack(b, u),
                            **{k: w[k] for k in ("pic", "syn", "ant", "col", "colf", "fam", "bad") if w.get(k)}})
    return out


def hd_gram(units) -> list:
    out, seen = [], set()
    for b, u in units:
        try:
            cs = lg_gcands(b, u)
            x = lg_unit(b, u)
        except FamError:
            continue
        src = f"{lg_bname(b)} · {(x.get('title') or f'{u}-unit')[:40]}"
        for c in cs:
            if c["w"].lower() not in seen:
                seen.add(c["w"].lower())
                out.append({**c, "src": src, "ref": f"{b}:{u}"})
    return out


async def hd_words_old(src, uid, sp) -> list:
    """🎲 Umumiy duel uchun so'zlar: kurs va darsliklar (ikkalasi o'rgangan qismlar)."""
    out = []
    if src in ("kurs", "mix"):
        for key in kurs_en():
            if await kurs_enr(uid, key) and await kurs_enr(sp, key):
                try:
                    out += [{**w, "src": "🎓 IELTS kurs"} for w in await duel_pool(kurs_get(key), key, uid, sp)]
                except Exception:
                    log.exception("hduel kurs")
                break
    if src in ("lugat", "mix"):
        try:
            out += [{"w": w["w"], "uz": w["uz"], "def": w.get("def") or "", "ex": w.get("ex") or "", "exf": w.get("exf") or "", "src": "📖 Darslik", "pk": w.get("pk") or "",
                     **{k: w[k] for k in ("pic", "syn", "ant", "col", "colf", "fam", "bad") if w.get(k)}}
                    for w in await lduel_pool(uid, sp) if w.get("w") and w.get("uz")]
        except Exception:
            log.exception("hduel lugat")
    return out


def hd_story_qs(units, rnd) -> list:
    """📖 Storybooks unitlari: hikoyani tushunish savollari (4 variantli) — duelga qo'shimcha."""
    out = []
    for b, u in units:
        try:
            x = lg_unit(b, u)
        except FamError:
            continue
        for q in (x.get("gs") or {}).get("qa") or []:
            o = list(q.get("o") or [])
            if len(o) != 4 or not isinstance(q.get("a"), int) or not 0 <= q["a"] < 4:
                continue
            right = o[q["a"]]
            rnd.shuffle(o)
            out.append({"w": q["q"], "pos": "", "opts": o, "a": o.index(right), "kind": "book", "tag": f"📖 {x.get('title') or ''}"[:60],
                        "ref": f"{b}:{u}", "src": f"{lg_bname(b)} · {x.get('title') or ''}"[:60]})
    return out


def _hd_missp(word, rnd) -> list:
    """🔤 «To'g'ri yozilishi» uchun 3 ta ishonarli xato yozilish (harflar o'rni, qo'sh harf, tushib qolgan harf, unli almashishi)."""
    w0, vow, outs = word.lower(), "aeiou", set()
    for _ in range(60):
        if len(outs) >= 3:
            break
        s, k, opn = list(w0), rnd.randrange(len(w0)), rnd.randrange(4)
        if opn == 0 and k < len(s) - 1 and s[k] != s[k + 1]:
            s[k], s[k + 1] = s[k + 1], s[k]
        elif opn == 1 and s[k].isalpha():
            s.insert(k, s[k])
        elif opn == 2 and len(s) > 4:
            del s[k]
        elif opn == 3 and s[k] in vow:
            s[k] = rnd.choice([c for c in vow if c != s[k]])
        else:
            continue
        m = "".join(s)
        if m != w0:
            outs.add(m)
    return list(outs)


def _hd_fam(w) -> list:
    """«decision (n) · decisive (adj)» → [(shakl, so'z turkumi)]"""
    out = []
    for part in str(w.get("fam") or "").split("·"):
        m = re.match(r"^\s*(.+?)\s*\((\w+)\.?\)\s*$", part)
        if m and m.group(1).lower() != str(w.get("w") or "").lower():
            out.append((m.group(1).strip(), m.group(2)))
    return out


def hd_word_q(rnd, w, pool, game):
    """Bitta so'z savoli (unitdagi mashq turlari): meaning · uz_en · listen · pic · def · fill · col · syn · fam · tf · spell.
    Kerakli ma'lumot bo'lmasa — None (chaqiruvchi «ma'nosini top»ga o'tadi)."""
    ex = {k: w[k] for k in ("ref", "src", "pk") if w.get(k)}
    words_ = lambda: sorted({x["w"] for x in pool if x["w"].lower() != w["w"].lower()})

    def ch(prompt, right, others, kind, tag, **more):
        others = [o for o in dict.fromkeys(others) if o and o.lower() != str(right).lower()]
        if len(others) < 3:
            return None
        opts = rnd.sample(others, 3) + [right]
        rnd.shuffle(opts)
        return {"w": prompt, "pos": "", "opts": opts, "a": opts.index(right), "kind": kind, "tag": f"{tag} · {w['src']}", **more, **ex}
    if game == "uz_en":
        q = ch(w["uz"], w["w"], words_(), "uz_en", "📝 Inglizchasi qaysi?")
        if q:
            return q
    if game == "pic" and w.get("pic"):
        q = ch(w["pic"], w["w"], words_(), "pic", "🖼 Rasmga mos so‘z")
        if q:
            return q
    if game == "def" and w.get("def"):
        q = ch(w["def"], w["w"], words_(), "def", "📖 Ta’rifga mos so‘z")
        if q:
            return q
    if game == "syn" and (w.get("syn") or w.get("ant")):
        use_ant = bool(w.get("ant")) and (not w.get("syn") or rnd.random() < 0.4)
        right = rnd.choice(w["ant"] if use_ant else w["syn"])
        bad = {x.lower() for x in (w.get("syn") or []) + (w.get("ant") or [])}
        q = ch(w["w"], right, [o for o in words_() if o.lower() not in bad], "syn", "🔁 Antonimi (zid ma’nolisi) qaysi?" if use_ant else "🔁 Sinonimi (ma’nodoshi) qaysi?")
        if q:
            return q
    if game == "col" and w.get("col"):
        f = w.get("colf") or w["w"]
        if f.lower() in w["col"].lower():
            i = w["col"].lower().index(f.lower())
            q = ch(w["col"][:i] + "_____" + w["col"][i + len(f):], w["col"][i:i + len(f)], words_(), "col", "🧩 Birikmaga mos so‘z")
            if q:
                return q
    if game == "fam":
        fs = _hd_fam(w)
        if fs:
            f, p = rnd.choice(fs)
            pool_f = [x for o in pool if o is not w for x, _ in _hd_fam(o)] + words_()
            q = ch(f"{w['w']} → {HD_POS_UZ.get(p, p)}", f, [x for x, _ in fs if x != f] + pool_f, "fam", f"🌳 {HD_POS_UZ.get(p, p).capitalize()} shakli qaysi?")
            if q:
                return q
    if game == "tf" and w.get("ex"):
        bad = bool(w.get("bad")) and rnd.random() < 0.5
        opts = ["✅ To‘g‘ri", "❌ Noto‘g‘ri"]
        return {"w": w["bad"] if bad else w["ex"], "pos": "", "opts": opts, "a": 1 if bad else 0, "kind": "tf",
                "tag": f"✅ «{w['w']}» to‘g‘ri ishlatilganmi? · {w['src']}", **ex}
    if game == "spell" and re.fullmatch(r"[A-Za-z]{4,14}", w["w"]):
        ms = _hd_missp(w["w"], rnd)
        if len(ms) >= 3:
            opts = ms[:3] + [w["w"].lower()]
            rnd.shuffle(opts)
            return {"w": w["uz"], "pos": "", "opts": opts, "a": opts.index(w["w"].lower()), "kind": "spell", "tag": f"🔤 To‘g‘ri yozilishi qaysi? · {w['src']}", **ex}
    if game == "fill" and w.get("ex") and w.get("exf") and w["exf"] in w["ex"]:
        others = sorted({x["exf"] for x in pool if x.get("exf") and x["exf"] != w["exf"]}) or sorted({x["w"] for x in pool if x["w"] != w["w"]})
        if len(others) >= 3:
            opts = rnd.sample(others, 3) + [w["exf"]]
            rnd.shuffle(opts)
            return {"w": w["ex"].replace(w["exf"], "_____", 1), "pos": "", "opts": opts, "a": opts.index(w["exf"]), "kind": "fill",
                    "tag": f"✍️ Gapni to‘ldir · {w['src']}", **ex}
    if game == "listen":
        others = sorted({x["w"] for x in pool if x["w"] != w["w"]})
        if len(others) >= 3:
            opts = rnd.sample(others, 3) + [w["w"]]
            rnd.shuffle(opts)
            return {"w": "🎧 Tinglang va toping", "pos": "", "opts": opts, "a": opts.index(w["w"]), "kind": "listen", "say": w["w"],
                    "alt": w.get("uz") or "", "tag": f"🎧 Eshitib top · {w['src']}", **ex}
    others = sorted({x["uz"] for x in pool if x["uz"] != w["uz"]})
    if len(others) < 3:
        return None
    opts = rnd.sample(others, 3) + [w["uz"]]
    rnd.shuffle(opts)
    return {"w": w["w"], "pos": w.get("pos") or "", "opts": opts, "a": opts.index(w["uz"]), "kind": "meaning", "tag": f"🔤 Ma’nosini top · {w['src']}", **ex}


def hd_level(qs, lv, rnd) -> list:
    """🙂 Oson — 3 ta variant (bitta noto'g'ri olib tashlanadi); o'rta va qiyin — hammasi (qiyinda vaqt qisqa)."""
    if lv != "easy":
        return qs
    for q in qs:
        if len(q["opts"]) > 3:
            drop = rnd.choice([i for i in range(len(q["opts"])) if i != q["a"]])
            q["opts"] = [o for i, o in enumerate(q["opts"]) if i != drop]
            q["a"] -= 1 if drop < q["a"] else 0
    return qs


async def hd_make(src, game, uid, sp, seed, book=None, scope=None, n=DUEL_N, lv="mid") -> list:
    import random
    rnd = random.Random(seed)
    if src == "book":
        qs = [{**q, "kind": "book", "tag": "📚 Kitob testi"} for q in bduel_qs(bq_get(book), seed, n)]
        return hd_level(qs, lv, rnd)
    if scope:                                       # 🎯 tanlangan unitlar / kunlar / mavzu
        if scope["kind"] == "g":
            qs = [{**q, "kind": "gram", "tag": f"🧩 {q.get('src') or 'Grammatika'}"} for q in gduel_qs(hd_gram(scope["units"]), seed, n)]
            return hd_level(qs, lv, rnd)
        words = hd_words(scope["units"]) if scope["kind"] == "w" else [w for d_ in scope["days"] for w in kurs_day_words(scope["c"], d_)]
        extra = hd_story_qs(scope["units"], rnd) if scope["kind"] == "w" else []
    elif src == "gram" or (game == "gram" and src != "mix"):
        return hd_level([{**q, "kind": "gram", "tag": "🧩 Grammatika"} for q in gduel_qs(await gduel_pool(uid, sp), seed, n)], lv, rnd)
    else:
        words = await hd_words_old(src, uid, sp)
        extra = []                      # umumiy duel: grammatika va kitob savollari ham aralashadi
        if src == "mix":
            try:
                extra += [{**q, "kind": "gram", "tag": "🧩 Grammatika"} for q in gduel_qs(await gduel_pool(uid, sp), seed, n)]
            except Exception:
                pass
            try:
                books = [qz for qz in bq_load() if len(bduel_qs(qz, 1)) >= 5]
                if books:
                    qz = rnd.choice(books)
                    extra += [{**q, "kind": "book", "tag": f"📚 {qz['book_title']}"} for q in bduel_qs(qz, seed, n)]
            except Exception:
                pass
    games = HD_WORD_GAMES if game in ("mix", "gram") else [game]
    qs = []
    # so'zlar unitlar bo'yicha teng taqsimlanadi (bitta katta unit boshqalarini «yutib» yubormasin)
    by: dict = {}
    for w in words:
        by.setdefault(w.get("ref") or "", []).append(w)
    for v in by.values():
        rnd.shuffle(v)
    keys = sorted(by)
    rnd.shuffle(keys)
    pool = []
    while any(by[k] for k in keys):
        for k in keys:
            if by[k]:
                pool.append(by[k].pop())
    for i, w in enumerate(pool):
        if len(qs) >= n:
            break
        q = hd_word_q(rnd, w, words, games[i % len(games)]) or hd_word_q(rnd, w, words, "meaning")
        if q:
            qs.append(q)
    if extra:
        k = min(len(extra), n // (3 if scope else 2) if qs else n)       # hikoya savollari — duelning uchdan biri
        qs = rnd.sample(qs, min(len(qs), n - k)) + rnd.sample(extra, k)
    rnd.shuffle(qs)
    return hd_level(qs[:n], lv, rnd)


def _ints(v, lim=60) -> list:
    return [int(x) for x in re.findall(r"\d+", str(v or ""))][:lim]


def _bus(v, lim=60) -> list:
    """«11:5,11:6» → [(11,5),(11,6)]"""
    return [(int(a), int(b)) for a, b in re.findall(r"(\d+):(\d+)", str(v or ""))][:lim]


async def hd_warn(sp, scope) -> dict:
    """Raqib (taklif qabul qiluvchi) 50% dan kam ishlagan qismlar: {"n", "all", "names"} yoki None."""
    if not scope:
        return None
    low = []
    if scope["kind"] == "kurs":
        key = next((k for k, c in _kurs.items() if c is scope["c"]), None)
        op_ = await kurs_dpct(sp, key, scope["c"]) if key else {}
        low = [(f"{n}-kun", op_.get(n, 0)) for n in scope["days"] if op_.get(n, 0) < HD_PASS]
        tot = len(scope["days"])
    else:
        Po = await lg_prog(sp)
        X = await asyncio.to_thread(hd_index)
        low = [(f"{lg_bname(b)} · {X['units'].get((b, u), (f'{u}-unit',))[0]}", lg_upct(b, u, Po)) for b, u in scope["units"] if lg_upct(b, u, Po) < HD_PASS]
        tot = len(scope["units"])
    if not low:
        return None
    return {"n": len(low), "all": tot, "names": [f"{t} ({p}%)" for t, p in low[:3]], "pass": HD_PASS}


async def hd_scope(src, uid, sp, us, tp, ds):
    """Tanlangan qism → (scope, nomi). Istalgan kitob / unit / kun / mavzu tanlanadi (kim o'tgani faqat rang bilan ko'rsatiladi);
    hech narsa tanlanmasa — kamida bittangiz o'tgan qismlar."""
    if src == "kurs":
        key, c = await hd_kurs(uid, sp)
        if not c:
            raise FamError("IELTS kursiga hali hech kim yozilmagan.")
        days = [n for n in _ints(ds) if n in c["days"]]
        if not days:
            om, op_ = await kurs_dpct(uid, key, c), await kurs_dpct(sp, key, c)
            days = [n for n in sorted(c["days"]) if max(om.get(n, 0), op_.get(n, 0)) >= HD_PASS and c["days"][n].m["nw"] >= 4]
            if not days:
                raise FamError("Hali birorta kun o‘tilmagan — kunni pastdan tanlang.")
        if not ds:
            lab = "o‘tilgan hamma kunlar"
        elif len(days) == 1:
            lab = f"{days[0]}-kun: {(c['days'][days[0]].get('title') or '')[:50]}"
        else:
            lab = f"{_rng_lab(days)}-kun"
        return {"kind": "kurs", "c": c, "days": days}, f"🎓 IELTS · {lab}"
    if src not in ("lugat", "gram"):
        return None, ""
    kind = "g" if src == "gram" else "w"
    X = await asyncio.to_thread(hd_index)
    ok_ = lambda b, u: (b, u) in X["units"] and X["units"][(b, u)][2 if kind == "g" else 1]
    Pm, Po = await lg_prog(uid), await lg_prog(sp)
    seen = lambda b, u: max(lg_upct(b, u, Pm), lg_upct(b, u, Po)) >= HD_PASS
    if tp:
        t = HD_TOP.get(tp)
        if not t or t[2] != kind or not X["topics"].get(tp):
            raise FamError("Mavzu topilmadi.")
        allu = X["topics"][tp]
        units = [k for k in allu if seen(*k)] or allu           # avval o'tilganlari; hech biri o'tilmagan bo'lsa — hammasi
        return {"kind": kind, "units": units}, f"🏷 {t[1]}"
    units = [k for k in _bus(us) if ok_(*k)]
    if _bus(us) and not units:
        raise FamError("Bu unitda duel uchun savol yo‘q — boshqa unitni tanlang.")
    if units:
        bs = sorted({b for b, _ in units})
        if len(units) == 1:
            lab = f"{lg_bname(bs[0])} · {X['units'][units[0]][0]}"
        elif len(bs) == 1:
            lab = f"{lg_bname(bs[0])} · {_rng_lab([u for _, u in units])}-unit"
        else:
            lab = f"{len(units)} ta unit · {len(bs)} ta darslik"
        return {"kind": kind, "units": units}, ("📖 " if kind == "w" else "🧩 ") + lab
    units = [k for k in X["units"] if ok_(*k) and seen(*k)]
    if not units:
        raise FamError("Hali birorta unit o‘tilmagan — darslik va unitni pastdan tanlang.")
    return {"kind": kind, "units": units}, ("📖 " if kind == "w" else "🧩 ") + "o‘tilgan hamma unitlar"


# ---------- 🏅 Reyting (ELO) · 🏆 haftalik turnir ----------
def elo_step(R, N, a, b, w):
    """Bitta duel natijasi bo'yicha reyting: kutilganidan yaxshi o'ynasa — ko'proq ball (kuchliroqni yutish qimmatroq)."""
    if w is None:
        return
    ra, rb = R.get(a, ELO0), R.get(b, ELO0)
    ea = 1 / (1 + 10 ** ((rb - ra) / 400))
    sa = 1.0 if w == a else 0.0 if w == b else 0.5
    ka, kb = (40 if N.get(x, 0) < 10 else 24 for x in (a, b))
    R[a], R[b] = ra + ka * (sa - ea), rb + kb * ((1 - sa) - (1 - ea))
    N[a], N[b] = N.get(a, 0) + 1, N.get(b, 0) + 1


async def elo_table(upto=None, lg="en"):
    """Tugagan duellar bo'yicha reyting — har til kursiniki alohida (baza o'zgarmaguncha db.fetch keshida turadi)."""
    R, N = {}, {}
    for r in await db.fetch("SELECT id, a, b, course, data FROM kurs_duel_match WHERE state='done' ORDER BY id"):
        if upto is not None and r["id"] >= upto:
            break
        if duel_lg(r["course"]) != lg:
            continue
        elo_step(R, N, r["a"], r["b"], _dj(r).get("winner"))
    return R, N


def elo_lvl(r) -> str:
    return "🌱 Yangi" if r < 950 else "⚔️ Jangchi" if r < 1050 else "🛡 Usta" if r < 1150 else "🏅 Chempion" if r < 1250 else "👑 Afsona"


async def duel_ref_save(m, d, w):
    """📊 Unit / kun bo'yicha statistika: har bir o'yinchi — savollar, to'g'ri javoblar, duellar, g'alabalar."""
    qs = json.loads(m["qs"])
    if not any(q.get("ref") for q in qs):
        return
    for u in (m["a"], m["b"]):
        ans = d.get("ans", {}).get(str(u)) or []
        if not any(ans):
            continue
        agg: dict = {}
        for i, q in enumerate(qs):
            if q.get("ref"):
                a = ans[i] if i < len(ans) else None
                x = agg.setdefault(q["ref"], [0, 0])
                x[0] += 1
                x[1] += 1 if a and a.get("ok") else 0
        for rk, (n_, ok_) in agg.items():
            await db.execute("INSERT INTO duel_ref(user_id, rk, n, ok, duels, wins) VALUES(?, ?, ?, ?, 1, ?) ON CONFLICT(user_id, rk) DO UPDATE SET "
                             "n=duel_ref.n+excluded.n, ok=duel_ref.ok+excluded.ok, duels=duel_ref.duels+1, wins=duel_ref.wins+excluded.wins",
                             u, rk, n_, ok_, 1 if w == u else 0)


async def hd_tour(uid) -> dict:
    """🏆 Haftalik turnir (siz + do'stlar, 3+ kishi): har juftlikning shu haftadagi BIRINCHI duel natijasi — g'alaba 3, durang 1."""
    ids = [uid] + friends_of(uid)[:11]
    if len(ids) < 3:
        return None

    async def calc(a, b):
        res: dict = {}
        for r in await db.fetch("SELECT a, b, course, data FROM kurs_duel_match WHERE state='done' AND created>=? AND created<=? ORDER BY id",
                                d_iso(a), d_iso(b) + "T99"):
            if duel_lg(r["course"]) != "en":
                continue
            pr = tuple(sorted((r["a"], r["b"])))
            if pr in res or r["a"] not in ids or r["b"] not in ids:
                continue
            res[pr] = _dj(r).get("winner")
        tb = {m: {"id": m, "name": member_name(m), "p": 0, "w": 0, "d": 0, "l": 0} for m in ids}
        for (x, y), w in res.items():
            if w in (x, y):
                lo = y if w == x else x
                tb[w]["p"] += 3
                tb[w]["w"] += 1
                tb[lo]["l"] += 1
            elif w == 0:
                for z in (x, y):
                    tb[z]["p"] += 1
                    tb[z]["d"] += 1
        return res, sorted(tb.values(), key=lambda z: (-z["p"], -z["w"], z["name"]))
    wa, wb = week_bounds(today())
    res, table = await calc(wa, wb)
    _, last = await calc(wa - timedelta(days=7), wb - timedelta(days=7))
    pairs = []
    for i, x in enumerate(ids):
        for y in ids[i + 1:]:
            pr = tuple(sorted((x, y)))
            pairs.append({"a": x, "b": y, "an": member_name(x), "bn": member_name(y), "played": pr in res, "w": res.get(pr)})
    champ = last[0] if last and last[0]["p"] > 0 and (len(last) < 2 or last[0]["p"] > last[1]["p"]) else None
    return {"table": table, "pairs": pairs, "left": sum(1 for p in pairs if not p["played"]), "total": len(pairs),
            "from": d_iso(wa), "to": d_iso(wb), "champ": champ and {"id": champ["id"], "name": champ["name"]}}


async def hd_info(uid, sp) -> dict:
    """Tanlov ekrani uchun: darsliklar va unitlar (sizning va raqib %), mavzular, IELTS kunlari, zaif joylar, statistika."""
    X = await asyncio.to_thread(hd_index)
    Pm, Po = await lg_prog(uid), await lg_prog(sp)
    books = []
    for b, bk in sorted(_lg.items()):
        us = [(u, X["units"][(b, u)]) for u in sorted(bk["units"]) if (b, u) in X["units"]]
        if not us:
            continue
        it = {"b": b, "t": lg_bname(b), "s": bk["series"], "w": any(v[1] for _, v in us), "g": any(v[2] for _, v in us), "nu": len(us)}
        # hamma kitobning unitlari — istalganini tanlash mumkin (foizlar: siz · raqib)
        it["u"] = [[u, v[0][:52], lg_upct(b, u, Pm), lg_upct(b, u, Po), (1 if v[1] else 0) + (2 if v[2] else 0)] for u, v in us]
        books.append(it)
    tops = []
    for k, lab, kind, _rx in HD_TOPICS:
        us = X["topics"].get(k) or []
        if not us:
            continue
        op_ = [x for x in us if lg_upct(x[0], x[1], Po) >= HD_PASS]
        both = [x for x in op_ if lg_upct(x[0], x[1], Pm) >= HD_PASS]
        tops.append({"k": k, "t": lab, "kind": kind, "n": len(us), "open": len(op_), "both": len(both),
                     "me": sum(1 for x in us if lg_upct(x[0], x[1], Pm) >= HD_PASS),
                     "from": sorted({lg_bname(b) for b, _ in op_})[:3]})
    kd = None
    key, c = await hd_kurs(uid, sp)
    if c:
        pm, po = await kurs_dpct(uid, key, c), await kurs_dpct(sp, key, c)
        kd = {"days": [[n, ((c["days"][n].get("title") or "")[:60]), pm.get(n, 0), po.get(n, 0)] for n in sorted(c["days"]) if c["days"][n].m["nw"] >= 4]}
    rows = [dict(r) for r in await db.fetch("SELECT rk, n, ok, duels, wins FROM duel_ref WHERE user_id=?", uid)]
    weak = sorted((r for r in rows if r["n"] >= 3 and r["ok"] / r["n"] < 0.75), key=lambda r: (r["ok"] / r["n"], -r["n"]))
    stats = sorted(rows, key=lambda r: (-r["duels"], -r["n"]))[:8]
    return {"lg": books, "topics": tops, "kurs": kd, "pass": HD_PASS,
            "weak": [{"rk": r["rk"], "acc": round(100 * r["ok"] / r["n"])} for r in weak[:12]],
            "stats": [{**r, "label": hd_ref_label(r["rk"]), "acc": round(100 * r["ok"] / max(1, r["n"]))} for r in stats]}


@api
async def f_hduel(request, body):
    """⚔️ Duel markazi: ?vs&src&game&b&us&tp&ds&n&lv — manba, qism (unit / kun / mavzu), o'yin, savollar soni, qiyinlik.
    O'yin o'zi — umumiy duel tizimida (jonli / kim birinchi / chaqiruv)."""
    uid = request["uid"]
    sp = duel_opp(uid, request.query.get("vs") or body.get("vs"))
    if not sp:
        raise FamError("Duel uchun do‘st kerak — 👥 Do‘stlar bo‘limidan taklif havolasini yuboring.")
    g = lambda k: str((request.query.get(k) if request.method == "GET" else body.get(k)) or "")
    src = g("src") if g("src") in HD_SRC else "mix"
    game = g("game") if g("game") in HD_GAME else "mix"
    if src == "gram":
        game = "gram"
    elif src in ("lugat", "kurs") and game == "gram":
        game = "mix"
    book = g("b") or None
    n = int(g("n")) if g("n").isdigit() and int(g("n")) in HD_NS else DUEL_N
    lv = g("lv") if g("lv") in HD_LV else "mid"
    us, tp, ds = g("us"), g("tp"), g("ds")
    key = f"hub:{src}:{game}" + (f":{book}" if src == "book" and book else "")
    title = f"{HD_SRC[src]} · {HD_GAME[game]}"
    scope, cfg, note = None, None, ""
    if request.method == "POST" and str(body.get("action") or "") == "invite":
        label = ""
        if src == "book":
            if book in (None, ""):
                raise FamError("Kitobni tanlang.")
            title = f"📚 {bq_get(book)['book_title']}"
            label = title
        elif src == "mix":
            label = "🎲 Umumiy · hamma manbadan"
        else:
            scope, label = await hd_scope(src, uid, sp, us, tp, ds)
        if len(await hd_make(src, game, uid, sp, 1, book, scope, n, lv)) < 5:
            raise FamError("Bu tanlov bo‘yicha savollar yetarli emas — boshqa qism, manba yoki o‘yinni tanlang.")
        cfg = {"req": {"src": src, "game": game, "b": book or "", "us": us, "tp": tp, "ds": ds, "n": n, "lv": lv},
               "label": label, "lv": lv, "n": n, "qt": HD_LV[lv][1], "at": round(n * HD_LV[lv][2])}
        note = f"{label} · {n} savol · {HD_LV[lv][0]}"
        warn = await hd_warn(sp, scope)
        if warn:                       # ⚠️ qabul qiluvchi bu qismlarni hali 50% ishlamagan — taklifda va bot xabarida aytiladi
            cfg["warn"] = warn
            note += (f"\n⚠️ Siz bu unitdan hali {HD_PASS}% ishlamagansiz — shunda ham qabul qilasizmi?" if warn["all"] == 1
                     else f"\n⚠️ Siz bu qismlarning {warn['n']} tasini hali {HD_PASS}% ishlamagansiz — shunda ham qabul qilasizmi?")

    async def mk(seed, mode):
        qs_ = await hd_make(src, game, uid, sp, seed, book, scope, n, lv)
        try:
            await aud_warm({q["pk"] for q in qs_ if q.get("say") and q.get("pk")}, request.app.get("fam_bot"))
        except Exception:
            log.exception("duel audio tayyorlash")
        return qs_
    x = await duel_api(request, body, uid, sp, key, "hub:%", mk, title, cfg=cfg, note=note)
    if request.method == "GET" and not request.query.get("m") and not request.query.get("lite"):
        books = []
        for i, qz in enumerate(bq_load()):
            if len(bduel_qs(qz, 1)) >= 5:
                books.append({"b": i, "title": qz["book_title"]})
        # 🏅 umumiy reyting — barcha duellar (kurs, lug'at, kitob, markaz): ELO + g'alabalar
        wins: dict = {}
        for r in await db.fetch("SELECT a, b, course, data FROM kurs_duel_match WHERE state='done'"):
            w_ = _dj(r).get("winner")
            if w_ and duel_lg(r["course"]) == "en":
                wins[w_] = wins.get(w_, 0) + 1
        R, N = await elo_table()
        top = sorted((m for m in R if N.get(m) and (m == uid or can_see(uid, m))), key=lambda m: -R[m])[:10]          # 🌍 umumiy TOP-10 + siz + do'stlar
        who = list(dict.fromkeys(top + [uid] + friends_of(uid)[:30]))
        board = [{"id": m, "name": member_name(m), "wins": wins.get(m, 0), "r": round(R.get(m, ELO0)), "n": N.get(m, 0), "lvl": elo_lvl(R.get(m, ELO0)),
                  "fr": m in _friends.get(uid, set())} for m in who]
        x.update({"src_list": HD_SRC, "game_list": HD_GAME, "books": books, "lv_list": {k: v[0] for k, v in HD_LV.items()}, "n_list": HD_NS,
                  "board": sorted(board, key=lambda y: (-y["r"], -y["wins"])), "tour": await hd_tour(uid),
                  **await hd_info(uid, sp)})
    return x


async def aud_warm(names, bot=None):
    """🎧 Duel audiosini oldindan tayyorlash: ro'yxatdagi paketlar (.json + .m4a) diskda eskirgan / yo'q bo'lsa — kanaldan fonda yuklanadi."""
    if not names:
        return
    for (course, name), info in (await aud_registered()).items():
        if name.rsplit(".", 1)[0] in names and not aud_is_current(course, name, info):
            aud_schedule(course, name, info, bot or _AUD.get("bot"))


def duel_view(course) -> str:
    """Duel qaysi sahifaga tegishli: hub (Duel markazi) · kurs · lg (lug'at/grammatika) · book (kitob testi)."""
    return "hub" if course.startswith("hub:") else "book" if course.startswith("bk:") else "lg" if course.startswith(("lg:", "gr:")) else "kurs"


@api
async def f_duel_inbox(request, body):
    """📬 Duel qutisi — ilova ochiq turganda har ~3 s: menga kelgan takliflar / chaqiruvlar va boshlangan jonli duellar (hamma turdagi).
    POST {action: accept|decline, match} — qaysi sahifada bo'lishidan qat'i nazar qabul qilish.
    POST {action: decline_all, dry?} — menga kelgan hamma javobsiz taklif va chaqiruvlarni birdan rad etish (dry — faqat soni va ismlar)."""
    uid = request["uid"]
    t = duel_clock()
    if request.method == "POST":
        if body.get("action") == "decline_all":
            return await duel_decline_all(uid, bool(body.get("dry")))
        m = await db.fetchrow("SELECT a, b, course FROM kurs_duel_match WHERE id=?", int(body.get("match") or 0))
        if not m or uid not in (m["a"], m["b"]):
            raise FamError("Duel topilmadi.", 404)
        x = await duel_api(request, body, uid, m["a"] if uid == m["b"] else m["b"], m["course"], m["course"], None)
        return {**x, "view": duel_view(m["course"]), "course": m["course"]}
    rows = await db.fetch("SELECT id FROM kurs_duel_match WHERE (b=? AND state IN ('invite', 'async')) OR ((a=? OR b=?) AND state='live') ORDER BY id DESC LIMIT 8",
                          uid, uid, uid)
    items = []
    for r in rows:
        m, d = await duel_load(r["id"])
        if m["state"] == "async" and (str(uid) in d.get("st", {}) or str(uid) in d.get("fin", {})):
            continue
        if m["state"] not in ("invite", "async", "live") or (m["state"] != "live" and m["b"] != uid):
            continue
        x = duel_pub(m, d, uid, t)
        cf = x.get("cfg") or {}
        items.append({"id": m["id"], "state": m["state"], "mode": m["mode"], "mode_t": x["mode_t"], "from_name": x["from_name"], "op_name": x["op_name"],
                      "mine": x["mine"], "label": cf.get("label") or (f"📚 {x['book']}" if x.get("book") else "") or (f"{LG_DUEL[duel_lg(m['course'])][0]} {LG_DUEL[duel_lg(m['course'])][1]} tili dueli" if duel_lg(m["course"]) in LG_DUEL else ""), "warn": cf.get("warn"),
                      "expires": x.get("expires"), "view": duel_view(m["course"]), "course": m["course"], "says": x.get("says")})
    return {"now": t, "items": items}


async def duel_decline_all(uid, dry=False) -> dict:
    """🚫 Menga kelgan, hali boshlamagan taklif va chaqiruvlar (hamma turdagi) birdan rad etiladi.
    O'zim yuborganlarim, boshlagan / o'ynab bo'lganlarim va jonli duellarga tegilmaydi."""
    rows = await db.fetch("SELECT id FROM kurs_duel_match WHERE b=? AND a<>? AND state IN ('invite', 'async') ORDER BY id DESC LIMIT 300", uid, uid)
    n, who, me = 0, [], str(uid)
    for r in rows:
        async with _duel_locks.setdefault(r["id"], asyncio.Lock()):
            m, d = await duel_load(r["id"])
            if m["state"] not in ("invite", "async") or me in (d.get("st") or {}) or me in (d.get("fin") or {}):
                continue
            n += 1
            who.append(member_name(m["a"]))
            if not dry:
                m["state"] = "declined"
                await duel_save(m, d)
    return {"ok": True, "n": n, "names": list(dict.fromkeys(who))}


def duel_opp(uid, v=None):
    """⚔️ Duel raqibi: tanlangan do'st (vs); bo'lmasa — haftalik raqib yoki birinchi do'st."""
    others = [x for x in friends_of(uid) if can_meet(uid, x)]
    try:
        v = int(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        v = None
    if v in others:
        return v
    sp = _pint((_KV or {}).get(f"kdvs:{uid}"), "raqib", 0, 10**15)
    return sp if sp in others else (others[0] if others else None)


async def duel_api(request, body, uid, sp, key, like, make_qs, title="", cfg=None, note="", who=None):
    """Umumiy duel API: kurs so'zlari (key=kurs) yoki kitob testi (key='bk:<nom>'). like — ro'yxat uchun course LIKE."""
    t = duel_clock()
    if request.method == "GET":
        if request.query.get("m"):
            m, d = await duel_load(request.query["m"])
            if uid not in (m["a"], m["b"]) or not _like(m["course"], like):
                raise FamError("Bu duel sizniki emas.", 403)
            return duel_pub(m, d, uid, t)
        rows = await db.fetch("SELECT id FROM kurs_duel_match WHERE course LIKE ? AND (a=? OR b=?) AND state IN ('invite', 'live', 'async') ORDER BY id DESC LIMIT 6",
                              like, uid, uid)
        open_ = []
        for r in rows:
            m, d = await duel_load(r["id"])
            if m["state"] in ("invite", "live", "async"):
                open_.append(duel_pub(m, d, uid, t))
        if request.query.get("lite"):          # kutish paytidagi tez-tez so'rov: faqat ochiq duellar (tarix, hafta, kitoblar ro'yxatisiz)
            return {"now": t, "open": open_}
        hist = []
        for r in await db.fetch("SELECT * FROM kurs_duel_match WHERE course LIKE ? AND (a=? OR b=?) AND state='done' ORDER BY id DESC LIMIT 5", like, uid, uid):
            r = dict(r)
            d = _dj(r)
            sc = duel_scores(r, d)
            oth = r["b"] if r["a"] == uid else r["a"]
            cf = d.get("cfg") or {}
            hist.append({"id": r["id"], "mode": r["mode"], "mode_t": DUEL_MODES[r["mode"]], "winner": d.get("winner"), "me": sc.get(str(uid), 0),
                         "op": sc.get(str(oth), 0), "op_id": oth if can_see(uid, oth) else None, "op_name": seen_name(uid, oth), "at": r["created"][:10], "book": duel_book(r),
                         "label": cf.get("label") or "", "req": cf.get("req")})
        return {"now": t, "open": open_, "hist": hist, "week": await duel_week(uid, like), "op_name": member_name(sp), "vs": sp,
                "people": [{"id": x, "name": member_name(x), "on": pres_one(x)["on"]}
                           for x in dict.fromkeys(([sp] if sp else []) + (who if who is not None else [y for y in friends_of(uid) if can_meet(uid, y)])[:15])], "invite": invite_link(uid)}
    act = str(body.get("action") or "")
    if act == "invite":
        mode = str(body.get("mode") or "ball")
        if mode not in DUEL_MODES:
            raise FamError("Noma’lum duel turi.")
        if not can_meet(uid, sp):
            raise FamError("Bu a’zo bilan duel o‘ynab bo‘lmaydi.", 403)
        # avvalgi ochiq taklif (ikkalasi orasida) bekor qilinadi
        for r in await db.fetch("SELECT id FROM kurs_duel_match WHERE course LIKE ? AND a=? AND state='invite'", like, uid):
            await db.execute("UPDATE kurs_duel_match SET state='cancel' WHERE id=?", r["id"])
        import random
        seed = random.randint(1, 10 ** 9)
        qs = await make_qs(seed, mode)
        lv_ = (cfg or {}).get("lv") or "mid"
        for q in qs:                      # ⏱ har savolga o'z vaqti — ikkala o'yinchi uchun bir xil
            q["t"] = duel_qtime(q, lv_)
        d = {"created_t": t, "ans": {str(uid): [None] * len(qs), str(sp): [None] * len(qs)}}
        if cfg:
            cfg["at"] = max(20, round(sum(q["t"] for q in qs) * 0.65))      # 📨 chaqiruvning umumiy vaqti — savollarga qarab
            d["cfg"] = cfg
        st = "async" if mode == "async" else "invite"
        if mode == "async":
            d["st"] = {}
        mid = await db.insert("INSERT INTO kurs_duel_match(course, a, b, mode, seed, qs, state, created, data) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
                              key, uid, sp, mode, seed, json.dumps(qs, ensure_ascii=False), st, now().isoformat(timespec="seconds"), json.dumps(d))
        if (await notify_cfg()).get("duel"):
            bot = request.app.get("fam_bot")
            if bot:
                kb = None
                if BASE_URL:
                    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⚔️ Qabul qilish", web_app=WebAppInfo(url=f"{BASE_URL}/app"))]])
                txt = (f"⚔️ <b>{esc(member_name(uid))}</b> sizni duelga chaqirdi: {esc(note)} ({DUEL_MODES[mode]})" if note
                       else duel_bot_text(member_name(uid), mode, title=title))
                await _notify(bot, sp, txt, kb)
        m, d = await duel_load(mid)
        return duel_pub(m, d, uid, t)
    m, d = await duel_load(body.get("match"))
    if uid not in (m["a"], m["b"]) or not _like(m["course"], like):
        raise FamError("Bu duel sizniki emas.", 403)
    lock = _duel_locks.setdefault(m["id"], asyncio.Lock())
    async with lock:
        m, d = await duel_load(m["id"])
        t = duel_clock()
        me = str(uid)
        if act == "accept":
            if m["state"] != "invite" or uid != m["b"]:
                raise FamError("Taklif endi amal qilmaydi." if m["state"] in ("expired", "cancel") else "Bu taklifni qabul qila olmaysiz.")
            m["state"] = "live"
            d.update({"qi": 0, "qs_t": [t + DUEL_START], "win": [None] * len(json.loads(m["qs"]))})
        elif act in ("decline", "cancel"):
            if m["state"] not in ("invite", "async"):
                raise FamError("Duel allaqachon boshlangan.")
            m["state"] = "declined" if act == "decline" else "cancel"
        elif act == "to_async":
            if m["state"] != "invite" or uid != m["a"]:
                raise FamError("Bu taklifni chaqiruvga aylantirib bo‘lmaydi.")
            m["state"], m["mode"] = "async", "async"
            d["st"] = {}
            await db.execute("UPDATE kurs_duel_match SET mode='async' WHERE id=?", m["id"])
        elif act == "start":
            if m["state"] != "async":
                raise FamError("Chaqiruv tugagan.")
            d.setdefault("st", {}).setdefault(me, t)
        elif act == "answer":
            qi, ch = int(body.get("qi", -1)), int(body.get("choice", -1))
            qs = json.loads(m["qs"])
            if not 0 <= qi < len(qs) or not 0 <= ch < len(qs[qi]["opts"]):
                raise FamError("Noto‘g‘ri javob.")
            ok = ch == qs[qi]["a"]
            if m["state"] == "async":
                s0 = d.get("st", {}).get(me)
                if s0 is None or me in d.get("fin", {}):
                    raise FamError("Chaqiruv tugagan.")
                if t - s0 > _dat(d) + 1:
                    duel_async_fin(d, me, s0 + _dat(d))
                elif d["ans"][me][qi] is None:
                    d["ans"][me][qi] = {"c": ch, "ok": ok, "t": round(t - s0, 2), "at": t}
                    if all(d["ans"][me]):
                        duel_async_fin(d, me, t)
            elif m["state"] == "live":
                if qi != d["qi"] or t < d["qs_t"][qi]:
                    raise FamError("Bu savol yopilgan.", 409)
                q0 = d["qs_t"][qi]
                if d["ans"][me][qi] is None and t < q0 + _qtq(d, qs[qi]) and not (m["mode"] == "first" and d["win"][qi] is not None):
                    d["ans"][me][qi] = {"c": ch, "ok": ok, "t": round(t - q0, 2), "at": t}
                    if m["mode"] == "first" and ok and d["win"][qi] is None:
                        d["win"][qi] = uid
            else:
                raise FamError("Duel tugagan.")
        elif act == "finish":
            if m["state"] == "async" and me in d.get("st", {}) and me not in d.get("fin", {}):
                last = max([x["at"] for x in d["ans"][me] if x] or [d["st"][me]])
                duel_async_fin(d, me, last)
        else:
            raise FamError("Noma’lum amal.")
        duel_tick(m, d, t)
        if m["state"] == "done":
            await duel_finish(m, d)
        await duel_save(m, d)
        x = duel_pub(m, d, uid, t)
        if m["state"] == "done" and d.get("coins", {}).get(me):
            x["coins"] = {"got": d["coins"][me], "items": [{"amount": d["coins"][me], "note": "⚔️ Duel"}], "balance": await coin_balance(uid, m["course"])}
        return x


# @@@ KITOB @@@
# ---------------------------- 📚 Kitobxonlik (oila botidan ko'chirilgan, ochiq bot uchun moslashtirilgan) ----------------------------
# Har kim o'z kitoblarini yuritadi (o'qilmoqda / o'qimoqchi / o'qilgan, bet, mutolaa, xulosa, iqtiboslar, testlar, duel);
# boshqalarning nima o'qiyotgani va qaysi betga yetgani hammaga ko'rinadi (bloklanganlardan tashqari, 🔒 shaxsiy kitoblar — nomisiz).
# Kutubxona: «Ustoz tavsiyasi» — umumiy (admin to'ldiradi); «Mening kutubxonam», «Qarzga olingan», 🛒 sotib olish — har kimniki o'zi.
import functools


def _person(uid, v) -> int:
    """So'rovdagi odam: berilmasa — o'zi; boshqa a'zo — faqat bir-birini ko'ra oladiganlar (blok yo'q)."""
    if v in (None, "", "me"):
        return uid
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise FamError("Kim ekanini tanlang.")
    if v != uid and not can_see(uid, v):
        raise FamError("Bu a’zoning ma’lumotlari sizga ochiq emas.", 403)
    return v


def can_edit_person(uid, person) -> bool:
    return uid == person


def can_view(uid, x) -> bool:
    return x == uid or can_see(uid, x)


def can_see_book(uid, b) -> bool:
    """Kitob (nomi, beti, xulosasi): o'ziniki; boshqaniki — shaxsiy bo'lmasa va bir-birini bloklamagan bo'lsa."""
    return b["user_id"] == uid or (not b["private"] and can_see(uid, b["user_id"]))


async def audit(*_a, **_k):
    """Oila botidagi o'zgarishlar jurnali bu botda yo'q."""
    return None


# === family.py:2999-3111
_CYR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяўқғҳ",
                ["a", "b", "v", "g", "d", "e", "yo", "j", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f", "x", "ts", "ch", "sh",
                 "sh", "", "i", "", "e", "yu", "ya", "o", "q", "g", "h"]))
_CYR.update({"ö": "o", "ğ": "g", "ş": "sh", "ç": "ch"})        # yangi alifbo (2027): Ö, Ğ, Ş, Ç — hozirgi O‘, G‘, Sh, Ch bilan bir xil tanilsin


def cur_alpha(t) -> str:
    """Yangi alifboda (Ö, Ğ, Ş, Ç) yozilgan kitob nomi/muallif — bazada hozirgi alifboda saqlanadi."""
    t = str(t or "")
    for a_, b_ in (("Ö", "O‘"), ("ö", "o‘"), ("Ğ", "G‘"), ("ğ", "g‘"), ("Ş", "Sh"), ("ş", "sh"), ("Ç", "Ch"), ("ç", "ch")):
        t = t.replace(a_, b_)
    return t


def book_key(t) -> str:
    """Kitob nomini solishtirish uchun: kirill → lotin, tutuq belgilari, tinish belgilari, raqamli boshlanish, katta-kichik harf farqi yo'qoladi."""
    t = "".join(_CYR.get(ch, ch) for ch in str(t or "").lower())
    t = re.sub(r"^\s*\d+\s*[.)]\s+", "", t)
    t = re.sub(r"[‘’ʻʼ`´'\"«»“”]", "", t)
    t = re.sub(r"[^\w\s]", " ", t)
    return " ".join(t.split())


def _norm_t(t) -> str:
    return book_key(t)


@functools.lru_cache(maxsize=20000)
def _vol_nums(k: str) -> frozenset:
    return frozenset(re.findall(r"\d+", k))


@functools.lru_cache(maxsize=20000)
def _bkey(t: str) -> str:
    return book_key(t)


def book_sim(a, b, aa=None, ab=None) -> float:
    """0..1 — ikki kitob bir xilmi. Jild/qism raqamlari farq qilsa — boshqa kitob; mualliflar aniq boshqa bo'lsa — boshqa kitob."""
    return _book_sim(str(a or ""), str(b or ""), str(aa or ""), str(ab or ""))


@functools.lru_cache(maxsize=200000)
def _book_sim(a, b, aa, ab) -> float:
    # Tezlik: kutubxona sahifasi yuzlab kitobni bir-biri bilan solishtiradi. Natija xotirada saqlanadi,
    # nomlar umuman o'xshamasa (difflib'ning tez yuqori chegarasi 0.86 dan past) — og'ir hisob qilinmaydi.
    from difflib import SequenceMatcher
    ka, kb = _bkey(a), _bkey(b)
    if not ka or not kb or _vol_nums(ka) != _vol_nums(kb):
        return 0.0
    if ka == kb:
        r = 1.0
    elif 2 * min(len(ka), len(kb)) / (len(ka) + len(kb)) < 0.86 and not (min(len(ka), len(kb)) >= 6 and (ka in kb or kb in ka)):
        r = 0.0   # uzunliklar juda farq qiladi — o'xshashlik 0.86 ga yetmaydi (difflib real_quick_ratio)
    else:
        sm = SequenceMatcher(None, ka, kb)
        r = sm.real_quick_ratio()
        if r >= 0.86:
            r = sm.quick_ratio()
            if r >= 0.86:
                r = sm.ratio()
    if ka != kb and min(len(ka), len(kb)) >= 6 and (ka in kb or kb in ka):
        r = max(r, 0.9)
    if aa and ab:
        xa, xb = _bkey(aa), _bkey(ab)
        if xa and xb and SequenceMatcher(None, xa, xb).ratio() < 0.5 and not (xa in xb or xb in xa):
            r = min(r, 0.6)
    return r


class _SimIndex:
    """Tez o'xshash kitob qidirish: har kitob uning so'zlari (3+ harf) va to'liq kaliti bo'yicha indekslanadi —
    faqat umumiy so'zi bor kitoblar book_sim bilan solishtiriladi (yuzlab kitobda ham bir zumda)."""
    def __init__(self, rows):
        self.rows = list(rows)
        self.by_word: dict = {}
        self._nw = []
        for i, r in enumerate(self.rows):
            ws = [w for w in set(_bkey(str(r["title"] or "")).split()) if len(w) >= 3]
            self._nw.append(len(ws))
            for w in ws:
                self.by_word.setdefault(w, []).append(i)
        self._pref: dict = {}
        for w, L in self.by_word.items():
            if len(w) >= 5:
                self._pref.setdefault(w[:4], []).append((w, L))

    def _cands(self, title):
        """Nomzodlar: umumiy so'zlari (to'liq yoki 4 harfli boshi bo'yicha) yetarli bo'lganlar. 0.86 o'xshashlik uchun
        so'zlarning kamida yarmi mos kelishi kerak — qolganlari og'ir solishtirishsiz tashlab yuboriladi."""
        k = _bkey(str(title or ""))
        words = [w for w in set(k.split()) if len(w) >= 3]
        if not words:
            return list(range(len(self.rows))) if k else []
        hits: dict = {}
        for w in words:
            ids = set(self.by_word.get(w, ()))
            if len(w) >= 5:                                       # imlo xatosi: so'z boshi bo'yicha ham
                ids.update(i for ww, L in self._pref.get(w[:4], ()) if ww != w for i in L)
            for i in ids:
                hits[i] = hits.get(i, 0) + 1
        need = max(1, -(-len(words) // 2))
        return sorted(i for i, n in hits.items() if n >= need and self._nw[i] <= 2 * len(words) + 1)

    def match(self, title, author=None, limit=0.86):
        return [self.rows[i] for i in self._cands(title) if book_sim(title, self.rows[i]["title"], author, self.rows[i]["author"]) >= limit]

    def first(self, title, author=None, limit=0.86):
        for i in self._cands(title):
            r = self.rows[i]
            if book_sim(title, r["title"], author, r["author"]) >= limit:
                return r
        return None


# === family.py:2995 LIB_LISTS
LIB_LISTS = {"ustoz": "Ustoz Muhammadali Eshonqulov tavsiyasi", "home": "Mening kutubxonam", "borrowed": "Qarzga olingan kitoblar"}
# 🤝 borrowed — boshqalarniki (qarzga olingan): place = kimniki, returned = qaytarilgan sana


# === family.py:1854 norms_of
async def norms_of(person) -> dict:
    r = await db.fetchrow("SELECT * FROM norms WHERE user_id=?", person) or {}
    return {"quran_pages": r.get("quran_pages") or 0, "qazo_per_day": r.get("qazo_per_day") or 0,
            "qazo_total": r.get("qazo_total") or 0, "quran_start": r.get("quran_start") or 1, "book_pages": r.get("book_pages") or 0}


# === family.py:1860 AUDIO_MIN_PER_PAGE
AUDIO_MIN_PER_PAGE = 2      # 🎧 audio kitob: shuncha daqiqa eshitish = 1 bet (maktab boti bilan bir xil)


# === family.py:1863 audio_eq
def audio_eq(mins) -> int:
    return (int(mins or 0) + AUDIO_MIN_PER_PAGE // 2) // AUDIO_MIN_PER_PAGE


# === family.py:1867 book_daily
async def book_daily(person) -> dict:
    """{kun: o'sha kuni barcha kitoblardan o'qilgan betlar} — bitta so'rov bilan (uzoq davr statistikasi uchun).
    🎧 audio kitobda yozuvlar daqiqada — betga aylantiriladi (2 daqiqa = 1 bet)."""
    rows = await db.fetch("SELECT id, start_page, fmt FROM books WHERE user_id=?", person)
    starts = {r["id"]: r["start_page"] or 0 for r in rows}
    audio = {r["id"] for r in rows if r["fmt"] == "audio"}
    out: dict = {}
    if not starts:
        return out
    prev = dict(starts)
    for r in await db.fetch("SELECT l.book_id, l.day, l.page FROM book_log l JOIN books b ON b.id = l.book_id WHERE b.user_id=? "
                            "ORDER BY l.book_id, l.day", person):
        inc = max(0, r["page"] - prev.get(r["book_id"], 0))
        prev[r["book_id"]] = max(prev.get(r["book_id"], 0), r["page"])
        if inc and r["book_id"] in audio:
            inc = audio_eq(inc)
        if inc:
            out[r["day"]] = out.get(r["day"], 0) + inc
    return out


# === family.py:10901 book_daily_one
async def book_daily_one(bid) -> dict:
    """Bitta kitob: {kun: o'sha kuni o'qilgan betlar}."""
    b = await db.fetchrow("SELECT start_page FROM books WHERE id=?", bid)
    prev, out = (b or {}).get("start_page") or 0, {}
    for r in await db.fetch("SELECT day, page FROM book_log WHERE book_id=? ORDER BY day", bid):
        inc = max(0, r["page"] - prev)
        prev = max(prev, r["page"])
        if inc:
            out[r["day"]] = inc
    return out


# === family.py:1888 book_pages_between
async def book_pages_between(person, a: date, b: date) -> int:
    """Shu kunlarda barcha kitoblardan o'qilgan betlar."""
    m = await book_daily(person)
    return sum(v for k, v in m.items() if d_iso(a) <= k <= d_iso(b))


# === family.py:1899 _book_calc
def _book_calc(b: dict, base_today: int) -> dict:
    """O'qilayotgan kitob: qolgan bet, muddatgacha kuniga kerakli bet, haqiqiy sur'at, taxminiy tugash."""
    t = today()
    pages, cur = b["pages"] or 0, b["current"] or 0
    left = max(0, pages - cur) if pages else None
    out = {"left": left, "today_read": max(0, cur - base_today), "need_per_day": None, "days_left": None, "overdue": False,
           "pace": None, "eta": None, "state": None, "pct": round(100 * cur / pages) if pages else None}
    if b["due"] and left is not None:
        due = d_parse(b["due"])
        days_left = (due - t).days + 1
        out["days_left"] = days_left
        if days_left <= 0:
            out["overdue"] = left > 0
        else:
            out["need_per_day"] = -(-left // days_left)
    if b["started"]:
        spent = max(1, (t - d_parse(b["started"])).days + 1)
        read = cur - (b["start_page"] or 0)
        if read > 0:
            out["pace"] = round(read / spent, 1)
            if left:
                out["eta"] = d_iso(t + timedelta(days=int(-(-left // max(0.1, read / spent))) - 1))
        if b["due"] and pages:
            due = d_parse(b["due"])
            total_days = max(1, (due - d_parse(b["started"])).days + 1)
            plan = (b["start_page"] or 0) + (pages - (b["start_page"] or 0)) * min(spent, total_days) / total_days
            out["state"] = "ahead" if cur >= plan + 1 else ("behind" if cur < plan - 1 else "ontrack")
    return out


# === family.py:1929 books_of
async def books_of(person) -> dict:
    rows = await db.fetch("SELECT * FROM books WHERE user_id=? ORDER BY id", person)
    t = d_iso(today())
    base = {}
    if rows:
        for r in await db.fetch("SELECT book_id, page FROM book_log WHERE book_id IN (SELECT id FROM books WHERE user_id=?) AND day < ? "
                                "ORDER BY day", person, t):
            base[r["book_id"]] = r["page"]
    out = {"reading": [], "want": [], "done": []}
    for b in rows:
        x = {k: b[k] for k in ("id", "title", "author", "pages", "current", "status", "started", "due", "finished", "rating")}
        x["fmt"] = b["fmt"] or ""
        x["link"] = b.get("link") or ""
        x["private"] = bool(b["private"])
        x["created"] = (b["created_at"] or "")[:10]
        x["has_notes"] = bool(b["summary"])
        x["author"] = x["author"] or ""
        if b["status"] == "reading":
            x.update(_book_calc(b, base.get(b["id"], b["start_page"] or 0)))
        out[b["status"] if b["status"] in out else "want"].append(x)
    out["done"].sort(key=lambda x: x["finished"] or "", reverse=True)
    return out


# === family.py:2094 _book_row
async def _book_row(uid, bid):
    b = await db.fetchrow("SELECT * FROM books WHERE id=?", int(bid))
    if not b:
        raise FamError("Kitob topilmadi.", 404)
    if not can_edit_person(uid, b["user_id"]):
        raise FamError("Faqat o‘z kitoblaringizni o‘zgartirasiz.", 403)
    return b


# === family.py:2103 _book_day_pages
async def _book_day_pages(bid, d: date) -> int:
    rows = await db.fetch("SELECT day, page FROM book_log WHERE book_id=? AND day <= ? ORDER BY day DESC LIMIT 2", bid, d_iso(d))
    if not rows or rows[0]["day"] != d_iso(d):
        return 0
    prev = rows[1]["page"] if len(rows) > 1 else ((await db.fetchrow("SELECT start_page FROM books WHERE id=?", bid)) or {}).get("start_page") or 0
    return max(0, rows[0]["page"] - prev)


# === family.py:2111 _log_page
async def _log_page(bid, page):
    await db.execute("INSERT INTO book_log(book_id, day, page) VALUES(?, ?, ?) ON CONFLICT(book_id, day) DO UPDATE SET page=excluded.page",
                     bid, d_iso(today()), page)


# === family.py:2116 _book_set_day
async def _book_set_day(b, d: date, val: int) -> dict:
    """✏️ O'tgan kun: shu kitobdan o'sha kuni o'qilgan bet (audio — daqiqa) `val` bo'ladi.
    book_log — yig'ma bet: o'sha kundan keyingi yozuvlar ham farq qadar suriladi, books.current ham."""
    bid, di = b["id"], d_iso(d)
    rows = await db.fetch("SELECT day, page FROM book_log WHERE book_id=? ORDER BY day", bid)
    before = max([b["start_page"] or 0] + [r["page"] for r in rows if r["day"] < di])
    at = next((r["page"] for r in rows if r["day"] == di), None)
    old = max(0, at - before) if at is not None else 0
    delta = val - old
    if b["pages"]:
        delta = min(delta, b["pages"] - (b["current"] or 0))
    if delta:
        await db.execute("UPDATE book_log SET page = page + ? WHERE book_id=? AND day > ?", delta, bid, di)
        await db.execute("INSERT INTO book_log(book_id, day, page) VALUES(?, ?, ?) ON CONFLICT(book_id, day) DO UPDATE SET page=excluded.page",
                         bid, di, before + old + delta)
        cur = max(0, (b["current"] or 0) + delta)
        done = bool(b["pages"]) and cur >= b["pages"]
        last = (await db.fetchrow("SELECT MAX(day) AS m FROM book_log WHERE book_id=?", bid) or {}).get("m") or di
        await db.execute("UPDATE books SET current=?, status=?, finished=? WHERE id=?", cur, "done" if done else b["status"],
                         (b["finished"] or last) if done else b["finished"], bid)
    return {"day": di, "pages": old + delta, "delta": delta}


# === family.py:2139 _book_history
async def _book_history(b) -> list:
    """Kitobning kunlik yozuvlari (yangisi birinchi): [{day, pages}]."""
    return [{"day": k, "pages": v} for k, v in sorted((await book_daily_one(b["id"])).items(), reverse=True)]


# === family.py:2144 f_book
@api
async def f_book(request, body):
    """{user, title, author, pages, status: reading|want, current, due} — yangi; {id, page} — qaysi betga yetdi;
    {id, start, due, pages} — o'qishni boshlash; {id, finish}; {id, delete}; {id, title, author, pages, due} — tahrir."""
    uid = request["uid"]
    t = d_iso(today())
    if body.get("id"):
        b = await _book_row(uid, body["id"])
        if body.get("delete"):
            lg = [dict(x) for x in await db.fetch("SELECT day, page FROM book_log WHERE book_id=?", b["id"])]
            qs = [dict(x) for x in await db.fetch("SELECT text, page, created_at FROM book_quotes WHERE book_id=?", b["id"])]
            await audit(uid, "delete", "book", b["id"], b["title"], {"row": b, "children": {"log": lg, "quotes": qs}})
            await sys.modules["oila_sync"].del_book(uid, b)           # 🔗 oila botida ham o‘chsin
            await db.execute("DELETE FROM books WHERE id=?", b["id"])
            await db.execute("DELETE FROM book_log WHERE book_id=?", b["id"])
            await db.execute("DELETE FROM book_quotes WHERE book_id=?", b["id"])
            return {"ok": True}
        if body.get("history") or "day_pages" in body:     # ✏️ kitobning o'tgan kunlari — Menejer (oila) / bosh koordinator (maktab)
            if b["user_id"] != uid:
                raise FamError("Faqat o‘z kitobingizni tuzatasiz.", 403)
            if "day_pages" in body:
                d = _date(body.get("day"))
                if d > today():
                    raise FamError("Kelajakdagi kunni yozib bo‘lmaydi.")
                if d < today() - timedelta(days=800):
                    raise FamError("Sana juda eski.")
                r = await _book_set_day(b, d, _pint(body.get("day_pages"), "Bet", 0, 20000, 0))
                await audit(uid, "edit", "book", b["id"], f"{b['title']}: {r['day']} — {r['pages']}")
                b = await db.fetchrow("SELECT * FROM books WHERE id=?", b["id"])
            return {"ok": True, "days": await _book_history(b), "current": b["current"], "pages": b["pages"], "status": b["status"],
                    "started": b["started"], "fmt": b["fmt"], "today": d_iso(today())}
        if set(body) <= {"id", "private"}:          # 🔒 shaxsiy: maktabdagi «Ustozlar nima o'qiyapti»da nomi ko'rinmaydi (betlari hisobga kiradi)
            await db.execute("UPDATE books SET private=? WHERE id=?", 1 if body.get("private") else None, b["id"])
            return {"ok": True}
        if "page" in body:
            page = _pint(body.get("page"), "Bet", 0, 20000, 0)
            if b["pages"] and page > b["pages"]:
                page = b["pages"]
            done = bool(b["pages"]) and page >= b["pages"]
            await db.execute("UPDATE books SET current=?, status=?, finished=? WHERE id=?", page, "done" if done else b["status"],
                             t if done else b["finished"], b["id"])
            await _log_page(b["id"], page)
            if done and request.app.get("fam_bot"):
                for other in [x for x in sorted(_friends.get(uid, set())) if can_see(x, uid)]:
                    await _notify(request.app["fam_bot"], other, f"📗 {esc(member_name(b['user_id']))} «{esc(b['title'])}» kitobini o‘qib tugatdi!")
            return {"ok": True, "done": done}
        if body.get("finish"):
            await db.execute("UPDATE books SET status='done', finished=?, current=COALESCE(pages, current) WHERE id=?", t, b["id"])
            if b["pages"]:
                await _log_page(b["id"], b["pages"])
            return {"ok": True}
        if body.get("start"):
            pages = _pint(body.get("pages"), "Kitob necha bet", 1, 20000, b["pages"])
            due = d_iso(_date(body["due"])) if body.get("due") else None
            if due and due < t:
                raise FamError("Tugatish sanasi bugundan oldin bo‘lmasin.")
            await db.execute("UPDATE books SET status='reading', started=?, due=?, pages=?, current=0, start_page=0 WHERE id=?", t, due, pages, b["id"])
            return {"ok": True}
        title = cur_alpha(" ".join(str(body.get("title") or "").split()))[:150]
        if len(title) < 2:
            raise FamError("Kitob nomini yozing.")
        author = cur_alpha(" ".join(str(body.get("author") or "").split()))[:100]
        pages = _pint(body.get("pages"), "Kitob necha bet", 1, 20000, None)
        if b["status"] == "reading" and not pages:
            raise FamError("O‘qilayotgan kitobning necha betligini yozing.")
        if pages and b["current"] and pages < b["current"]:
            raise FamError(f"Siz {b['current']}-betgacha o‘qigansiz — kitob undan kam bo‘lmasin.")
        due = d_iso(_date(body["due"])) if body.get("due") and b["status"] == "reading" else (b["due"] if b["status"] == "reading" and "due" not in body else None)
        fin = b["finished"]
        if b["status"] == "done" and body.get("finished"):
            fd = _date(body["finished"])
            if fd > today():
                raise FamError("Tugatilgan sana kelajakda bo‘lmasin.")
            fin = d_iso(fd)
        if not body.get("force"):
            d_ = await book_dupes(b["user_id"], title, author or None, exclude=b["id"])
            if d_:
                raise _dupe_error(d_)
        await db.execute("UPDATE books SET title=?, author=?, pages=?, due=?, finished=? WHERE id=?", title, author or None, pages, due, fin, b["id"])
        if "fmt" in body and (body.get("fmt") == "audio") != (b["fmt"] == "audio"):       # 📖 ↔ 🎧 — faqat hali bet/daqiqa yozilmagan kitobda
            if (b["current"] or 0) > (b["start_page"] or 0):
                raise FamError("Bu kitob bo‘yicha bet/daqiqa yozilgan — turini o‘zgartirib bo‘lmaydi. Yangi kitob sifatida qo‘shing.")
            await db.execute("UPDATE books SET fmt=? WHERE id=?", "audio" if body.get("fmt") == "audio" else None, b["id"])
        if "private" in body:
            await db.execute("UPDATE books SET private=? WHERE id=?", 1 if body.get("private") else None, b["id"])
        await audit(uid, "edit", "book", b["id"], title, before=b, after=await db.fetchrow("SELECT * FROM books WHERE id=?", b["id"]))
        return {"ok": True}
    person = _person(uid, body.get("user"))
    if not can_edit_person(uid, person):
        raise FamError("Faqat o‘zingizga kitob qo‘shasiz.", 403)
    title = cur_alpha(" ".join(str(body.get("title") or "").split()))[:150]
    if len(title) < 2:
        raise FamError("Kitob nomini yozing.")
    author = cur_alpha(" ".join(str(body.get("author") or "").split()))[:100]
    status = body.get("status") if body.get("status") in ("reading", "want", "done") else "reading"
    pages = _pint(body.get("pages"), "Kitob necha bet", 1, 20000, None)
    if status == "reading" and not pages:
        raise FamError("Audio kitob necha daqiqaligini yozing." if body.get("fmt") == "audio" else
                       "Kitob necha betligini yozing — kuniga qancha o‘qish kerakligi shundan hisoblanadi.")
    cur = _pint(body.get("current"), "Hozirgi bet", 0, 20000, 0) if status == "reading" else 0
    if pages and cur > pages:
        raise FamError("Hozirgi bet kitob betidan ko‘p bo‘lmasin.")
    due = d_iso(_date(body["due"])) if body.get("due") and status == "reading" else None
    if due and due < t:
        raise FamError("Tugatish sanasi bugundan oldin bo‘lmasin.")
    if not body.get("force"):
        d_ = await book_dupes(person, title, author or None)
        if d_:
            raise _dupe_error(d_)
    bid = await db.insert("INSERT INTO books(user_id, title, author, pages, current, start_page, status, started, due, finished, created_at, private, fmt) "
                          "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id", person, title, author or None, pages, cur, cur, status,
                          t if status == "reading" else None, due, t if status == "done" else None, now().strftime("%Y-%m-%d %H:%M"),
                          1 if body.get("private") else None, "audio" if body.get("fmt") == "audio" else None)
    if status == "reading":
        await _log_page(bid, cur)
    return {"ok": True, "id": bid}


# === family.py:3114 BOOK_ST
BOOK_ST = {"reading": "o‘qilmoqda", "want": "o‘qimoqchi", "done": "o‘qilgan"}


# === family.py:3117 book_dupes
async def book_dupes(person, title, author=None, exclude=None, limit=0.86) -> list:
    out = []
    for r in await db.fetch("SELECT id, title, author, status, pages FROM books WHERE user_id=?", person):
        if exclude and r["id"] == exclude:
            continue
        sc = book_sim(title, r["title"], author, r["author"])
        if sc >= limit:
            out.append({"id": r["id"], "title": r["title"], "author": r["author"] or "", "status": r["status"], "status_name": BOOK_ST.get(r["status"], ""),
                        "score": round(sc, 2)})
    return sorted(out, key=lambda x: -x["score"])


# === family.py:3129 _dupe_error
def _dupe_error(d):
    x = d[0]
    return FamError(f"Bu kitob ro‘yxatingizda bor: «{x['title']}» ({x['status_name']}).", 409, {"dupes": d})


# === family.py:3134 f_book_check
@api
async def f_book_check(request, body):
    """Kitob nomi yozilayotganda: o'zida bor-yo'qligi va oila kutubxonasi / tavsiyalardan tayyor ma'lumot (muallif, bet)."""
    uid = request["uid"]
    person = _person(uid, request.query.get("user"))
    title, author = request.query.get("title") or "", request.query.get("author") or ""
    ex = int(request.query.get("id")) if str(request.query.get("id") or "").isdigit() else None
    if len(book_key(title)) < 3:
        return {"dupes": [], "suggest": []}
    dupes = await book_dupes(person, title, author or None, ex)
    k = book_key(title)
    sug, seen = [], set()
    rows = [("lib", r["title"], r["author"], r["pages"], r["list"]) for r in await db.fetch("SELECT title, author, pages, list FROM library")]
    rows += [("book", r["title"], r["author"], r["pages"], None) for r in await db.fetch("SELECT title, author, pages FROM books WHERE user_id != ?", person)]
    for src, t_, a_, p_, lst in rows:
        kk = book_key(t_)
        if kk in seen:
            continue
        from difflib import SequenceMatcher
        sc = 1.0 if kk.startswith(k) else SequenceMatcher(None, k, kk[:len(k) + 4]).ratio()
        if sc >= 0.75:
            seen.add(kk)
            sug.append({"title": t_, "author": a_ or "", "pages": p_, "src": {"ustoz": "Ustoz tavsiyasi", "home": "Oila kutubxonasi"}.get(lst, "Turmush o‘rtog‘ingizda"),
                        "score": sc})
    sug.sort(key=lambda x: -x["score"])
    return {"dupes": dupes, "suggest": sug[:5]}


# === family.py:3162 _lib_parse
def _lib_parse(line: str):
    line = re.sub(r"^\s*(?:\d{1,3}\s*[.)]\s*|[-•*·]+\s*)", "", line.replace("\t", " — ")).strip()
    if not line:
        return None
    pages = None
    m = re.search(r"[(\[,]?\s*(\d{2,5})\s*(?:bet|b\.|sahifa)\s*[)\]]?\s*$", line, re.I)
    if m:
        pages = int(m.group(1))
        line = line[:m.start()].strip(" ,;-–—")
    parts = re.split(r"\s+[—–-]\s+|\s*\|\s*", line, maxsplit=1)
    title = " ".join(parts[0].split()).strip(" .,;")
    if len(title) < 2:
        return None
    return title[:150], (" ".join(parts[1].split()).strip(" .,;")[:100] if len(parts) > 1 else ""), pages


# === family.py:3178 f_library
@api
async def f_library(request, body):  # oila kutubxonasi — qarindosh-a'zo faqat ko'radi (boshqalarning o'qishi ko'rinmaydi)
    uid = request["uid"]
    books = [dict(b) for b in await db.fetch("SELECT user_id, title, author, status, private FROM books") if can_see_book(uid, b)]
    allr = [r for r in await db.fetch("SELECT * FROM library ORDER BY pos, id") if r["list"] == "ustoz" or r["created_by"] == uid]
    home_rows = [r for r in allr if r["list"] == "home"]
    ustoz_rows = [r for r in allr if r["list"] == "ustoz"]
    bix, hix, uix = _SimIndex(books), _SimIndex(home_rows), _SimIndex(ustoz_rows)
    out = {}
    for lst in LIB_LISTS:
        rows = [r for r in allr if r["list"] == lst]
        items = []
        for r in rows:
            who = {}
            for b in bix.match(r["title"], r["author"]):
                if can_view(uid, b["user_id"]):          # kim nimani o'qiyotgani — faqat ko'ra oladiganlar
                    who[str(b["user_id"])] = b["status"]
            hm = hix.first(r["title"], r["author"]) if lst != "home" else None
            us = uix.first(r["title"], r["author"]) if lst != "ustoz" else None
            items.append({"id": r["id"], "title": r["title"], "author": r["author"] or "", "pages": r["pages"], "note": r["note"] or "",
                          "place": r["place"] or "", "who": who, "by": r["created_by"], "can_del": (adm_on(request, uid) if r["list"] == "ustoz" else r["created_by"] == uid),
                          "created": (r["created_at"] or "")[:10], "pos": r["pos"] or 0, "returned": r["returned"] or "",
                          "can_edit": r["list"] != "ustoz" or adm_on(request, uid), "home": bool(hm) if lst != "home" else None, "home_place": (hm["place"] or "") if hm else "",
                          "home_id": hm["id"] if hm else None, "ustoz": bool(us) if lst != "ustoz" else None, "ustoz_id": us["id"] if us else None})
        out[lst] = items
    prog = {}
    for u in [uid]:
        w = [x["who"].get(str(u)) for x in out.get("ustoz", [])]
        prog[str(u)] = {"done": w.count("done"), "reading": w.count("reading"), "want": w.count("want"), "total": len(w),
                        "pct": round(w.count("done") * 100 / len(w)) if w else 0}
    return {"lists": LIB_LISTS, **out, "can_edit": adm_on(request, uid), "ustoz_progress": prog,
            "home_denied": False,
            "ustoz_home": sum(1 for x in out.get("ustoz", []) if x["home"])}


# === family.py:3219 f_suggest
@api
async def f_suggest(request, body):
    """Yozayotganda tavsiya: ?kind=author|source|spec|project&q= — oldin kiritilganlardan (ikkalangizniki), eng ko'p ishlatilgani oldinda."""
    uid = request["uid"]
    kind = request.query.get("kind") or "author"
    q = book_key(request.query.get("q") or "")
    cnt: dict = {}
    disp: dict = {}
    def add(v):
        v = " ".join(str(v or "").split())
        if len(v) < 2:
            return
        k = book_key(v)
        cnt[k] = cnt.get(k, 0) + 1
        disp.setdefault(k, v)
    if kind == "author":
        for r in await db.fetch("SELECT author, user_id, private FROM books WHERE author IS NOT NULL"):
            if can_see_book(uid, r):
                add(r["author"])
        for r in await db.fetch("SELECT author FROM library WHERE author IS NOT NULL AND (list='ustoz' OR created_by=?)", uid):
            add(r["author"])
    elif kind == "place":
        for r in await db.fetch("SELECT place FROM library WHERE place IS NOT NULL AND list=? AND created_by=?", request.query.get("list") or "home", uid):
            add(r["place"])
    else:
        return {"items": []}
    def score(k):
        if not q:
            return (0, -cnt[k])
        words = k.split()
        if k.startswith(q):
            return (0, -cnt[k])
        if any(w.startswith(q) for w in words):
            return (1, -cnt[k])
        if q in k:
            return (2, -cnt[k])
        return None
    out = [(score(k), k) for k in cnt]
    out = sorted((sc, k) for sc, k in out if sc is not None)
    return {"items": [{"value": disp[k], "n": cnt[k]} for _sc, k in out[:8]]}


# === family.py:3269 f_library_check
@api
async def f_library_check(request, body):
    """Kutubxonaga kitob yozilayotganda: shu ro'yxatda bor-yo'qligi va boshqa ro'yxat / kitoblardan tayyor variantlar (Ustoz tavsiyasi birinchi)."""
    uid = request["uid"]
    lst = request.query.get("list") if request.query.get("list") in LIB_LISTS else "home"
    title, author = request.query.get("title") or "", request.query.get("author") or ""
    k = book_key(title)
    if len(k) < 2:
        return {"dupes": [], "suggest": []}
    from difflib import SequenceMatcher
    dupes, sug, seen = [], [], set()
    for r in await db.fetch("SELECT * FROM library WHERE list='ustoz' OR created_by=? ORDER BY list, pos", uid):
        kk = book_key(r["title"])
        if r["list"] == lst:
            if book_sim(title, r["title"], author or None, r["author"]) >= 0.86 or (len(k) >= 4 and kk.startswith(k)):
                dupes.append({"id": r["id"], "title": r["title"], "author": r["author"] or "", "place": r["place"] or ""})
            continue
        sc = 1.0 if kk.startswith(k) or k in kk else SequenceMatcher(None, k, kk[:len(k) + 4]).ratio()
        if sc >= 0.72 and kk not in seen:
            seen.add(kk)
            sug.append({"title": r["title"], "author": r["author"] or "", "pages": r["pages"], "src": LIB_LISTS.get(r["list"], r["list"]), "score": sc + (0.01 if r["list"] == "ustoz" else 0)})
    for b in await db.fetch("SELECT title, author, pages, user_id, private FROM books"):
        if not can_see_book(uid, b):
            continue
        kk = book_key(b["title"])
        sc = 1.0 if kk.startswith(k) or k in kk else SequenceMatcher(None, k, kk[:len(k) + 4]).ratio()
        if sc >= 0.72 and kk not in seen:
            seen.add(kk)
            sug.append({"title": b["title"], "author": b["author"] or "", "pages": b["pages"], "src": f"{member_name(b['user_id'])}ning kitoblari", "score": sc})
    sug.sort(key=lambda x: -x["score"])
    return {"dupes": dupes[:3], "suggest": sug[:6]}


# === family.py:3300 f_library_save
@api
async def f_library_save(request, body):
    uid = request["uid"]
    if body.get("id"):
        r = await db.fetchrow("SELECT * FROM library WHERE id=?", int(body["id"]))
        if not r:
            raise FamError("Kitob topilmadi.", 404)
        if body.get("delete"):
            if not (adm_on(request, uid) if r["list"] == "ustoz" else r["created_by"] == uid):
                raise FamError("Kitobni kiritgan odam (Ustoz tavsiyasini — admin) o‘chiradi.", 403)
            await audit(uid, "delete", "library", r["id"], r["title"], {"row": r})
            await db.execute("DELETE FROM library WHERE id=?", r["id"])
            return {"ok": True}
        if "returned" in body and set(body) <= {"id", "returned"}:      # 🤝 qarzga olingan kitob egasiga qaytarildi / qaytarish bekor
            if r["created_by"] != uid or r["list"] != "borrowed":
                raise FamError("Faqat qarzga olingan kitobni belgilaysiz.", 403)
            await db.execute("UPDATE library SET returned=? WHERE id=?", d_iso(today()) if body.get("returned") else None, r["id"])
            await audit(uid, "edit", "library", r["id"], f"{r['title']}: {'qaytarildi' if body.get('returned') else 'qaytarish bekor'}")
            return {"ok": True}
        if body.get("edit"):
            if not (adm_on(request, uid) if r["list"] == "ustoz" else r["created_by"] == uid):
                raise FamError("Faqat o‘zingiz kiritgan kitobni o‘zgartirasiz.", 403)
            title = cur_alpha(" ".join(str(body.get("title") or "").split()))[:150]
            if len(title) < 2:
                raise FamError("Kitob nomini yozing.")
            for x in await db.fetch("SELECT id, title, author FROM library WHERE list=? AND id != ? AND (list='ustoz' OR created_by=?)", r["list"], r["id"], uid):
                if book_sim(title, x["title"], body.get("author"), x["author"]) >= 0.86 and not body.get("force"):
                    raise FamError(f"Bu ro‘yxatda shunday kitob bor: «{x['title']}».", 409, {"dupes": [{"id": x["id"], "title": x["title"]}]})
            await db.execute("UPDATE library SET title=?, author=?, pages=?, place=?, note=? WHERE id=?", title,
                             " ".join(str(body.get("author") or "").split())[:100] or None, _pint(body.get("pages"), "Bet", 1, 20000, None),
                             str(body.get("place") or "").strip()[:60] or None, str(body.get("note") or "").strip()[:300] or None, r["id"])
            await audit(uid, "edit", "library", r["id"], title, before=r, after=await db.fetchrow("SELECT * FROM library WHERE id=?", r["id"]))
            return {"ok": True}
        if body.get("want") or body.get("read"):
            person = _person(uid, body.get("user"))
            if not can_edit_person(uid, person):
                raise FamError("Faqat o‘zingizga qo‘shasiz.", 403)
            d_ = await book_dupes(person, r["title"], r["author"])
            if d_:
                raise _dupe_error(d_)
            st = "done" if body.get("read") else "want"
            await db.execute("INSERT INTO books(user_id, title, author, pages, current, start_page, status, finished, created_at) "
                             "VALUES(?, ?, ?, ?, ?, 0, ?, ?, ?)", person, r["title"], r["author"], r["pages"], r["pages"] or 0 if st == "done" else 0,
                             st, d_iso(today()) if st == "done" else None, now().strftime("%Y-%m-%d %H:%M"))
            return {"ok": True}
        title = cur_alpha(" ".join(str(body.get("title") or "").split()))[:150]
        if len(title) < 2:
            raise FamError("Kitob nomini yozing.")
        if not (adm_on(request, uid) if r["list"] == "ustoz" else r["created_by"] == uid):
            raise FamError("Faqat o‘zingiz kiritgan kitobni o‘zgartirasiz.", 403)
        await db.execute("UPDATE library SET title=?, author=?, pages=?, note=?, place=? WHERE id=?", title,
                         " ".join(str(body.get("author") or "").split())[:100] or None, _pint(body.get("pages"), "Bet", 1, 20000, None),
                         str(body.get("note") or "").strip()[:200] or None, str(body.get("place") or "").strip()[:60] or None, r["id"])
        return {"ok": True}
    lst = body.get("list")
    if lst not in LIB_LISTS:
        raise FamError("Ro‘yxatni tanlang.")
    if lst == "ustoz" and not adm_on(request, uid):
        raise FamError("Ustoz tavsiyasiga kitobni admin qo‘shadi.", 403)
    have = {_norm_t(r["title"]) for r in await db.fetch("SELECT title FROM library WHERE list=? AND (list='ustoz' OR created_by=?)", lst, uid)}
    pos = (await db.fetchrow("SELECT COALESCE(MAX(pos), 0) AS m FROM library WHERE list=?", lst))["m"] or 0
    if body.get("title") is not None and not body.get("text"):          # bitta kitob — forma orqali
        title = cur_alpha(" ".join(str(body.get("title") or "").split()))[:150]
        if len(title) < 2:
            raise FamError("Kitob nomini yozing.")
        if _norm_t(title) in have:
            raise FamError("Bu kitob ro‘yxatda bor.")
        await db.execute("INSERT INTO library(list, title, author, pages, place, pos, created_by, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                         lst, title, " ".join(str(body.get("author") or "").split())[:100] or None, _pint(body.get("pages"), "Bet", 1, 20000, None),
                         str(body.get("place") or "").strip()[:60] or None, pos + 1, uid, now().strftime("%Y-%m-%d %H:%M"))
        return {"ok": True, "added": 1, "skipped": 0}
    added, skipped = 0, 0
    for raw in str(body.get("text") or "").splitlines()[:500]:
        p_ = _lib_parse(raw)
        if not p_:
            continue
        if _norm_t(p_[0]) in have:
            skipped += 1
            continue
        have.add(_norm_t(p_[0])); pos += 1
        await db.execute("INSERT INTO library(list, title, author, pages, pos, created_by, created_at) VALUES(?, ?, ?, ?, ?, ?, ?)",
                         lst, p_[0], p_[1] or None, p_[2], pos, uid, now().strftime("%Y-%m-%d %H:%M"))
        added += 1
    if not added and not skipped:
        raise FamError("Kitoblarni yozing: har qatorda bitta.")
    return {"ok": True, "added": added, "skipped": skipped}


# === family.py:3389 BUY_PRIO
BUY_PRIO = {1: "Albatta kerak", 2: "Kerak", 3: "Keyinroq"}


# === family.py:3392 _buy_price
def _buy_price(v):
    if v in (None, ""):
        return None
    try:
        n = int(re.sub(r"[^\d]", "", str(v)) or 0)
    except ValueError:
        n = 0
    if not 0 < n <= 100_000_000:
        raise FamError("Narxni so‘mda yozing.")
    return n


# === family.py:3404 _buy_line
def _buy_line(line: str):
    """«Nomi — Muallif — 45 000 so‘m» → (nom, muallif, narx). Raqamli boshlanish, «(320 bet)» olib tashlanadi."""
    price = None
    m = re.search(r"[\s,;—–-]*(\d[\d\s]{2,})\s*(?:so[‘'’`ʻ]?m|sum|сўм|сум)\.?\s*$", line, re.I)
    if m:
        price = int(re.sub(r"\D", "", m.group(1)))
        line = line[:m.start()]
    p_ = _lib_parse(line)
    if not p_:
        return None
    return p_[0], p_[1], price


# === family.py:3417 _buy_flags
async def _buy_flags(rows, uid) -> dict:
    """Har bir kitob: uyda bormi (oila kutubxonasi), Ustoz tavsiyasidami, kim o'qigan/o'qiyapti."""
    lib = await db.fetch("SELECT id, list, title, author, place FROM library WHERE list='ustoz' OR created_by=?", uid)
    hix, uix = _SimIndex([x for x in lib if x["list"] == "home"]), _SimIndex([x for x in lib if x["list"] == "ustoz"])
    bix = _SimIndex([b for b in await db.fetch("SELECT user_id, title, author, status, private FROM books") if can_see_book(uid, b)])
    out = {}
    for r in rows:
        home = hix.first(r["title"], r["author"])
        ust = bool(uix.first(r["title"], r["author"]))
        who = {}
        for b in bix.match(r["title"], r["author"]):
            if b["user_id"] == uid or can_see(uid, b["user_id"]):
                who[str(b["user_id"])] = b["status"]
        out[r["id"]] = {"home": bool(home), "home_place": (home["place"] or "") if home else "", "ustoz": ust, "who": who}
    return out


# === family.py:3433 f_bookbuy
@api
async def f_bookbuy(request, body):
    uid = request["uid"]
    rows = await db.fetch("SELECT * FROM book_buy WHERE status='want' AND created_by=? ORDER BY prio, id DESC", uid)
    bought = await db.fetch("SELECT * FROM book_buy WHERE status='bought' AND created_by=? ORDER BY bought_at DESC, id DESC LIMIT 60", uid)
    fl = await _buy_flags(list(rows), uid)
    item = lambda r, f=None: {"id": r["id"], "title": r["title"], "author": r["author"] or "", "price": r["price"], "for_id": r["for_id"],
                              "prio": r["prio"] or 2, "shop": r["shop"] or "", "note": r["note"] or "", "by": r["created_by"],
                              "created": (r["created_at"] or "")[:10], "bought_at": (r["bought_at"] or "")[:10] or None, "bought_by": r["bought_by"],
                              "paid": r["paid"], "lib_id": r["lib_id"], "expense_id": r["expense_id"], **(f or {})}
    items = [item(r, fl.get(r["id"])) for r in rows]
    # Ustoz tavsiyasidan: uyda yo'q, ro'yxatda yo'q, hech kim o'qimagan — sotib olishga taklif
    lib = await db.fetch("SELECT * FROM library WHERE list='ustoz' OR created_by=? ORDER BY pos, id", uid)
    hix = _SimIndex([x for x in lib if x["list"] == "home"])
    dix = _SimIndex(await db.fetch("SELECT title, author FROM books WHERE user_id=? AND status IN ('done', 'reading')", uid))
    rix = _SimIndex(list(rows) + list(bought))
    sug = []
    for u in (x for x in lib if x["list"] == "ustoz"):
        if hix.first(u["title"], u["author"]) or rix.first(u["title"], u["author"]) or dix.first(u["title"], u["author"]):
            continue
        sug.append({"lib_id": u["id"], "title": u["title"], "author": u["author"] or "", "pages": u["pages"]})
        if len(sug) >= 8:
            break
    month = d_iso(today().replace(day=1))
    spent_m = sum(r["paid"] or 0 for r in bought if (r["bought_at"] or "") >= month)
    return {"items": items, "bought": [item(r) for r in bought], "prio": BUY_PRIO, "suggest": sug, "can_edit": True,
            "stats": {"count": len(items), "sum": sum(x["price"] or 0 for x in items), "no_price": sum(1 for x in items if not x["price"]),
                      "must": sum(1 for x in items if x["prio"] == 1), "must_sum": sum(x["price"] or 0 for x in items if x["prio"] == 1),
                      "at_home": sum(1 for x in items if x["home"]), "bought_month": sum(1 for r in bought if (r["bought_at"] or "") >= month),
                      "spent_month": spent_m}}


# === family.py:3465 f_bookbuy_save
@api
async def f_bookbuy_save(request, body):
    """{title, author, price, for_id, prio, shop, note, force} | {text} ro'yxat bilan | {from_lib: id} |
    {id, edit...} | {id, delete} | {id, buy: true, paid, to_home, to_expense, method, category, want} | {id, unbuy: true}"""
    uid = request["uid"]
    now_s = now().strftime("%Y-%m-%d %H:%M")
    want_rows = list(await db.fetch("SELECT id, title, author FROM book_buy WHERE status='want' AND created_by=?", uid))

    def fields():
        title = cur_alpha(" ".join(str(body.get("title") or "").split()))[:150]
        if len(title) < 2:
            raise FamError("Kitob nomini yozing.")
        fid = body.get("for_id")
        fid = None
        prio = int(body.get("prio")) if str(body.get("prio")) in ("1", "2", "3") else 2
        return (title, " ".join(str(body.get("author") or "").split())[:100] or None, _buy_price(body.get("price")), fid, prio,
                " ".join(str(body.get("shop") or "").split())[:80] or None, str(body.get("note") or "").strip()[:300] or None)

    async def dup_check(title, author, exclude=None):
        if body.get("force"):
            return
        for r in want_rows:
            if r["id"] != exclude and book_sim(title, r["title"], author, r["author"]) >= 0.86:
                raise FamError(f"«{r['title']}» sotib olish ro‘yxatida bor.", 409, {"dupes": [{"id": r["id"], "title": r["title"]}]})
        for h in await db.fetch("SELECT title, author, place FROM library WHERE list='home' AND created_by=?", uid):
            if book_sim(title, h["title"], author, h["author"]) >= 0.86:
                raise FamError(f"«{h['title']}» kutubxonangizda bor{' (📍 ' + h['place'] + ')' if h['place'] else ''}.", 409, {"home": True})

    if body.get("id"):
        r = await db.fetchrow("SELECT * FROM book_buy WHERE id=? AND created_by=?", int(body["id"]), uid)
        if not r:
            raise FamError("Kitob topilmadi.", 404)
        if body.get("delete"):
            await audit(uid, "delete", "bookbuy", r["id"], r["title"], {"row": r})
            await db.execute("DELETE FROM book_buy WHERE id=?", r["id"])
            return {"ok": True}
        if body.get("buy"):
            if r["status"] == "bought":
                raise FamError("Bu kitob allaqachon sotib olingan.")
            paid = _buy_price(body.get("paid")) if body.get("paid") not in (None, "") else r["price"]
            lib_id = exp_id = None
            if body.get("to_home", True):
                ex = next((h for h in await db.fetch("SELECT id, title, author FROM library WHERE list='home' AND created_by=?", uid)
                           if book_sim(r["title"], h["title"], r["author"], h["author"]) >= 0.86), None)
                if not ex:
                    pos = (await db.fetchrow("SELECT COALESCE(MAX(pos), 0) AS m FROM library WHERE list='home' AND created_by=?", uid))["m"] or 0
                    lib_id = await db.insert("INSERT INTO library(list, title, author, place, pos, created_by, created_at) VALUES('home', ?, ?, ?, ?, ?, ?) RETURNING id",
                                             r["title"], r["author"], " ".join(str(body.get("place") or "").split())[:60] or None, pos + 1, uid, now_s)
            if body.get("want") and not await book_dupes(uid, r["title"], r["author"]):
                await db.execute("INSERT INTO books(user_id, title, author, current, start_page, status, created_at) VALUES(?, ?, ?, 0, 0, 'want', ?)",
                                 uid, r["title"], r["author"], now_s)
            await db.execute("UPDATE book_buy SET status='bought', bought_by=?, bought_at=?, paid=?, lib_id=?, expense_id=? WHERE id=?",
                             uid, now_s, paid, lib_id, exp_id, r["id"])
            return {"ok": True, "home": bool(lib_id), "expense": bool(exp_id)}
        if body.get("unbuy"):
            if r["lib_id"]:
                await db.execute("DELETE FROM library WHERE id=? AND list='home' AND created_by=?", r["lib_id"], uid)
            await db.execute("UPDATE book_buy SET status='want', bought_by=NULL, bought_at=NULL, paid=NULL, lib_id=NULL, expense_id=NULL WHERE id=?", r["id"])
            return {"ok": True}
        f = fields()
        await dup_check(f[0], f[1], exclude=r["id"])
        await db.execute("UPDATE book_buy SET title=?, author=?, price=?, for_id=?, prio=?, shop=?, note=? WHERE id=?", *f, r["id"])
        await audit(uid, "edit", "bookbuy", r["id"], f[0], before=r, after=await db.fetchrow("SELECT * FROM book_buy WHERE id=?", r["id"]))
        return {"ok": True}
    if body.get("from_lib"):
        x = await db.fetchrow("SELECT * FROM library WHERE id=? AND (list='ustoz' OR created_by=?)", int(body["from_lib"]), uid)
        if not x:
            raise FamError("Kitob topilmadi.", 404)
        body = {"title": x["title"], "author": x["author"], "prio": body.get("prio") or 2, "force": body.get("force")}
    if body.get("text") is not None and body.get("title") is None:
        added, skipped = 0, 0
        for raw in str(body.get("text") or "").splitlines()[:300]:
            p_ = _buy_line(raw)
            if not p_:
                continue
            if any(book_sim(p_[0], r["title"], p_[1] or None, r["author"]) >= 0.86 for r in want_rows):
                skipped += 1
                continue
            await db.insert("INSERT INTO book_buy(title, author, price, prio, status, created_by, created_at) VALUES(?, ?, ?, 2, 'want', ?, ?) RETURNING id",
                            p_[0], p_[1] or None, p_[2], uid, now_s)
            want_rows.append({"id": 0, "title": p_[0], "author": p_[1]})
            added += 1
        if not added and not skipped:
            raise FamError("Kitoblarni yozing: har qatorda bitta.")
        return {"ok": True, "added": added, "skipped": skipped}
    f = fields()
    await dup_check(f[0], f[1])
    n = (await db.fetchrow("SELECT COUNT(*) AS n FROM book_buy WHERE status='want' AND created_by=?", uid))["n"]
    if n >= 500:
        raise FamError("Ro‘yxatda 500 ta kitob — avval keraksizlarini o‘chiring.")
    bid = await db.insert("INSERT INTO book_buy(title, author, price, for_id, prio, shop, note, status, created_by, created_at) "
                          "VALUES(?, ?, ?, ?, ?, ?, ?, 'want', ?, ?) RETURNING id", *f, uid, now_s)
    return {"ok": True, "id": bid}


# === family.py:4299 f_book_notes
@api
async def f_book_notes(request, body):
    uid = request["uid"]
    b = await db.fetchrow("SELECT * FROM books WHERE id=?", int(request.query.get("id") or 0))
    if not b:
        raise FamError("Kitob topilmadi.", 404)
    if not can_see_book(uid, b):
        raise FamError("Bu kitob sizga ochiq emas.", 403)
    qs = await db.fetch("SELECT id, text, page, created_at FROM book_quotes WHERE book_id=? ORDER BY id", b["id"])
    return {"id": b["id"], "title": b["title"], "author": b["author"] or "", "rating": b["rating"], "summary": b["summary"] or "",
            "quotes": [{"id": q["id"], "text": q["text"], "page": q["page"]} for q in qs], "can_edit": can_edit_person(uid, b["user_id"])}


# === family.py:4310 f_book_notes_save
@api
async def f_book_notes_save(request, body):
    """{id, rating?, summary?} | {id, quote, page?} | {quote_id, delete}"""
    uid = request["uid"]
    if body.get("quote_id"):
        q = await db.fetchrow("SELECT q.id, b.user_id FROM book_quotes q JOIN books b ON b.id = q.book_id WHERE q.id=?", int(body["quote_id"]))
        if not q or not can_edit_person(uid, q["user_id"]):
            raise FamError("Iqtibos topilmadi.", 404)
        await db.execute("DELETE FROM book_quotes WHERE id=?", q["id"])
        return {"ok": True}
    b = await db.fetchrow("SELECT * FROM books WHERE id=?", int(body.get("id") or 0))
    if not b:
        raise FamError("Kitob topilmadi.", 404)
    if not can_edit_person(uid, b["user_id"]):
        raise FamError("Faqat o‘z kitobingizga yozasiz.", 403)
    if body.get("quote") is not None:
        txt = str(body.get("quote") or "").strip()[:1000]
        if len(txt) < 3:
            raise FamError("Iqtibosni yozing.")
        await db.execute("INSERT INTO book_quotes(book_id, text, page, created_at) VALUES(?, ?, ?, ?)", b["id"], txt,
                         _pint(body.get("page"), "Bet", 1, 20000, None), now().strftime("%Y-%m-%d %H:%M"))
        return {"ok": True}
    rating = _pint(body.get("rating"), "Baho", 0, 5, b["rating"])
    summary = str(body.get("summary") if "summary" in body else (b["summary"] or "")).strip()[:3000]
    await db.execute("UPDATE books SET rating=?, summary=? WHERE id=?", rating or None, summary or None, b["id"])
    return {"ok": True}


# === family.py:10522 BQ_ERR_UZ
BQ_ERR_UZ = {"prompt length 3-500": "savol matnini yozing", "2-6 non-empty options": "2–6 ta variantni to‘ldiring", "correct must be list of option indexes": "to‘g‘ri variantni belgilang",
             "single needs exactly 1 correct": "bitta to‘g‘ri javobni belgilang", "multi needs >=2 correct": "kamida 2 ta to‘g‘ri javobni belgilang", "option >200 chars": "variant 200 belgidan oshmasin",
             "tf correct must be true/false": "To‘g‘ri yoki Noto‘g‘rini tanlang", "answers list required": "to‘g‘ri javobni yozing", "text/blank answers must be 1-4 words": "javob 1–4 so‘z bo‘lsin",
             "blank prompt must contain ___": "savolda bo‘sh joy (___) bo‘lsin", "number answer must be numeric": "javob son bo‘lsin", "order 3-6 items in CORRECT order": "3–6 band yozing",
             "match 3-6 [left,right] pairs": "3–6 juftlik yozing (chap — o‘ng)", "not an object": "savol noto‘g‘ri"}


# === family.py:10537 BQ_KINDS
BQ_KINDS = {"single", "multi", "tf", "text", "blank", "number", "order", "match"}


# === family.py:10631 bq_norm
def bq_norm(s) -> str:
    s = str(s or "").lower().replace("’", "'").replace("‘", "'").replace("ʻ", "'").replace("`", "'")
    s = re.sub(r"[^\w' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# === family.py:10700 f_bquiz
@api
async def f_bquiz(request, body):
    uid = request["uid"]
    Q = bq_load()
    if request.method == "GET":
        person = bq_who(uid, request.query.get("user"))
        if request.query.get("b") is not None:
            qz = bq_get(request.query["b"])
            tr = await bq_tries(person, bq_rkey(qz))
            if request.query.get("hist"):
                return {"b": int(request.query["b"]), "title": qz["book_title"], "user": person, "name": member_name(person), "tries": tr}
            mine = await db.fetchrow("SELECT COUNT(*) AS n FROM book_quiz_try WHERE user_id=? AND book=?", uid, bq_rkey(qz))
            seed = uid * 1009 + int((mine or {}).get("n") or 0) * 7919 + int(request.query["b"]) * 31 + int(time.time()) // 60   # har urinishda boshqa tartib
            return {"b": int(request.query["b"]), "title": qz["book_title"], "author": qz.get("book_author"), "n": len(qz["questions"]),
                    "cid": qz.get("cid"), "questions": bq_public(qz, seed)}
        mine = {}
        for r in await db.fetch("SELECT title, status FROM books WHERE user_id=?", person):
            mine[bq_key(r["title"])] = r["status"]
        res = {r["book"]: r for r in await db.fetch("SELECT book, best, total, tries, last_at FROM book_quiz WHERE user_id=?", person)}
        trs = {}
        for r in await db.fetch("SELECT book, score, total FROM book_quiz_try WHERE user_id=? ORDER BY id", person):
            trs.setdefault(r["book"], []).append(round(100 * r["score"] / (r["total"] or 1)))
        items = []
        for i, qz in enumerate(Q):
            by = qz.get("by")
            if qz.get("com") and by and by != uid and not can_see(uid, by):
                continue                                   # bloklangan a'zoning testi ko'rinmaydi
            k = bq_key(qz["book_title"])
            st = next((v for kk, v in mine.items() if kk == k or (len(k) > 5 and (k in kk or kk in k))), None)
            r = res.get(bq_rkey(qz))
            items.append({"b": i, "title": qz["book_title"], "author": qz.get("book_author") or "", "n": len(qz["questions"]), "status": st,
                          "best": r["best"] if r else None, "tries": r["tries"] if r else 0, "hist": trs.get(bq_rkey(qz), []), "cid": qz.get("cid"),
                          "com": bool(qz.get("com")), "by_name": member_name(by) if by else "", "mine": by == uid, "can_edit": bool(qz.get("cid")) and (by == uid or staff_on(request, uid))})
        items.sort(key=lambda x: (0 if x["status"] == "done" else 1 if x["status"] else 2, x["title"]))
        done = [x for x in items if x["best"] is not None]
        drafts = [{"id": r["id"], "title": r["book_title"], "n": len(_rjson(r["questions"], [])), "by": member_name(r["created_by"]) if r["created_by"] else ""}
                  for r in await db.fetch("SELECT id, book_title, questions, created_by FROM book_quiz_custom WHERE status='draft' ORDER BY id DESC LIMIT 60")
                  if r["created_by"] == uid or staff_on(request, uid)][:20]
        people = [uid] + ([person] if person != uid else [])
        return {"items": items, "done": len(done), "coins": await coin_balance(uid, ""), "perfect": sum(1 for x in done if x["best"] == x["n"]),
                "avg": round(100 * sum(x["best"] / x["n"] for x in done) / len(done)) if done else None, "user": person, "me": person == uid,
                "people": [{"id": x, "name": member_name(x)} for x in people], "drafts": drafts, "ai": ai_for(uid), "gen_left": await bq_gen_left(),
                "rules": "Birinchi urinish: har to‘g‘ri javob — 1 🪙, 18+ to‘g‘ri — +5, hammasi to‘g‘ri — +10. Qayta yechib natijani yaxshilasangiz — har yangi to‘g‘ri javob uchun 1 🪙 (kuniga 80 gacha). O‘zingiz tuzgan testga tanga berilmaydi.",
                "admin": adm_on(request, uid)}
    qz = bq_get(body.get("b"))
    ans = body.get("answers") or []
    if not isinstance(ans, list):
        ans = []
    oks = [bq_check(q, ans[i] if i < len(ans) else None) for i, q in enumerate(qz["questions"])]
    sc, n = sum(oks), len(oks)
    title, rk = qz["book_title"], bq_rkey(qz)
    old = await db.fetchrow("SELECT best, tries FROM book_quiz WHERE user_id=? AND book=?", uid, rk)
    at = now().isoformat(timespec="seconds")
    await db.execute("INSERT INTO book_quiz(user_id, book, best, total, tries, last_at) VALUES(?, ?, ?, ?, 1, ?) "
                     "ON CONFLICT(user_id, book) DO UPDATE SET best=CASE WHEN excluded.best > book_quiz.best THEN excluded.best ELSE book_quiz.best END, "
                     "total=excluded.total, tries=book_quiz.tries+1, last_at=excluded.last_at", uid, rk, sc, n, at)
    secs = _pint(body.get("secs"), "Vaqt", 0, 86400, 0) if body.get("secs") not in (None, "") else None
    await db.execute("INSERT INTO book_quiz_try(user_id, book, score, total, secs, at) VALUES(?, ?, ?, ?, ?, ?)", uid, rk, sc, n, secs, at)
    key = await coin_any_key(uid)
    got = []
    room = BQ_CAP - await coins_today(uid, key, ("bquiz",))
    if qz.get("by") == uid:
        room = 0                                       # o'z testiga tanga yo'q
    awards = []
    if not old:
        awards.append((sc, f"🧠 «{title}»: {sc}/{n} to‘g‘ri"))
        if sc == n:
            awards.append((10, "💯 Kitob testi xatosiz"))
        elif sc >= round(n * 0.9):
            awards.append((5, "🎯 Kitob testi 90%+"))
    elif sc > old["best"]:
        awards.append((sc - old["best"], f"📈 «{title}»: natija yaxshilandi ({old['best']} → {sc})"))
        if sc == n:
            awards.append((5, "💯 Endi xatosiz!"))
    for amt, note in awards:
        amt = min(amt, room)
        if amt > 0:
            room -= await coin(uid, key, "bquiz", None, amt, note, got)
    if awards and room <= 0 and not got:
        got.append({"amount": 0, "note": "✍️ O‘zingiz tuzgan test — tanga berilmaydi" if qz.get("by") == uid else f"Bugungi kitob testi tangalari limiti ({BQ_CAP}) to‘ldi"})
    return {"ok": True, "score": sc, "total": n, "best": max(sc, old["best"] if old else 0), "first": not old, "tries": await bq_tries(uid, rk),
            "res": [{"ok": o, "answer": bq_answer(q)} for o, q in zip(oks, qz["questions"])], "coins": await coins_out(uid, key, got)}


# === family.py:10812 f_bquiz_gen
@api
async def f_bquiz_gen(request, body):
    """SI kitob matnidan 20 savollik test tuzadi → qoralama (ko'rib chiqib e'lon qilinadi)."""
    uid = request["uid"]
    title = str(body.get("title") or "").strip()[:160]
    author = str(body.get("author") or "").strip()[:120]
    text = str(body.get("text") or "").strip()
    if not title:
        raise FamError("Kitob nomini yozing.")
    if len(text) < 600:
        raise FamError("Matn juda qisqa — kamida 1 sahifa (600+ belgi) konspekt yoki parcha qo‘ying.")
    text = text[:60000]
    ai_guard(uid)
    if not AI.on():
        raise FamError("SI testi tez orada ishga tushadi. Hozircha testni qo‘lda tuzishingiz mumkin.", 503)
    if await bq_gen_left() <= 0:
        raise FamError(f"Bugungi SI test limiti ({BQ_GEN_DAY} ta) tugadi — ertaga yana urinib ko‘ring.")
    kk = f"bqgen:{d_iso(today())}"
    await kv_set(kk, str(int(await kv_get(kk) or 0) + 1))
    msgs = [{"role": "user", "content": f"BOOK: {title}" + (f" — {author}" if author else "") + f"\n\nTEXT:\n{text}"}]
    out, errs = None, ["no output"]
    for attempt in range(2):
        txt, _ = await claude_call(BQ_GEN_SYS, msgs, 8000)
        try:
            d = bq_json(txt)
            qs = d.get("questions") if isinstance(d, dict) else None
            errs = bq_check_quiz(qs or [], True) if isinstance(qs, list) else ["questions list missing"]
        except (ValueError, TypeError) as e:
            d, qs, errs = None, None, [f"invalid JSON: {e}"]
        if not errs:
            out = qs
            break
        msgs += [{"role": "assistant", "content": txt[:12000]},
                 {"role": "user", "content": "Fix these problems and output the full corrected JSON object only:\n- " + "\n- ".join(errs[:30])}]
    if out is None:
        if qs and isinstance(qs, list) and not bq_check_quiz(qs, False):
            out = qs                                  # 20 ta bo'lmasa ham — ishlaydigan savollar qoralamaga
        else:
            raise FamError("SI testni to‘g‘ri tuza olmadi — matnni qisqartirib yoki boshqa parcha bilan qayta urinib ko‘ring.", 502)
    at = now().isoformat(timespec="seconds")
    cid = await db.insert("INSERT INTO book_quiz_custom(book_title, author, created_by, questions, status, created_at, updated_at) VALUES(?, ?, ?, ?, 'draft', ?, ?) RETURNING id",
                          title, author, uid, json.dumps(out, ensure_ascii=False), at, at)
    return {"ok": True, "id": cid, "title": title, "author": author, "questions": out, "status": "draft", "warn": errs if errs else [], "gen_left": await bq_gen_left()}


# === family.py:10856 f_bquiz_custom
@api
async def f_bquiz_custom(request, body):
    """Qo'lda test: ko'rish/tahrirlash/e'lon qilish/o'chirish; tayyor testdan nusxa olish."""
    uid = request["uid"]
    if request.method == "GET" and request.query.get("list"):
        if not staff_on(request, uid):
            raise FamError("Bu bo‘lim faqat Admin rejimida.", 403)
        rows = await db.fetch("SELECT id, book_title, author, created_by, questions, status, updated_at FROM book_quiz_custom ORDER BY id DESC LIMIT 300")
        tries = {r["book"]: r["n"] for r in await db.fetch("SELECT book, COUNT(*) AS n FROM book_quiz_try GROUP BY book")}
        return {"items": [{"id": r["id"], "title": r["book_title"], "author": r["author"] or "", "by": member_name(r["created_by"]) if r["created_by"] else "",
                           "by_id": r["created_by"], "n": len(_rjson(r["questions"], [])), "status": r["status"], "at": (r["updated_at"] or "")[:10],
                           "tries": tries.get(f"{r['book_title']} · #{r['id']}", 0)} for r in rows], "admin": adm_on(request, uid)}
    if request.method == "GET":
        r = await db.fetchrow("SELECT * FROM book_quiz_custom WHERE id=?", int(request.query.get("id") or 0))
        if not r or (r["created_by"] != uid and not staff_on(request, uid)):
            raise FamError("Test topilmadi.", 404)
        return {"id": r["id"], "title": r["book_title"], "author": r["author"] or "", "status": r["status"], "questions": _rjson(r["questions"], []),
                "by": member_name(r["created_by"]) if r["created_by"] else ""}
    at = now().isoformat(timespec="seconds")
    if body.get("copy_b") is not None:
        if not staff_on(request, uid):
            raise FamError("Tayyor testdan nusxani admin yoki menejer oladi (Admin rejimida).", 403)
        qz = bq_get(body["copy_b"])
        cid = await db.insert("INSERT INTO book_quiz_custom(book_title, author, created_by, questions, status, created_at, updated_at) VALUES(?, ?, ?, ?, 'draft', ?, ?) RETURNING id",
                              qz["book_title"], qz.get("book_author") or "", uid, json.dumps(qz["questions"], ensure_ascii=False), at, at)
        return {"ok": True, "id": cid}
    cid = int(body.get("id") or 0)
    cr = await db.fetchrow("SELECT id, created_by FROM book_quiz_custom WHERE id=?", cid) if cid else None
    if cid and not cr:
        raise FamError("Test topilmadi.", 404)
    if cr and cr["created_by"] != uid and not staff_on(request, uid):
        raise FamError("Faqat o‘zingiz tuzgan testni o‘zgartirasiz.", 403)

    if body.get("promote") or body.get("demote"):
        if not adm_on(request, uid):
            raise FamError("Rasmiy testlarni faqat admin belgilaydi (Admin rejimida).", 403)
        await db.execute("UPDATE book_quiz_custom SET status=? WHERE id=? AND status IN ('published', 'community')",
                         "published" if body.get("promote") else "community", cid)
        await bq_refresh()
        return {"ok": True}
    if body.get("delete"):
        await db.execute("DELETE FROM book_quiz_custom WHERE id=?", cid)
        await bq_refresh()
        return {"ok": True}
    title = str(body.get("title") or "").strip()[:160]
    if not title:
        raise FamError("Kitob nomini yozing.")
    qs = body.get("questions")
    if not isinstance(qs, list):
        raise FamError("Savollar topilmadi.")
    errs = bq_check_quiz(qs, False)
    if errs:
        raise FamError("Tuzating: " + "; ".join(bq_err_uz(e) for e in errs[:4]))
    # e'lon: admin — rasmiy testlar qatoriga; a'zo — «👥 A'zolar testlari» bo'limiga
    st = ("published" if adm_on(request, uid) and not body.get("community") else "community") if body.get("publish") else "draft"
    if cid:
        await db.execute("UPDATE book_quiz_custom SET book_title=?, author=?, questions=?, status=?, updated_at=? WHERE id=?",
                         title, str(body.get("author") or "")[:120], json.dumps(qs, ensure_ascii=False), st, at, cid)
    else:
        cid = await db.insert("INSERT INTO book_quiz_custom(book_title, author, created_by, questions, status, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?) RETURNING id",
                              title, str(body.get("author") or "")[:120], uid, json.dumps(qs, ensure_ascii=False), st, at, at)
    await bq_refresh()
    idx = next((i for i, q in enumerate(bq_load()) if q.get("cid") == cid), None)
    return {"ok": True, "id": cid, "status": st, "b": idx}


# === family.py:10934 f_bookstats
@api
async def f_bookstats(request, body):
    uid = request["uid"]
    person = _person(uid, request.query.get("user") or body.get("user"))
    if request.method == "POST":
        if person != uid:
            raise FamError("Faqat o‘z maqsadingizni o‘zgartirasiz.", 403)
        g = _pint(body.get("goal"), "Yillik maqsad", 1, 365)
        await kv_set(f"bkgoal:{uid}", str(g))
        return {"ok": True, "goal": g}
    t = today()
    daily = await book_daily(person)
    ses = {r["day"] for r in await db.fetch("SELECT DISTINCT day FROM book_session WHERE user_id=? AND minutes>0", person)}
    cur, best = day_streak(set(daily) | ses)
    y = str(t.year)
    done_year = await db.fetchrow("SELECT COUNT(*) AS n FROM books WHERE user_id=? AND status='done' AND finished LIKE ?", person, y + "%")
    n = await norms_of(person)
    wk0 = t - timedelta(days=6)
    q = await db.fetch("SELECT best, total FROM book_quiz WHERE user_id=?", person)
    return {"goal": int(await kv_get(f"bkgoal:{person}") or 24), "done_year": int((done_year or {}).get("n") or 0), "year": t.year,
            "streak": cur, "best_streak": best, "today": daily.get(d_iso(t), 0), "norm": n.get("book_pages") or 0,
            "week": sum(v for k, v in daily.items() if k >= d_iso(wk0)),
            "week_days": [{"d": d_iso(wk0 + timedelta(days=i)), "p": daily.get(d_iso(wk0 + timedelta(days=i)), 0)} for i in range(7)],
            "min_today": await mutolaa_minutes(person, d_iso(t)), "year_pages": sum(v for k, v in daily.items() if k.startswith(y)),
            "quiz_done": len(q), "quiz_total": len(bq_load()), "quiz_avg": round(100 * sum(r["best"] / (r["total"] or 20) for r in q) / len(q)) if q else None}


# === family.py:10970 f_bookpage
@api
async def f_bookpage(request, body):
    uid = request["uid"]
    b = await db.fetchrow("SELECT * FROM books WHERE id=?", int(request.query.get("id") or 0))
    if not b:
        raise FamError("Kitob topilmadi.", 404)
    if not can_see_book(uid, b):
        raise FamError("Bu kitob sizga ochiq emas.", 403)
    daily = await book_daily_one(b["id"])
    t = today()
    base = 0
    for r in await db.fetch("SELECT page FROM book_log WHERE book_id=? AND day < ? ORDER BY day", b["id"], d_iso(t)):
        base = r["page"]
    x = {k: b[k] for k in ("id", "title", "author", "pages", "current", "status", "started", "due", "finished", "rating")}
    x["fmt"] = b["fmt"] or ""
    x["link"] = dict(b).get("link") or ""
    x.update({"author": b["author"] or "", "summary": b["summary"] or "", "user": b["user_id"], "can_edit": can_edit_person(uid, b["user_id"]), "owner": member_name(b["user_id"])})
    if b["status"] == "reading":
        x.update(_book_calc(b, base or (b["start_page"] or 0)))
    else:
        x["pct"] = 100 if b["status"] == "done" else (round(100 * (b["current"] or 0) / b["pages"]) if b["pages"] else 0)
    days = [{"d": d_iso(t - timedelta(days=13 - i)), "p": daily.get(d_iso(t - timedelta(days=13 - i)), 0)} for i in range(14)]
    read_days = len(daily)
    qn = await db.fetchrow("SELECT COUNT(*) AS n FROM book_quotes WHERE book_id=?", b["id"])
    mins = await db.fetchrow("SELECT SUM(minutes) AS s, COUNT(*) AS n FROM book_session WHERE book_id=?", b["id"])
    qi = bq_index(b["title"])
    quiz = None
    if qi is not None:
        r = await db.fetchrow("SELECT best, total, tries FROM book_quiz WHERE user_id=? AND book=?", b["user_id"], bq_rkey(bq_load()[qi]))
        quiz = {"b": qi, "n": len(bq_load()[qi]["questions"]), "best": r["best"] if r else None, "tries": r["tries"] if r else 0}
    x.update({"days": days, "read_days": read_days, "per_day": round(sum(daily.values()) / read_days, 1) if read_days else None,
              "quotes": int((qn or {}).get("n") or 0), "minutes": int((mins or {}).get("s") or 0), "sessions": int((mins or {}).get("n") or 0),
              "quiz": quiz})
    return x


# === family.py:11005 f_booksession
@api
async def f_booksession(request, body):
    """⏱ Bugungi mutolaa yakuni: {book_id, minutes, page?} — betni yozadi, vaqtni saqlaydi, tanga beradi."""
    uid = request["uid"]
    b = await _book_row(uid, body.get("book_id") or 0)
    if b["user_id"] != uid:
        raise FamError("Faqat o‘z kitobingizni o‘qiysiz 🙂", 403)
    minutes = _pint(body.get("minutes"), "Daqiqa", 0, 600, 0)
    t = d_iso(today())
    before = (await book_daily(uid)).get(t, 0)
    pages_read = 0
    if body.get("page") not in (None, ""):
        page = _pint(body.get("page"), "Bet", 0, 20000, 0)
        if b["pages"] and page > b["pages"]:
            page = b["pages"]
        if page < (b["current"] or 0):
            raise FamError(f"Siz {b['current']}-betgacha o‘qigansiz — kamroq bet yozib bo‘lmaydi.")
        if page != (b["current"] or 0):
            if (b["current"] or 0) > (b["start_page"] or 0) and not await db.fetchrow("SELECT 1 AS x FROM book_log WHERE book_id=? AND day < ?", b["id"], t):
                # kitob qo'shilganda oldin o'qilgan betlar «bugun o'qildi» bo'lib ketmasin — kechagi holat sifatida yoziladi
                await db.execute("INSERT INTO book_log(book_id, day, page) VALUES(?, ?, ?) ON CONFLICT(book_id, day) DO NOTHING",
                                 b["id"], d_iso(today() - timedelta(days=1)), b["current"])
            done = bool(b["pages"]) and page >= b["pages"]
            await db.execute("UPDATE books SET current=?, status=?, finished=? WHERE id=?", page, "done" if done else b["status"], t if done else b["finished"], b["id"])
            await _log_page(b["id"], page)
            pages_read = page - (b["current"] or 0)
    if minutes or pages_read:
        await db.execute("INSERT INTO book_session(user_id, book_id, day, minutes, pages, at) VALUES(?, ?, ?, ?, ?, ?)",
                         uid, b["id"], t, minutes, pages_read, now().isoformat(timespec="seconds"))
    after = (await book_daily(uid)).get(t, 0)
    norm = (await norms_of(uid)).get("book_pages") or 0
    key = await coin_any_key(uid)
    got = []
    tot_min = await mutolaa_minutes(uid, t)
    if tot_min >= 15:
        await coin(uid, key, "read", f"mut:{t}", 5, "📖 Mutolaa: 15+ daqiqa", got)
    if tot_min >= 30:
        await coin(uid, key, "read", f"mut30:{t}", 5, "⏱ Mutolaa: 30+ daqiqa", got)
    if norm and after >= norm > before:
        await coin(uid, key, "read", f"norm:{t}", 10, f"🎯 Kunlik me’yor: {after}/{norm} bet", got)
    if pages_read and (b["pages"] and (b["current"] or 0) + pages_read >= b["pages"]):
        await coin(uid, key, "read", f"fin:{b['id']}", 20, f"📗 «{b['title']}» tugatildi", got)
    return {"ok": True, "pages": pages_read, "today": after, "norm": norm, "minutes_today": tot_min, "coins": await coins_out(uid, key, got)}


# === family.py:12008 f_bduel
@api
async def f_bduel(request, body):
    """⚔️ Kitob testi bo'yicha duel — so'z duelining o'zi (jonli / kim birinchi / chaqiruv)."""
    uid = request["uid"]
    sp = duel_opp(uid, request.query.get("vs") or body.get("vs"))
    if not sp:
        raise FamError("Duel uchun yana bir a’zo ilovada bo‘lishi kerak.")
    title = ""
    key = "bk:%"
    bi = request.query.get("b") if request.method == "GET" else body.get("b")
    if request.method == "POST" and str(body.get("action") or "") == "invite":
        qz = bq_get(bi)
        title = qz["book_title"]
        key = "bk:" + title
        if len(bduel_qs(qz, 1)) < 5:
            raise FamError("Bu kitob testida duel uchun savol yetarli emas.")

    async def mk(seed, mode):
        return bduel_qs(bq_get(bi), seed)
    if request.method == "GET" and not request.query.get("m") and not request.query.get("lite"):
        x = await duel_api(request, body, uid, sp, key, "bk:%", mk)
        both = {}
        for u in (uid, sp):
            for r in await db.fetch("SELECT title, status FROM books WHERE user_id=?", u):
                both.setdefault(bq_key(r["title"]), set()).add((u, r["status"]))
        items = []
        for i, qz in enumerate(bq_load()):
            k = bq_key(qz["book_title"])
            who = {u for kk, v in both.items() if kk == k or (len(k) > 5 and (k in kk or kk in k)) for (u, st) in v if st == "done"}
            n = len(bduel_qs(qz, 1))
            if n >= 5:
                items.append({"b": i, "title": qz["book_title"], "author": qz.get("book_author") or "", "n": n, "both": len(who) == 2, "me": uid in who, "sp": sp in who})
        items.sort(key=lambda x: (not x["both"], not (x["me"] or x["sp"]), x["title"]))
        x["books"] = items
        return x
    return await duel_api(request, body, uid, sp, key, "bk:%", mk, title)


# === family.py:10517 bq_rkey
def bq_rkey(qz: dict) -> str:
    """Natija kaliti: tayyor test — kitob nomi; o'zimiz qo'shgan — nomi + #id (tayyor test bilan aralashmasin)."""
    return f"{qz['book_title']} · #{qz['cid']}" if qz.get("cid") else qz["book_title"]


# === family.py:10781 bq_gen_left
async def bq_gen_left() -> int:
    return max(0, BQ_GEN_DAY - int(await kv_get(f"bqgen:{d_iso(today())}") or 0))


# === family.py:10540 bq_check_quiz
def bq_check_quiz(Q: list, strict: bool) -> list:
    """validate.py bilan bir xil qoidalar. strict — SI tuzgan test (aniq 20 ta, kamida 5 tur)."""
    errs = []
    if strict and len(Q) != 20:
        errs.append(f"need exactly 20 questions, got {len(Q)}")
    if not strict and not 1 <= len(Q) <= 60:
        errs.append("Savollar soni 1–60 bo‘lsin")
    if strict and len({q.get("kind") for q in Q if isinstance(q, dict)}) < 5:
        errs.append("use at least 5 different kinds")
    for i, q in enumerate(Q, 1):
        if not isinstance(q, dict):
            errs.append(f"q{i}: not an object"); continue
        k, pr = q.get("kind"), str(q.get("prompt") or "")
        if k not in BQ_KINDS:
            errs.append(f"q{i}: bad kind {k}"); continue
        if len(pr.strip()) < 3 or len(pr) > 500:
            errs.append(f"q{i}: prompt length 3-500")
        if k in ("single", "multi"):
            o, c = q.get("options") or [], q.get("correct") or []
            if not 2 <= len(o) <= 6 or any(not str(x).strip() for x in o):
                errs.append(f"q{i}: 2-6 non-empty options")
            if not isinstance(c, list) or not c or any(not isinstance(x, int) or not 0 <= x < len(o) for x in c):
                errs.append(f"q{i}: correct must be list of option indexes")
            elif k == "single" and len(c) != 1:
                errs.append(f"q{i}: single needs exactly 1 correct")
            elif k == "multi" and len(c) < 2:
                errs.append(f"q{i}: multi needs >=2 correct")
            if any(len(str(x)) > 200 for x in o):
                errs.append(f"q{i}: option >200 chars")
        elif k == "tf":
            if not isinstance(q.get("correct"), bool):
                errs.append(f"q{i}: tf correct must be true/false")
        elif k in ("text", "blank"):
            a = q.get("answers") or []
            if not isinstance(a, list) or not a or any(not str(x).strip() for x in a):
                errs.append(f"q{i}: answers list required")
            elif any(len(str(x).split()) > 4 for x in a):
                errs.append(f"q{i}: text/blank answers must be 1-4 words")
            if k == "blank" and "___" not in pr:
                errs.append(f"q{i}: blank prompt must contain ___")
        elif k == "number":
            if not isinstance(q.get("answer"), (int, float)) or isinstance(q.get("answer"), bool):
                errs.append(f"q{i}: number answer must be numeric")
        elif k == "order":
            if not 3 <= len(q.get("items") or []) <= 6:
                errs.append(f"q{i}: order 3-6 items in CORRECT order")
        elif k == "match":
            pp = q.get("pairs") or []
            if not 3 <= len(pp) <= 6 or any(not isinstance(x, list) or len(x) != 2 for x in pp):
                errs.append(f"q{i}: match 3-6 [left,right] pairs")
    return errs


# === family.py:10929 mutolaa_minutes
async def mutolaa_minutes(person, a: str, b: str = None) -> int:
    r = await db.fetchrow("SELECT SUM(minutes) AS s FROM book_session WHERE user_id=? AND day>=? AND day<=?", person, a, b or a)
    return int((r or {}).get("s") or 0)


# === family.py:10685 bq_tries
async def bq_tries(person, rk) -> list:
    rows = await db.fetch("SELECT score, total, secs, at FROM book_quiz_try WHERE user_id=? AND book=? ORDER BY id", person, rk)
    return [{"pct": round(100 * r["score"] / (r["total"] or 1)), "score": r["score"], "total": r["total"], "secs": r["secs"], "at": r["at"]} for r in rows]


# === family.py:10506 bq_refresh
async def ustoz_seed():
    """ustoz_seed.json (99 kitob) — faqat bir marta (kv ustoz_seed): admin keyin o'chirgan kitob qayta paydo bo'lmaydi."""
    f = Path(__file__).with_name("ustoz_seed.json")
    if await kv_get("ustoz_seed") or not f.is_file():
        return
    have = {_norm_t(r["title"]) for r in await db.fetch("SELECT title FROM library WHERE list='ustoz'")}
    pos, n = (await db.fetchrow("SELECT COALESCE(MAX(pos), 0) AS m FROM library WHERE list='ustoz'"))["m"] or 0, 0
    for x in json.loads(f.read_text(encoding="utf-8")):
        t = cur_alpha(x["title"])[:150]
        if _norm_t(t) in have:
            continue
        have.add(_norm_t(t))
        pos, n = pos + 1, n + 1
        await db.execute("INSERT INTO library(list, title, author, pos, created_at) VALUES('ustoz', ?, ?, ?, ?)", t, cur_alpha(x["author"])[:100] or None, pos,
                         now().strftime("%Y-%m-%d %H:%M"))
    await kv_set("ustoz_seed", str(n))
    log.info("🎓 Ustoz tavsiyasi kiritildi: %s kitob", n)


async def bq_refresh():
    _bqc.clear()
    for r in await db.fetch("SELECT * FROM book_quiz_custom WHERE status IN ('published', 'community') ORDER BY id"):
        try:
            qs = json.loads(r["questions"])
        except ValueError:
            continue
        _bqc.append({"book_title": r["book_title"], "book_author": r["author"] or "", "title": f"«{r['book_title']}» bo‘yicha test", "age_from": None,
                     "questions": qs, "cid": r["id"], "by": r["created_by"], "com": r["status"] == "community"})


# === family.py:10490 BQ_CAP
BQ_CAP = 80            # kuniga kitob testlaridan ko'pi bilan tanga
_bq: list = []


_bqc: list = []          # oila o'zi qo'shgan (e'lon qilingan) testlar — tayyor testlardan keyin


# === family.py:10913 day_streak
def day_streak(days: set) -> tuple:
    """(hozirgi, eng uzun) ketma-ket kunlar."""
    d, cur = today(), 0
    if d_iso(d) not in days:
        d -= timedelta(days=1)
    while d_iso(d) in days:
        cur += 1
        d -= timedelta(days=1)
    best, run, last = 0, 0, None
    for k in sorted(days):
        dd = d_parse(k)
        run = run + 1 if last and (dd - last).days == 1 else 1
        best, last = max(best, run), dd
    return cur, best


# === family.py:10690 bq_who
def bq_who(uid, v) -> int:
    """Kimning natijasi: o'zi, turmush o'rtog'i yoki (Menejer) er-xotindan biri."""
    if v in (None, "", "me"):
        return uid
    p = _person(uid, v)
    if p != uid and not can_see(uid, p):
        raise FamError("Bu natijani ko‘ra olmaysiz.", 403)
    return p


# === family.py:10607 bq_public
def bq_public(qz: dict, seed: int) -> list:
    """Javoblarsiz savollar. order/match variantlari aralashtiriladi (har urinishda bir xil — seed bo'yicha)."""
    import random
    rnd = random.Random(seed)
    out = []
    for i, q in enumerate(qz["questions"]):
        x = {"i": i, "kind": q["kind"], "prompt": q["prompt"]}
        if q["kind"] in ("single", "multi"):
            x["options"] = q["options"]
        elif q["kind"] == "order":
            ids = list(range(len(q["items"])))
            while len(ids) > 1 and ids == sorted(ids):
                rnd.shuffle(ids)
            x["items"] = [{"id": j, "t": q["items"][j]} for j in ids]
        elif q["kind"] == "match":
            r = list(range(len(q["pairs"])))
            while len(r) > 1 and r == sorted(r):
                rnd.shuffle(r)
            x["left"] = [p[0] for p in q["pairs"]]
            x["right"] = [{"id": j, "t": q["pairs"][j][1]} for j in r]
        out.append(x)
    return out


# === family.py:10803 bq_json
def bq_json(txt: str):
    t = txt.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j < i:
        raise ValueError("JSON topilmadi")
    return json.loads(t[i:j + 1])


# === family.py:10961 bq_index
def bq_index(title) -> int:
    k = bq_key(title)
    for i, qz in enumerate(bq_load()):
        kk = bq_key(qz["book_title"])
        if kk == k or (len(k) > 5 and (k in kk or kk in k)):
            return i
    return None


# === family.py:10529 bq_err_uz
def bq_err_uz(e: str) -> str:
    m = re.match(r"q(\d+): (.+)", e)
    if m:
        k = m.group(2)
        return f"{m.group(1)}-savol: " + next((v for kk, v in BQ_ERR_UZ.items() if k.startswith(kk)), k)
    return "Savollar soni 1–60 bo‘lsin" if "1–60" in e else e


# === family.py:10637 bq_check
def bq_check(q: dict, a) -> bool:
    k = q["kind"]
    try:
        if k == "single":
            return int(a) == q["correct"][0]
        if k == "multi":
            return sorted(int(x) for x in (a or [])) == sorted(q["correct"])
        if k == "tf":
            return bool(a) == bool(q["correct"]) and a is not None
        if k in ("blank", "text"):
            return bool(str(a or "").strip()) and bq_norm(a) in {bq_norm(x) for x in q["answers"]}
        if k == "number":
            return float(str(a).replace(",", ".").replace(" ", "")) == float(q["answer"])
        if k == "order":
            return [int(x) for x in a] == list(range(len(q["items"])))
        if k == "match":
            return [int(x) for x in a] == list(range(len(q["pairs"])))
    except (TypeError, ValueError):
        return False
    return False


# === family.py:10659 bq_answer
def bq_answer(q: dict):
    """To'g'ri javobni ko'rsatish uchun matn."""
    k = q["kind"]
    if k == "single":
        return q["options"][q["correct"][0]]
    if k == "multi":
        return ", ".join(q["options"][i] for i in q["correct"])
    if k == "tf":
        return "To‘g‘ri" if q["correct"] else "Noto‘g‘ri"
    if k in ("blank", "text"):
        return q["answers"][0]
    if k == "number":
        return str(q["answer"])
    if k == "order":
        return " → ".join(q["items"])
    if k == "match":
        return "; ".join(f"{a} — {b}" for a, b in q["pairs"])
    return ""


# === family.py:10785 BQ_GEN_SYS
BQ_GEN_SYS = """You write book quizzes for an Uzbek family reading app. Output ONLY a JSON object, no prose, no code fences:
{"book_title": "...", "book_author": "...", "questions": [ ... exactly 20 ... ]}
Use ONLY facts stated in the provided text (konspekt or excerpt). Never invent facts. If unsure about a fact, ask about another one.
Exactly 20 questions with this mix: single 8, multi 3, tf 3 (at least 1 false statement), blank 2, text 1, number 1 (only if the text gives an exact number; otherwise one more single), order 1, match 1.
Formats:
{"kind":"single","prompt":"…?","options":["A","B","C","D"],"correct":[1]}
{"kind":"multi","prompt":"…","options":["…","…","…","…"],"correct":[0,2]}   (2–3 correct of 4–5)
{"kind":"tf","prompt":"Statement.","correct":true}
{"kind":"blank","prompt":"… ___ …","answers":["1–3 words","alternative spelling"]}
{"kind":"text","prompt":"…?","answers":["1–3 words"]}
{"kind":"number","prompt":"…?","answer":2}
{"kind":"order","prompt":"Voqealarni to‘g‘ri tartibda joylang","items":["first","second","third","fourth"]}   (items in the CORRECT order)
{"kind":"match","prompt":"Juftlang","pairs":[["left","right"],["…","…"],["…","…"]]}   (3–5 pairs)
correct = option indexes from 0. Option ≤ 200 chars, pair part ≤ 120, prompt ≤ 500.
Language: Uzbek Latin with correct spelling — use ‘ (U+2018) for o‘ g‘ and ’ (U+2019) for the tutuq belgisi (ma’no). Short clear questions; plausible but clearly wrong distractors;
cover the beginning, middle and end of the text and include some meaning/lesson questions whose answer is still unambiguous."""


# === family.py:10778 BQ_GEN_DAY
BQ_GEN_DAY = 10          # oilaga kuniga ko'pi bilan SI test




@api
async def f_spirit(request, body):
    """📚 Kitoblar sahifasi uchun (oila botidagi «Ruhiyat»ning faqat kitob qismi): ?user= — boshqa a'zoniki (faqat ko'rish)."""
    uid = request["uid"]
    person = _person(uid, request.query.get("user"))
    t = today()
    bk = await books_of(person)
    if person != uid:                                # 🔒 shaxsiy kitoblar boshqalarga ko'rinmaydi
        bk = {k: [x for x in v if not x.get("private")] for k, v in bk.items()}
    return {"user": person, "name": member_name(person), "norms": await norms_of(person),
            "today": {"books": await book_pages_between(person, t, t)}, "books": bk,
            "can_edit": person == uid, "can_norms": person == uid}


async def reading_now(ids) -> dict:
    """{uid: [o'qilayotgan kitoblar]} — shaxsiylarsiz; har kitob: nom, muallif, bet, foiz, bugun o'qilgani."""
    ids = list(ids)
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = await db.fetch(f"SELECT * FROM books WHERE status='reading' AND (private IS NULL OR private=0) AND user_id IN ({marks}) ORDER BY id", *ids)
    t = d_iso(today())
    base = {}
    if rows:
        bm = ",".join("?" * len(rows))
        for r in await db.fetch(f"SELECT book_id, page FROM book_log WHERE book_id IN ({bm}) AND day < ? ORDER BY day", *[r["id"] for r in rows], t):
            base[r["book_id"]] = r["page"]
    out: dict = {}
    for b in rows:
        pages, cur = b["pages"] or 0, b["current"] or 0
        out.setdefault(b["user_id"], []).append({"id": b["id"], "title": b["title"], "author": b["author"] or "", "current": cur, "pages": pages,
                                                 "pct": round(100 * cur / pages) if pages else None, "fmt": b["fmt"] or "",
                                                 "today": max(0, cur - base.get(b["id"], b["start_page"] or 0))})
    return out


@api
async def f_readfeed(request, body):
    """👥 Kim nima o'qiyapti: o'zingiz + bir-biringizni ko'ra oladigan a'zolar (bloklanganlarsiz); o'qilgan kitoblar soni ham."""
    uid = request["uid"]
    ids = [uid] + friends_of(uid)
    cur = await reading_now(ids)
    marks = ",".join("?" * len(ids))
    done = {r["user_id"]: r["n"] for r in await db.fetch(f"SELECT user_id, COUNT(*) AS n FROM books WHERE status='done' AND user_id IN ({marks}) GROUP BY user_id", *ids)}
    items = []
    for u in ids:
        if u != uid and not cur.get(u) and not done.get(u):
            continue
        items.append({"id": u, "name": member_name(u), "me": u == uid, "reading": cur.get(u, []), "done": done.get(u, 0), **pres_one(u)})
    items.sort(key=lambda x: (not x["me"], not x["reading"], -sum(b["today"] for b in x["reading"]), x["name"].lower()))
    return {"items": items}


# @@@ ZAXIRA @@@
# ---------------------------- 🗄 Zaxira nusxa: har kuni (BACKUP_AT, standart 03:00) admin va menejerlarga Telegram orqali ----------------------------
# Dushanba — «haftalik», oyning 1-kuni — «oylik» deb belgilanadi (bitta fayl). Bot o'chiq bo'lsa — yonishi bilan o'sha kun yuboriladi.
# Fayl — SQLite bazaning to'liq, izchil nusxasi (sqlite backup API), gzip. Tiklash: ochib, /opt/kurs/data/kurs.db o'rniga qo'yiladi.
BK_AT = (os.getenv("BACKUP_AT") or "03:00").strip()
BK_MAX = 48 * 1024 * 1024                      # Telegram bot hujjat chegarasi ~50 MB


def _db_snapshot(check=False) -> bytes:
    import gzip
    import sqlite3
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "kurs.db"
        src, dst = sqlite3.connect(SQLITE_PATH), sqlite3.connect(str(p))
        try:
            src.backup(dst)
            if check and (dst.execute("PRAGMA quick_check").fetchone() or [""])[0] != "ok":
                raise RuntimeError("baza shikastlangan (quick_check) — eski nusxa ustidan yozilmadi")
        finally:
            dst.close()
            src.close()
        return gzip.compress(p.read_bytes(), 6)


async def backup_send(bot, to, kinds) -> int:
    """Nusxani olib, ro'yxatdagilarga yuboradi. Necha kishiga yetib borgani."""
    if DATABASE_URL.startswith("postgres"):
        return 0                                   # Postgres — zaxira provayder tomonida
    data = await asyncio.to_thread(_db_snapshot)
    d = d_iso(today())
    label = "+".join(kinds)
    if len(data) > BK_MAX:
        for s_ in to:
            await _notify(bot, s_, f"⚠️ Zaxira nusxa {len(data) // 1048576} MB — Telegram orqali yuborib bo‘lmaydi. Serverda: /opt/kurs/data/backups")
        return 0
    enr = await db.fetchrow("SELECT COUNT(*) AS n FROM kurs_enroll")
    cap = (f"🗄 <b>Zaxira nusxa · {label}</b> · {d}\n👥 {len(_members)} a’zo · 🎓 {(enr or {}).get('n') or 0} kursda · 📦 {max(1, len(data) // 1024)} KB\n"
           "Tiklash: faylni ochib (gzip), serverdagi kurs.db o‘rniga qo‘yiladi.")
    fn = f"kurs_{label.replace('‘', '')}_{d}.db.gz"
    n = 0
    for s_ in to:
        try:
            await bot.send_document(s_, BufferedInputFile(data, filename=fn), caption=cap, disable_notification=True)
            n += 1
        except Exception as e:
            log.warning("🗄 zaxira yuborilmadi (%s): %s", s_, type(e).__name__)
        await asyncio.sleep(0.1)
    await kv_set("bk_last", f"{now().strftime('%Y-%m-%d %H:%M')} · {label}", quiet=True)
    return n


async def backup_tick(bot, n: datetime):
    if not bot or os.getenv("NO_TELEGRAM") or n.strftime("%H:%M") < BK_AT:
        return
    key = f"bk:d:{d_iso(n.date())}"
    if key in _sent:
        return
    await _mark(key)                               # xato bo'lsa ham bugun qayta urinmaydi (har 30 s takrorlanmasin)
    kinds = ["kunlik"] + (["haftalik"] if n.weekday() == 0 else []) + (["oylik"] if n.day == 1 else [])
    to = [s_ for s_ in dict.fromkeys(list(ADMIN_IDS) + sorted(_MGR)) if s_ not in _BKM]
    if to:
        try:
            log.info("🗄 zaxira: %s → %s ta", "+".join(kinds), await backup_send(bot, to, kinds))
        except Exception:
            log.exception("🗄 zaxira olinmadi")


# ---------------------------- 📡 Zaxira kanali: shaxsiy (yopiq) kanaldagi bitta xabar har soat boshida yangilanadi ----------------------------
# Ulash: admin botni yopiq kanaliga admin qiladi (yoki kanalga /zaxira_kurs yozadi) → bot admin shaxsiy chatiga «Ulash» tugmasini yuboradi.
# Baza begona kanalga ketib qolmasin: faqat username'siz kanal, unda ADMIN_IDS dan biri admin/egasi bo'lishi va o'zi tasdiqlashi shart.
# Holat — kv "bk_chan": {"id", "title", "msg", "at", "n"}. Yangi (bo'sh) bazada bu yozuv yo'q — eski yaxshi nusxa ustidan yozilmaydi.
BKC_RETRY = 600                                # xatodan keyin qayta urinish oralig'i (s)
_BKC = {"lock": asyncio.Lock(), "fails": 0, "next": 0.0, "err": ""}


async def bkc_get() -> dict:
    return await _kvj("bk_chan", {})


async def bkc_owner(bot, cid: int, uid: int) -> bool:
    try:
        return (await bot.get_chat_member(cid, uid)).status in ("creator", "administrator")
    except Exception:
        return False


async def bkc_offer(bot, chat, uids):
    """Yopiq kanal uchun «Zaxira kanali qilinsinmi?» taklifi — faqat shu kanalda admin bo'lgan bot adminlariga."""
    if DATABASE_URL.startswith("postgres") or chat.type != ChatType.CHANNEL or chat.username:
        return
    if (await bkc_get()).get("id") == chat.id:
        return
    for uid in uids:
        if not is_admin(uid) or not await bkc_owner(bot, chat.id, uid):
            continue
        try:
            cnt = await bot.get_chat_member_count(chat.id)
        except Exception:
            cnt = 0
        await _notify(bot, uid, f"🗄 <b>{esc(chat.title or 'Kanal')}</b> kanali zaxira uchun ulansinmi?\n\n"
                                "Bot u yerga o‘zining alohida xabarini (#english_kurs_zaxira) qo‘yadi va har soatda faqat o‘shani yangilaydi, boshqa botlarning xabarlariga tegmaydi.\n"
                                f"👥 Kanalda {cnt} kishi. Faylda barcha a’zolarning ma’lumotlari bor — kanalda faqat o‘zingiz bo‘lganingiz ma’qul.",
                      InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🗄 Ulash", callback_data=f"bkch:{chat.id}")]]))


@router.my_chat_member()
async def on_bot_member(ev: ChatMemberUpdated, bot: Bot):
    if ev.new_chat_member.status == "administrator" and is_admin(ev.from_user.id):
        await bkc_offer(bot, ev.chat, [ev.from_user.id])


@router.callback_query(F.data.startswith("bkch:"))
async def on_bkc_link(cq: CallbackQuery, bot: Bot):
    uid = cq.from_user.id
    if not is_admin(uid):
        return await cq.answer("Faqat admin uchun.", show_alert=True)
    try:
        cid = int(cq.data[5:])
        chat = await bot.get_chat(cid)
    except Exception:
        return await cq.answer("Kanal topilmadi — bot kanalda adminmi?", show_alert=True)
    if chat.type != ChatType.CHANNEL or chat.username or not await bkc_owner(bot, cid, uid):
        return await cq.answer("Faqat siz admin bo‘lgan yopiq kanalni ulash mumkin.", show_alert=True)
    await cq.answer("Zaxira yuborilmoqda…")
    old = await kv_get("bk_chan")
    if (await bkc_get()).get("id") != cid:
        await kv_set("bk_chan", json.dumps({"id": cid, "title": chat.title or "Kanal"}, ensure_ascii=False))
    ok = await bkc_update(bot, "ulash")
    if not ok:                                 # avvalgi kanal (bo'lsa) ulanganicha qoladi
        await (kv_set("bk_chan", old) if old else kv_del("bk_chan"))
    txt = (f"✅ <b>{esc(chat.title or 'Kanal')}</b> ulandi. Zaxira har soat boshida yangilanadi." if ok else
           f"⚠️ Kanalga yuborib bo‘lmadi: {esc(_BKC['err'])}\nBotga «Post yuborish» va «Xabarlarni tahrirlash» ruxsatini berib, kanalga /zaxira_kurs deb yozing.")
    await _notify(bot, uid, txt)


async def bkc_update(bot, why="soatlik") -> bool:
    """Kanaldagi zaxira xabarini yangilaydi (yo'q bo'lsa — yangisini qo'yadi va qadaydi)."""
    async with _BKC["lock"]:
        st = await bkc_get()
        if not bot or not st.get("id"):
            return False
        try:
            data = await asyncio.to_thread(_db_snapshot, True)
            if len(data) > BK_MAX:
                raise RuntimeError(f"nusxa {len(data) // 1048576} MB — Telegram chegarasidan katta")
            t, n, msg = now(), len(_members), st.get("msg")
            lost = bool(msg) and n < (st.get("n") or 0) * 0.8     # a'zolar keskin kamaygan: eski nusxa saqlanib qolsin, yangisi alohida
            enr = await db.fetchrow("SELECT COUNT(*) AS n FROM kurs_enroll")
            cap = (f"🎓 <b>ENGLISH KURS BOTI — zaxira</b>\n🤖 @{BOT_USERNAME} · #english_kurs_zaxira\n🕐 Yangilandi: <b>{t.strftime('%d.%m.%Y %H:%M')}</b> (har soatda)\n"
                   f"👥 {n} a’zo · 🎓 {(enr or {}).get('n') or 0} kursda · 📦 {max(1, len(data) // 1024)} KB\n"
                   "Tiklash: faylni ochib (gzip), serverdagi kurs.db o‘rniga qo‘yiladi.")
            f = BufferedInputFile(data, filename=f"english_kurs_zaxira_{t.strftime('%Y-%m-%d_%H-%M')}.db.gz")
            edited = False
            if msg and not lost:
                try:
                    await bot.edit_message_media(chat_id=st["id"], message_id=msg, media=InputMediaDocument(media=f, caption=cap), request_timeout=120)
                    edited = True
                except TelegramBadRequest as e:
                    # xabar o'chirilgan — yangisi qo'yiladi; boshqa xatolar (ruxsat va h.k.) yuqoriga
                    if not re.search(r"message to edit not found|message_id_invalid|message can't be edited", str(e), re.I):
                        raise
            if not edited:
                m = await bot.send_document(st["id"], f, caption=cap, disable_notification=True, request_timeout=120)
                msg = m.message_id
            st.update({"msg": msg, "at": t.strftime("%Y-%m-%d %H:%M"), "n": n})
            await kv_set("bk_chan", json.dumps(st, ensure_ascii=False), quiet=True)
            _BKC.update(fails=0, next=0.0, err="")
            log.info("📡 zaxira kanali (%s): %s, %s KB", why, "yangilandi" if edited else "yangi xabar", len(data) // 1024)
        except Exception as e:
            _BKC["fails"] += 1
            _BKC["next"] = time.time() + BKC_RETRY
            _BKC["err"] = str(e)[:200] or type(e).__name__
            log.warning("📡 zaxira kanali (%s): %s", why, _BKC["err"])
            if _BKC["fails"] == 3:
                for a in ADMIN_IDS:
                    await _notify(bot, a, f"⚠️ <b>Zaxira kanali yangilanmayapti</b>\n{esc(_BKC['err'])}\nBot kanalda admin ekanini tekshiring.")
            return False
        if lost:
            for a in ADMIN_IDS:
                await _notify(bot, a, f"⚠️ A’zolar soni keskin kamaydi (hozir {n}). Zaxira kanalidagi eski nusxa saqlab qolindi, yangisi alohida xabar bo‘lib qo‘yildi.")
        if not edited:
            try:
                await bot.pin_chat_message(st["id"], msg, disable_notification=True)
            except Exception:
                pass                           # qadash ruxsati bo'lmasa ham zaxira ishlayveradi
        return True


async def bkc_tick(bot, n: datetime):
    if not bot or os.getenv("NO_TELEGRAM") or time.time() < _BKC["next"]:
        return
    st = await bkc_get()
    if st.get("id") and (st.get("at") or "")[:13] != n.strftime("%Y-%m-%d %H"):
        await bkc_update(bot)


async def bkc_info() -> dict:
    st = await bkc_get()
    if not st.get("id"):
        return {"on": False}
    link = f"https://t.me/c/{str(st['id'])[4:]}/{st['msg']}" if st.get("msg") and str(st["id"]).startswith("-100") else ""
    return {"on": True, "title": st.get("title") or "Kanal", "at": st.get("at") or "", "err": _BKC["err"], "link": link}


# @@@ KARTA @@@
# ---------------------------- 🪪 A'zo kartasi, ⭐ daraja (XP), 📈 faollik, 💬 taklif va shikoyatlar ----------------------------
# XP — topilgan tangalar (sovg'a va xaridlarsiz). Daraja: 2-daraja 100 XP, 3 — 300, 4 — 600, 5 — 1000 … (har daraja oldingisidan 100 ko'p).
LVL_T = ["🌱 Boshlovchi", "📘 O‘quvchi", "✏️ Izlanuvchi", "🎯 Maqsadli", "🚀 Ilg‘or", "🏅 Bilimdon", "🧠 Ustoz", "👑 Afsona"]


def lvl_of(xp) -> dict:
    n, acc, need = 1, 0, 100
    while xp >= acc + need:
        acc += need
        n += 1
        need = 100 * n
    return {"n": n, "title": LVL_T[min(n - 1, len(LVL_T) - 1)], "xp": int(xp), "cur": int(xp - acc), "need": need}


XP_KINDS = EARN_KINDS + ("bquiz", "read")             # + kitob testlari va mutolaa


async def xp_map() -> dict:
    marks = ",".join("?" * len(XP_KINDS))
    return {r["user_id"]: int(r["s"] or 0) for r in await db.fetch(
        f"SELECT user_id, SUM(amount) AS s FROM kurs_coins WHERE amount > 0 AND kind IN ({marks}) GROUP BY user_id", *XP_KINDS)}


async def duel_rec(pid, viewer=None) -> dict:
    """Tugagan duellar: g'alaba / durang / mag'lubiyat; viewer berilsa — unga qarshi natija ham."""
    out = {"games": 0, "win": 0, "draw": 0, "loss": 0, "vs": {"win": 0, "draw": 0, "loss": 0}}
    for r in await db.fetch("SELECT a, b, course, data FROM kurs_duel_match WHERE state='done' AND (a=? OR b=?)", pid, pid):
        w = _dj(r).get("winner")
        if w is None or duel_lg(r["course"]) != "en":
            continue
        k = "draw" if w == 0 else "win" if w == pid else "loss"
        out["games"] += 1
        out[k] += 1
        if viewer and viewer != pid and viewer in (r["a"], r["b"]):
            out["vs"][k] += 1
    return out


@api
async def f_profile(request, body):
    """🪪 A'zo kartasi (hammaga ko'rinadi, bloklanganlardan tashqari): daraja, IELTS ball, kurs, duel, so'zlar, kitoblar."""
    uid = request["uid"]
    pid = _pint(request.query.get("id"), "A’zo", 1, 10 ** 15, uid) if staff_on(request, uid) else _person(uid, request.query.get("id"))
    if pid not in _members:
        raise FamError("Bunday a’zo yo‘q.", 404)
    return await profile_data(uid, pid)


async def profile_data(uid, pid) -> dict:
    m = _members[pid]
    xp = (await xp_map()).get(pid, 0)
    R, _N = await elo_table()
    elo = round(R.get(pid, ELO0))
    kurs = None
    if not _kurs:
        kurs_load()
    for key, c in _kurs.items():
        enr = await kurs_enr(pid, key)
        if not enr:
            continue
        s = kurs_summary(c, await kurs_prog(pid, key), enr)
        st = await kurs_stats(pid, key, c)
        last = next((t for t in reversed(st.get("tests") or []) if t.get("overall") is not None), None) if kurs_lang(key) == "en" else None
        kurs = {"key": key, "title": c.get("title") or key, "day": s.get("cur"), "pct": s.get("pct"), "target": enr.get("target") or "",
                "band": last.get("overall") if last else None, "streak": st.get("streak") or 0, "active_days": st.get("active_days") or 0}
        break
    words = int((await db.fetchrow("SELECT COUNT(*) AS n FROM kurs_words WHERE user_id=?", pid) or {}).get("n") or 0)
    units = int((await db.fetchrow("SELECT COUNT(DISTINCT b * 1000 + u) AS n FROM lugat_prog WHERE user_id=? AND best > 0", pid) or {}).get("n") or 0)
    bdone = int((await db.fetchrow("SELECT COUNT(*) AS n FROM books WHERE user_id=? AND status='done'", pid) or {}).get("n") or 0)
    quiz = int((await db.fetchrow("SELECT COUNT(*) AS n FROM book_quiz WHERE user_id=?", pid) or {}).get("n") or 0)
    return {"id": pid, "name": member_name(pid), "emoji": m.get("emoji") or "", "username": m.get("username") or "",
            "joined": (m.get("created_at") or "")[:10], "me": pid == uid, "friend": pid in _friends.get(uid, set()), "role": staff_role(pid),
            "lvl": lvl_of(xp), "elo": {"r": elo, "t": elo_lvl(elo)}, "duel": await duel_rec(pid, uid), "kurs": kurs,
            "words": words, "units": units, "reading": (await reading_now([pid])).get(pid, []), "books_done": bdone, "quizzes": quiz,
            "coins": await coin_balance(pid, ""), "meet": can_meet(uid, pid), **pres_one(pid)}


async def activity_map() -> dict:
    """📈 Faollik (oxirgi 7 kun): ilovadagi daqiqa, dars bloklari, duellar; oxirgi kirishdan beri kunlar; baho."""
    d7 = d_iso(today() - timedelta(days=6))
    mins = {r["user_id"]: int((r["s"] or 0) // 60) for r in await db.fetch("SELECT user_id, SUM(secs) AS s FROM app_time WHERE day>=? GROUP BY user_id", d7)}
    les = {r["user_id"]: r["n"] for r in await db.fetch("SELECT user_id, COUNT(*) AS n FROM kurs_prog WHERE at>=? GROUP BY user_id", d7)}
    du: dict = {}
    for r in await db.fetch("SELECT a, b FROM kurs_duel_match WHERE state='done' AND created>=?", d7):
        for u in (r["a"], r["b"]):
            du[u] = du.get(u, 0) + 1
    pc, out = _pclock(), {}
    for u, m in _members.items():
        seen = _seen.get(u)
        days = int((pc - seen) // 86400) if seen else None
        if days is None:                                   # ilovaga umuman kirmagan — qo'shilgan kundan beri
            try:
                days = (today() - d_parse((m.get("created_at") or "")[:10])).days
            except ValueError:
                days = 0
        score = mins.get(u, 0) + 10 * les.get(u, 0) + 5 * du.get(u, 0)
        lv = "off" if days >= 30 else "sleep" if days >= 14 else "hot" if score >= 60 else "ok" if score > 0 else "low"
        out[u] = {"m7": mins.get(u, 0), "l7": les.get(u, 0), "d7": du.get(u, 0), "days": days, "score": score, "lv": lv}
    return out


async def staff_kick(bot, by, t, reason="") -> bool:
    """🚪 Chiqarib yuborish: blocked=2 (bloklashdan farqi — sababi «nofaol»), a'zoga xabar. Admin/menejerni chiqarib bo'lmaydi."""
    m = _members.get(t)
    if not m or is_staff(t) or t == by or m.get("blocked"):
        return False
    m["blocked"] = 2
    await db.execute("UPDATE members SET blocked=2 WHERE user_id=?", t)
    if bot and not os.getenv("NO_TELEGRAM"):
        await _notify(bot, t, "🚪 Siz <b>English kurs</b> guruhidan chiqarildingiz" + (f": {esc(reason)}" if reason else "") +
                      ".\nQaytmoqchi bo‘lsangiz, menejerga yozing.")
    return True


# ---------------------------- 📲 Hikoya: natija rasmi (1080×1920) — Telegram hikoyasiga yoki chatga ulashish ----------------------------
# Rasm faqat o'z natijasidan (a'zoning o'zi bosganda); «hafta» — Admin rejimida, yashirilgan/bloklanganlarsiz.
# Fayl nomi tasodifiy (taxmin qilib bo'lmaydi), 24 soatdan keyin o'chadi — Telegram uni shu havoladan oladi.
STORY_DIR = Path(__file__).parent / "_stories"
STORY_RX = re.compile(r"^[A-Za-z0-9_-]{20,40}\.jpg$")
STORY_DAY = 30
_story_n: dict = {}


def _story_font(size, bold=True):
    from PIL import ImageFont
    for f in (("DejaVuSans-Bold.ttf", "segoeuib.ttf", "arialbd.ttf") if bold else ("DejaVuSans.ttf", "segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _story_txt(t) -> str:
    """Shriftda yo'q belgilar (emoji) olib tashlanadi."""
    return re.sub(r"\s+", " ", "".join(c for c in str(t or "") if ord(c) < 0x2500)).strip()


def story_image(d) -> bytes:
    """d: {title, name, sub, bar (0..1) | None, cells: [(qiymat, izoh)], rows: [(ism, qiymat)], foot}"""
    import io
    from PIL import Image, ImageDraw
    W, H = 1080, 1920
    grad = Image.new("RGB", (1, H))
    for y in range(H):
        k = y / H
        grad.putpixel((0, y), tuple(round(a + (b - a) * k) for a, b in zip((255, 176, 32), (20, 150, 140))))
    im = grad.resize((W, H))
    dr = ImageDraw.Draw(im)
    ink, soft, white = (43, 33, 24), (122, 102, 80), (255, 255, 255)

    def fit(t, size, width, bold=True):
        t = _story_txt(t)
        while size > 26 and dr.textlength(t, font=_story_font(size, bold)) > width:
            size -= 2
        f = _story_font(size, bold)
        while len(t) > 1 and dr.textlength(t, font=f) > width:
            t = t[:-2].rstrip() + "…"
        return t, f

    def mid(y, t, size, fill, width=920, bold=True):
        t, f = fit(t, size, width, bold)
        dr.text((W / 2, y), t, font=f, fill=fill, anchor="mm")

    mid(300, "English kurs", 46, white)
    mid(380, d["title"], 66, white)
    dr.rounded_rectangle((70, 470, W - 70, 1500), 56, fill=(255, 250, 240))
    if d.get("rows") is not None:
        y = 550
        for i, (nm, v) in enumerate(d["rows"][:10]):
            dr.rounded_rectangle((110, y - 38, W - 110, y + 38), 24, fill=(255, 231, 199) if i < 3 else white)
            dr.text((140, y), f"{i + 1}.", font=_story_font(40), fill=(200, 90, 18) if i < 3 else soft, anchor="lm")
            t, f = fit(nm, 40, 520)
            dr.text((215, y), t, font=f, fill=ink, anchor="lm")
            dr.text((W - 140, y), _story_txt(v), font=_story_font(38), fill=(14, 138, 125), anchor="rm")
            y += 93
        if not d["rows"]:
            mid(960, "Bu hafta hali natija yo‘q", 44, soft)
    else:
        mid(570, d["name"], 76, ink, 860)
        mid(650, d["sub"], 40, (200, 90, 18), 860)
        dr.rounded_rectangle((140, 705, W - 140, 733), 14, fill=(240, 223, 198))
        w = round((W - 280) * max(0.0, min(1.0, d.get("bar") or 0)))
        if w > 28:
            dr.rounded_rectangle((140, 705, 140 + w, 733), 14, fill=(20, 184, 166))
        for i, (v, cap) in enumerate(d["cells"][:6]):
            x0, y0 = 120 + (i % 2) * 430, 780 + (i // 2) * 230
            dr.rounded_rectangle((x0, y0, x0 + 410, y0 + 205), 32, fill=white, outline=(240, 223, 198), width=4)
            t, f = fit(v, 72, 370)
            dr.text((x0 + 205, y0 + 85), t, font=f, fill=ink, anchor="mm")
            t, f = fit(cap, 32, 375, False)
            dr.text((x0 + 205, y0 + 158), t, font=f, fill=soft, anchor="mm")
    mid(1585, d["foot"], 40, white)
    if BOT_USERNAME:
        mid(1650, "@" + BOT_USERNAME, 48, white)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=88)
    return out.getvalue()


async def story_data(uid, kind) -> dict:
    if kind == "week":
        a, b = week_bounds(today())
        marks = ",".join("?" * len(XP_KINDS))
        rows = await db.fetch(f"SELECT user_id, SUM(amount) AS s FROM kurs_coins WHERE amount > 0 AND d>=? AND d<=? AND kind IN ({marks}) GROUP BY user_id ORDER BY s DESC",
                              d_iso(a), d_iso(b), *XP_KINDS)
        ok = [(member_name(r["user_id"]), f"{int(r['s'])} XP") for r in rows
              if r["user_id"] in _members and r["user_id"] not in _HID and not _members[r["user_id"]].get("blocked")]
        return {"title": f"Hafta natijalari · {a.day:02d}.{a.month:02d} – {b.day:02d}.{b.month:02d}", "rows": ok[:10], "foot": "Siz ham qo‘shiling!"}
    p = await profile_data(uid, uid)
    L, D, K = p["lvl"], p["duel"], p["kurs"]
    return {"title": "Mening natijam", "name": p["name"], "sub": f"{L['n']}-daraja · {_story_txt(L['title'])} · {L['xp']} XP", "bar": L["cur"] / max(1, L["need"]),
            "cells": [(f"{K['day'] or 1}-kun" if K else "—", f"kurs · {K['pct'] or 0}%" if K else "kursga yozilmagan"),
                      (str(K["streak"] if K else 0), "kunlik zanjir"),
                      (str(K["band"]) if K and K["band"] is not None else str(p["elo"]["r"]), "IELTS ball" if K and K["band"] is not None else "duel reytingi"),
                      (f"{D['win']} / {D['games']}", "duelda g‘alaba"), (str(p["words"]), "so‘z o‘rganildi"), (str(p["books_done"]), "kitob o‘qildi")],
            "foot": "Ingliz tilini birga o‘rganamiz"}


@api
async def f_story(request, body):
    """POST {kind: me|week, send?: true} — rasm tayyorlaydi: havola (hikoya uchun) yoki bot orqali o'ziga yuborish."""
    uid = request["uid"]
    kind = "week" if body.get("kind") == "week" else "me"
    if kind == "week" and not staff_on(request, uid):
        raise FamError("Hafta natijalarini admin yoki menejer ulashadi (Admin rejimida).", 403)
    k = (uid, d_iso(today()))
    if _story_n.get(k, 0) >= STORY_DAY:
        raise FamError("Bugungi rasm limiti tugadi — ertaga davom eting.")
    _story_n[k] = _story_n.get(k, 0) + 1
    img = await asyncio.to_thread(story_image, await story_data(uid, kind))
    if body.get("send"):
        bot = _BOT["b"]
        if not bot or os.getenv("NO_TELEGRAM"):
            raise FamError("Bot ulanmagan.")
        try:
            await bot.send_photo(uid, BufferedInputFile(img, filename="natija.jpg"), caption="📲 Natijangiz tayyor — do‘stlaringizga yoki kanalingizga yuboring.")
        except Exception:
            raise FamError("Bot sizga yoza olmadi — avval botda /start bosing.")
        return {"ok": True, "sent": True}
    import secrets
    name = secrets.token_urlsafe(18) + ".jpg"

    def save():
        STORY_DIR.mkdir(exist_ok=True)
        for f in STORY_DIR.glob("*.jpg"):
            if time.time() - f.stat().st_mtime > 86400:
                f.unlink(missing_ok=True)
        (STORY_DIR / name).write_bytes(img)
    await asyncio.to_thread(save)
    return {"ok": True, "path": f"/app/story/{name}", "url": f"{BASE_URL}/app/story/{name}" if BASE_URL else "", "link": invite_link(uid)}


async def page_story(request):
    n = request.match_info["name"]
    f = STORY_DIR / n
    if not STORY_RX.match(n) or not f.is_file() or time.time() - f.stat().st_mtime > 86400:
        raise web.HTTPNotFound()
    return web.FileResponse(f, headers={"Content-Type": "image/jpeg", "Cache-Control": "private, max-age=3600", "X-Robots-Tag": "noindex"})


# ---------------------------- 💬 Taklif va shikoyatlar ----------------------------
FB_KINDS = {"idea": "💡 Taklif", "bad": "⚠️ Shikoyat", "bug": "🐞 Xatolik"}
FB_DAY = 10                                 # kuniga bitta a'zodan ko'pi bilan shuncha murojaat


def fb_out(r) -> dict:
    return {"id": r["id"], "user": r["user_id"], "name": member_name(r["user_id"]), "kind": r["kind"], "kind_t": FB_KINDS.get(r["kind"], r["kind"]),
            "text": r["text"], "about": r["about"], "about_name": member_name(r["about"]) if r["about"] else "", "status": r["status"],
            "reply": r["reply"] or "", "reply_by": member_name(r["reply_by"]) if r["reply_by"] else "", "at": (r["created_at"] or "")[:16],
            "reply_at": (r["reply_at"] or "")[:16]}


@api
async def f_feedback(request, body):
    """GET — o'z murojaatlari (Admin rejimida — hammasi, ?st=new|done|all). POST {kind, text, about?} — yangi;
    Admin rejimida {id, reply} — javob (a'zoga bot orqali boradi), {id, status} — holat."""
    uid = request["uid"]
    staff = staff_on(request, uid)
    bot = _BOT["b"]
    if request.method == "POST":
        if body.get("id"):
            if not staff:
                raise FamError("Javobni admin yoki menejer yozadi.", 403)
            r = await db.fetchrow("SELECT * FROM feedback WHERE id=?", int(body["id"]))
            if not r:
                raise FamError("Murojaat topilmadi.", 404)
            at = now().strftime("%Y-%m-%d %H:%M")
            if body.get("reply") is not None:
                rep = str(body.get("reply") or "").strip()[:2000]
                if not rep:
                    raise FamError("Javob matnini yozing.")
                await db.execute("UPDATE feedback SET reply=?, reply_by=?, reply_at=?, status='done' WHERE id=?", rep, uid, at, r["id"])
                if bot and not os.getenv("NO_TELEGRAM"):
                    await _notify(bot, r["user_id"], f"💬 Murojaatingizga javob ({FB_KINDS.get(r['kind'], '')}):\n<i>{esc(r['text'][:300])}</i>\n\n"
                                                     f"<b>{esc(member_name(uid))}:</b> {esc(rep)}", app_kb())
            elif body.get("status") in ("new", "done"):
                await db.execute("UPDATE feedback SET status=? WHERE id=?", body["status"], r["id"])
            return {"ok": True}
        kind = body.get("kind") if body.get("kind") in FB_KINDS else "idea"
        text = re.sub(r"[ \t]+", " ", str(body.get("text") or "")).strip()[:2000]
        if len(text) < 5:
            raise FamError("Fikringizni batafsilroq yozing.")
        about = _pint(body.get("about"), "Kim haqida", 0, 10 ** 15, 0) or None
        if about and about not in _members:
            about = None
        n = (await db.fetchrow("SELECT COUNT(*) AS n FROM feedback WHERE user_id=? AND created_at>=?", uid, d_iso(today())) or {}).get("n") or 0
        if n >= FB_DAY:
            raise FamError(f"Bugun {FB_DAY} ta murojaat yubordingiz — ertaga davom eting.")
        at = now().strftime("%Y-%m-%d %H:%M")
        fid = await db.insert("INSERT INTO feedback(user_id, kind, text, about, status, created_at) VALUES(?, ?, ?, ?, 'new', ?) RETURNING id",
                              uid, kind, text, about, at)
        if bot and not os.getenv("NO_TELEGRAM"):
            txt = (f"💬 <b>Yangi murojaat</b> · {FB_KINDS[kind]}\n👤 {esc(member_name(uid))}" + (f"\n🎯 Kim haqida: {esc(member_name(about))}" if about else "")
                   + f"\n\n{esc(text[:1500])}")
            for s_ in list(dict.fromkeys(list(ADMIN_IDS) + sorted(_MGR))):
                if s_ != uid:
                    await _notify(bot, s_, txt, staff_kb())
                    await asyncio.sleep(0.05)
        return {"ok": True, "id": fid}
    if staff:
        st = request.query.get("st") or "new"
        rows = await db.fetch("SELECT * FROM feedback " + ("" if st == "all" else "WHERE status=? ") + "ORDER BY id DESC LIMIT 200",
                              *([] if st == "all" else [st]))
        cnt = {r["status"]: r["n"] for r in await db.fetch("SELECT status, COUNT(*) AS n FROM feedback GROUP BY status")}
        return {"items": [fb_out(r) for r in rows], "staff": True, "new": cnt.get("new", 0), "done": cnt.get("done", 0), "kinds": FB_KINDS}
    rows = await db.fetch("SELECT * FROM feedback WHERE user_id=? ORDER BY id DESC LIMIT 50", uid)
    return {"items": [fb_out(r) for r in rows], "staff": False, "kinds": FB_KINDS}


# @@@ MAIN @@@
# ---------------------------- 🤖 Bot: /start (taklif havolasi bilan), fon sikli, ishga tushirish ----------------------------
START_TEXT = ("🎓 <b>English kurs</b> — ingliz tilini noldan IELTS 7.0 gacha o‘rganing!\n\n"
              "📚 Kunlik darslar: lug‘at, grammatika, Reading, Listening, Writing, Speaking\n"
              "📖 Lug‘at: 41 ta kitob, so‘z o‘yinlari va takrorlash\n"
              "🧑‍🏫 SI ustoz: Writing va Speaking’ni tekshiradi, savollarga javob beradi\n"
              "📋 Mock imtihonlar · ⚔️ do‘stlar bilan so‘z dueli · 🪙 tangalar\n\n"
              "Pastdagi <b>«Kurs»</b> tugmasini bosing.")


@router.message(Command("myid"))
async def cmd_myid(message: Message):
    await message.answer(f"Telegram ID: <code>{message.from_user.id}</code>")


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start(message: Message, command: CommandObject):
    uid = message.from_user.id
    arg = (command.args or "").strip()
    ref = int(arg[1:]) if re.fullmatch(r"f\d{3,15}", arg) else None
    new = uid not in _members
    await member_touch(message.from_user, ref if new else None)
    txt = START_TEXT
    if ref and ref != uid and ref in _members:
        if not new:
            await friend_add(uid, ref)
        txt = f"🤝 Siz <b>{esc(member_name(ref))}</b> bilan do‘st bo‘ldingiz — endi duel o‘ynab, natijalarni solishtirasiz.\n\n" + txt
        if new:
            await _notify(message.bot, ref, f"🤝 <b>{esc(member_name(uid))}</b> taklifingiz bilan qo‘shildi — endi do‘stsiz!", app_kb())
    await message.answer(txt, reply_markup=app_kb())


@router.message(Command("dost"), F.chat.type == ChatType.PRIVATE)
async def cmd_friend(message: Message):
    await member_touch(message.from_user)
    link = invite_link(message.from_user.id)
    await message.answer("👥 Do‘stingizga shu havolani yuboring — u qo‘shilganda do‘st bo‘lasiz:\n" + (link or "(bot username aniqlanmadi)"))


@router.message(Command("stat"), F.chat.type == ChatType.PRIVATE)
async def cmd_stat(message: Message):
    if not is_staff(message.from_user.id):
        return
    t = d_iso(today())
    enr = await db.fetchrow("SELECT COUNT(*) AS n FROM kurs_enroll")
    new = sum(1 for m in _members.values() if (m.get("created_at") or "")[:10] == t)
    act = sum(1 for x in _seen.values() if _pclock() - x < 86400)
    await message.answer(f"📊 Foydalanuvchilar: <b>{len(_members)}</b> (bugun +{new})\n🎓 Kursga yozilgan: <b>{(enr or {}).get('n') or 0}</b>\n"
                         f"🟢 Oxirgi 24 soatda ilovada: <b>{act}</b>")


@router.message(Command("zaxira"), F.chat.type == ChatType.PRIVATE)
async def cmd_backup(message: Message):
    """🗄 Zaxira nusxani hozir olish (admin/menejer)."""
    if not is_staff(message.from_user.id):
        return
    if not await backup_send(message.bot, [message.from_user.id], ["qo‘lda"]):
        await message.answer("Zaxira nusxani yuborib bo‘lmadi.")


@router.message(Command("menejer"), F.chat.type == ChatType.PRIVATE)
async def cmd_manager(message: Message):
    """🛠 Admin/menejer uchun alohida kirish: Boshqaruv bo'limini ochadigan tugma."""
    uid = message.from_user.id
    if not is_staff(uid):
        return
    await message.answer(f"🛠 <b>Boshqaruv</b> ({'admin' if is_admin(uid) else 'menejer'})\n"
                         "A’zolar ro‘yxati, faollik, shaxsiy xabar, e’lon, bloklash" + (", menejer tayinlash" if is_admin(uid) else "") + ".\n"
                         f"🔔 Yangi a’zo xabari: {'o‘chiq' if uid in _MUTE else 'yoqilgan'}.", reply_markup=staff_kb())


# --- 🔎 /skan — kanaldagi ESKI postlarni ulash. Bot kanalga admin bo'lishidan oldingi postlarni Telegram botga yubormaydi,
# shuning uchun bot har bir postni adminga jim forward qiladi, fayl nomini o'qib ulaydi va forwardni darhol o'chiradi.
_SKAN = {"run": False}


async def skan_last_id(ch) -> int:
    """Ochiq kanalning oxirgi post raqami (t.me/s/<kanal> sahifasidan); topilmasa 0."""
    import aiohttp
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s_:
            async with s_.get(f"https://t.me/s/{ch}") as r:
                html = await r.text()
        ids = [int(x) for x in re.findall(rf"{re.escape(ch)}/(\d+)", html, re.I)]
        return max(ids) if ids else 0
    except Exception:
        return 0


async def skan_run(bot: Bot, uid: int, ch: str, a: int, b: int, status: Message):
    from aiogram.exceptions import TelegramRetryAfter
    cnt = {"audio": 0, "linked": 0, "pending": 0, "skip": 0, "nonum": 0, "empty": 0}
    last = a - 1
    try:
        chat = await bot.get_chat(f"@{ch}")
        miss = 0
        for mid in range(a, b + 1):
            if not _SKAN["run"]:
                break
            last = mid
            fm = None
            for _ in range(3):
                try:
                    fm = await bot.forward_message(chat_id=uid, from_chat_id=chat.id, message_id=mid, disable_notification=True)
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after + 1)
                except Exception:
                    break
            if not fm:
                cnt["empty"] += 1
                miss += 1
                if b == 10 ** 6 and miss >= 50:          # oxiri noma'lum — ketma-ket 50 ta bo'sh raqamdan keyin to'xtaymiz
                    break
                continue
            miss = 0
            try:
                r = await vid_channel_post(fm, bot, chat, mid) or "skip"
                cnt[r if r in cnt else "skip"] += 1
            except Exception:
                log.exception("🔎 skan: %s/%s", ch, mid)
            finally:
                try:
                    await bot.delete_message(chat_id=uid, message_id=fm.message_id)
                except Exception:
                    pass
            if mid % 25 == 0:
                try:
                    await status.edit_text(f"🔎 Skan: {mid}/{b if b < 10 ** 6 else '?'} · 🔊 {cnt['audio']} · ▶ {cnt['linked']}")
                except Exception:
                    pass
            await asyncio.sleep(0.7)
    except Exception as e:
        log.exception("🔎 skan to'xtadi")
        cnt["xato"] = type(e).__name__
    finally:
        _SKAN["run"] = False
    await bot.send_message(uid, f"✅ Skan tugadi (@{ch}, {a}–{last}).\n"
                                f"🔊 Audio fayllar: <b>{cnt['audio']}</b>\n▶ Video darslar: <b>{cnt['linked']}</b>\n"
                                f"⏳ Tasdiq kutayotgan: {cnt['pending']}\n❔ Video, lekin dars raqami topilmadi: {cnt['nonum']}\n"
                                f"▫️ Boshqa postlar: {cnt['skip']} · bo‘sh raqamlar: {cnt['empty']}"
                                + (f"\n⚠️ Xato: {cnt['xato']}" if cnt.get("xato") else ""))


@router.message(Command("skan"), F.chat.type == ChatType.PRIVATE)
async def cmd_skan(message: Message, command: CommandObject):
    """/skan [kanal] [dan] [gacha] — kanal postlarini qaytadan o'qib, audio va videolarni ulaydi. /skan stop — to'xtatish."""
    if not is_admin(message.from_user.id):
        return
    args = (command.args or "").split()
    if args[:1] == ["stop"]:
        _SKAN["run"] = False
        await message.answer("⏹ Skan to‘xtatilmoqda…")
        return
    if _SKAN["run"]:
        await message.answer("🔎 Skan allaqachon ketyapti. To‘xtatish: /skan stop")
        return
    ch = next((x.lstrip("@") for x in args if not x.isdigit()), None) or sorted(KURS_CHANNELS)[0]
    nums = [int(x) for x in args if x.isdigit()]
    a = nums[0] if nums else 1
    b = nums[1] if len(nums) > 1 else (await skan_last_id(ch) or 10 ** 6)
    _SKAN["run"] = True
    status = await message.answer(f"🔎 @{ch} kanali skanerlanmoqda: {a}–{b if b < 10 ** 6 else '…'}. "
                                  "Bir necha daqiqa oladi — chatda xabarlar chiqib, darhol o‘chib turadi. To‘xtatish: /skan stop")
    asyncio.get_running_loop().create_task(skan_run(message.bot, message.from_user.id, ch, a, b, status))


# ---------------------------- 📝 Referat boti reklamasi: har REKLAMA_KUN kunda (standart 3) REKLAMA_SOAT dan keyin hamma a'zolarga ----------------------------
REK_BOT = (os.getenv("REKLAMA_BOT") or "Taqdimot_testlar_hujjatlar_bot").strip().lstrip("@")
REK_KUN = int(os.getenv("REKLAMA_KUN") or 3)
REK_AT = (os.getenv("REKLAMA_SOAT") or "19:00").strip()
REK_MATN = [
    "📝 <b>Referat, slayd yoki test kerakmi?</b>\n\n"
    "Bizning yana bir botimiz buni bir neça daqiqada qilib beradi:\n"
    "1️⃣ Mavzuni yozasiz\n2️⃣ Tilni va hajmni tanlaysiz\n3️⃣ Tayyor Word yoki PowerPoint fayl keladi\n\n"
    f"👉 @{REK_BOT}",
    "📊 <b>Ertaga taqdimot, slayd esa hali yöqmi?</b>\n\n"
    "Botga mavzuni yozing — tayyor PowerPoint taqdimot keladi:\n"
    "✅ Sarlavha va reja\n✅ Har slaydda qisqa, tuşunarli matn\n✅ Özbek, rus yoki ingliz tilida\n\n"
    f"👉 @{REK_BOT}",
    "📄 <b>Referat, mustaqil iş, kurs işi</b> — Word formatida, tayyor holda:\n"
    "• Titul varağı va reja\n• Kiriş, asosiy qism, xulosa\n• Foydalanilgan adabiyotlar\n\n"
    "Faylni oçib, xohlagan joyini özgartirişingiz mumkin.\n\n"
    f"👉 @{REK_BOT}",
    "✅ <b>Testga tayyorlanyapsizmi?</b>\n\n"
    "Mavzuni yozing — bot javoblari bilan test tuzib beradi. Öqituvçilar uçun ham qulay: "
    "nazorat işi va testlarni tez tayyorlaydi.\n\n"
    f"👉 @{REK_BOT}",
]


async def reklama_tick(bot, n: datetime):
    if not bot or os.getenv("NO_TELEGRAM") or not REK_BOT or n.strftime("%H:%M") < REK_AT:
        return
    last = await kv_get("reklama_last")
    if last and (n.date() - date.fromisoformat(last)).days < REK_KUN:
        return
    await kv_set("reklama_last", d_iso(n.date()))      # xato bo'lsa ham shu davrda qayta yubormaydi
    i = int(await kv_get("reklama_n") or 0)
    await kv_set("reklama_n", str(i + 1))
    asyncio.get_running_loop().create_task(reklama_send(bot, i))   # yuborish fonda: 30 soniyalik tsiklni to'xtatmasin


async def reklama_send(bot, i: int):
    body = REK_MATN[i % len(REK_MATN)]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📝 Botni oçiş", url=f"https://t.me/{REK_BOT}?start=kurs")]])
    ok = bad = 0
    for u in list(_members):
        if (_members.get(u) or {}).get("blocked"):
            continue
        try:
            await bot.send_message(u, body, reply_markup=kb, disable_web_page_preview=True)
            ok += 1
        except Exception:
            bad += 1
        await asyncio.sleep(0.05)
    log.info("📝 reklama #%s: %s ta, yetmadi %s", i % len(REK_MATN) + 1, ok, bad)


async def tick(bot: Bot):
    n = now()
    try:
        if time.time() - _last_req[0] < 600:   # ilova ishlatilayotgan paytda ulanishni iliq tutish
            await db.ping()
    except Exception:
        log.exception("DB keep-alive")
    try:
        await kurs_tick(bot, n)
    except Exception:
        log.exception("Kurs eslatmalari")
    try:
        await backup_tick(bot, n)
    except Exception:
        log.exception("Zaxira")
    try:
        await bkc_tick(bot, n)
    except Exception:
        log.exception("Zaxira kanali")
    try:
        await reklama_tick(bot, n)
    except Exception:
        log.exception("Reklama")


async def loop(bot: Bot):
    while True:
        try:
            await tick(bot)
        except Exception:
            log.exception("Eslatmalarda xato")
        await asyncio.sleep(30)


def build_app() -> web.Application:
    if not TOKEN:
        raise SystemExit("BOT_TOKEN kiritilmagan (.env yoki Render → Environment).")
    app = web.Application(client_max_size=12 * 1024 ** 2)
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    add_routes(app, bot)
    if BASE_URL:
        SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=SECRET).register(app, path="/webhook")

    async def on_start(_app):
        global BOT_USERNAME
        try:
            BOT_USERNAME = os.getenv("BOT_USERNAME") or ("" if os.getenv("NO_TELEGRAM") else (await bot.get_me()).username or "")
        except Exception:
            log.exception("Bot username olinmadi")
        await db.connect()
        await load_cache()
        kurs_load()
        try:
            await bq_refresh()
            await ustoz_seed()
        except Exception:
            log.exception("Kitob testlari yoki Ustoz ro'yxati yuklanmadi")
        asyncio.create_task(loop(bot))
        asyncio.create_task(_prewarm())
        asyncio.create_task(_hb_loop(bot))
        try:
            if os.getenv("NO_TELEGRAM"):             # lokal sinov: Telegram'ga ulanmaydi (faqat ilova va API)
                pass
            elif BASE_URL:
                await bot.set_webhook(f"{BASE_URL}/webhook", secret_token=SECRET,
                                      allowed_updates=["message", "callback_query", "channel_post", "edited_channel_post", "my_chat_member"])
                await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Kurs", web_app=WebAppInfo(url=f"{BASE_URL}/app")))
            else:
                await bot.delete_webhook()
                asyncio.create_task(dp.start_polling(bot, handle_signals=False,
                                                     allowed_updates=["message", "callback_query", "channel_post", "edited_channel_post", "my_chat_member"]))
        except Exception:
            log.exception("Telegram'ga ulanib bo'lmadi (token yoki internet)")
        log.info("English kurs boti ishga tushdi: @%s (%s foydalanuvchi)", BOT_USERNAME, len(_members))
        if os.getenv("RENDER") and not DATABASE_URL.startswith("postgres"):      # faqat Render (vaqtinchalik disk); Oracle'da SQLite doimiy
            for uid in ADMIN_IDS:
                await _notify(bot, uid, "⚠️ DATABASE_URL kiritilmagan: ma’lumotlar vaqtinchalik faylda va server qayta ishga tushganda o‘chadi. "
                                        "Render → Environment’ga Neon manzilini qo‘shing.")

    async def on_stop(_app):
        try:
            await db.close()
            await bot.session.close()
        except Exception:
            pass
    app.on_startup.append(on_start)
    app.on_shutdown.append(stop_guard)
    app.on_cleanup.append(on_stop)
    return app


STOP_GRACE = 5           # to'xtashda ochiq so'rovlarga (sekin audio yuklash, Ustoz oqimi) shuncha soniya beriladi
STOP_HARD = 20           # shundan keyin ham chiqmasa — qayerda qotgani jurnalga yoziladi va jarayon o'zi tugaydi (systemd 90 s kutmasin)


async def stop_guard(_app):
    """⏹ Deploy/qayta ishga tushirish: bazaga har yozuv darhol commit qilinadi, shuning uchun majburiy chiqish ma'lumotni buzmaydi."""
    import faulthandler
    import threading
    log.info("⏹ To‘xtash boshlandi")

    def hard():
        log.warning("⏹ %s s da to‘xtamadi — qotgan joylar quyida, jarayon majburan tugatiladi", STOP_HARD)
        try:
            faulthandler.dump_traceback(all_threads=True)
        finally:
            os._exit(0)
    t = threading.Timer(STOP_HARD, hard)
    t.daemon = True
    t.start()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    web.run_app(build_app(), host="0.0.0.0", port=int(os.getenv("PORT") or 8080), shutdown_timeout=STOP_GRACE)
