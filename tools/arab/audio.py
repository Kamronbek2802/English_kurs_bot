"""Arab kursi audiosi (Piper, internetsiz): kurs/arab365/audio/arNN.m4a + .json. NN — ikki haftalik bo'lak (1–14-kun → ar01).
Kerak: pip install piper-tts imageio-ffmpeg; ovoz modeli ar_JO-kareem-medium.onnx
Ishlatish: python tools/arab/audio.py <model.onnx> [bo'lak raqami | qosh]"""
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import imageio_ffmpeg
from piper import PiperVoice
from piper.config import SynthesisConfig

sys.stdout.reconfigure(encoding="utf-8")
K = Path(__file__).parent.parent.parent / "kurs" / "arab365"
GAP = 0.25
voice = PiperVoice.load(sys.argv[1])
voice.use_tashkeel = False                           # matn to'liq harakatli — qayta harakatlash uni buzadi (بُ → «bāʼ»)
MARK = "[\u064b-\u0652\u0670]"
SUN = "تثدذرزسشصضطظلن"
bare = lambda t: len(re.sub(MARK, "", t))


def spoken(t):
    """Yozuv → aytilish: shadda ikki harfga yoyiladi (espeak shaddadan keyingi unlini yutadi), al- oldingi so'zga ulanadi (vasl),
    quyosh harfida «l» aytilmaydi."""
    t = t.replace("ٱ", "ا")
    V = "[\u064b-\u0650]"
    t = re.sub(f"([\u0621-\u064a])({V}|\u0670)?\u0651({V}|\u0670)?", lambda m: m[1] + "\u0652" + m[1] + (m[2] or m[3] or ""), t)     # لِّ → لْلِ

    def al(m):                                        # ال + harf: quyosh harfi allaqachon yoyilgan (شْشَ)
        return (m[2] + "\u0652" + m[2]) if m[2] in SUN else "لْ" + m[2]
    t = re.sub(f"(ال)([\u0621-\u064a])\u0652\\2", lambda m: "\u0001" + (al(m) if m[2] in SUN else "لْ" + m[2] + "\u0652" + m[2]), t)
    t = re.sub("(?:(?<=\\s)|^|(?<=\\s[وبفك][\u064e\u0650])|(?<=^[وبفك][\u064e\u0650]))ال(?![\u064b-\u0652])", "\u0001لْ", t)
    t = re.sub("([\u064e-\u0650])\\s+\u0001", r"\1", t)                 # unlidan keyin — vasl: kayfa al-ḥāl → kayfal-ḥāl
    t = re.sub("(?<=[\u064e\u0650])\u0001", "", t)                       # وَالـ، بِالـ
    t = t.replace("\u0001", "أَ")
    t = re.sub("ً[اى]?", "َنْ", t)     # tanvin: -an, -un, -in (espeak ba'zan buzadi)
    return t.replace("ٌ", "ُنْ").replace("ٍ", "ِنْ")


def cfg(t):                                          # bo'g'in va harf nomlari — ancha sekin
    return SynthesisConfig(length_scale=2.3 if bare(t) <= 1 else 1.6 if bare(t) <= 4 and " " not in t else 1.25)


norm = lambda t: " ".join(t.split())
RUN = re.compile("[\u0600-\u06FF_][\u0600-\u06FF_ ،؛؟]*[\u0600-\u06FF_]|[\u0600-\u06FF]")
packs: dict = {}
for f in sorted(K.glob("w*.json")):
    for d in json.loads(f.read_text(encoding="utf-8")):
        s = packs.setdefault((d["day"] - 1) // 14 + 1, {})
        for b in d["blocks"]:
            for w in b.get("words") if isinstance(b.get("words"), list) else []:
                s[norm(w["w"])] = 1
            for x in b.get("letters") or []:
                for t in [x["say"]] + [y[0] for y in x["syl"]]:
                    s[norm(t)] = 1
            for q in b.get("qs") or []:
                for k in ("say", "sayA"):
                    if q.get(k):
                        s[norm(q[k])] = 1
            for t in RUN.findall(b.get("explain") or ""):           # qoidadagi har bir harakatli namuna
                if "_" not in t and re.search(MARK, t) and re.search("[ء-ي]", t):
                    s[norm(t)] = 1
            for ln in (b.get("script") or "").split("\n"):
                if ln.strip():
                    s[norm(ln.split(":", 1)[1])] = 1
(K / "audio").mkdir(exist_ok=True)
if sys.argv[2:3] == ["qosh"]:      # tuzatishdan keyin: ar01–ar27 da yo'q matnlargina — qo'shimcha ar28 (katta bo'laklar qayta yasalmaydi)
    have = {k.split("|", 1)[1] for f in (K / "audio").glob("ar[0-9][0-9].json") if f.stem != "ar28" for k in json.loads(f.read_text(encoding="utf-8"))["clips"]}
    packs = {28: {t: 1 for s in packs.values() for t in s if t not in have}}
    print("yetishmagan:", len(packs[28]))
for n, texts in packs.items():
    if len(sys.argv) > 2 and sys.argv[2] != "qosh" and int(sys.argv[2]) != n or not texts:
        continue
    sr, pcm, clips = voice.config.sample_rate, bytearray(), {}
    pad = b"\0\0" * int(sr * GAP)
    pcm += pad
    for t in texts:
        raw = b"".join(c.audio_int16_bytes for c in voice.synthesize(spoken(t) if t[-1] in ".؟!" else spoken(t) + ".", cfg(t)))
        clips[f"male|{t}"] = [round(len(pcm) / 2 / sr, 3), round(len(raw) / 2 / sr, 3)]
        pcm += raw + pad
    name = f"ar{n:02d}"
    wav = K / "audio" / f"{name}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(pcm))
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "aac", "-b:a", "48k", "-movflags", "+faststart", str(wav.with_suffix(".m4a"))], check=True)
    wav.unlink()
    (K / "audio" / f"{name}.json").write_text(json.dumps({"file": f"{name}.m4a", "sr": sr, "gap": GAP, "duration": round(len(pcm) / 2 / sr, 3), "voices": {"male": "ar_JO-kareem-medium"},
                                                        "key": "<female|male>|<text>", "clips": clips}, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(name, len(clips), "klip", round(len(pcm) / 2 / sr), "s", (K / "audio" / f"{name}.m4a").stat().st_size // 1024, "KB")
