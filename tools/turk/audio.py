"""Turk kursi audiosi (Piper, internetsiz): kurs/turk365/audio/trNN.m4a + .json. NN — ikki haftalik bo'lak (1–14-kun → tr01).
Kerak: pip install piper-tts imageio-ffmpeg; ovoz modeli tr_TR-dfki-medium.onnx (DFKI-OT, CC BY-NC-SA 4.0 — notijorat)
Ishlatish: python tools/turk/audio.py <model.onnx> [bo'lak raqami | qosh]"""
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
K = Path(__file__).parent.parent.parent / "kurs" / "turk365"
GAP = 0.25
MARK = re.compile(r"\[\[(.+?)\]\]")
voice = PiperVoice.load(sys.argv[1])


def norm(t):
    return " ".join(t.split())


def cfg(t):                                          # yakka so'zlar va qisqa gaplar — sekinroq
    return SynthesisConfig(length_scale=1.45 if len(t) <= 4 else 1.3 if " " not in t else 1.18)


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
            for src in [b.get("explain") or ""] + [q.get(k) or "" for q in b.get("qs") or [] for k in ("q", "why")]:
                for t in MARK.findall(src):
                    if "_" not in t:
                        s[norm(t)] = 1
            for ln in (b.get("script") or "").split("\n"):
                if ln.strip():
                    s[norm(ln.split(":", 1)[1])] = 1
(K / "audio").mkdir(exist_ok=True)
if sys.argv[2:3] == ["qosh"]:      # tuzatishdan keyin: tr01–tr27 da yo'q matnlargina — qo'shimcha tr28 (katta bo'laklar qayta yasalmaydi)
    have = {k.split("|", 1)[1] for f in (K / "audio").glob("tr[0-9][0-9].json") if f.stem != "tr28" for k in json.loads(f.read_text(encoding="utf-8"))["clips"]}
    packs = {28: {t: 1 for s in packs.values() for t in s if t not in have}}
    print("yetishmagan:", len(packs[28]))
for n, texts in packs.items():
    if len(sys.argv) > 2 and sys.argv[2] != "qosh" and int(sys.argv[2]) != n or not texts:
        continue
    sr, pcm, clips = voice.config.sample_rate, bytearray(), {}
    pad = b"\0\0" * int(sr * GAP)
    pcm += pad
    for t in texts:
        raw = b"".join(c.audio_int16_bytes for c in voice.synthesize((t if t[-1] in ".?!" else t + ".").replace("’", ""), cfg(t)))
        clips[f"male|{t}"] = [round(len(pcm) / 2 / sr, 3), round(len(raw) / 2 / sr, 3)]
        pcm += raw + pad
    name = f"tr{n:02d}"
    wav = K / "audio" / f"{name}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(pcm))
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "aac", "-b:a", "32k", "-movflags", "+faststart", str(wav.with_suffix(".m4a"))], check=True)
    wav.unlink()
    (K / "audio" / f"{name}.json").write_text(json.dumps({"file": f"{name}.m4a", "sr": sr, "gap": GAP, "duration": round(len(pcm) / 2 / sr, 3), "voices": {"male": "tr_TR-dfki-medium"},
                                                        "key": "<female|male>|<text>", "clips": clips}, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(name, len(clips), "klip", round(len(pcm) / 2 / sr), "s", (K / "audio" / f"{name}.m4a").stat().st_size // 1024, "KB")
