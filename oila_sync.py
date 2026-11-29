"""🔗 Oila boti → shu bot: kurs, lug'at va kitob natijalarini qabul qilish (bir tomonlama).

Himoya: admin /oila_ulash bilan olgan tasodifiy kalit (bazada faqat sha256 saqlanadi); kalit ko'pi bilan ikki kishiga
bog'lanadi (birinchi kelgan ID lar) va faqat shu botga kirgan a'zolarga yozadi.
oila_imp — qaysi qator oxirgi marta qanday kelgani: bir xil qator qayta kelsa, hech narsa o'zgarmaydi.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import secrets

from aiohttp import web
from aiogram import F
from aiogram.enums import ChatType
from aiogram.filters import Command

log = logging.getLogger("kurs.oila_sync")
K = None                 # kurs_bot moduli
KEY, IDS = "oila_key", "oila_ids"
MAX_IDS = 2
_lock = asyncio.Lock()
_ready = [False]

TABLES = {
    "kurs_enroll": (("course",), ("start", "exam", "target", "created_at")),
    "kurs_prog": (("course", "day", "block"), ("score", "total", "data", "feedback", "band", "at")),
    "kurs_words": (("course", "w"), ("uz", "ex", "box", "due")),
    "kurs_wcard": (("course", "k"), ("wrong", "rightv", "why", "cat", "box", "due", "created", "source")),
    "kurs_mist": (("course", "day", "block", "qi"), ("wrong", "hits", "at")),
    "kurs_log": (("course", "d", "kind"), ("n", "ok")),
    "kurs_mock": (("course", "n", "part"), ("data", "score", "total", "band", "feedback", "started", "finished")),
    "lugat_prog": (("b", "u", "ex"), ("best", "total", "tries", "at")),
    "lugat_srs": (("b", "u", "w"), ("box", "due")),
    "kurs_coins": (("course", "at", "d", "kind", "ref", "amount", "note"), ()),
    "book_quiz": (("book",), ("best", "total", "tries", "last_at")),
    "book_quiz_try": (("book", "score", "total", "secs", "at"), ()),
}
PK = {"lugat_srs": ("b", "w")}                    # birlamchi kaliti boshqacha jadval
BOOK_COLS = ("title", "author", "pages", "current", "start_page", "status", "started", "due", "finished", "created_at", "rating", "summary", "private", "fmt")
RANK = {"want": 0, "reading": 1, "done": 2}


def _h(x) -> str:
    return hashlib.md5(json.dumps(x, ensure_ascii=False).encode()).hexdigest()


async def ex(sql, *a):
    """Yozish: SQLite'da commit paket oxirida (har qatorda diskka yozilmasin)."""
    if K.db.pg:
        await K.db.execute(sql, *a)
        return
    K.db._bump(sql)
    await K.db.lite.execute(sql, a)


async def ensure():
    if not _ready[0]:
        await K.db.execute("CREATE TABLE IF NOT EXISTS oila_imp (user_id BIGINT NOT NULL, t TEXT NOT NULL, k TEXT NOT NULL, h TEXT NOT NULL, x TEXT, "
                           "PRIMARY KEY (user_id, t, k))")
        _ready[0] = True


async def mark(uid, t, k, h, x=None):
    await ex("INSERT INTO oila_imp(user_id, t, k, h, x) VALUES(?, ?, ?, ?, ?) ON CONFLICT(user_id, t, k) DO UPDATE SET h=excluded.h, x=excluded.x",
             uid, t, k, h, x)


def pct(s, t) -> float:
    return (s or 0) / t if t else -1.0


