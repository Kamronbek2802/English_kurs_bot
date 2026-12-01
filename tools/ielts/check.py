"""IELTS kunlarini tekshiradi (hech narsa yozmaydi): python tools/ielts/check.py 29 56   — kunlar tools/ielts/dNNN.json da.
--kurs: kurs/ielts7/w*.json dagi tayyor kunlarni tekshiradi (tekshiruvchining o'zini sinash uchun)."""
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
H = Path(__file__).parent
K = H.parent.parent / "kurs" / "ielts7"
REL = re.compile(r"\b(allah|god|gods|jesus|christ\w*|bible|quran|koran|prophet|mosque|church(?:es)?|temple|pray(?:er|ers|ing|ed)?|ramadan|easter|muslim\w*|islam\w*|hindu\w*|buddhis\w*|masjid|namoz|ro‘za|alloh|xudo|ibodat|fotiha)\b", re.I)
KEYS = {"vocab": "id kind title min words qs", "grammar": "id kind title min explain qs", "reading": "id kind title min tip text qs", "listening": "id kind title min tip script voices qs",
        "writing": "id kind title min task task_uz words model check", "speaking": "id kind title min part qs model phrases task_uz", "review": "id kind title min task_uz words qs"}
ORDER = ["vocab", "grammar", "reading", "listening", "writing", "speaking"]


def old_days():
    return {d["day"]: d for f in sorted(K.glob("w*.json")) for d in json.loads(f.read_text(encoding="utf-8")) if d["day"] <= 28}


def wc(t):
    return len(t.split())


def check(d, seen, strict):
    n, err = d["day"], []
    E = err.append
    if not d.get("title") or not d.get("focus"):
        E("title/focus yo'q")
    sunday, kinds = n % 7 == 0, [b["kind"] for b in d["blocks"]]
    if not sunday and kinds != ORDER:
        E(f"bloklar tartibi {kinds}")
    if sunday and (kinds[:4] != ["review", "reading", "listening", "writing"] or kinds.count("speaking") < 2):
        E(f"yakshanba bloklari {kinds}")
    if len({b["id"] for b in d["blocks"]}) != len(d["blocks"]):
        E("blok id takror")
    for b in d["blocks"]:
        k, I = b["kind"], b["id"]
        miss = [x for x in KEYS[k].split() if x not in b]
        if miss:
            E(f"{I}: maydon yo'q {miss}")
            continue
        if k == "vocab":
            if len(b["words"]) != 12:
                E(f"{I}: so'z {len(b['words'])} (12)")
            for w in b["words"]:
                if set(w) < {"w", "pos", "uz", "ex"} or not all(w[x].strip() for x in ("w", "pos", "uz", "ex")):
                    E(f"{I}: so'z maydoni {w}")
                key = w["w"].lower()
                if key in seen and strict:
                    E(f"so'z takror: {key} (oldin {seen[key]}-kun)")
                seen.setdefault(key, n)
        need = {"vocab": (20, 20), "grammar": (25, 25), "reading": (7, 14), "listening": (9, 10), "review": (8, 8)}.get(k)
        if need and not need[0] <= len(b["qs"]) <= need[1]:
            E(f"{I}: savol {len(b['qs'])} ({need[0]}-{need[1]})")
        if k == "speaking":
            if b["part"] not in (1, 2, 3) or not b["qs"] or not all(isinstance(q, str) for q in b["qs"]):
                E(f"{I}: part/qs noto'g'ri")
        elif k != "writing":
            qs = [q["q"] for q in b["qs"]]
            if len(set(qs)) != len(qs):
                E(f"{I}: takror savol")
            for q in b["qs"]:
                s = f"{I}: {q.get('q', '')[:60]}"
                if q.get("t") not in ("mcq", "gap", "short", "tfng", "ynng") or not q.get("q") or not q.get("a") or not q.get("why"):
                    E(s + " — t/q/a/why")
                    continue
                if q["t"] == "mcq":
                    o = q.get("opts") or []
                    if len(o) < 3 or len({x.strip().casefold() for x in o}) != len(o) or q["a"] not in o:
                        E(s + f" — variantlar {o} / {q['a']}")
                if q["t"] == "tfng" and q["a"] not in ("TRUE", "FALSE", "NOT GIVEN") or q["t"] == "ynng" and q["a"] not in ("YES", "NO", "NOT GIVEN"):
                    E(s + " — javob")
                if q["t"] == "gap" and k in ("vocab", "grammar") and "_" not in q["q"] and strict:
                    E(s + " — bo'sh joy yo'q")
                if q["t"] in ("gap", "short") and k in ("reading", "listening") and strict:
                    src = re.sub(r"[^\w]+", " ", (b.get("text") or b.get("script")).lower())
                    if not any(re.sub(r"[^\w]+", " ", a.lower()).strip() in src for a in q["a"].split("|")):
                        E(s + f" — javob matnda yo'q: {q['a']}")
        if k == "listening":
            sp = re.findall(r"(?m)^([A-Z]): \S", b["script"])
            bad = [x for x in b["script"].split("\n") if x.strip() and not re.match(r"[A-Z]: \S", x)]
            if bad or not set(sp) <= set(b["voices"]) or not set(b["voices"].values()) <= {"male", "female"}:
                E(f"{I}: skript/ovoz {bad[:1]} {set(sp)} {b['voices']}")
        if k == "reading" and strict and not sunday and wc(b["text"]) < (550 if n <= 56 else 650 if n <= 112 else 750):
            E(f"{I}: matn qisqa {wc(b['text'])} so'z")
        if k == "writing" and strict and wc(b["model"]) < b["words"]:
            E(f"{I}: namuna {wc(b['model'])} < {b['words']}")
    if strict:
        t = json.dumps(d, ensure_ascii=False)
        for m in REL.finditer(t):
            E(f"diniy so'z: {t[max(0, m.start() - 20):m.end() + 15]}")
        for m in re.finditer(r"[а-яА-ЯёЁўқғҳ]", t):
            E(f"kirill harfi: {t[max(0, m.start() - 15):m.end() + 10]}")
            break
        for m in re.finditer(r"\b[OoGg]['`ʻʼ](?=[a-z])", t):
            if m[0][0] in "OoGg" and t[m.end():m.end() + 5] != "clock":
                E(f"o‘/g‘ belgisi ‘ bo'lsin: {t[max(0, m.start() - 10):m.end() + 10]}")
                break
    return err


def main():
    seen, errs = {}, []
    if "--kurs" in sys.argv:
        for n, d in sorted(old_days().items()):
            errs += [f"{n}: {e}" for e in check(d, seen, False)]
    else:
        a, b = int(sys.argv[1]), int(sys.argv[2])
        for n, d in sorted(old_days().items()):
            check(d, seen, False)
        for n in range(29, 366):
            f = H / f"d{n:03d}.json"
            if not f.exists():
                errs += [f"{n}: fayl yo'q"] if a <= n <= b else []
                continue
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                e = check(d, seen, True) + ([] if d["day"] == n else ["day raqami fayl nomiga mos emas"])
            except (ValueError, KeyError, TypeError) as x:
                e = [f"o'qib bo'lmadi: {x!r}"]
            errs += [f"{n}: {x}" for x in e] if a <= n <= b else []
    print("XATOLAR:", len(errs))
    for e in errs:
        print("  ", e)


if __name__ == "__main__":
    main()
