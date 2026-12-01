"""Faqat tekshiradi (hech narsa yozmaydi): python tools/turk/check.py 1 14"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
H = Path(__file__).parent
sys.path.insert(0, str(H))
import build as B  # noqa: E402

a, b = int(sys.argv[1]), int(sys.argv[2])
# diniy mavzu yo'q (foydalanuvchi talabi)
REL = re.compile(r"\b(allah|namaz|camii|ramazan|oruç|dua|kuran-ı|imam|günah|cennet|cehennem|hac|ezan|maşallah|inşallah|bismillah|masjid|namoz|ro‘za|alloh)\b", re.I)
BAD = re.compile("[а-яА-ЯқғўҳҚҒЎҲ]")
err, seen = [], {}
for n in range(a, b + 1):
    if not (H / f"d{n:03d}.txt").exists():
        err.append(f"{n}: fayl yo'q")
for f in sorted(H.glob("d[0-9][0-9][0-9].txt")):
    n = int(f.stem[1:])
    mine = a <= n <= b
    try:
        d = B.parse(f)
    except (AssertionError, KeyError) as e:
        if mine:
            err.append(f"{n}: format xatosi {e}")
        continue

    def E(m):
        if mine:
            err.append(f"{n}: {m}")
    for w in d["words"]:
        if w["tr"] in seen:
            E(f"so'z takror: {w['tr']} (oldin {seen[w['tr']]}-kun)")
        seen.setdefault(w["tr"], n)
        for k in ("tr", "ex"):
            if re.search("[‘ʻqxw]", w[k]):
                E(f"turkchada yo'q harf: {w[k]}")
        if not any(x[:2] in B.low(w["ex"]) for x in B.low(w["tr"]).split()):          # «arz etmek» → «arz ederim»: fe'l yumshaydi, boshqa so'z ham yetadi
            E(f"misolda so'z yo'q: {w['tr']} / {w['ex']}")
    if not d.get("title") or not d.get("focus"):
        E("# sarlavha | maqsad yo'q")
    if not d["explain"].strip():
        E("@explain yo'q")
    if n % 7 and not 5 <= len(d["words"]) <= 9:
        E(f"so'zlar {len(d['words'])} ta (5-9 bo'lsin)")
    if len(d["qs"]) < 5:
        E(f"@q/@g kam ({len(d['qs'])}, kamida 5)")
    if not d["read"].strip() or len(d["rqs"]) < 2:
        E("@read va kamida 2 ta @rq kerak")
    if len(d["listen"]) < 4:
        E("@listen kamida 4 qator")
    for x in [d["read"]] + d["listen"]:
        if re.search("[‘ʻqxw]", x):
            E(f"turkchada yo'q harf: {x[:60]}")
    for q in d["lqs"]:
        m = re.match(r"\[(\d+)(?:-(\d+))?\]", q["q"])
        if not m or int(m[2] or m[1]) > len(d["listen"]):
            E(f"@lq [qator] noto'g'ri: {q['q']}")
    if not d["write"]:
        E("@write yo'q")
    elif len(d["write"][1].split()) < int(d["write"][2]):
        E("@write namunasi eng kam so'zdan qisqa")
    for q in d["qs"] + d["rqs"] + d["lqs"]:
        if q["t"] == "mcq":
            if len(q["opts"]) != 4 or len(set(q["opts"])) != 4:
                E(f"4 xil variant bo'lsin: {q['q'][:60]} {q['opts']}")
            if len({B.low(x) for x in q["opts"]}) != len(q["opts"]):
                E(f"variantlar faqat bosh harfi bilan farq qiladi: {q['opts']}")
            if any("[[" in o for o in q["opts"]):
                E(f"variantda [[ bo'lmasin: {q['opts']}")
        if not q["why"]:
            E(f"izoh (= ...) yo'q: {q['q'][:50]}")
    for t in [d["explain"]] + [q[k] for q in d["qs"] + d["rqs"] + d["lqs"] for k in ("q", "why")]:
        if t.count("[[") != t.count("]]") or t.count("**") % 2:
            E(f"[[ ]] yoki ** yopilmagan: {t[:80]}")
        for m in B.MARK.findall(t):
            if re.search("[‘ʻqxw→+*=]", m) or m != B.sp(m):
                E(f"[[ ]] ichida turkcha bo'lmagan belgi: {m}")
    txt = f.read_text(encoding="utf-8")
    for m in REL.finditer(txt):
        E(f"diniy so'z: {m[0]}")
    for m in BAD.finditer(txt):
        E(f"kirill harfi: {txt[max(0, m.start() - 15):m.end() + 10]!r}")
print("XATOLAR:", len(err))
for e in err:
    print("  ", e)
