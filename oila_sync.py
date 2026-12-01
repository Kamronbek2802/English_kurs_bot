"""🔗 Oila boti ⇄ shu bot: kurs, lug'at va kitob natijalari (ikki tomonlama; so'rovni doim oila boti yuboradi).

Himoya: admin /oila_ulash bilan olgan tasodifiy kalit (bazada faqat sha256 saqlanadi); kalit ko'pi bilan ikki kishiga
bog'lanadi (birinchi kelgan ID lar) va faqat shu botga kirgan a'zolarga yozadi.
oila_imp — qaysi qator oxirgi marta qanday kelgani: bir xil qator qayta kelsa, hech narsa o'zgarmaydi.
Orqaga (pull): shu yerda oila_imp dagidan farq qiladigan qatorlar asosi (hash) bilan qaytariladi; oila boti o'z qatori
shu asosga teng bo'lsagina qabul qiladi. Shu yerda a'zo o'zi o'chirgan kitob va chiqqan kursi oila_del ga yoziladi va oila botida ham o'chadi; shunchaki yo'qolgan qator — yo'q.
"""
import asyncio
import collections
import hashlib
import hmac
import json
import logging
import re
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
_out: dict = {}          # (uid, jadval, kalit) -> oila botiga oxirgi berilgan qator hash'i (aks-sado shu yerdagi yangiroq natijani bosmasin)
_outb: dict = {}         # (uid, kitob raqami) -> oila botiga oxirgi berilgan maydonlar va jurnal
_boot = secrets.token_hex(4)
PULL_CHARS = 1_500_000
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
BOOK_COLS = ("title", "author", "pages", "current", "start_page", "status", "started", "due", "finished", "created_at", "rating", "summary", "private", "fmt", "link")
LINK_RX = re.compile(r"https?://(?:www[.])?mutolaa[.](?:com|uz)/(?:[a-z]{2}/)?book/[A-Za-z0-9_%.-]{1,250}", re.I)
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
        await K.db.execute("CREATE TABLE IF NOT EXISTS oila_del (id TEXT PRIMARY KEY, user_id BIGINT NOT NULL, x TEXT NOT NULL)")
        _ready[0] = True


async def _tomb(uid, x: dict):
    await K.db.execute("INSERT INTO oila_del(id, user_id, x) VALUES(?, ?, ?)", secrets.token_hex(8), uid, json.dumps(x, ensure_ascii=False))


async def _pinned(uid) -> bool:
    return bool(await K.kv_get(KEY)) and uid in json.loads(await K.kv_get(IDS) or "[]")


async def del_book(uid, b):
    """A'zo kitobini o'chiryapti (f_book) — oila botida ham o'chsin."""
    if not await _pinned(uid):
        return
    async with _lock:
        await ensure()
        k = None
        for y in await K.db.fetch("SELECT k, x FROM oila_imp WHERE user_id=? AND t='books'", uid):
            if y["x"] and bref(y["x"])["id"] == b["id"]:
                k = y["k"]
                await K.db.execute("DELETE FROM oila_imp WHERE user_id=? AND t='books' AND k=?", uid, k)
        await _tomb(uid, {"t": "books", "k": k, "n": K.book_key(b["title"]), "fmt": b["fmt"] or "", "at": b["created_at"] or ""})


async def del_course(uid, course):
    """A'zo kursdan chiqyapti — oila botida ham chiqsin."""
    if not await _pinned(uid):
        return
    async with _lock:
        await ensure()
        for t, (keys, _) in TABLES.items():
            if "course" not in keys:
                continue
            for y in await K.db.fetch("SELECT k FROM oila_imp WHERE user_id=? AND t=?", uid, t):
                if json.loads(y["k"][:y["k"].rindex("]") + 1])[0] == course:
                    await ex("DELETE FROM oila_imp WHERE user_id=? AND t=? AND k=?", uid, t, y["k"])
        for k in [k for k in _out if k[0] == uid]:
            _out.pop(k)
        await _tomb(uid, {"t": "course", "course": course})


async def tombs(uid) -> list:
    return [{"id": y["id"], **json.loads(y["x"])} for y in await K.db.fetch("SELECT id, x FROM oila_del WHERE user_id=?", uid)]


async def mark(uid, t, k, h, x=None):
    await ex("INSERT INTO oila_imp(user_id, t, k, h, x) VALUES(?, ?, ?, ?, ?) ON CONFLICT(user_id, t, k) DO UPDATE SET h=excluded.h, x=excluded.x",
             uid, t, k, h, x)


