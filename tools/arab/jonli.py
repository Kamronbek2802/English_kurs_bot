"""🗣 Jonli odam ovozi paketi: kurs/arab365/audio/ar00.m4a + .json (kalit: "jonli|so'z", "src" — muallif va litsenziya).
Ishlatish: python tools/arab/jonli.py <manba papkasi> <hcheck.json>
Manba papkasi: cand.json (Wikimedia Commons nomzodlari) va human/ (yozuvlar). hcheck.json — har yozuvning tekshiruv natijasi.

Yozuv kiradi, agar: nutqni tanuvchi dastur aynan shu so'zni eshitgan bo'lsa; fayl nomidagi harakat so'zga zid bo'lmasa; so'zning
harakatsiz yozuvi boshqacha o'qilmasa (AMBIG emas) yoki nomi harakatli bo'lsa; so'zlovchining yozuvlari umuman yaxshi tanilsa."""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import imageio_ffmpeg
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
SRC, OUT = Path(sys.argv[1]), Path(__file__).parent.parent.parent / "kurs" / "arab365" / "audio"
SR, GAP = 22050, 0.25
# harakatsiz yozuvi boshqacha ham o'qiladigan so'zlar: yozuv faqat nomi harakatli bo'lsa olinadi
AMBIG = set("عالم ذهب درس رجل سكر جد ولد دار قلب حبل خاتم مدرسة نعم كتاب أب أم كلب ملك علم كتب جمل حجر قمر شجر عنب ورقة ظل سهل من بطل".split())
REJECT = set("ضيف صديق غرفة ساعة طريق ذهب مدرسة فراشة".split())          # paketga yig'ilgach qayta tekshiruvda tanilmagan yoki odam eshitib rad etgan so'zlar
D = re.compile("[ً-ْٰـ]")
cand = json.loads((SRC / "cand.json").read_text(encoding="utf-8"))
H = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
sp = lambda n: n.split("(ara)-")[-1].split("-")[0] if "LL-" in n else "Shtooka"
tot, good = Counter(), Counter()
for f, (n, s, cl) in {h["file"]: (h["file"], h["same"], h["clash"]) for h in H}.items():
    if not cl:
        tot[sp(n)] += 1
        good[sp(n)] += s
RANK = {"CC0": 0, "Public domain": 0}
pick: dict = {}
for h in H:
    bare = D.sub("", h["w"])
    if not h["same"] or h["clash"] or bare in REJECT or h["act"] < 0.16 or h["snr"] < 35 or h["clip"] > 0.01 or (h["lp"] or -9) < -1.05:
        continue
    if bare in AMBIG and not h["harakat"] or good[sp(h["file"])] / tot[sp(h["file"])] < 0.25:
        continue
    k = (RANK.get(h["lic"], 1), -h["lp"])
    if h["w"] not in pick or k < pick[h["w"]][0]:
        pick[h["w"]] = (k, h)
ff = imageio_ffmpeg.get_ffmpeg_exe()
pcm, clips, src = [np.zeros(int(SR * GAP))], {}, {}
for w, (_, h) in pick.items():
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
    t = sum(map(len, pcm)) / SR
    clips["jonli|" + w] = [round(t, 3), round(len(x) / SR, 3)]
    pcm += [x, np.zeros(int(SR * GAP))]
    i = cand["info"][h["file"]]
    by = list(dict.fromkeys(y.split(":", 1)[-1].strip() for y in i["by"].split("\n") if y.strip()))
    src[w] = {"by": ", ".join(by), "lic": i["lic"], "lu": i["lic_url"], "page": i["page"]}
y = (np.concatenate(pcm) * 32767).astype("int16")
subprocess.run([ff, "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(OUT / "ar00.m4a")], input=y.tobytes(), check=True)
(OUT / "ar00.json").write_text(json.dumps({"file": "ar00.m4a", "sr": SR, "gap": GAP, "duration": round(len(y) / SR, 3), "key": "jonli|<so'z>", "clips": clips, "src": src}, ensure_ascii=False), encoding="utf-8", newline="\n")
print(len(clips), "so'z", round(len(y) / SR), "s", (OUT / "ar00.m4a").stat().st_size // 1024, "KB", Counter(s["lic"] for s in src.values()))
print("so'zlovchilar:", {k: f"{good[k]}/{tot[k]}" for k in tot})
for w, (_, h) in pick.items():
    print(h["day"], w, "|", h["fn"], "|", src[w]["by"], "|", src[w]["lic"], "|", src[w]["lu"], "|", clips["jonli|" + w][1])
