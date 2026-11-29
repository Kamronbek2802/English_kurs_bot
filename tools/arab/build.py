"""Arab tili kursini yig'ish: tools/arab/*.txt, plan.py → kurs/arab365/*.json (dars fayllari qo'lda tahrirlanmaydi).
Ishlatish: python tools/arab/build.py      (audio: tools/arab/audio.py)

dNN.txt — bitta kun:
  # sarlavha | maqsad (focus)
  @letters ب ت ث                 — shu kungi harflar (mashqlari o'zi tuziladi)
  @explain                       — grammatika/qoida matni (keyingi @ gacha; **qalin**)
  @q savol | to'g'ri | xato | xato | xato = izoh      — qoida savoli (variantli)
  @g savol ___ | javob|boshqa javob = izoh            — yozma javob (harakatsiz ham qabul qilinadi)
  @w arabcha | o'zbekcha | misol (arabcha) | misol tarjimasi | rasm
  @read matn (keyingi @ gacha)   — o'qish matni;  @rq savol | to'g'ri | xato … = izoh
  @listen Sarlavha               — «A: …» qatorlari; har qatorga eshitish savoli o'zi tuziladi. Qo'shimcha: @lq [3] savol | to'g'ri | xato … = izoh
                                   ([3] yoki [2-4] — savoldan oldin aytiladigan qatorlar)
  @write vazifa (o'zbekcha) | namunaviy javob | eng kam so'z
"""
import json
import random
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).parent
OUT = HERE.parent.parent / "kurs" / "arab365"

# ---------------------------- harflar
L = {  # harf: (nomi, o'qilishi, o'ngga ulanadi-yu chapga ulanmaydimi)
    "ا": ("alif", "cho‘ziq ā yoki hamza tayanchi", 1), "ب": ("bāʼ", "b", 0), "ت": ("tāʼ", "t", 0), "ث": ("thāʼ", "th (til uchi tishlar orasida: inglizcha think)", 0),
    "ج": ("jīm", "j", 0), "ح": ("ḥāʼ", "ḥ (bo‘g‘iz o‘rtasidan, jarangsiz kuchli h)", 0), "خ": ("xāʼ", "x", 0), "د": ("dāl", "d", 1),
    "ذ": ("dhāl", "dh (til uchi tishlar orasida, jarangli: inglizcha this)", 1), "ر": ("rāʼ", "r", 1), "ز": ("zāy", "z", 1), "س": ("sīn", "s", 0), "ش": ("shīn", "sh", 0),
    "ص": ("ṣād", "ṣ (qalin s)", 0), "ض": ("ḍād", "ḍ (qalin d)", 0), "ط": ("ṭāʼ", "ṭ (qalin t)", 0), "ظ": ("ẓāʼ", "ẓ (qalin dh)", 0), "ع": ("ʻayn", "ʻ (bo‘g‘iz o‘rtasidan, jarangli)", 0),
    "غ": ("ghayn", "gʻ", 0), "ف": ("fāʼ", "f", 0), "ق": ("qāf", "q", 0), "ك": ("kāf", "k", 0), "ل": ("lām", "l", 0), "م": ("mīm", "m", 0), "ن": ("nūn", "n", 0),
    "ه": ("hāʼ", "h (yengil, inglizcha home)", 0), "و": ("wāw", "w yoki cho‘ziq ū", 1), "ي": ("yāʼ", "y yoki cho‘ziq ī", 0)}
