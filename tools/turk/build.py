"""Turk tili kursini yig'ish: tools/turk/*.txt, plan.py → kurs/turk365/*.json (dars fayllari qo'lda tahrirlanmaydi).
Ishlatish: python tools/turk/build.py [oxirgi kun]      (audio: tools/turk/audio.py)

dNNN.txt — bitta kun. Izoh, savol va qoidada turkcha matn [[...]] ichida yoziladi: u bosilsa o'qiladi (variantlarda belgilanmaydi).
  # sarlavha | maqsad (focus)
  @letter Ğ ğ | nomi | talaffuz izohi | so'z=ma'no | so'z=ma'no | so'z=ma'no      — harf kartasi (tinglash savoli o'zi tuziladi)
  @explain                       — grammatika/qoida matni (keyingi @ gacha; **qalin**)
  @q savol | to'g'ri | xato | xato | xato = izoh      — [[... ___ ...]] bo'lsa to'ldirilgan gap javobdan keyin o'qiladi
  @g savol ___ | javob|boshqa javob = izoh            — yozma javob (turkcha harflarsiz yozilgani ham qabul qilinadi)
  @w turkcha | o'zbekcha | misol (turkcha) | misol tarjimasi | rasm
  @read matn (keyingi @ gacha)   — o'qish matni;  @rq savol | to'g'ri | xato … = izoh
  @listen Sarlavha               — «A: …» qatorlari; har qatorga eshitish savoli o'zi tuziladi. Qo'shimcha: @lq [3] savol | to'g'ri | xato … = izoh
  @write vazifa (o'zbekcha) | namunaviy javob | eng kam so'z
"""
import json
import random
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).parent
OUT = HERE.parent.parent / "kurs" / "turk365"
MARK = re.compile(r"\[\[(.+?)\]\]")
ASCII = str.maketrans("çğıöşüâîûÇĞİÖŞÜ", "cgiosuaiuCGIOSU")


def sp(t):
    return " ".join(t.split())


def low(t):
    return t.replace("İ", "i").replace("I", "ı").lower()


def add_say(q):
    """say — savoldan oldin aytiladi; sayA — javob oshkor bo'lmasligi uchun faqat javobdan keyin."""
    if "say" in q or "sayA" in q:
        return q
    ms = [sp(x) for x in MARK.findall(q["q"])]
    blank = next((x for x in ms if "_" in x), None)
    full = next((x for x in ms if "_" not in x), None)
    if blank:
        q["sayA"] = sp(re.sub(r"\s*\(.*?\)", "", re.sub(r"_+", str(q["a"]).split("|")[0], blank)))
    elif full:
        q["sayA" if "o‘qiladi" in q["q"] else "say"] = full
    else:
        w = next((sp(x) for x in MARK.findall(q.get("why") or "")), None)
        if w:
            q["sayA"] = w
    return q


def opts_q(s):
    s, _, why = s.partition(" = ")
    return [x.strip() for x in s.split("|")], why.strip()


def parse(path):
    d = {"letters": [], "explain": "", "qs": [], "words": [], "read": "", "rqs": [], "ltitle": "", "listen": [], "lqs": [], "write": None}
    mode = None
    for ln in path.read_text(encoding="utf-8").split("\n"):
        t = ln.strip()
        if t.startswith("# "):
            d["title"], _, d["focus"] = [x.strip() for x in t[2:].partition("|")]
        elif t.startswith("@"):
            cmd, _, arg = t.partition(" ")
            mode = cmd
            if cmd == "@letter":
                p = [x.strip() for x in arg.split("|")]
                assert len(p) == 6 and all("=" in x for x in p[3:]), (path.name, t)
                d["letters"].append({"c": p[0], "name": p[1], "tr": p[2], "say": p[1], "syl": [x.split("=") for x in p[3:]]})
            elif cmd in ("@q", "@rq", "@lq"):
                p, why = opts_q(arg)
                assert len(p) >= 3, (path.name, t)
                d[{"@q": "qs", "@rq": "rqs", "@lq": "lqs"}[cmd]].append({"t": "mcq", "q": p[0], "opts": p[1:], "a": p[1], "why": why})
            elif cmd == "@g":
                q, _, rest = arg.partition(" | ")
                a, _, why = rest.partition(" = ")
                al = [x.strip() for x in a.split("|")]
                al += [x.translate(ASCII) for x in al]
                d["qs"].append({"t": "gap", "q": q.strip(), "a": "|".join(dict.fromkeys(al)), "why": why.strip()})
            elif cmd == "@w":
                p = [x.strip() for x in arg.split("|")]
                assert len(p) == 5 and all(p), (path.name, t)
                d["words"].append(dict(zip(("tr", "uz", "ex", "exuz", "pic"), p)))
            elif cmd == "@listen":
                d["ltitle"] = arg
            elif cmd == "@write":
                d["write"] = [x.strip() for x in arg.split("|")]
                assert len(d["write"]) == 3, (path.name, t)
            elif cmd == "@read":
                d["read"] = arg + "\n"
            else:
                assert cmd == "@explain", (path.name, t)
        elif mode == "@explain":
            d["explain"] += ln.rstrip() + "\n"
        elif mode == "@read":
            d["read"] += ln.rstrip() + "\n"
        elif mode == "@listen" and t:
            assert re.match(r"[A-Z]: ", t), (path.name, t)
            d["listen"].append(t)
        else:
            assert not t, (path.name, "ortiqcha qator", t)
    return d


