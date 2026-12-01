"""🗣 Jonli odam ovozi paketlari: kurs/turk365/audio/trNNj.m4a + .json (NN — 14 kunlik bo'lak; kalit "jonli|so'z"; src: so'z → [muallif raqami, Commons fayl nomi]).
Ishlatish: python tools/turk/jonli.py <manba papkasi>      (cand.json, hcheck2.json va human/ — git'ga kirmaydi)

Yozuv kiradi, agar: litsenziyasi erkin (CC0, CC BY, CC BY-SA); yozuv toza, boshi-oxiri qirqilmagan; nutqni tanuvchi dastur aynan shu so'zni
eshitgan bo'lsa yoki yopiq ro'yxatda (o'xshash so'zlar orasida) shu so'z ancha ishonchli chiqsa; so'zlovchining yozuvlari umuman yaxshi tanilsa."""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import imageio_ffmpeg
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
SRC, OUT = Path(sys.argv[1]), Path(__file__).parent.parent.parent / "kurs" / "turk365" / "audio"
SR, GAP = 22050, 0.25
REJECT: set = set()          # odam eshitib yoki qayta tekshiruvda rad etilgan so'zlar
rj = SRC / "reject.json"
if rj.exists():
    REJECT |= set(json.loads(rj.read_text(encoding="utf-8")))
cand = json.loads((SRC / "cand.json").read_text(encoding="utf-8"))
H = json.loads((SRC / "hcheck2.json").read_text(encoding="utf-8"))
WORDS = {"".join(c for c in w.lower() if c.isalnum()) for w in cand["words"]}
sp = lambda n: n.split("(tur)-")[-1].split("-")[0] if "LL-" in n else "boshqa"
tot, good = Counter(), Counter()
for h in H:
    tot[sp(h["file"])] += 1
    good[sp(h["file"])] += h["dist"] == 0
pick: dict = {}
for h in H:
    w, s = h["w"], sp(h["file"])
    if w in REJECT or h["act"] < 0.15 or h["act"] > 4 or h["snr"] < 30 or h["clip"] > 0.01:
        continue
    if max(h["edge"]) > 0.12 or good[s] / tot[s] < 0.4:                    # boshi/oxiri qirqilgan yoki so'zlovchi ishonchsiz
        continue
    asr = "".join(c for c in h["asr"].lower() if c.isalnum())
    ok = h["dist"] == 0 and h["lp"] >= -1.25
    # aniq tanilmagan, lekin lug'atdagi hamma o'xshash so'zlardan ancha ishonchli (tanuvchi boshqacha yozgan: «juma» — cuma)
    ok = ok or h["dist"] and len(w) >= 4 and h["dist"] <= max(1, len(w) // 4) and h["vm"] >= 0.5 and h["mar"] >= -0.25 and asr not in WORDS
    if not ok:
        continue
    k = (h["dist"], -h["lp"])
    if w not in pick or k < pick[w][0]:
        pick[w] = (k, h)
ff = imageio_ffmpeg.get_ffmpeg_exe()
for f in OUT.glob("tr??j.*"):
    f.unlink()
packs: dict = {}
for w, (_, h) in pick.items():
    packs.setdefault((cand["words"][w]["day"] - 1) // 14 + 1, []).append((cand["words"][w]["day"], w, h))
lic, size = Counter(), 0
for no, ws in sorted(packs.items()):
    pcm, clips, src, authors = [np.zeros(int(SR * GAP))], {}, {}, []
    for _, w, h in sorted(ws, key=lambda x: x[:2]):
        raw = subprocess.run([ff, "-loglevel", "error", "-i", str(SRC / "human" / h["path"]), "-af", "highpass=f=70", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, dtype="int16").astype("float64") / 32768
        fr = np.array([np.sqrt((x[i:i + 220] ** 2).mean()) for i in range(0, len(x) - 220, 220)])
        on = np.where(fr > fr.max() * 0.03)[0]
        x = x[max(0, on[0] * 220 - int(SR * 0.08)):min(len(x), on[-1] * 220 + int(SR * 0.18))].copy()      # boshi va oxiridagi jimlik kesiladi
        lv = np.sqrt((x[np.abs(x) > np.abs(x).max() * 0.1] ** 2).mean())
        x *= min(0.16 / lv, 0.95 / np.abs(x).max())                                                       # balandlik tekislanadi
        n = int(SR * 0.015)
        x[:n] *= np.linspace(0, 1, n)
        x[-n:] *= np.linspace(1, 0, n)
        clips["jonli|" + w] = [round(sum(map(len, pcm)) / SR, 3), round(len(x) / SR, 3)]
        pcm += [x, np.zeros(int(SR * GAP))]
        i = cand["info"][h["file"]]
        by = list(dict.fromkeys(y.split(":", 1)[-1].strip() for y in i["by"].split("\n") if y.strip()))
        a = {"by": ", ".join(by) or sp(h["file"]), "lic": i["lic"], "lu": i["lic_url"]}
        if a not in authors:
            authors.append(a)
        src[w] = [authors.index(a), re.sub("^File:", "", h["file"])]
        lic[i["lic"]] += 1
    y = (np.concatenate(pcm) * 32767).astype("int16")
    nm = f"tr{no:02}j"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "aac", "-b:a", "48k", "-movflags", "+faststart", str(OUT / f"{nm}.m4a")], input=y.tobytes(), check=True)
    (OUT / f"{nm}.json").write_text(json.dumps({"file": f"{nm}.m4a", "sr": SR, "gap": GAP, "duration": round(len(y) / SR, 3), "key": "jonli|<so'z>", "clips": clips, "authors": authors, "src": src}, ensure_ascii=False), encoding="utf-8", newline="\n")
    size += (OUT / f"{nm}.m4a").stat().st_size
print(len(pick), "so'z", len(packs), "paket", size // 1024, "KB", dict(lic))
print("so'zlovchilar:", {k: f"{good[k]}/{tot[k]}" for k in tot})
