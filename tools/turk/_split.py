"""Bir faylda yozilgan bir nechta kunni («=== 3» bilan ajratilgan) dNNN.txt larga bo'ladi: python tools/turk/_split.py fayl.txt"""
import re
import sys
from pathlib import Path

H = Path(__file__).parent
for m in re.finditer(r"(?ms)^=== (\d+)\n(.*?)(?=^=== |\Z)", Path(sys.argv[1]).read_text(encoding="utf-8")):
    (H / f"d{int(m[1]):03d}.txt").write_text(m[2].strip() + "\n", encoding="utf-8", newline="\n")
