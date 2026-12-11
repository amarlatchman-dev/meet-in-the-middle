#!/usr/bin/env python3
# Copyright (c) 2026 Amar Latchman. All rights reserved. Proprietary; see LICENSE.
"""
Check delivered design files against the sizes in design/BRIEF.md and print a
Markdown report (the design-check workflow posts it on the pull request).

  python3 tools/check_design.py design/delivered/12-style-frame/cover-template.png ...
"""
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

IMAGES = [("cover-*.png", (1080, 1920)), ("carousel-*.png", (1080, 1350)), ("highlight-*.png", (1080, 1920)),
          ("profile-*.png", (1080, 1350)), ("ad-*-square.png", (1080, 1080)), ("ad-*-story.png", (1080, 1920))]
AUDIO = [("music-*.mp3", 25, 35), ("music-*.wav", 25, 35), ("sfx-*.wav", 0, 2), ("vo-*.wav", 0, 4)]
NOTES = {"TEXT.md", "README.md", "NOTES.md"}


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), {})
    return float(d["format"]["duration"]), int(a.get("sample_rate", 0) or 0)


def check(path):
    name = path.name.lower()
    if name.upper() in NOTES or path.suffix.lower() == ".md":
        return None, "notes"
    if not path.parent.parent.name == "delivered" or not path.parent.name.split("-")[0].isdigit():
        return False, "put it in `design/delivered/<issue number>-<short name>/`"
    for pat, size in IMAGES:
        if fnmatch.fnmatch(name, pat):
            try:
                with Image.open(path) as im:
                    got, fmt = im.size, im.format
            except Exception as e:
                return False, f"can't open as an image ({e})"
            if fmt != "PNG":
                return False, f"is {fmt}, needs PNG"
            if got != size:
                return False, f"is {got[0]}×{got[1]}, needs {size[0]}×{size[1]}"
            return True, f"{got[0]}×{got[1]} PNG"
    for pat, lo, hi in AUDIO:
        if fnmatch.fnmatch(name, pat):
            try:
                dur, rate = probe(path)
            except Exception as e:
                return False, f"can't read as audio ({e})"
            problems = []
            if not lo <= dur <= hi:
                problems.append(f"is {dur:.1f} s, needs {lo}–{hi} s")
            if name.startswith("music-") and rate not in (44100, 48000):
                problems.append(f"sample rate {rate} Hz, needs 44.1 or 48 kHz")
            return (False, "; ".join(problems)) if problems else (True, f"{dur:.1f} s, {f'{rate / 1000:g}' if rate else '?'} kHz")
    return False, "name doesn't match any pattern in design/BRIEF.md (e.g. cover-perth.png, music-1-lofi.mp3)"


def main():
    files = [Path(f) for f in sys.argv[1:] if Path(f).is_file()]
    rows, bad = [], 0
    for f in files:
        ok, msg = check(f)
        if ok is None:
            continue
        bad += not ok
        rows.append(f"| {'✅' if ok else '❌'} | `{f}` | {msg} |")
    print("### Design file check\n")
    if not rows:
        print("No design files in this pull request. Deliveries go in `design/delivered/<issue number>-<short name>/`.")
        return
    print("| | File | Result |\n|---|---|---|")
    print("\n".join(rows))
    print(f"\n{'All files pass.' if not bad else f'{bad} file(s) need fixing; see design/BRIEF.md for sizes and names.'} "
          "Claude will review the designs themselves next.")


if __name__ == "__main__":
    main()