def pct(s, t) -> float:
    return (s or 0) / t if t else -1.0


async def put_coin(uid, r: dict, known, x):
    """Faqat kurs, lug'at va kitob uchun ishlab topilgan tangalar (duel va sarf emas); shu ish uchun tanga berilgan bo'lsa — takrorlanmaydi."""
    if known or r["kind"] not in set(K.XP_KINDS) - set(K.COIN_GROUPS["game"]):
        return x
    if type(r["amount"]) is not int or not 0 < r["amount"] <= 1000:
        return x
    ref = r["ref"]
    if ref and str(ref).startswith("kurs-"):              # shu botning o'z tangasi oila botidan qaytdi
        ref = str(ref)[5:]
        if ref.startswith("c:"):
            return "="
        return "=" + ref
    if ref and await K.db.fetchrow("SELECT 1 AS x FROM kurs_coins WHERE user_id=? AND ref=? AND at=? AND kind=? AND amount=?",
                                   uid, ref, r["at"], r["kind"], r["amount"]):
        return "=" + ref
    if ref and str(ref).startswith(("fin:", "tx:")):      # kitob va suhbat raqamlari ikki bazada boshqa-boshqa
        ref = "oila-" + str(ref)
    if ref and await K.db.fetchrow("SELECT 1 AS x FROM kurs_coins WHERE user_id=? AND ref=?", uid, ref):
        return
    await ex("INSERT INTO kurs_coins(user_id, course, at, d, kind, ref, amount, note) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
             uid, r["course"], r["at"], r["d"], r["kind"], ref, r["amount"], r["note"])
    return "=" + (ref or "")


async def put(uid, t, r: dict, known, x=None):
    """Bitta qatorni qo'shadi. known — oila botidan oldin kelgan holatining hash'i (shu yerda tegilmagan bo'lsa, yangi holat aynan ko'chadi)."""
    if t == "kurs_coins":
        return await put_coin(uid, r, known, x)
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
    if known and _h([old[c] for c in keys + cols]) == known:
        n = {c: r[c] for c in cols}
    elif t == "kurs_enroll":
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


def bref(x) -> dict:
    """oila_imp.x (kitob): {id — shu botdagi raqami, n — nom kaliti, f — oxirgi kelgan maydonlar, log, q — iqtiboslar, s — mutolaa}."""
    return json.loads(x)


async def find_book(uid, r):
    """Bog'lanmagan kitobni shu botda alohida yuritilgan (hali bog'lanmagan) kitoblar orasidan topadi."""
    used = {bref(y["x"])["id"] for y in await K.db.fetch("SELECT x FROM oila_imp WHERE user_id=? AND t='books'", uid) if y["x"]}
    bk = K.book_key(r["title"])
    for y in await K.db.fetch("SELECT * FROM books WHERE user_id=? ORDER BY id", uid):
        if y["id"] not in used and K.book_key(y["title"]) == bk and (y["fmt"] or "") == (r["fmt"] or ""):
            return y
    return None


def join_book(b, r) -> dict:
    """Birinchi bog'lanish: shu botda ham yuritilgan kitob orqaga qaytmaydi."""
    n = {}
    if RANK.get(r["status"], 1) > RANK.get(b["status"], 1) or r["current"] > (b["current"] or 0):
        n["current"] = max(r["current"], b["current"] or 0)
        n["pages"] = max(r["pages"] or 0, b["pages"] or 0) or None
        if RANK.get(r["status"], 1) >= RANK.get(b["status"], 1):
            n.update({c: r[c] or b[c] for c in ("status", "started", "due", "finished")})
    for c in ("author", "pages", "rating", "summary", "link", "private"):
        if not b[c] and r[c] and c not in n:
            n[c] = r[c]
    return n