async def put_coin(uid, r: dict, known):
    """Faqat kurs, lug'at va kitob uchun ishlab topilgan tangalar (duel va sarf emas); shu ish uchun tanga berilgan bo'lsa — takrorlanmaydi."""
    if known or r["kind"] not in set(K.XP_KINDS) - set(K.COIN_GROUPS["game"]):
        return
    if type(r["amount"]) is not int or not 0 < r["amount"] <= 1000:
        return
    ref = r["ref"]
    if ref and str(ref).startswith(("fin:", "tx:")):      # kitob va suhbat raqamlari ikki bazada boshqa-boshqa
        ref = "oila-" + str(ref)
    if ref and await K.db.fetchrow("SELECT 1 AS x FROM kurs_coins WHERE user_id=? AND ref=?", uid, ref):
        return
    await ex("INSERT INTO kurs_coins(user_id, course, at, d, kind, ref, amount, note) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
             uid, r["course"], r["at"], r["d"], r["kind"], ref, r["amount"], r["note"])


async def put(uid, t, r: dict, known):
    """Bitta qatorni qo'shadi. known — shu qator oldin ham oila botidan kelgan (so'nggi holati ustun)."""
    if t == "kurs_coins":
        await put_coin(uid, r, known)
        return
    if t == "book_quiz_try":
        if not known and not await K.db.fetchrow("SELECT 1 AS x FROM book_quiz_try WHERE user_id=? AND book=? AND at=?", uid, r["book"], r["at"]):
            await ex("INSERT INTO book_quiz_try(user_id, book, score, total, secs, at) VALUES(?, ?, ?, ?, ?, ?)",
                     uid, r["book"], r["score"], r["total"], r["secs"], r["at"])
        return
    keys, cols = TABLES[t]
    pk = PK.get(t, keys)
    w = " AND ".join(f"{c}=?" for c in pk)
    old = await K.db.fetchrow(f"SELECT * FROM {t} WHERE user_id=? AND {w}", uid, *(r[c] for c in pk))
    if not old:
        al = keys + cols
        await ex(f"INSERT INTO {t}(user_id, {', '.join(al)}) VALUES({', '.join('?' * (len(al) + 1))}) ON CONFLICT DO NOTHING", uid, *(r[c] for c in al))
        return
    n = {}
    if t == "kurs_enroll":
        if r["start"] and r["start"] < old["start"]:
            n = {"start": r["start"]}
    elif t in ("kurs_prog", "kurs_mock"):
        a, b = pct(r["score"], r["total"]), pct(old["score"], old["total"])
        at = "at" if t == "kurs_prog" else "finished"
        if a > b or (a == b and str(r[at] or "") >= str(old[at] or "")):
            n = {c: r[c] for c in cols}
            if not r["feedback"] and old["feedback"] and r["data"] == old["data"]:
                n.pop("feedback")
                n.pop("band")
    elif t in ("kurs_words", "kurs_wcard", "lugat_srs"):
        if known or (r["box"] or 0) > (old["box"] or 0):
            n = {"box": r["box"] or 0, "due": r["due"]}
    elif t == "kurs_log":
        n = {c: max(r[c] or 0, old[c] or 0) for c in cols}
    elif t in ("lugat_prog", "book_quiz"):
        if pct(r["best"], r["total"]) > pct(old["best"], old["total"]):
            n = {c: r[c] for c in cols}
        n["tries"] = max(r["tries"] or 0, old["tries"] or 0)
    elif t == "kurs_mist" and known:
        n = {c: r[c] for c in cols}
    n = {c: v for c, v in n.items() if old[c] != v}
    if n:
        await ex(f"UPDATE {t} SET {', '.join(c + '=?' for c in n)} WHERE user_id=? AND {w}", *n.values(), uid, *(r[c] for c in pk))


async def find_book(uid, r):
    """Bog'lanmagan kitobni shu botda alohida yuritilgan (hali bog'lanmagan) kitoblar orasidan topadi."""
    used = {bref(y["x"])[1] for y in await K.db.fetch("SELECT x FROM oila_imp WHERE user_id=? AND t='books'", uid) if y["x"]}
    bk = K.book_key(r["title"])
    for y in await K.db.fetch("SELECT * FROM books WHERE user_id=? ORDER BY id", uid):
        if y["id"] not in used and K.book_key(y["title"]) == bk and (y["fmt"] or "") == (r["fmt"] or ""):
            return y
    return None


def bref(x):
    """oila_imp.x: 'm12|nom' -> (shu yerda alohida yuritilganmi, raqami, nom kaliti)."""
    a, _, name = x.partition("|")
    return a.startswith("m"), int(a.lstrip("m")), name