SUN = set("تثدذرزسشصضطظلن")
TR = {"ء": "ʼ", "أ": "ʼ", "إ": "ʼ", "ؤ": "ʼ", "ئ": "ʼ", "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "ḥ", "خ": "x", "د": "d", "ذ": "dh", "ر": "r", "ز": "z", "س": "s", "ش": "sh",
      "ص": "ṣ", "ض": "ḍ", "ط": "ṭ", "ظ": "ẓ", "ع": "ʻ", "غ": "gʻ", "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "و": "w", "ي": "y", "ة": "t"}
A, I, U, AN, IN, UN, SH, SK, DA = "َ", "ِ", "ُ", "ً", "ٍ", "ٌ", "ّ", "ْ", "ٰ"
MARKS = {A, I, U, AN, IN, UN, SH, SK, DA}


def tr_word(w):
    """Harakatli so'z → lotincha o'qilishi (qoidaga asoslangan; harakat to'liq bo'lishi shart)."""
    w = re.sub("[ـ]", "", w)
    out, i, n = "", 0, len(w)
    units = []                       # (harf, {belgilar})
    while i < n:
        c, m = w[i], set()
        i += 1
        while i < n and w[i] in MARKS:
            m.add(w[i])
            i += 1
        units.append((c, m))
    k = 0
    while k < len(units):
        c, m = units[k]
        nx = units[k + 1] if k + 1 < len(units) else (None, set())
        if c in "اٱ" and k == 0:      # alif boshida: al- yoki vasl hamzasi
            if nx[0] == "ل" and not (nx[1] & {A, I, U}):
                nn = units[k + 2] if k + 2 < len(units) else (None, set())
                if nn[0] in SUN and SH in nn[1]:
                    out += "a" + TR[nn[0]] + "-"
                    units[k + 2] = (nn[0], nn[1] - {SH})
                else:
                    out += "al-"
                k += 2
                continue
            out += "u" if U in m else "a" if A in m else "i"
            k += 1
            continue
        if c == "آ":
            out += "ʼā" if k else "ā"
        elif c == "ا" and k and AN in units[k - 1][1]:
            pass                                 # كِتَابًا — tanvin alifi o'qilmaydi
        elif c == "ا":
            if not (out and out[-1] in "āa") and not (m & {AN}):
                out += "ā"
            elif out.endswith("a") and not (nx[0] is None and False):
                out = out[:-1] + "ā" if not (m & {AN}) and not out.endswith("an") else out
        elif c == "ى":
            if out.endswith("a"):
                out = out[:-1] + "ā"
        elif c == "و" and not (m & {A, I, U, SH, AN, IN, UN, SK}) and out.endswith("u"):
            out = out[:-1] + "ū"
        elif c == "ي" and not (m & {A, I, U, SH, AN, IN, UN, SK}) and out.endswith("i"):
            out = out[:-1] + "ī"
        elif c in TR:
            t = TR[c]
            if c in "أإ" and k == 0:
                t = ""
            if c == "ة" and not (m & {A, I, U, AN, IN, UN}):
                t = "" if out.endswith("a") else "a"
            out += t * (2 if SH in m else 1)
        elif c == "ٰ":
            pass
        if DA in m:
            out += "ā"
        elif A in m:
            out += "a"
        elif I in m:
            out += "i"
        elif U in m:
            out += "u"
        elif AN in m:
            out += "an"
        elif IN in m:
            out += "in"
        elif UN in m:
            out += "un"
        k += 1
    out = re.sub("aan", "an", out)
    return out.replace("aā", "ā")


def tr(text):
    return " ".join(tr_word(x) for x in re.sub(r"[،.؟!؛:«»\"]", " ", text).split())


def forms(c):
    """Alohida, boshida, o'rtasida, oxirida."""
    return (c, c, "ـ" + c, "ـ" + c) if L[c][2] else (c, c + "ـ", "ـ" + c + "ـ", "ـ" + c)


# ---------------------------- ovoz: har savolning o'z ovozi
AR_RUN = re.compile("[\u0600-\u06FF_][\u0600-\u06FF_ ،؛؟]*[\u0600-\u06FF_]|[\u0600-\u06FF]")      # ilovadagi arBdi bilan bir xil
NAMES = dict(zip(L, "أَلِفْ بَاءْ تَاءْ ثَاءْ جِيمْ حَاءْ خَاءْ دَالْ ذَالْ رَاءْ زَايْ سِينْ شِينْ صَادْ ضَادْ طَاءْ ظَاءْ عَيْنْ غَيْنْ فَاءْ قَافْ كَافْ لَامْ مِيمْ نُونْ هَاءْ وَاوْ يَاءْ".split()))
voc = lambda t: bool(t) and "_" not in t and not re.search("[A-Za-z‘ʻ]", t) and any(c in MARKS for c in t)       # harakatli (ovoz berish mumkin) matn
sp = lambda t: " ".join(t.split())


def runs(t):
    return [sp(x) for x in AR_RUN.findall(t or "")]


def add_say(q):
    """say — savoldan oldin aytiladi; sayA — javob oshkor bo'lmasligi uchun faqat javobdan keyin."""
    if "say" in q or "sayA" in q:
        return q
    rq = runs(q["q"])
    a = str(q["a"]).split("|")[0]
    first = next((x for x in rq if voc(x)), None)
    blank = next((x for x in rq if "_" in x), None)
    if blank and voc(a):
        q["sayA"] = sp(re.sub("_+", a, blank))
    elif "o‘qil" in q["q"] and first:
        q["sayA"] = first
    elif first:
        q["say"] = first
        if voc(a):
            q["sayA"] = sp(a)
    elif voc(a):
        q["sayA"] = sp(a)
    elif a in NAMES:
        q["sayA"] = NAMES[a]
    else:
        w = next((x for x in runs(q.get("why")) if voc(x)), None)
        if w:
            q["sayA"] = w
    return q


# ---------------------------- fayl o'qish
def opts_q(s):
    s, _, why = s.partition(" = ")
    p = [x.strip() for x in s.split("|")]
    return p, why.strip()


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
            if cmd == "@letters":
                d["letters"] = arg.split()
            elif cmd in ("@q", "@rq", "@lq"):
                p, why = opts_q(arg)
                assert len(p) >= 3, (path.name, t)
                d[{"@q": "qs", "@rq": "rqs", "@lq": "lqs"}[cmd]].append({"t": "mcq", "q": p[0], "opts": p[1:], "a": p[1], "why": why})
            elif cmd == "@g":
                q, _, rest = arg.partition(" | ")
                a, _, why = rest.partition(" = ")
                d["qs"].append({"t": "gap", "q": q.strip(), "a": a.strip(), "why": why.strip()})
            elif cmd == "@w":
                p = [x.strip() for x in arg.split("|")]
                assert len(p) == 5 and all(p), (path.name, t)
                d["words"].append(dict(zip(("ar", "uz", "ex", "exuz", "pic"), p)))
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
    return d


# ---------------------------- mashqlar
def mix(rng, q):
    o = list(dict.fromkeys(q["opts"]))
    assert len(o) == len(q["opts"]) and q["a"] in o, q
    rng.shuffle(o)
    return {**q, "opts": o}


def letter_qs(rng, ls, known):
    qs, al = [], list(L)
    for c in ls:
        near = [x for x in (known + al) if x != c]
        ot = list(dict.fromkeys(rng.sample(near, 8)))[:3]
        qs.append({"t": "mcq", "q": f"«{L[c][0]}» harfi qaysi?", "opts": [c] + ot, "a": c, "why": f"{c} — {L[c][0]}: {L[c][1]}.", "say": NAMES[c]})
        ot = [x for x in al if x != c and x not in "او"]
        ot = rng.sample(ot, 3)
        f = forms(c)
        qs.append({"t": "mcq", "q": f"So‘z o‘rtasidagi bu shakl qaysi harf: {f[2]}", "opts": [L[c][0]] + [L[x][0] for x in ot], "a": L[c][0],
                   "why": f"Shakllari: alohida {f[0]} · boshida {f[1]} · o‘rtada {f[2]} · oxirida {f[3]}.", "sayA": NAMES[c]})
        v = rng.choice([(A, "a"), (I, "i"), (U, "u")])
        if c != "ا":
            s = lambda x: TR[x]
            t = s(c) + v[1]
            o2 = [s(c) + y for y in "aiu" if y != v[1]] + [s(rng.choice([x for x in al if x not in (c, "ا")])) + v[1]]
            qs.append({"t": "mcq", "q": f"{c}{v[0]} — qanday o‘qiladi?", "opts": [t] + list(dict.fromkeys(o2)), "a": t, "why": f"{c} = {s(c)}, harakat = {v[1]}."})
    return qs


def letter_cards(ls):
    return [{"c": c, "name": L[c][0], "tr": L[c][1], "f": list(forms(c)), "no": bool(L[c][2]), "say": NAMES[c],
             "syl": [["أَ", "a"], ["إِ", "i"], ["أُ", "u"]] if c == "ا" else [[c + m, TR[c] + v] for m, v in ((A, "a"), (I, "i"), (U, "u"))]} for c in ls]


def listen_qs(rng, d, pool):
    """Har qator — alohida ovozli savol."""
    by = {w["ar"]: w for w in pool}
    lines = [sp(x.split(":", 1)[1]) for x in d["listen"]]
    allx = [sp(w["ex"]) for w in pool]
    qs = []
    for t in dict.fromkeys(lines):
        if t in by:
            o = [x["uz"] for x in rng.sample([x for x in pool if x["uz"] != by[t]["uz"]], 3)]
            qs.append({"t": "mcq", "q": "Eshitgan so‘zingizning ma’nosi?", "opts": [by[t]["uz"]] + o, "a": by[t]["uz"], "why": f"{t} ({tr(t)}) — {by[t]['uz']}.", "say": t})
        else:
            o = [x for x in dict.fromkeys(lines) if x != t]
            rng.shuffle(o)
            o = (o + [x for x in rng.sample(allx, 6) if x != t and x not in o])[:3]
            qs.append({"t": "mcq", "q": "Eshitgan gapingiz qaysi?", "opts": [t] + o, "a": t, "why": f"{t} = {tr(t)}.", "say": t})
    for q in d["lqs"]:
        m = re.match(r"\[(\d+)(?:-(\d+))?\]\s*", q["q"])
        assert m, ("@lq oldida [qator] kerak", q["q"])
        a, b = int(m[1]), int(m[2] or m[1])
        assert 1 <= a <= b <= len(lines), q["q"]
        qs.append({**q, "q": q["q"][m.end():], "say": " ".join(x + ("" if x[-1] in ".؟!" else ".") for x in lines[a - 1:b]) if b > a else lines[a - 1]})
    return qs


def word_qs(rng, ws, pool):
    qs = []
    oth = lambda w, key: [x[key] for x in rng.sample([x for x in pool if x["ar"] != w["ar"] and x["uz"] != w["uz"]], 3)]
    for w in ws:
        qs.append({"t": "mcq", "q": f"{w['ar']} — ma’nosi?", "opts": [w["uz"]] + oth(w, "uz"), "a": w["uz"], "why": f"{w['ar']} ({tr(w['ar'])}) — {w['uz']}."})
    for w in ws:
        qs.append({"t": "mcq", "q": f"«{w['uz']}» arabchada qaysi?", "opts": [w["ar"]] + oth(w, "ar"), "a": w["ar"], "why": f"{w['ex']} — {w['exuz']}."})
    for w in rng.sample(ws, min(4, len(ws))):
        t = tr(w["ar"])
        o = list(dict.fromkeys(x for x in (tr(y) for y in oth(w, "ar")) if x != t))
        qs.append({"t": "mcq", "q": f"{w['ar']} — o‘qilishi?", "opts": [t] + o, "a": t, "why": f"{w['ar']} = {t}."})
    rng.shuffle(qs)
    return qs


def vocab(d, rng, pool, title, bid="vocab", kind="vocab"):
    ws = d["words"]
    return {"id": bid, "kind": kind, "title": title, "min": 12,
            "words": [{"w": w["ar"], "pos": tr(w["ar"]), "uz": w["uz"], "ex": f"{w['ex']} — {w['exuz']}", "pic": w["pic"]} for w in ws],
            "qs": [mix(rng, q) for q in word_qs(rng, ws, pool)]}


def build():
    sys.path.insert(0, str(HERE))
    import plan
    days, pool, known = {}, [], []
    upto = int(sys.argv[1]) if len(sys.argv) > 1 else 10 ** 4          # python build.py 28 — faqat 1–28-kun (qolganlari hali tekshirilmagan)
    files = sorted(f for f in HERE.glob("d[0-9][0-9][0-9].txt") if int(f.stem[1:]) <= upto)
    nums = [int(f.stem[1:]) for f in files]
    assert nums == list(range(1, len(nums) + 1)), "kunlar uzluksiz bo'lsin"
    P = [parse(f) for f in files]
    seen = {}
    for n, d in zip(nums, P):
        for w in d["words"]:
            assert w["ar"] not in seen, (n, w["ar"], "takror, oldin", seen[w["ar"]])
            seen[w["ar"]] = n
            pool.append(w)
    for n, d in zip(nums, P):
        rng = random.Random(1000 + n)
        bl = []
        if d["letters"] or d["explain"].strip():
            ex = d["explain"]
            bl.append({"id": "grammar", "kind": "grammar", "title": ("Harflar: " + " ".join(d["letters"])) if d["letters"] else "Qoida: " + d["title"], "min": 12, "explain": ex.strip(), **({"letters": letter_cards(d["letters"])} if d["letters"] else {}),
                       "qs": [mix(rng, q) for q in letter_qs(rng, d["letters"], known)] + [mix(rng, q) if q["t"] == "mcq" else q for q in d["qs"]]})
        if d["words"]:
            bl.append(vocab(d, rng, [w for w in pool if seen[w["ar"]] <= max(n, 4)], "Yangi so‘zlar"))
        elif n % 7 == 0:
            ws = [w for w in pool if n - 7 < seen[w["ar"]] < n]
            ws = rng.sample(ws, min(14, len(ws)))
            b = vocab({"words": ws}, rng, [w for w in pool if seen[w["ar"]] <= max(n, 14)], "Hafta so‘zlari: takrorlash", "review", "review")
            bl.append(b)
        if d["read"].strip():
            bl.append({"id": "reading", "kind": "reading", "title": "O‘qish", "min": 8, "tip": "Avval ovoz chiqarib o‘zingiz o‘qing, so‘ng savollarga javob bering.", "text": re.sub(r"(?m)^[A-Z]: ", "— ", d["read"].strip()),
                       "qs": [mix(rng, q) for q in d["rqs"]]})
        if d["listen"]:
            bl.append({"id": "listening", "kind": "listening", "title": d["ltitle"], "min": 8, "tip": "Har savol oldidagi 🔊 ni bosing, takrorlang, keyin javobni belgilang. To‘liq matn javobdan keyin ochiladi.", "voices": {"A": "male", "B": "male"},
                       "script": "\n".join(d["listen"]), "qs": [mix(rng, q) for q in listen_qs(rng, d, [w for w in pool if seen[w["ar"]] <= n])]})
        if d["write"]:
            bl.append({"id": "writing", "kind": "writing", "title": "Yozish", "min": 8, "task": d["write"][0], "task_uz": "Avval daftarga o‘ngdan chapga qo‘lda yozing, keyin telefonning arabcha klaviaturasida shu yerga kiriting. Harakat qo‘yish shart emas.",
                       "words": int(d["write"][2]), "min_words": int(d["write"][2]), "model": d["write"][1],
                       "check": ["Har bir harf to‘g‘ri shaklda ulanganmi?", "Ulanmaydigan harflardan (ا د ذ ر ز و) keyin uzilish bormi?", "Nuqtalar soni va joyi to‘g‘rimi?"]})
        assert bl, n
        for b in bl:
            for q in b.get("qs") or []:
                add_say(q)
        days[n] = {"day": n, "title": d["title"], "focus": d["focus"], "blocks": bl}
        known += d["letters"]
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("w*.json"):
        f.unlink()
    for w in range(1, (len(days) - 1) // 7 + 2):
        (OUT / f"w{w:02d}.json").write_text(json.dumps([days[n] for n in days if (n - 1) // 7 + 1 == w], ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (OUT / "plan.json").write_text(json.dumps(plan.PLAN, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    rng = random.Random(5)
    st = [{**s, "qs": [mix(rng, {"q": q[0], "opts": list(q[1:]), "a": q[1]}) for q in s["qs"]]} for s in plan.PLACE["stages"]]
    (OUT / "placement.json").write_text(json.dumps({**plan.PLACE, "stages": st}, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    qa = [q for d in days.values() for b in d["blocks"] for q in b.get("qs", [])]
    print(f"ovozli savollar: oldin {sum('say' in q for q in qa)}, keyin {sum('say' not in q and 'sayA' in q for q in qa)}, ovozsiz {sum('say' not in q and 'sayA' not in q for q in qa)}")
    print(f"kunlar: {len(days)}, so'zlar: {len(pool)}, savollar: {sum(len(b.get('qs', [])) for d in days.values() for b in d['blocks'])}, harflar: {len(set(known))}")
    for w in pool:
        print(f"{seen[w['ar']]:>3} {w['ar']:<14} {tr(w['ar']):<18} {w['uz']:<22} | {w['ex']} = {tr(w['ex'])} — {w['exuz']}")


if __name__ == "__main__":
    build()