def mix(rng, q):
    if q["t"] != "mcq":
        return q
    o = list(dict.fromkeys(q["opts"]))
    assert len(o) == len(q["opts"]) and q["a"] in o, q
    rng.shuffle(o)
    return {**q, "opts": o}


def letter_qs(rng, ls, known):
    """Harf kartasidagi so'zlarni eshitib tanish."""
    qs = []
    al = list(dict.fromkeys(s[0] for x in known + ls for s in x["syl"]))
    for x in ls:
        for w, m in x["syl"][:2]:
            o = rng.sample([y for y in al if y != w], 3)
            qs.append({"t": "mcq", "q": "🎧 Eshitgan so‘zingiz qaysi?", "opts": [w] + o, "a": w, "why": f"[[{w}]] — {m}.", "say": w})
    return qs


def listen_qs(rng, d, pool):
    by = {w["tr"]: w for w in pool}
    lines = [sp(x.split(":", 1)[1]) for x in d["listen"]]
    allx = [sp(w["ex"]) for w in pool]
    qs = []
    for t in dict.fromkeys(lines):
        if t in by:
            o = [x["uz"] for x in rng.sample([x for x in pool if x["uz"] != by[t]["uz"]], 3)]
            qs.append({"t": "mcq", "q": "Eshitgan so‘zingizning ma’nosi?", "opts": [by[t]["uz"]] + o, "a": by[t]["uz"], "why": f"[[{t}]] — {by[t]['uz']}.", "say": t})
        else:
            o = [x for x in dict.fromkeys(lines) if x != t]
            rng.shuffle(o)
            o = (o + [x for x in rng.sample(allx, min(6, len(allx))) if x != t and x not in o])[:3]
            qs.append({"t": "mcq", "q": "Eshitgan gapingiz qaysi?", "opts": [t] + o, "a": t, "why": f"[[{t}]]", "say": t})
    for q in d["lqs"]:
        m = re.match(r"\[(\d+)(?:-(\d+))?\]\s*", q["q"])
        assert m, ("@lq oldida [qator] kerak", q["q"])
        a, b = int(m[1]), int(m[2] or m[1])
        assert 1 <= a <= b <= len(lines), q["q"]
        qs.append({**q, "q": q["q"][m.end():], "say": " ".join(x + ("" if x[-1] in ".?!" else ".") for x in lines[a - 1:b]) if b > a else lines[a - 1]})
    return qs


def word_qs(rng, ws, pool):
    qs = []

    def oth(w, key):
        return [x[key] for x in rng.sample([x for x in pool if x["tr"] != w["tr"] and x["uz"] != w["uz"]], 3)]
    for w in ws:
        qs.append({"t": "mcq", "q": f"[[{w['tr']}]] — ma’nosi?", "opts": [w["uz"]] + oth(w, "uz"), "a": w["uz"], "why": f"[[{w['ex']}]] — {w['exuz']}.", "say": w["tr"]})
    for w in ws:
        qs.append({"t": "mcq", "q": f"«{w['uz']}» turkchada qaysi?", "opts": [w["tr"]] + oth(w, "tr"), "a": w["tr"], "why": f"[[{w['ex']}]] — {w['exuz']}.", "sayA": w["tr"]})
    for w in rng.sample(ws, min(4, len(ws))):
        qs.append({"t": "mcq", "q": "🎧 Eshitgan so‘zingizning ma’nosi?", "opts": [w["uz"]] + oth(w, "uz"), "a": w["uz"], "why": f"[[{w['tr']}]] — {w['uz']}.", "say": w["tr"]})
    rng.shuffle(qs)
    return qs


def vocab(ws, rng, pool, title, bid="vocab"):
    return {"id": bid, "kind": bid, "title": title, "min": 12,
            "words": [{"w": w["tr"], "pos": "", "uz": w["uz"], "ex": f"{w['ex']} — {w['exuz']}", "pic": w["pic"]} for w in ws],
            "qs": [mix(rng, q) for q in word_qs(rng, ws, pool)]}