async def put_book(uid, r: dict, x):
    """Kitob + jurnali, iqtiboslari, mutolaa vaqti. x — shu botdagi raqami ('12|nom' — oila botidan yaratilgan, 'm12|nom' — shu yerda bor edi, birlashdi)."""
    if x:
        mine, bid, _ = bref(x)
        b = await K.db.fetchrow("SELECT * FROM books WHERE id=? AND user_id=?", bid, uid)
        if not b:
            return x                              # shu botda o'chirilgan — qaytarilmaydi
    else:
        b = await find_book(uid, r)
        mine = bool(b)
    if not b:
        bid = await K.db.insert(f"INSERT INTO books(user_id, {', '.join(BOOK_COLS)}) VALUES({', '.join('?' * (len(BOOK_COLS) + 1))}) RETURNING id",
                                uid, *(r[c] for c in BOOK_COLS))
    else:
        bid, n = b["id"], {}
        if mine:                                  # shu botda ham yuritilgan kitob: orqaga qaytmaydi
            if RANK.get(r["status"], 1) > RANK.get(b["status"], 1) or r["current"] > (b["current"] or 0):
                n["current"] = max(r["current"], b["current"] or 0)
                n["pages"] = max(r["pages"] or 0, b["pages"] or 0) or None
                if RANK.get(r["status"], 1) >= RANK.get(b["status"], 1):
                    n.update({c: r[c] or b[c] for c in ("status", "started", "due", "finished")})
            for c in ("author", "pages", "rating", "summary"):
                if not b[c] and r[c] and c not in n:
                    n[c] = r[c]
        else:
            n = {c: r[c] for c in BOOK_COLS if c not in ("private", "created_at") and not (c in ("rating", "summary") and not r[c])}
        if r["private"]:                          # 🔒 oila botida shaxsiy bo'lsa — bu yerda ham; bu yerda yashirilgani ochilmaydi
            n["private"] = 1
        n = {c: v for c, v in n.items() if b[c] != v}
        if n:
            await ex(f"UPDATE books SET {', '.join(c + '=?' for c in n)} WHERE id=?", *n.values(), bid)
    have = {y["day"]: y["page"] for y in await K.db.fetch("SELECT day, page FROM book_log WHERE book_id=?", bid)}
    for day, page in r["log"]:
        if have.get(day) != page and (not mine or page > have.get(day, -1)):
            await ex("INSERT INTO book_log(book_id, day, page) VALUES(?, ?, ?) ON CONFLICT(book_id, day) DO UPDATE SET page=excluded.page", bid, day, page)
    qs = {y["text"] for y in await K.db.fetch("SELECT text FROM book_quotes WHERE book_id=?", bid)}
    for text, page, at in r["quotes"]:
        if text not in qs:
            await ex("INSERT INTO book_quotes(book_id, text, page, created_at) VALUES(?, ?, ?, ?)", bid, text, page, at)
    ss = {(y["day"], y["at"]) for y in await K.db.fetch("SELECT day, at FROM book_session WHERE book_id=?", bid)}
    for day, mins, pages, at in r["sess"]:
        if (day, at) not in ss:
            await ex("INSERT INTO book_session(user_id, book_id, day, minutes, pages, at) VALUES(?, ?, ?, ?, ?, ?)", uid, bid, day, mins, pages, at)
    return f"{'m' if mine else ''}{bid}|{K.book_key(r['title'])}"


