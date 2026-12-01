"""IELTS kursi audiosi (Piper, internetsiz): kurs/ielts7/audio/wNN.m4a + .json — w01–w04 dagi bilan bir xil tuzilish.
So'z va misol — female (en_US-lessac-medium), tinglash qatorlari — `voices` bo'yicha (male: en_US-ryan-high).
Ishlatish: python tools/ielts/audio.py <voice papkasi> 5 6 7 8"""
import json
import subprocess
import sys
import wave
from pathlib import Path

import imageio_ffmpeg
from piper import PiperVoice

sys.stdout.reconfigure(encoding="utf-8")
K = Path(__file__).parent.parent.parent / "kurs" / "ielts7"
V = Path(sys.argv[1])
GAP = 0.25
NAMES = {"female": "en_US-lessac-medium", "male": "en_US-ryan-high"}
voice = {k: PiperVoice.load(str(V / f"{n}.onnx")) for k, n in NAMES.items()}


def norm(t):
    return " ".join(str(t).split())


for w in [int(x) for x in sys.argv[2:]]:
    days = json.loads((K / f"w{w:02d}.json").read_text(encoding="utf-8"))
    lines: dict = {}
    for d in days:
        for b in d["blocks"]:
            for x in b.get("words") if isinstance(b.get("words"), list) else []:
                for t in (x["w"], x["ex"]):
                    lines[("female", norm(t))] = 1
            vv = b.get("voices") or {}
            for ln in str(b.get("script") or "").split("\n"):
                if ":" in ln and ln.split(":", 1)[0].strip().isupper():
                    s, t = ln.split(":", 1)
                    lines[(vv.get(s.strip(), "female"), norm(t))] = 1
    srs = {v.config.sample_rate for v in voice.values()}
    assert len(srs) == 1, srs
    sr = srs.pop()
    pcm, clips = bytearray(b"\0\0" * int(sr * GAP)), {}
    for v, t in lines:
        raw = b"".join(c.audio_int16_bytes for c in voice[v].synthesize(t))
        clips[f"{v}|{t}"] = [round(len(pcm) / 2 / sr, 3), round(len(raw) / 2 / sr, 3)]
        pcm += raw + b"\0\0" * int(sr * GAP)
    name = f"w{w:02d}"
    wav = K / "audio" / f"{name}.wav"
    with wave.open(str(wav), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(bytes(pcm))
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "aac", "-b:a", "32k", "-movflags", "+faststart", str(wav.with_suffix(".m4a"))], check=True)
    wav.unlink()
    (K / "audio" / f"{name}.json").write_text(json.dumps({"file": f"{name}.m4a", "sr": sr, "gap": GAP, "duration": round(len(pcm) / 2 / sr, 3),
                                                        "voices": {"female": "en-us-lessac-medium", "male": "en-us-ryan-high"},
                                                        "key": "<female|male>|<text trimmed, whitespace runs collapsed to one space>", "clips": clips}, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(name, len(clips), "klip", round(len(pcm) / 2 / sr), "s", (K / "audio" / f"{name}.m4a").stat().st_size // 1024, "KB")