def build():
    sys.path.insert(0, str(HERE))
    import plan
    days, pool, known = {}, [], []
    upto = int(sys.argv[1]) if len(sys.argv) > 1 else 10 ** 4
    files = sorted(f for f in HERE.glob("d[0-9][0-9][0-9].txt") if int(f.stem[1:]) <= upto)
    nums = [int(f.stem[1:]) for f in files]
    assert nums == list(range(1, len(nums) + 1)), "kunlar uzluksiz bo'lsin"
    P = [parse(f) for f in files]
    seen = {}
    for n, d in zip(nums, P):
        dup = [w["tr"] for w in d["words"] if w["tr"] in seen]          # parallel yozilgan kunlarda takror so'z — keyingisi tashlanadi
        if dup:
            print(f"takror so'z tashlandi: {n}-kun {dup}")
        d["words"] = [w for w in d["words"] if w["tr"] not in seen]
        for w in d["words"]:
            seen[w["tr"]] = n
            pool.append(w)
    for n, d in zip(nums, P):
        rng = random.Random(2000 + n)
        bl = []
        bl.append({"id": "grammar", "kind": "grammar", "title": ("Harflar: " + " ".join(x["c"].split()[-1] for x in d["letters"])) if d["letters"] else "Qoida: " + d["title"],
                   "min": 12, "explain": d["explain"].strip(), **({"letters": d["letters"]} if d["letters"] else {}),
                   "qs": [mix(rng, q) for q in letter_qs(rng, d["letters"], known) + d["qs"]]})
        if d["words"]:
            bl.append(vocab(d["words"], rng, [w for w in pool if seen[w["tr"]] <= max(n, 3)], "Yangi so‘zlar"))
        else:
            ws = [w for w in pool if n - 7 < seen[w["tr"]] < n]
            bl.append(vocab(rng.sample(ws, min(14, len(ws))), rng, [w for w in pool if seen[w["tr"]] <= n], "Hafta so‘zlari: takrorlash", "review"))
        if d["read"].strip():
            bl.append({"id": "reading", "kind": "reading", "title": "O‘qish", "min": 8, "tip": "Avval ovoz chiqarib o‘zingiz o‘qing, so‘ng savollarga javob bering.",
                       "text": re.sub(r"(?m)^[A-Z]: ", "— ", d["read"].strip()), "qs": [mix(rng, q) for q in d["rqs"]]})
        if d["listen"]:
            bl.append({"id": "listening", "kind": "listening", "title": d["ltitle"], "min": 8, "tip": "Har savol oldidagi 🔊 ni bosing, takrorlang, keyin javobni belgilang. To‘liq matn javobdan keyin ochiladi.",
                       "voices": {"A": "male", "B": "male"}, "script": "\n".join(d["listen"]), "qs": [mix(rng, q) for q in listen_qs(rng, d, [w for w in pool if seen[w["tr"]] <= max(n, 2)])]})
        if d["write"]:
            bl.append({"id": "writing", "kind": "writing", "title": "Yozish", "min": 8, "task": d["write"][0],
                       "task_uz": "Telefon klaviaturasiga turk tilini qo‘shib oling (Sozlamalar → Til va klaviatura → Türkçe), shunda ç, ğ, ı, ö, ş, ü harflari chiqadi.",
                       "words": int(d["write"][2]), "min_words": int(d["write"][2]), "model": d["write"][1],
                       "check": ["ı va i, o va ö, u va ü to‘g‘ri yozildimi?", "Qo‘shimchalar unlilar uyg‘unligiga mosmi?", "Gap bosh harf bilan boshlanib, tinish belgisi bilan tugadimi?"]})
        for b in bl:
            for q in b.get("qs") or []:
                add_say(q)
        days[n] = {"day": n, "title": d["title"], "focus": d["focus"], "blocks": bl}
        known += d["letters"]
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("w*.json"):
        f.unlink()

    def dump(name, x):
        (OUT / name).write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    for w in range(1, (len(days) - 1) // 7 + 2):
        dump(f"w{w:02d}.json", [days[n] for n in days if (n - 1) // 7 + 1 == w])
    dump("plan.json", plan.PLAN)
    rng = random.Random(5)
    dump("placement.json", {**plan.PLACE, "stages": [{**s, "qs": [mix(rng, {"t": "mcq", "q": q[0], "opts": list(q[1:]), "a": q[1]}) for q in s["qs"]]} for s in plan.PLACE["stages"]]})
    qa = [q for d in days.values() for b in d["blocks"] for q in b.get("qs", [])]
    print(f"ovozli savollar: oldin {sum('say' in q for q in qa)}, keyin {sum('say' not in q and 'sayA' in q for q in qa)}, ovozsiz {sum('say' not in q and 'sayA' not in q for q in qa)}")
    print(f"kunlar: {len(days)}, so'zlar: {len(pool)}, savollar: {len(qa)}")


if __name__ == "__main__":
    build()
