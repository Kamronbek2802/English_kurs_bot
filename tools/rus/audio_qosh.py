"""Tuzatilgan jumlalar ovozi: ru01–ru27 da yo'q hamma matn bitta qo'shimcha ru28 bo'lagiga yasaladi (katta bo'laklarni qayta yasamaslik uchun).
Ilova ovozni hamma bo'laklardan qidiradi. Har safar ru28 boshidan yoziladi. Ishlatish: python tools/rus/audio_qosh.py <model.onnx>"""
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
K = Path(__file__).parent.parent.parent / "kurs" / "rus365"
NAME, GAP = "ru28", 0.25
MARK = re.compile(r"\[\[(.+?)\]\]")


def norm(t):
    return " ".join(t.split())


need: dict = {}
for f in sorted(K.glob("w*.json")):
    for d in json.loads(f.read_text(encoding="utf-8")):
        for b in d["blocks"]:
            for w in b.get("words") if isinstance(b.get("words"), list) else []:
                need[norm(w["w"])] = 1
            for x in b.get("letters") or []:
                for t in [x["say"]] + [y[0] for y in x["syl"]]:
                    need[norm(t)] = 1
            for q in b.get("qs") or []:
                for k in ("say", "sayA"):
                    if q.get(k):
                        need[norm(q[k])] = 1
            for src in [b.get("explain") or ""] + [q.get(k) or "" for q in b.get("qs") or [] for k in ("q", "why")]:
                for t in MARK.findall(src):
                    if "_" not in t:
                        need[norm(t)] = 1
            for ln in (b.get("script") or "").split("\n"):
                if ln.strip():
                    need[norm(ln.split(":", 1)[1])] = 1
have = set()
for p in (K / "audio").glob("ru*.json"):
    if p.stem != NAME:
        have |= {k.split("|", 1)[1] for k in json.loads(p.read_text(encoding="utf-8"))["clips"]}
texts = [t for t in need if t not in have]
print("yetishmagan:", len(texts))
if texts:
    voice = PiperVoice.load(sys.argv[1])
    sr, pcm, clips = voice.config.sample_rate, bytearray(), {}
    pad = b"\0\0" * int(sr * GAP)
    pcm += pad
    for t in texts:
        c = SynthesisConfig(length_scale=1.45 if len(t) <= 4 else 1.3 if " " not in t else 1.18)
        raw = b"".join(x.audio_int16_bytes for x in voice.synthesize(t if t[-1] in ".?!" else t + ".", c))
        clips[f"male|{t}"] = [round(len(pcm) / 2 / sr, 3), round(len(raw) / 2 / sr, 3)]
        pcm += raw + pad
    wav = K / "audio" / f"{NAME}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(pcm))
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "aac", "-b:a", "32k", "-movflags", "+faststart", str(wav.with_suffix(".m4a"))], check=True)
    wav.unlink()
    (K / "audio" / f"{NAME}.json").write_text(json.dumps({"file": f"{NAME}.m4a", "sr": sr, "gap": GAP, "duration": round(len(pcm) / 2 / sr, 3), "voices": {"male": "ru_RU-dmitri-medium"},
                                                        "key": "<female|male>|<text>", "clips": clips}, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(NAME, len(clips), "klip", (K / "audio" / f"{NAME}.m4a").stat().st_size // 1024, "KB")
