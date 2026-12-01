"""tools/ielts/dNNN.json (29-kundan) → kurs/ielts7/wNN.json. Faqat TO'LIQ va xatosiz haftalar yig'iladi; w01–w04 ga tegilmaydi.
Ishlatish: python tools/ielts/build.py"""
import json
import sys
from pathlib import Path

H = Path(__file__).parent
sys.path.insert(0, str(H))
import check as C  # noqa: E402

seen: dict = {}
for n, d in sorted(C.old_days().items()):
    C.check(d, seen, False)
for w in range(5, 60):
    fs = [H / f"d{n:03d}.json" for n in range(7 * w - 6, 7 * w + 1)]
    if not all(f.exists() for f in fs):
        continue
    ds = [json.loads(f.read_text(encoding="utf-8")) for f in fs]
    bad = [f"{d['day']}: {e}" for d in ds for e in C.check(d, seen, True)]
    if bad:
        print(f"w{w:02d} yig'ilmadi, {len(bad)} xato:", bad[0])
        continue
    (C.K / f"w{w:02d}.json").write_text(json.dumps(ds, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"w{w:02d} yig'ildi")