async def put_book(uid, r: dict, x):
    """Kitob (📖 va 🎧) jurnali, iqtiboslari va mutolaa vaqti bilan. Bog'langandan keyin oila botida nima o'zgarsa, o'sha o'zgaradi;
    faqat shu botda yozilgan narsaga tegilmaydi."""
    p = bref(x) if x else None
    if p:
        b = await K.db.fetchrow("SELECT * FROM books WHERE id=? AND user_id=?", p["id"], uid)
        if not b:
            return x                              # shu botda o'chirilgan — qaytarilmaydi
    else:
        b = await find_book(uid, r)
    if not b:
        bid = await K.db.insert(f"INSERT INTO books(user_id, {', '.join(BOOK_COLS)}) VALUES({', '.join('?' * (len(BOOK_COLS) + 1))}) RETURNING id",
                                uid, *(r[c] for c in BOOK_COLS))
    else:
        bid = b["id"]
        n = {c: r[c] for c in BOOK_COLS if c != "created_at" and r[c] != p["f"].get(c)} if p else join_book(b, r)
        out = _outb.get((uid, bid)) or {"f": {}, "log": {}}
        if p:
            n = {c: v for c, v in n.items() if c not in out["f"] or out["f"][c] != v}        # o'zimiz bergan qiymat qaytdi
        n = {c: v for c, v in n.items() if b[c] != v}
        if n:
            await ex(f"UPDATE books SET {', '.join(c + '=?' for c in n)} WHERE id=?", *n.values(), bid)
    was = p or {"log": {}, "q": [], "s": []}
    log = {d: pg for d, pg in r["log"]}
    olog = (_outb.get((uid, bid)) or {"log": {}})["log"] if b and p else {}
    have = {y["day"]: y["page"] for y in await K.db.fetch("SELECT day, page FROM book_log WHERE book_id=?", bid)}
    for d, pg in log.items():
        if olog.get(d) == pg and d in have:
            continue
        if (was["log"].get(d) != pg if p else pg > have.get(d, -1)) and have.get(d) != pg:
            await ex("INSERT INTO book_log(book_id, day, page) VALUES(?, ?, ?) ON CONFLICT(book_id, day) DO UPDATE SET page=excluded.page", bid, d, pg)
    for d in was["log"]:
        if d not in log and olog.get(d, 0) is not None:
            await ex("DELETE FROM book_log WHERE book_id=? AND day=?", bid, d)
    qs = {y["text"] for y in await K.db.fetch("SELECT text FROM book_quotes WHERE book_id=?", bid)}
    for text, page, at in r["quotes"]:
        if text not in qs and text not in was["q"]:
            await ex("INSERT INTO book_quotes(book_id, text, page, created_at) VALUES(?, ?, ?, ?)", bid, text, page, at)
    q_now = [y[0] for y in r["quotes"]]
    for text in was["q"]:
        if text not in q_now:
            await ex("DELETE FROM book_quotes WHERE book_id=? AND text=?", bid, text)
    ss = {(y["day"], y["at"]) for y in await K.db.fetch("SELECT day, at FROM book_session WHERE book_id=?", bid)}
    for day, mins, pages, at in r["sess"]:
        if (day, at) not in ss and [day, at] not in was["s"]:
            await ex("INSERT INTO book_session(user_id, book_id, day, minutes, pages, at) VALUES(?, ?, ?, ?, ?, ?)", uid, bid, day, mins, pages, at)
    s_now = [[y[0], y[3]] for y in r["sess"]]
    for day, at in was["s"]:
        if [day, at] not in s_now:
            await ex("DELETE FROM book_session WHERE book_id=? AND day=? AND at=?", bid, day, at)
    _outb.pop((uid, bid), None)
    return json.dumps({"id": bid, "n": K.book_key(r["title"]), "f": {c: r[c] for c in BOOK_COLS}, "log": log, "q": q_now, "s": s_now}, ensure_ascii=False)


async def drop(uid, t, k, x, h=None):
    """Oila botida o'chirilgan qator shu yerda ham o'chadi."""
    if t == "books":
        bid = bref(x)["id"] if x else 0
        if await K.db.fetchrow("SELECT 1 AS x FROM books WHERE id=? AND user_id=?", bid, uid):
            for sql in ("DELETE FROM books WHERE id=?", "DELETE FROM book_log WHERE book_id=?", "DELETE FROM book_quotes WHERE book_id=?"):
                await ex(sql, bid)
    elif t == "kvseen":
        await K.kv_del(f"kvseen:{uid}:{k}")
    else:
        keys = TABLES[t][0]
        v = dict(zip(keys, json.loads(k[:k.rindex("]") + 1])))      # «…]#2» — aynan bir xil yozuvning ikkinchisi
        if t == "kurs_coins":
            if x:                                 # '=ref' — shu yerga yozilgan; None — bu tanga shu yerda oldindan bor edi
                await ex("DELETE FROM kurs_coins WHERE id = (SELECT id FROM kurs_coins WHERE user_id=? AND at=? AND kind=? AND amount=? AND COALESCE(ref, '')=? "
                         "ORDER BY CASE WHEN course=? THEN 0 ELSE 1 END, id DESC LIMIT 1)", uid, v["at"], v["kind"], v["amount"], x[1:], v["course"])
        else:
            pk = keys if t == "book_quiz_try" else PK.get(t, keys)
            w = " AND ".join(f"{c}=?" if v[c] is not None else f"{c} IS NULL" for c in pk)
            al = keys + TABLES[t][1]
            now = await K.db.fetchrow(f"SELECT {', '.join(al)} FROM {t} WHERE user_id=? AND {w}", uid, *(v[c] for c in pk)) if t == "kurs_mist" else None
            if not now or _h([now[c] for c in al]) == h:             # shu yerda qaytadan qilingan xato o'chmasin
                await ex(f"DELETE FROM {t} WHERE user_id=? AND {w}", uid, *(v[c] for c in pk if v[c] is not None))
    await ex("DELETE FROM oila_imp WHERE user_id=? AND t=? AND k=?", uid, t, k)


