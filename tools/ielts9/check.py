"""IELTS 9.0 kursi kunlarini tekshiradi (hech narsa yozmaydi): python tools/ielts9/check.py 1 7
Kunlar tools/ielts9/dNNN.json da. So'zlar ielts7 (kurs/ielts7 va tools/ielts/dNNN.json) bilan ham takrorlanmasligi kerak."""
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
H = Path(__file__).parent
ROOT = H.parent.parent
PLAN = json.loads((H / "plan.json").read_text(encoding="utf-8"))
REL = re.compile(r"\b(allah|god|gods|jesus|christ\w*|bible|quran|koran|prophet|mosque|church(?:es)?|temple|pray(?:er|ers|ing|ed)?|ramadan|easter|muslim\w*|islam\w*|hindu\w*|buddhis\w*|masjid|namoz|ro‘za|alloh|xudo|ibodat|fotiha)\b", re.I)
KEYS = {"vocab": "id kind title min words qs", "grammar": "id kind title min explain qs", "reading": "id kind title min tip text qs", "listening": "id kind title min tip script voices qs",
        "writing": "id kind title min task task_uz words model check", "speaking": "id kind title min part qs model phrases task_uz", "review": "id kind title min task_uz words qs"}
ORDER = ["vocab", "grammar", "reading", "listening", "writing", "speaking"]


def phase(n):
    w = (n - 1) // 7 + 1
    return next((p["n"] for p in PLAN["phases"] if p["weeks"][0] <= w <= p["weeks"][1]), 6)


def min_words(n):
    return 800 if phase(n) <= 2 else 900


def ielts7_words():
    out = set()
    fs = list((ROOT / "kurs" / "ielts7").glob("w*.json"))
    days = [d for f in fs for d in json.loads(f.read_text(encoding="utf-8"))]
    for f in (ROOT / "tools" / "ielts").glob("d*.json"):
        try:
            days.append(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            pass
    for d in days:
        for b in d.get("blocks", []):
            if b.get("kind") == "vocab":
                out |= {w["w"].lower() for w in b.get("words", []) if isinstance(w, dict) and w.get("w")}
    return out


def wc(t):
    return len(t.split())


def norm(s):
    return re.sub(r"[^\w]+", " ", s.lower()).strip()


def check(d, seen, old):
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
                if set(w) < {"w", "pos", "uz", "ex"} or not all(str(w[x]).strip() for x in ("w", "pos", "uz", "ex")):
                    E(f"{I}: so'z maydoni {w}")
                    continue
                key = w["w"].lower()
                if key in old:
                    E(f"so'z ielts7 da bor: {key}")
                if key in seen and seen[key] != n:
                    E(f"so'z takror: {key} (oldin {seen[key]}-kun)")
                seen.setdefault(key, n)
        need = {"vocab": (20, 20), "grammar": (25, 25), "reading": (12, 14), "listening": (10, 10), "review": (10, 10)}.get(k)
        if need and not need[0] <= len(b["qs"]) <= need[1]:
            E(f"{I}: savol {len(b['qs'])} ({need[0]}-{need[1]})")
        if k == "speaking":
            if b["part"] not in (1, 2, 3) or not b["qs"] or not all(isinstance(q, str) for q in b["qs"]):
                E(f"{I}: part/qs noto'g'ri")
        elif k != "writing":
            qs = [q.get("q") for q in b["qs"]]
            if len(set(qs)) != len(qs):
                E(f"{I}: takror savol")
            for q in b["qs"]:
                s = f"{I}: {str(q.get('q', ''))[:60]}"
                if q.get("t") not in ("mcq", "gap", "short", "tfng", "ynng") or not q.get("q") or not q.get("a") or not q.get("why"):
                    E(s + " — t/q/a/why")
                    continue
                if q["t"] == "mcq":
                    o = q.get("opts") or []
                    if len(o) < 3 or len({x.strip().casefold() for x in o}) != len(o) or q["a"] not in o:
                        E(s + f" — variantlar {o} / {q['a']}")
                if q["t"] == "tfng" and q["a"] not in ("TRUE", "FALSE", "NOT GIVEN") or q["t"] == "ynng" and q["a"] not in ("YES", "NO", "NOT GIVEN"):
                    E(s + " — javob")
                if q["t"] == "gap" and k in ("vocab", "grammar", "review") and "_" not in q["q"]:
                    E(s + " — bo'sh joy yo'q")
                if q["t"] in ("gap", "short") and k in ("reading", "listening"):
                    src = norm(b.get("text") or b.get("script"))
                    if not any(norm(a) in src for a in q["a"].split("|")):
                        E(s + f" — javob matnda yo'q: {q['a']}")
            m = [q for q in b["qs"] if q.get("t") == "mcq" and len(q.get("opts") or []) == 4]
            if len(m) >= 6:
                top = max(sum(q["a"] == q["opts"][i] for q in m) for i in range(4))
                if top > 0.45 * len(m):
                    E(f"{I}: to'g'ri javob ko'pincha bir joyda ({top}/{len(m)})")
            tf = [q["a"] for q in b["qs"] if q.get("t") in ("tfng", "ynng")]
            if len(tf) >= 6 and max(tf.count(x) for x in set(tf)) > 0.5 * len(tf):
                E(f"{I}: TFNG/YNNG javoblari bir xil ko'p")
        if k == "listening":
            sp = re.findall(r"(?m)^([A-Z]): \S", b["script"])
            bad = [x for x in b["script"].split("\n") if x.strip() and not re.match(r"[A-Z]: \S", x)]
            if bad or not set(sp) <= set(b["voices"]) or not set(b["voices"].values()) <= {"male", "female"}:
                E(f"{I}: skript/ovoz {bad[:1]} {set(sp)} {b['voices']}")
            if wc(b["script"]) < 600:
                E(f"{I}: skript qisqa {wc(b['script'])} so'z (600+)")
        if k == "reading" and wc(b["text"]) < min_words(n):
            E(f"{I}: matn qisqa {wc(b['text'])} so'z ({min_words(n)}+)")
        if k == "writing" and wc(b["model"]) < b["words"]:
            E(f"{I}: namuna {wc(b['model'])} < {b['words']}")
    t = json.dumps(d, ensure_ascii=False)
    for m in REL.finditer(t):
        E(f"diniy so'z: {t[max(0, m.start() - 20):m.end() + 15]}")
    for m in re.finditer(r"[а-яА-ЯёЁўқғҳ]", t):
        E(f"kirill harfi: {t[max(0, m.start() - 15):m.end() + 10]}")
        break
    for m in re.finditer(r"\b[OoGg]['`ʻʼ](?=[a-z])", t):
        if t[m.end():m.end() + 5] != "clock":
            E(f"o‘/g‘ belgisi ‘ bo'lsin: {t[max(0, m.start() - 10):m.end() + 10]}")
            break
    return err


def main():
    a, b = int(sys.argv[1]), int(sys.argv[2])
    old, seen, errs = ielts7_words(), {}, []
    for n in range(1, 366):
        f = H / f"d{n:03d}.json"
        if not f.exists():
            errs += [f"{n}: fayl yo'q"] if a <= n <= b else []
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            e = check(d, seen, old) + ([] if d["day"] == n else ["day raqami fayl nomiga mos emas"])
        except (ValueError, KeyError, TypeError) as x:
            e = [f"o'qib bo'lmadi: {x!r}"]
        errs += [f"{n}: {x}" for x in e] if a <= n <= b else []
    print("XATOLAR:", len(errs))
    for e in errs:
        print("  ", e)


if __name__ == "__main__":
    main()