async def take(uid, t, rows, keep) -> int:
    n = 0
    led = {y["k"]: y for y in await K.db.fetch("SELECT k, h, x FROM oila_imp WHERE user_id=? AND t=?", uid, t)}
    now_keys = {str(k) for k, _ in rows}
    for k, row in rows:
        k, h = str(k), _h(row)
        y = led.get(k)
        if y and y["h"] == h:
            continue
        x = y["x"] if y else None
        if t == "books":
            r = {c: row.get(c) for c in BOOK_COLS}
            r.update({c: row.get(c) or [] for c in ("log", "quotes", "sess")}, current=r["current"] or 0, start_page=r["start_page"] or 0)
            if not x:                             # oila bazasi tiklanib, raqami o'zgargan o'sha kitob (yaratilgan vaqti va nomi bir xil)
                bk, tail = K.book_key(r["title"]), "|" + k.partition("|")[2]
                x = next((z["x"] for zk, z in led.items() if zk.endswith(tail) and z["x"] and bref(z["x"])[2] == bk and zk not in now_keys), None)
            x = await put_book(uid, r, x)
        elif t == "kvseen":
            kk = f"kvseen:{uid}:{row[0]}"
            if not await K.kv_get(kk):
                await K.kv_set(kk, str(row[1]))
        else:
            al = TABLES[t][0] + TABLES[t][1]
            if len(row) != len(al):
                raise web.HTTPBadRequest(text="columns")
            r = dict(zip(al, row))
            if t != "kurs_coins" and "course" in r and r["course"] not in K._kurs:
                continue                          # bu botda yo'q kurs
            await put(uid, t, r, bool(y))
        await mark(uid, t, k, h, x)
        n += 1
    if t == "kurs_mist" and isinstance(keep, list):
        gone = set(led) - set(keep)
        if len(gone) <= max(50, len(led) // 2):   # oila bazasi bo'shab qolgan bo'lsa — hech narsa o'chirilmaydi
            for k in gone:
                await ex("DELETE FROM kurs_mist WHERE user_id=? AND course=? AND day=? AND block=? AND qi=?", uid, *json.loads(k))
                await ex("DELETE FROM oila_imp WHERE user_id=? AND t=? AND k=?", uid, t, k)
    return n


async def api_sync(request):
    want = await K.kv_get(KEY)
    tok = (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    if not want or not tok or not hmac.compare_digest(hashlib.sha256(tok.encode()).hexdigest(), want):
        raise web.HTTPForbidden(text="key")
    try:
        body = json.loads(await request.read())
        ids = [int(u) for u in (body["hello"] if "hello" in body else [body["uid"]])]
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest(text="json")
    async with _lock:
        await ensure()
        pin = json.loads(await K.kv_get(IDS) or "[]")
        ok = []
        for u in ids:
            if u not in pin and len(pin) < MAX_IDS and u in K._members:
                pin.append(u)
                await K.kv_set(IDS, json.dumps(pin))
            if u in pin and u in K._members:
                ok.append(u)
        if "hello" in body:
            return web.json_response({"ready": ok})
        t = body.get("t")
        if not ok:
            return web.json_response({"ok": False})
        if t not in TABLES and t not in ("books", "kvseen"):
            raise web.HTTPBadRequest(text="table")
        try:
            n = await take(ids[0], t, body.get("rows") or [], body.get("keep"))
        finally:
            if K.db.lite:
                await K.db.lite.commit()
    return web.json_response({"ok": True, "n": n})


async def cmd_link(message):
    key = secrets.token_urlsafe(32)
    await K.kv_set(KEY, hashlib.sha256(key.encode()).hexdigest())
    await K.kv_set(IDS, "[]")
    await message.answer("🔗 Quyidagi qatorni nusxalab, <b>oila botiga</b> yuboring (boshqa hech kimga bermang):\n\n"
                         f"<code>/kurs_ulash {K.BASE_URL} {key}</code>\n\nKeyin bu xabarni o‘chiring. Uzish: /oila_uzish")


async def cmd_unlink(message):
    await K.kv_del(KEY)
    await K.kv_del(IDS)
    await message.answer("Oila boti bilan bog‘lanish uzildi. Ko‘chgan natijalar qoladi.")


def setup(app, module):
    global K
    K = module
    app.router.add_post("/fapi/oila_sync", api_sync)
    admin = F.func(lambda m: bool(m.from_user) and m.from_user.id in module.ADMIN_IDS)
    for name, fn in (("oila_ulash", cmd_link), ("oila_uzish", cmd_unlink)):
        module.router.message.register(fn, Command(name), F.chat.type == ChatType.PRIVATE, admin)
