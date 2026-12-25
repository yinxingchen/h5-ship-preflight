"""FFprobe stream probing and FFmpeg EBU R128 loudness helpers."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

EBUR128_SUMMARY_I_RE = re.compile(r"Integrated loudness:\s*[\r\n]+\s*I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", re.MULTILINE)
EBUR128_TP_RE = re.compile(r"True peak:\s*[\r\n]+\s*Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", re.MULTILINE)


def parse_ratio_pair(raw: str | None, default: tuple[int, int] = (1, 1)) -> tuple[int, int]:
    if not raw or raw in ("0:1", "N/A", "unknown"):
        return default
    sep = ":" if ":" in raw else ("/" if "/" in raw else "")
    if not sep:
        return default
    left, right = raw.split(sep, 1)
    try:
        n, d = int(left), int(right)
        return (n, d) if (n > 0 and d > 0) else default
    except ValueError:
        return default


def parse_fps(raw: str | None) -> float:
    if not raw or raw in ("0/0", "N/A"):
        return 0.0
    if "/" in raw:
        num_s, den_s = raw.split("/", 1)
        try:
            num, den = float(num_s), float(den_s)
            return round(num / den, 3) if den > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(raw), 3)
    except ValueError:
        return 0.0


def probe_with_ffprobe(path: Path) -> dict[str, Any] | None:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return None
    proc = subprocess.run(
        [ffprobe_bin, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None

    streams = payload.get("streams", [])
    fmt = payload.get("format", {})
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not vstream:
        return None

    sar_n, sar_d = parse_ratio_pair(vstream.get("sample_aspect_ratio"), (1, 1))
    dur_raw = vstream.get("duration") or fmt.get("duration") or "0"
    try:
        duration_sec = round(float(dur_raw), 3)
    except ValueError:
        duration_sec = 0.0

    sr = astream.get("sample_rate", "") if astream else ""
    return {
        "probe_backend": "ffprobe",
        "width": int(vstream.get("width", 0)),
        "height": int(vstream.get("height", 0)),
        "sar_num": sar_n,
        "sar_den": sar_d,
        "fps": parse_fps(vstream.get("r_frame_rate")),
        "avg_fps": parse_fps(vstream.get("avg_frame_rate")),
        "duration_sec": duration_sec,
        "video_codec": (vstream.get("codec_name") or "").lower(),
        "pix_fmt": (vstream.get("pix_fmt") or "unknown").lower(),
        "has_audio": astream is not None,
        "audio_codec": (astream.get("codec_name") or "").lower() if astream else "",
        "audio_sample_rate": int(sr) if str(sr).isdigit() else None,
    }


def measure_loudness_ebur128(path: Path) -> dict[str, float] | None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None
    proc = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-nostats", "-t", "90", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    log = (proc.stderr or "") + "\n" + (proc.stdout or "")
    m_i = EBUR128_SUMMARY_I_RE.findall(log)
    if not m_i:
        return None
    result: dict[str, float] = {"integrated_lufs": round(float(m_i[-1]), 2)}
    m_tp = EBUR128_TP_RE.findall(log)
    if m_tp:
        result["true_peak_dbtp"] = round(float(m_tp[-1]), 2)
    return result
