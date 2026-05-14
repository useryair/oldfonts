# -*- coding: utf-8 -*-
"""דוח כפילויות מחרוזות זהות בתאי מפת האהבה (לפי love-map-master.tsv)."""
from __future__ import annotations

import csv
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # repo root
TSV = ROOT / "source-data" / "love-map-master.tsv"

_ROW_PREFIX = re.compile(r"^שורה\s+[^│]+│\s*")


def cells_only(content: str) -> str:
    s = _ROW_PREFIX.sub("", content.strip()).strip()
    s = re.sub(r"\s*\([^)]*\)", "", s)
    s = re.sub(r"  +", " ", s)
    return s.strip()


def pipe_cells(s: str) -> list[str]:
    return [c.strip() for c in s.split("│") if c.strip()]


def norm_cell(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if not TSV.is_file():
        print("Missing", TSV, file=sys.stderr)
        return 1
    with TSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    by_block: dict[str, dict[str, list[tuple[str, int]]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        blk = (r.get("block") or "").strip()
        idx = (r.get("idx") or "").strip()
        for i, c in enumerate(pipe_cells(norm_cell(cells_only(r.get("content", ""))))):
            by_block[blk][c].append((idx, i + 1))
    for blk in ("upper", "lower"):
        d = by_block.get(blk, {})
        dupes = {k: v for k, v in d.items() if len(v) > 1}
        print(f"=== {blk}: {len(dupes)} מחרוזות שמופיעות ביותר מתא אחד ===")
        for s in sorted(dupes, key=lambda x: (-len(dupes[x]), x)):
            locs = dupes[s]
            preview = s if len(s) <= 40 else s[:37] + "…"
            print(f"  «{preview}»  ×{len(locs)}  מיקומים: {locs}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
