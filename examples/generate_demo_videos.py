#!/usr/bin/env python3
"""Generate synthetic 9:16, 20:9, and 16:9 demo MP4 clips via FFmpeg for local testing."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

SPECS = [
    ("promo_9x16_1080x1920_60fps.mp4", 1080, 1920, 60, "1:1"),
    ("promo_20x9_2400x1080_60fps.mp4", 2400, 1080, 60, "1:1"),
    ("promo_16x9_1920x1080_60fps.mp4", 1920, 1080, 60, "1:1"),
    ("bad_sar_720x1280.mp4", 720, 1280, 30, "4:3"),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate demo promo MP4 clips using FFmpeg.")
    parser.add_argument("--out-dir", default="build/demo-media", help="Output directory for generated MP4 files.")
    args = parser.parse_args()

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("FFmpeg not found on PATH; install ffmpeg to generate demo MP4 files.", file=sys.stderr)
        return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for filename, w_px, h_px, fps, sar in SPECS:
        dest = out_dir / filename
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"testsrc2=size={w_px}x{h_px}:rate={fps}:duration=1.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5",
            "-vf", f"setsar={sar}",
            "-af", "volume=3dB",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            "-c:a", "aac", "-b:a", "128k",
            str(dest),
        ]
        subprocess.run(cmd, check=True)
        print(f"Generated: {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
