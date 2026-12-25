"""Zero-dependency ISO-BMFF (.mp4 / .mov) fallback parser when ffprobe is absent."""

from __future__ import annotations

from pathlib import Path
import struct
from typing import Any

CONTAINER_BOXES = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"udta"}


def _iter_boxes(buf: bytes, start: int = 0, end: int | None = None):
    limit = len(buf) if end is None else min(end, len(buf))
    pos = start
    while pos + 8 <= limit:
        size32 = struct.unpack(">I", buf[pos : pos + 4])[0]
        box_type = buf[pos + 4 : pos + 8]
        header = 8
        if size32 == 1:
            if pos + 16 > limit:
                break
            size = struct.unpack(">Q", buf[pos + 8 : pos + 16])[0]
            header = 16
        elif size32 == 0:
            size = limit - pos
        else:
            size = size32
        if size < header or pos + size > limit:
            break
        yield box_type, pos + header, pos + size
        pos += size


def probe_mp4_fallback(path: Path) -> dict[str, Any] | None:
    """Parse basic video/audio stream metadata from an MP4/MOV file using pure stdlib."""
    try:
        file_size = path.stat().st_size
        with path.open("rb") as fh:
            head = fh.read(min(file_size, 16 * 1024 * 1024))
    except OSError:
        return None

    if len(head) < 16:
        return None

    info: dict[str, Any] = {
        "probe_backend": "stdlib_mp4",
        "width": 0,
        "height": 0,
        "sar_num": 1,
        "sar_den": 1,
        "fps": 0.0,
        "avg_fps": 0.0,
        "duration_sec": 0.0,
        "video_codec": "",
        "pix_fmt": "unknown",
        "has_audio": False,
        "audio_codec": "",
    }

    def walk(buf: bytes, s: int, e: int, track_ctx: dict[str, Any] | None = None) -> None:
        for btype, payload_start, box_end in _iter_boxes(buf, s, e):
            if btype == b"trak":
                tctx: dict[str, Any] = {
                    "handler": "", "width": 0, "height": 0,
                    "timescale": 0, "duration": 0,
                    "sample_count": 0, "sample_delta_total": 0,
                    "sar_num": 1, "sar_den": 1, "codec": "",
                }
                walk(buf, payload_start, box_end, tctx)
                if tctx["handler"] == "vide" and tctx["width"] > 0 and info["width"] == 0:
                    info["width"] = tctx["width"]
                    info["height"] = tctx["height"]
                    info["sar_num"] = tctx["sar_num"]
                    info["sar_den"] = tctx["sar_den"]
                    info["video_codec"] = tctx["codec"]
                    if tctx["timescale"] > 0 and tctx["sample_delta_total"] > 0 and tctx["sample_count"] > 0:
                        fps = (tctx["sample_count"] * tctx["timescale"]) / tctx["sample_delta_total"]
                        info["fps"] = round(fps, 3)
                        info["avg_fps"] = round(fps, 3)
                    if tctx["timescale"] > 0 and tctx["duration"] > 0 and info["duration_sec"] == 0.0:
                        info["duration_sec"] = round(tctx["duration"] / tctx["timescale"], 3)
                elif tctx["handler"] == "soun":
                    info["has_audio"] = True
                    info["audio_codec"] = tctx["codec"]
            elif btype in CONTAINER_BOXES:
                walk(buf, payload_start, box_end, track_ctx)
            elif btype == b"mvhd":
                data = buf[payload_start:box_end]
                if len(data) >= 20:
                    ts, dur = struct.unpack(">IQ", data[20:32]) if (data[0] == 1 and len(data) >= 32) else struct.unpack(">II", data[12:20])
                    if ts > 0:
                        info["duration_sec"] = round(dur / ts, 3)
            elif btype == b"hdlr" and track_ctx is not None:
                data = buf[payload_start:box_end]
                if len(data) >= 12:
                    track_ctx["handler"] = data[8:12].decode("latin1", errors="ignore")
            elif btype == b"mdhd" and track_ctx is not None:
                data = buf[payload_start:box_end]
                if len(data) >= 20:
                    track_ctx["timescale"], track_ctx["duration"] = (
                        struct.unpack(">IQ", data[20:32]) if (data[0] == 1 and len(data) >= 32) else struct.unpack(">II", data[12:20])
                    )
            elif btype == b"tkhd" and track_ctx is not None:
                data = buf[payload_start:box_end]
                min_len = 96 if (data and data[0] == 1) else 84
                if len(data) >= min_len:
                    w_fixed, h_fixed = struct.unpack(">II", data[min_len - 8 : min_len])
                    w, h = w_fixed >> 16, h_fixed >> 16
                    if w > 0 and h > 0:
                        track_ctx["width"], track_ctx["height"] = w, h
            elif btype == b"stts" and track_ctx is not None:
                data = buf[payload_start:box_end]
                if len(data) >= 8:
                    entry_count = struct.unpack(">I", data[4:8])[0]
                    offset, total_samples, total_delta = 8, 0, 0
                    for _ in range(min(entry_count, 10000)):
                        if offset + 8 > len(data):
                            break
                        sc, sd = struct.unpack(">II", data[offset : offset + 8])
                        total_samples += sc
                        total_delta += sc * sd
                        offset += 8
                    track_ctx["sample_count"] = total_samples
                    track_ctx["sample_delta_total"] = total_delta
            elif btype == b"stsd" and track_ctx is not None:
                data = buf[payload_start:box_end]
                if len(data) >= 16:
                    entry_size = struct.unpack(">I", data[8:12])[0]
                    fourcc = data[12:16].decode("latin1", errors="ignore").strip()
                    cmap = {"avc1": "h264", "avc3": "h264", "hvc1": "hevc", "hev1": "hevc", "vp09": "vp9", "av01": "av1", "mp4a": "aac"}
                    track_ctx["codec"] = cmap.get(fourcc, fourcc.lower())
                    entry_end = min(len(data), 8 + entry_size)
                    if track_ctx["handler"] == "vide" and entry_end >= 94:
                        w, h = struct.unpack(">HH", data[40:44])
                        if w > 0 and h > 0:
                            track_ctx["width"], track_ctx["height"] = w, h
                        for ctype, cs, ce in _iter_boxes(data, 94, entry_end):
                            if ctype == b"pasp" and ce - cs >= 8:
                                hs, vs = struct.unpack(">II", data[cs : cs + 8])
                                if hs > 0 and vs > 0:
                                    track_ctx["sar_num"], track_ctx["sar_den"] = hs, vs

    walk(head, 0, len(head), None)
    if info["width"] == 0 and file_size > len(head):
        try:
            with path.open("rb") as fh:
                tail_len = min(file_size, 16 * 1024 * 1024)
                fh.seek(file_size - tail_len)
                tail = fh.read(tail_len)
            walk(tail, 0, len(tail), None)
        except OSError:
            pass
    return info if info["width"] > 0 else None
