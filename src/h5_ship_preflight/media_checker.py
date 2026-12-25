"""Promo video validator for 9:16, 20:9, and 16:9 aspect ratios, SAR 1:1, FPS, loudness, and safe zones."""

from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

from .ffmpeg_probe import measure_loudness_ebur128, probe_with_ffprobe
from .models import CheckReport, Severity
from .mp4_probe import probe_mp4_fallback
from .safe_zones import detect_media_preset, evaluate_ui_box, render_safe_guide_svg


def parse_ui_box_spec(raw: str) -> tuple[str, tuple[int, int, int, int]]:
    """Parse 'label:x,y,w,h' or 'x,y,w,h' into (label, (x, y, w, h))."""
    if ":" in raw:
        label, coords_s = raw.split(":", 1)
        label = label.strip() or "ui_box"
    else:
        label, coords_s = "ui_box", raw
    parts = [p.strip() for p in coords_s.split(",")]
    if len(parts) != 4:
        raise ValueError(f"Invalid --ui-box '{raw}'. Expected 'label:x,y,width,height'.")
    x, y, w, h = (int(v) for v in parts)
    if w <= 0 or h <= 0:
        raise ValueError(f"Invalid --ui-box '{raw}': width and height must be positive.")
    return label, (x, y, w, h)