async def take(uid, t, rows, gone, keep) -> int:
    n = 0
    led = {y["k"]: y for y in await K.db.fetch("SELECT k, h, x FROM oila_imp WHERE user_id=? AND t=?", uid, t)}
    now_keys = {str(k) for k, _ in rows}
    dels = await tombs(uid)
    left = {z["course"] for z in dels if z["t"] == "course"}
    dbooks = [z for z in dels if z["t"] == "books"]
    for k, row in rows:
        k, h = str(k), _h(row)
        y = led.get(k)
        if y and y["h"] == h:
            continue
        x = y["x"] if y else None
        if t == "books" and any(z["k"] == k or (not z["k"] and z["n"] == K.book_key(row.get("title")) and z["fmt"] == (row.get("fmt") or "")
                                                and z["at"] == (row.get("created_at") or "")) for z in dbooks):
            continue                              # shu yerda o'chirilgan, oila boti hali bilmaydi
        if left and t in TABLES and "course" in TABLES[t][0] and row and row[0] in left:
            continue
        if t == "books":
            r = {c: row.get(c) for c in BOOK_COLS}
            r.update({c: row.get(c) or [] for c in ("log", "quotes", "sess")}, current=r["current"] or 0, start_page=r["start_page"] or 0)
            if not x:                             # oila bazasi tiklanib, raqami o'zgargan o'sha kitob (yaratilgan vaqti va nomi bir xil)
                bk, tail = K.book_key(r["title"]), "|" + k.partition("|")[2]
                zk = next((zk for zk, z in led.items() if zk.endswith(tail) and z["x"] and bref(z["x"])["n"] == bk and zk not in now_keys), None)
                if zk:
                    x = led.pop(zk)["x"]
                    await ex("DELETE FROM oila_imp WHERE user_id=? AND t=? AND k=?", uid, t, zk)
            if r["link"] and not LINK_RX.fullmatch(str(r["link"])):
                r["link"] = None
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
            if t == "kurs_coins" or _out.pop((uid, t, k), None) != h:
                x = await put(uid, t, r, y["h"] if y else None, x)
        await mark(uid, t, k, h, x)
        n += 1
    if gone or keep:
        led = {y["k"]: y for y in await K.db.fetch("SELECT k, h, x FROM oila_imp WHERE user_id=? AND t=?", uid, t)}
        lost = [k for k in led if k not in set(keep)] if keep else []
        if len(lost) > max(3, len(led) // 5):     # oila bazasi bo'shab yoki eskirib qolgan bo'lsa — hech narsa o'chirilmaydi
            log.warning("oila_sync: %s da %s/%s qator yo'q — o'chirilmadi", t, len(lost), len(led))
            lost = []
        for k in dict.fromkeys([*(str(k) for k in gone or [] if str(k) in led), *lost]):
            await drop(uid, t, k, led[k]["x"], led[k]["h"])
    return n


def _js(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


def _same(a, b) -> bool:
    return (a or None) == (b or None)


async def out_rows(uid, t, courses) -> list:
    """Oila botidagi (oila_imp) holatdan farq qiladigan qatorlar: [{"k", "base" — oila qatorining hash'i yoki None, "row"} | {"k", "base", "del"}]."""
    led = {y["k"]: y["h"] for y in await K.db.fetch("SELECT k, h, x FROM oila_imp WHERE user_id=? AND t=?", uid, t)}
    out = []
    if t == "kvseen":
        pre = f"kvseen:{uid}:"
        return [{"k": k[len(pre):], "base": None, "row": [k[len(pre):], v]} for k, v in sorted((await K.kv_like(pre)).items())
                if k[len(pre):] not in led and k[len(pre):].split(":")[0] in courses]
    keys, cols = TABLES[t]
    al = keys + cols
    cond = " AND finished IS NOT NULL" if t == "kurs_mock" else ""
    rows = await K.db.fetch(f"SELECT {', '.join(al)} FROM {t} WHERE user_id=?{cond}", uid)
    srs = {(v[0], v[2]): k for k in led for v in (json.loads(k),)} if t == "lugat_srs" else {}
    have = set()
    for r in rows:
        if "course" in r and r["course"] not in courses:
            continue
        if t in ("book_quiz", "book_quiz_try") and " · #" in (r["book"] or ""):
            continue                              # a'zolar tuzgan test — raqami faqat shu botda ma'noli
        k = _js([r[c] for c in keys])
        if k in have:
            continue
        have.add(k)
        if t == "lugat_srs" and srs.get((r["b"], r["w"]), k) != k:
            continue
        if t == "book_quiz_try" and k in led:
            continue
        row = [r[c] for c in al]
        if led.get(k) != _h(row):
            out.append({"k": k, "base": led.get(k), "row": row})
    if t == "kurs_mist":                          # shu yerda tuzatilgan xato oila botida ham o'chadi (kursdan chiqilgan bo'lsa — yo'q)
        enr = {y["course"] for y in await K.db.fetch("SELECT course FROM kurs_enroll WHERE user_id=?", uid)} & set(courses)
        out += [{"k": k, "base": h, "del": 1} for k, h in led.items() if k not in have and json.loads(k)[0] in enr]
    return out


async def out_coins(uid, courses) -> list:
    """Faqat shu botda kurs, lug'at va kitob uchun ishlab topilgan, oila botida hali yo'q tangalar."""
    mine, sent = collections.Counter(), set()
    for y in await K.db.fetch("SELECT k, h, x FROM oila_imp WHERE user_id=? AND t='kurs_coins'", uid):
        v = dict(zip(TABLES["kurs_coins"][0], json.loads(y["k"][:y["k"].rindex("]") + 1])))
        if v["ref"]:
            sent.add(str(v["ref"]))
        if y["x"] and not str(v["ref"] or "").startswith("kurs-"):
            mine[(v["at"], v["kind"], y["x"][1:], v["amount"])] += 1          # oila botidan kelgan (yoki ikkalasida bitta) tanga
    ok = set(K.XP_KINDS) - set(K.COIN_GROUPS["game"])
    out = []
    for r in await K.db.fetch("SELECT * FROM kurs_coins WHERE user_id=? AND amount>0 ORDER BY id", uid):
        key = (r["at"], r["kind"], r["ref"] or "", r["amount"])
        if mine[key]:
            mine[key] -= 1
            continue
        if r["kind"] not in ok:
            continue
        c = r["course"]
        if c not in courses:
            if c in K._kurs and r["kind"] not in ("bquiz", "read", "lugat"):
                continue                          # oila botida yo'q kursniki (arab, turk, rus)
            c = "coin"
        ref = str(r["ref"] or "")
        if not ref or ref.startswith(("fin:", "tx:")):
            ref = "kurs-" + (ref or f"c:{r['id']}")
        if ref in sent:
            continue
        out.append({"k": ref, "base": None, "row": [c, r["at"], r["d"], r["kind"], ref, r["amount"], r["note"]]})
    return out


async def out_books(uid) -> list:
    led = {}
    for y in await K.db.fetch("SELECT k, h, x FROM oila_imp WHERE user_id=? AND t='books'", uid):
        if y["x"]:
            p = bref(y["x"])
            led[p["id"]] = (y["k"], p)
    kids = {"log": {}, "q": {}, "s": {}}
    for n, sql in (("log", "SELECT l.book_id, l.day, l.page FROM book_log l JOIN books b ON b.id = l.book_id WHERE b.user_id=? ORDER BY l.day"),
                   ("q", "SELECT q.book_id, q.text, q.page, q.created_at FROM book_quotes q JOIN books b ON b.id = q.book_id WHERE b.user_id=? ORDER BY q.id"),
                   ("s", "SELECT s.book_id, s.day, s.minutes, s.pages, s.at FROM book_session s JOIN books b ON b.id = s.book_id WHERE b.user_id=? ORDER BY s.id")):
        for r in await K.db.fetch(sql, uid):
            kids[n].setdefault(r["book_id"], []).append([v for c, v in r.items() if c != "book_id"])
    out = []
    for b in await K.db.fetch("SELECT * FROM books WHERE user_id=? ORDER BY id", uid):
        bid = b["id"]
        log_, qs, ss = (kids[n].get(bid, []) for n in ("log", "q", "s"))
        if bid not in led:
            out.append({"k": None, "new": {**{c: b[c] for c in BOOK_COLS}, "log": log_, "quotes": qs, "sess": ss}})
            continue
        k, p = led[bid]
        f = {c: [p["f"].get(c), b[c]] for c in BOOK_COLS if c != "created_at" and not _same(b[c], p["f"].get(c))}
        if "title" in f and K.book_key(b["title"]) == p["n"]:
            f.pop("title")
        have = {d: pg for d, pg in log_}
        lg = {d: [p["log"].get(d), have.get(d)] for d in sorted({*have, *p["log"]}) if have.get(d) != p["log"].get(d)}
        qt, sk = {y[0] for y in qs}, [[y[0], y[3]] for y in ss]
        e = {"set": f, "log": lg, "q_add": [y for y in qs if y[0] not in p["q"]], "q_del": [y for y in p["q"] if y not in qt],
             "s_add": [y for y in ss if [y[0], y[3]] not in p["s"]], "s_del": [y for y in p["s"] if y not in sk]}
        e = {a: v for a, v in e.items() if v}
        if e:
            out.append({"k": k, "bid": bid, **e})
    return out


async def pull(uid, body) -> dict:
    """Oila boti so'raydi: {"pull": 1, "courses": [...], "ver": oxirgi versiya, "skip": n} → {"ver", "rows": [[jadval, yozuv]], "next": n|None}."""
    courses = [c for c in body.get("courses") or [] if c in K._kurs]
    tabs = [*TABLES, "books", "book_log", "book_quotes", "book_session", "oila_imp", "oila_del", "kv"]
    ver = _boot + _h([K.db._tv.get(t, 0) for t in tabs] + courses)
    if body.get("ver") == ver:
        return {"ok": True, "ver": ver, "rows": [], "next": None}
    al = []
    for t in TABLES:
        al += [(t, e) for e in (await out_coins(uid, courses) if t == "kurs_coins" else await out_rows(uid, t, courses))]
    al += [("books", e) for e in await out_books(uid)] + [("kvseen", e) for e in await out_rows(uid, "kvseen", courses)]
    i, size, rows = max(0, int(body.get("skip") or 0)), 0, []
    while i < len(al) and (not rows or size < PULL_CHARS):
        t, e = al[i]
        if t == "books":
            if e.get("bid"):
                _outb[(uid, e["bid"])] = {"f": {c: v[1] for c, v in e.get("set", {}).items()}, "log": {d: v[1] for d, v in e.get("log", {}).items()}}
        elif "row" in e and t not in ("kurs_coins", "kvseen"):
            _out[(uid, t, e["k"])] = _h(e["row"])
        rows.append([t, e])
        size += len(_js(e))
        i += 1
    return {"ok": True, "ver": ver, "rows": rows, "next": i if i < len(al) else None}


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
        if body.get("dels"):                      # oila boti o'chirilganlarni so'raydi; bajarib bo'lgach ack bilan tasdiqlaydi
            for i in body.get("ack") or []:
                await K.db.execute("DELETE FROM oila_del WHERE id=? AND user_id=?", str(i), ids[0])
            return web.json_response({"ok": True, "dels": await tombs(ids[0])})
        if body.get("pull"):
            return web.json_response(await pull(ids[0], body), dumps=_js)
        if t not in TABLES and t not in ("books", "kvseen"):
            raise web.HTTPBadRequest(text="table")
        try:
            n = await take(ids[0], t, body.get("rows") or [], body.get("gone"), body.get("keep"))
        finally:
            if K.db.lite:
                await K.db.lite.commit()
    return web.json_response({"ok": True, "n": n})


async def cmd_link(message):
    key = secrets.token_urlsafe(32)
    await K.kv_set(KEY, hashlib.sha256(key.encode()).hexdigest())
    await K.kv_set(IDS, "[]")
    await ensure()
    await K.db.execute("DELETE FROM oila_del")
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
