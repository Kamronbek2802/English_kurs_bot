"""Faqat tekshiradi (hech narsa yozmaydi): python tools/arab/check.py 15 28
Berilgan kunlar fayllari formatini, harakatlarni, savollarni va so'z takrorini (1-14-kun va boshqa mavjud fayllar bilan) tekshiradi.
Har so'zning avtomatik o'qilishini chiqaradi — ko'z bilan solishtiring."""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
H = Path(__file__).parent
sys.path.insert(0, str(H))
import build as B  # noqa: E402

a, b = int(sys.argv[1]), int(sys.argv[2])
AR = re.compile("[ء-ي]")
err = []
own, others = {}, {}
for f in sorted(H.glob("d[0-9][0-9][0-9].txt")):
    n = int(f.stem[1:])
    try:
        d = B.parse(f)
    except AssertionError as e:
        if a <= n <= b:
            err.append(f"{n}: format xatosi {e}")
        continue
    for w in d["words"]:
        (own if a <= n <= b else others).setdefault(w["ar"], []).append(n)
for n in range(a, b + 1):
    f = H / f"d{n:03d}.txt"
    if not f.exists():
        err.append(f"{n}: fayl yo'q ({f.name})")
        continue
    try:
        d = B.parse(f)
    except AssertionError as e:
        continue
    E = lambda m: err.append(f"{n}: {m}")
    if not d.get("title") or not d.get("focus"):
        E("# sarlavha | maqsad yo'q")
    if not d["explain"].strip():
        E("@explain yo'q")
    if not (5 <= len(d["words"]) <= 9) and n % 7:
        E(f"so'zlar {len(d['words'])} ta (5-9 bo'lsin)")
    for w in d["words"]:
        if not B.voc(w["ar"]) or not B.voc(w["ex"]):
            E(f"harakatsiz: {w['ar']} / {w['ex']}")
        if w["ar"] in others:
            E(f"so'z takror: {w['ar']} (oldin {others[w['ar']]}-kun)")
        if len(own[w["ar"]]) > 1:
            E(f"so'z takror shu oraliqda: {w['ar']} {own[w['ar']]}")
    if len(d["qs"]) < 4:
        E(f"@q/@g kam ({len(d['qs'])}, kamida 4)")
    if not d["read"].strip() or len(d["rqs"]) < 2:
        E("@read va kamida 2 ta @rq kerak")
    elif not B.voc(d["read"]):
        E("@read harakatsiz")
    if len(d["listen"]) < 4:
        E("@listen kamida 4 qator")
    for x in d["listen"]:
        if not B.voc(x.split(":", 1)[1]):
            E(f"tinglash qatori harakatsiz: {x}")
    for q in d["lqs"]:
        m = re.match(r"\[(\d+)(?:-(\d+))?\]", q["q"])
        if not m or int(m[2] or m[1]) > len(d["listen"]):
            E(f"@lq [qator] noto'g'ri: {q['q']}")
    if not d["write"]:
        E("@write yo'q")
    for q in d["qs"] + d["rqs"] + d["lqs"]:
        if q["t"] != "mcq":
            continue
        if len(q["opts"]) != 4:
            E(f"variantlar {len(q['opts'])} ta (4 bo'lsin): {q['q'][:50]}")
        if len(set(q["opts"])) != len(q["opts"]):
            E(f"bir xil variant: {q['q'][:50]}")
        for o in q["opts"]:
            if AR.search(o) and not B.voc(o) and len(AR.findall(o)) > 1:
                E(f"variant harakatsiz: {o}")
        if not q["why"]:
            E(f"izoh (= ...) yo'q: {q['q'][:50]}")
    for q in d["qs"]:
        if q["t"] == "gap" and AR.search(q["a"]) and B.voc(q["a"]):
            E(f"@g javobi harakatsiz yozilsin (o'quvchi harakatsiz yozadi): {q['a']}")
print("XATOLAR:", len(err))
for e in err:
    print("  ", e)
print("\nSo'zlar va avtomatik o'qilishi (tekshiring):")
for w, ns in own.items():
    print(f"  {ns[0]:>3} {w:<16} {B.tr(w)}")
