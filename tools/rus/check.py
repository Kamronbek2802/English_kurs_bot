"""Faqat tekshiradi (hech narsa yozmaydi): python tools/rus/check.py 1 14"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
H = Path(__file__).parent
sys.path.insert(0, str(H))
import build as B  # noqa: E402

a, b = int(sys.argv[1]), int(sys.argv[2])
# diniy mavzu yo'q (foydalanuvchi talabi)
REL = re.compile(r"\b(бог[аеуом]?\b|боже|господь|господи\b|господу\b|господн|мечет|намаз|рамад|рамаз|молит|аллах|церк|монаст|монах|храм|грех|христ|пасх|рождеств|свят|ислам|мусульм|коран|библи(?!о)|ураз|хадж|имам|ангел|рай\b|иншалл|бисмилл|masjid|namoz|ro‘za|alloh|hayit|fotiha|duo qil|xudo|ibodat)", re.I)
BAD = re.compile("[қғўҳҚҒЎҲ]")          # o‘zbekcha kirill harflari
LAT = re.compile("[A-Za-z‘ʻ’]")             # ruscha matnda lotin harfi bo‘lmasin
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
            if LAT.search(w[k]):
                E(f"ruscha matnda lotin harfi: {w[k]}")
        if B.low(w["tr"]).split()[-1][:2] not in B.low(w["ex"]):
            E(f"misolda so'z yo'q: {w['tr']} / {w['ex']}")
    if not d.get("title") or not d.get("focus"):
        E("# sarlavha | maqsad yo'q")
    if not d["explain"].strip():
        E("@explain yo'q")
    if n % 7 and n != 365 and not 5 <= len(d["words"]) <= 9:
        E(f"so'zlar {len(d['words'])} ta (5-9 bo'lsin)")
    if len(d["qs"]) < 5:
        E(f"@q/@g kam ({len(d['qs'])}, kamida 5)")
    if not d["read"].strip() or len(d["rqs"]) < 2:
        E("@read va kamida 2 ta @rq kerak")
    if len(d["listen"]) < 4:
        E("@listen kamida 4 qator")
    for x in [d["read"]] + d["listen"]:
        if LAT.search(re.sub(r"(?m)^[A-Z]: ", "", x)):
            E(f"ruscha matnda lotin harfi: {x[:60]}")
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
            if len({x.lower() for x in q["opts"]}) != len(q["opts"]):
                E(f"variantlar faqat bosh harfi bilan farq qiladi: {q['opts']}")
            if any("[[" in o for o in q["opts"]):
                E(f"variantda [[ bo'lmasin: {q['opts']}")
        if not q["why"]:
            E(f"izoh (= ...) yo'q: {q['q'][:50]}")
    for t in [d["explain"]] + [q[k] for q in d["qs"] + d["rqs"] + d["lqs"] for k in ("q", "why")]:
        if t.count("[[") != t.count("]]") or t.count("**") % 2:
            E(f"[[ ]] yoki ** yopilmagan: {t[:80]}")
        for m in B.MARK.findall(t):
            if re.search("[A-Za-z‘ʻ’→+*=]", m) or m != B.sp(m) or not re.search("[а-яА-ЯёЁ]", m):
                E(f"[[ ]] ichida ruscha bo'lmagan belgi: {m}")
    txt = f.read_text(encoding="utf-8")
    for m in REL.finditer(txt):
        E(f"diniy so'z: {m[0]}")
    for m in re.finditer(r"[^\W\d_]*(?:[A-Za-z‘ʻ][а-яА-ЯёЁ]|[а-яА-ЯёЁ][A-Za-z‘ʻ])[^\W\d_]*", txt):
        E(f"bir so'zda kirill va lotin aralash: {m[0]!r}")
    for m in BAD.finditer(txt):
        E(f"o‘zbekcha kirill harfi: {txt[max(0, m.start() - 15):m.end() + 10]!r}")
print("XATOLAR:", len(err))
for e in err:
    print("  ", e)
