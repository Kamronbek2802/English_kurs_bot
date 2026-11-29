"""Arab kursi audiosi (Piper, internetsiz): kurs/arab365/audio/arNN.m4a + .json. NN — ikki haftalik bo'lak (1–14-kun → ar01).
Kerak: pip install piper-tts imageio-ffmpeg; ovoz modeli ar_JO-kareem-medium.onnx
Ishlatish: python tools/arab/audio.py <model.onnx> [bo'lak raqami]"""
import json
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
cfg = SynthesisConfig(length_scale=1.2)              # o'rganuvchi uchun biroz sekinroq
norm = lambda t: " ".join(t.split())
packs: dict = {}
for f in sorted(K.glob("w*.json")):
    for d in json.loads(f.read_text(encoding="utf-8")):
        s = packs.setdefault((d["day"] - 1) // 14 + 1, {})
        for b in d["blocks"]:
            for w in b.get("words") if isinstance(b.get("words"), list) else []:
                s[norm(w["w"])] = 1
            for ln in (b.get("script") or "").split("\n"):
                if ln.strip():
                    s[norm(ln.split(":", 1)[1])] = 1
(K / "audio").mkdir(exist_ok=True)
for n, texts in packs.items():
    if len(sys.argv) > 2 and int(sys.argv[2]) != n:
        continue
    sr, pcm, clips = voice.config.sample_rate, bytearray(), {}
    pad = b"\0\0" * int(sr * GAP)
    pcm += pad
    for t in texts:
        raw = b"".join(c.audio_int16_bytes for c in voice.synthesize(t if t[-1] in ".؟!" else t + ".", cfg))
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