def check_media(
    target_path: str | Path,
    *,
    aspect: str = "auto",
    min_fps: float | None = None,
    lufs_min: float = -24.0,
    lufs_max: float = -10.0,
    max_true_peak_dbtp: float = -1.0,
    require_audio: bool = True,
    ui_boxes: list[tuple[str, tuple[int, int, int, int]]] | None = None,
    export_safe_guide: str | Path | None = None,
    probe_override: dict[str, Any] | None = None,
) -> CheckReport:
    path = Path(target_path)
    if probe_override is None and not path.is_file():
        raise ValueError(f"Media file '{path}' does not exist.")

    meta = dict(probe_override) if probe_override is not None else (probe_with_ffprobe(path) or probe_mp4_fallback(path))
    if not meta or meta.get("width", 0) <= 0 or meta.get("height", 0) <= 0:
        raise ValueError(f"Unable to decode video stream metadata from '{path}'.")

    w, h = int(meta["width"]), int(meta["height"])
    preset = detect_media_preset(w, h, requested_aspect=aspect)
    report = CheckReport(command="check-media", input_path=str(path), targets=[preset.key])

    safe_box = preset.compute_safe_box(w, h)
    sar_n, sar_d = int(meta.get("sar_num", 1)), int(meta.get("sar_den", 1))
    sar_ratio = sar_n / max(1, sar_d)
    actual_aspect = w / h

    loudness: dict[str, float] | None = None
    if probe_override is not None and "integrated_lufs" in probe_override:
        loudness = {"integrated_lufs": float(probe_override["integrated_lufs"])}
        if "true_peak_dbtp" in probe_override:
            loudness["true_peak_dbtp"] = float(probe_override["true_peak_dbtp"])
    elif probe_override is None and meta.get("has_audio"):
        loudness = measure_loudness_ebur128(path)

    if abs(actual_aspect - preset.aspect_ratio) > 0.025:
        report.add(
            "MEDIA_ASPECT_MISMATCH",
            Severity.ERROR,
            f"Dimensions {w}x{h} (ratio {actual_aspect:.4f}) do not match {preset.aspect_label} ({preset.aspect_ratio:.4f}).",
            target=path.name,
            platform=preset.key,
            remediation=f"Export at {preset.recommended_resolution} with SAR 1:1.",
        )
    if w < preset.min_width or h < preset.min_height:
        report.add(
            "MEDIA_RESOLUTION_TOO_LOW",
            Severity.ERROR,
            f"Resolution {w}x{h} is below {preset.aspect_label} minimum ({preset.min_width}x{preset.min_height}).",
            target=path.name,
            platform=preset.key,
        )
    if (w % 2 != 0) or (h % 2 != 0):
        report.add("MEDIA_ODD_DIMENSIONS", Severity.ERROR, f"Odd dimensions {w}x{h} break hardware H.264 yuv420p decoders.", target=path.name, platform=preset.key)
    if abs(sar_ratio - 1.0) > 0.01:
        report.add(
            "MEDIA_SAR_NOT_SQUARE",
            Severity.ERROR,
            f"SAR is {sar_n}:{sar_d} instead of 1:1 (distorted display width {int(round(w * sar_ratio))}px).",
            target=path.name,
            platform=preset.key,
            remediation="Re-encode with `-vf setsar=1:1`.",
        )

    fps = float(meta.get("fps", 0.0))
    avg_fps = float(meta.get("avg_fps", fps))
    fps_floor = float(min_fps) if min_fps is not None else preset.min_fps
    if fps <= 0:
        report.add("MEDIA_FPS_UNKNOWN", Severity.WARNING, "Could not determine video frame rate.", target=path.name, platform=preset.key)
    elif fps + 0.15 < fps_floor:
        report.add(
            "MEDIA_FPS_TOO_LOW",
            Severity.ERROR,
            f"Frame rate {fps:.2f} fps is below required {fps_floor:.1f} fps.",
            target=path.name,
            platform=preset.key,
        )
    if fps > 0 and avg_fps > 0 and abs(fps - avg_fps) > 1.5:
        report.add(
            "MEDIA_VARIABLE_FRAMERATE",
            Severity.WARNING,
            f"Variable frame rate detected ({fps:.2f} nominal vs {avg_fps:.2f} avg fps).",
            target=path.name,
            platform=preset.key,
        )

    vcodec = meta.get("video_codec", "")
    pix_fmt = meta.get("pix_fmt", "unknown")
    if vcodec and vcodec not in ("h264", "avc1"):
        report.add("MEDIA_CODEC_COMPATIBILITY", Severity.WARNING, f"Codec '{vcodec}' has lower compatibility than H.264.", target=path.name, platform=preset.key)
    if pix_fmt not in ("unknown", "yuv420p", "yuvj420p"):
        report.add("MEDIA_PIX_FMT_INCOMPATIBLE", Severity.ERROR, f"Pixel format '{pix_fmt}' must be 'yuv420p'.", target=path.name, platform=preset.key)

    has_audio = bool(meta.get("has_audio"))
    if require_audio and not has_audio:
        report.add("MEDIA_AUDIO_MISSING", Severity.ERROR, "Video has no audio stream (pass --allow-silent for silent hover clips).", target=path.name, platform=preset.key)
    elif has_audio and loudness:
        lufs = loudness["integrated_lufs"]
        if lufs < lufs_min:
            report.add(
                "MEDIA_LOUDNESS_TOO_QUIET",
                Severity.ERROR if lufs < -35.0 else Severity.WARNING,
                f"Integrated loudness {lufs:.1f} LUFS is below [{lufs_min:.1f}, {lufs_max:.1f}] LUFS.",
                target=path.name,
                platform=preset.key,
            )
        elif lufs > lufs_max:
            report.add("MEDIA_LOUDNESS_TOO_LOUD", Severity.WARNING, f"Integrated loudness {lufs:.1f} LUFS exceeds {lufs_max:.1f} LUFS.", target=path.name, platform=preset.key)
        tp = loudness.get("true_peak_dbtp")
        if tp is not None and tp > max_true_peak_dbtp:
            report.add("MEDIA_TRUE_PEAK_CLIPPING", Severity.WARNING, f"True peak {tp:.2f} dBTP exceeds {max_true_peak_dbtp:.2f} dBTP.", target=path.name, platform=preset.key)
    elif has_audio and probe_override is None and shutil.which("ffmpeg") is None:
        report.add("MEDIA_LOUDNESS_SKIPPED_NO_FFMPEG", Severity.INFO, "FFmpeg not installed; LUFS check skipped.", target=path.name, platform=preset.key)

    ui_results: list[dict[str, Any]] = []
    for label, rect in ui_boxes or []:
        res = evaluate_ui_box(label, rect, safe_box, w, h)
        ui_results.append(res)
        if res["out_of_frame"]:
            report.add("SAFE_ZONE_OUT_OF_FRAME", Severity.ERROR, f"UI box '{label}' {rect} extends outside {w}x{h}.", target=label, platform=preset.key, details=res)
        elif not res["inside_safe_zone"]:
            pct = res["occluded_ratio"] * 100.0
            edges = ", ".join(res["breached_edges"])
            report.add(
                "SAFE_ZONE_OCCLUSION",
                Severity.ERROR if pct >= 15.0 else Severity.WARNING,
                f"UI box '{label}' breaches {preset.aspect_label} unsafe chrome ({edges}; {pct:.1f}% occluded).",
                target=label,
                platform=preset.key,
                details=res,
            )

    guide_out: str | None = None
    if export_safe_guide is not None:
        gp = Path(export_safe_guide)
        gp.parent.mkdir(parents=True, exist_ok=True)
        gp.write_text(render_safe_guide_svg(w, h, preset, ui_results), encoding="utf-8", newline="\n")
        guide_out = str(gp)

    report.metrics = {
        "probe_backend": meta.get("probe_backend", "unknown"),
        "preset": preset.key,
        "aspect_label": preset.aspect_label,
        "width": w,
        "height": h,
        "sar": f"{sar_n}:{sar_d}",
        "fps": fps,
        "avg_fps": avg_fps,
        "duration_sec": meta.get("duration_sec", 0.0),
        "video_codec": vcodec,
        "pix_fmt": pix_fmt,
        "has_audio": has_audio,
        "audio_codec": meta.get("audio_codec", ""),
        "loudness": loudness,
        "safe_zone": safe_box,
        "ui_boxes_checked": ui_results,
        "exported_safe_guide": guide_out,
    }
    return report
