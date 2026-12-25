from __future__ import annotations

from pathlib import Path
import struct

from h5_ship_preflight.media_checker import check_media, parse_ui_box_spec
from h5_ship_preflight.mp4_probe import probe_mp4_fallback


def _box(btype: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", 8 + len(payload)) + btype + payload


def build_synthetic_mp4(
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
    sar: tuple[int, int] = (1, 1),
    with_audio: bool = True,
) -> bytes:
    ftyp = _box(b"ftyp", b"isom\x00\x00\x02\x00isomiso2avc1mp41")
    mvhd = _box(b"mvhd", b"\x00\x00\x00\x00" + struct.pack(">IIII", 0, 0, 1000, 2000) + b"\x00" * 80)

    tkhd = _box(
        b"tkhd",
        b"\x00\x00\x00\x03" + b"\x00" * 72 + struct.pack(">II", width << 16, height << 16),
    )
    mdhd = _box(b"mdhd", b"\x00\x00\x00\x00" + struct.pack(">IIII", 0, 0, fps * 100, fps * 200) + b"\x00\x00\x00\x00")
    hdlr_v = _box(b"hdlr", b"\x00\x00\x00\x00\x00\x00\x00\x00vide" + b"\x00" * 12)
    pasp = _box(b"pasp", struct.pack(">II", sar[0], sar[1]))
    avc1_payload = (
        b"\x00" * 24
        + struct.pack(">HH", width, height)
        + b"\x00" * 50
        + pasp
    )
    avc1 = _box(b"avc1", avc1_payload)
    stsd_v = _box(b"stsd", b"\x00\x00\x00\x00\x00\x00\x00\x01" + avc1)
    stts_v = _box(b"stts", b"\x00\x00\x00\x00\x00\x00\x00\x01" + struct.pack(">II", fps * 2, 100))
    stbl_v = _box(b"stbl", stsd_v + stts_v)
    minf_v = _box(b"minf", stbl_v)
    mdia_v = _box(b"mdia", mdhd + hdlr_v + minf_v)
    trak_v = _box(b"trak", tkhd + mdia_v)

    tracks = trak_v
    if with_audio:
        hdlr_a = _box(b"hdlr", b"\x00\x00\x00\x00\x00\x00\x00\x00soun" + b"\x00" * 12)
        mp4a = _box(b"mp4a", b"\x00" * 28)
        stsd_a = _box(b"stsd", b"\x00\x00\x00\x00\x00\x00\x00\x01" + mp4a)
        trak_a = _box(b"trak", _box(b"mdia", hdlr_a + _box(b"minf", _box(b"stbl", stsd_a))))
        tracks += trak_a

    moov = _box(b"moov", mvhd + tracks)
    return ftyp + moov


def test_stdlib_mp4_fallback_parser(tmp_path: Path) -> None:
    clip = tmp_path / "synthetic_9x16.mp4"
    clip.write_bytes(build_synthetic_mp4(1080, 1920, fps=60, sar=(1, 1), with_audio=True))
    meta = probe_mp4_fallback(clip)
    assert meta is not None
    assert meta["width"] == 1080
    assert meta["height"] == 1920
    assert meta["fps"] == 60.0
    assert meta["sar_num"] == 1 and meta["sar_den"] == 1
    assert meta["video_codec"] == "h264"
    assert meta["has_audio"] is True
    assert meta["audio_codec"] == "aac"


def test_media_presets_9x16_20x9_16x9_pass(tmp_path: Path) -> None:
    svg_path = tmp_path / "guide_9x16.svg"
    rep_916 = check_media(
        tmp_path / "virtual_9x16.mp4",
        aspect="9:16",
        min_fps=60,
        ui_boxes=[parse_ui_box_spec("subtitle:120,1200,700,120")],
        export_safe_guide=svg_path,
        probe_override={
            "probe_backend": "test",
            "width": 1080,
            "height": 1920,
            "sar_num": 1,
            "sar_den": 1,
            "fps": 60.0,
            "avg_fps": 60.0,
            "duration_sec": 18.0,
            "video_codec": "h264",
            "pix_fmt": "yuv420p",
            "has_audio": True,
            "audio_codec": "aac",
            "integrated_lufs": -15.6,
            "true_peak_dbtp": -1.4,
        },
    )
    assert rep_916.error_count == 0
    assert rep_916.warning_count == 0
    assert svg_path.is_file()
    assert "SAFE ZONE 9:16" in svg_path.read_text(encoding="utf-8")

    rep_209 = check_media(
        tmp_path / "virtual_20x9.mp4",
        aspect="20:9",
        probe_override={
            "width": 2400,
            "height": 1080,
            "sar_num": 1,
            "sar_den": 1,
            "fps": 60.0,
            "avg_fps": 60.0,
            "video_codec": "h264",
            "pix_fmt": "yuv420p",
            "has_audio": True,
            "integrated_lufs": -16.2,
            "true_peak_dbtp": -1.8,
        },
    )
    assert rep_209.error_count == 0

    rep_169 = check_media(
        tmp_path / "virtual_16x9.mp4",
        aspect="16:9",
        probe_override={
            "width": 1920,
            "height": 1080,
            "sar_num": 1,
            "sar_den": 1,
            "fps": 30.0,
            "avg_fps": 30.0,
            "video_codec": "h264",
            "pix_fmt": "yuv420p",
            "has_audio": True,
            "integrated_lufs": -14.5,
            "true_peak_dbtp": -1.2,
        },
    )
    assert rep_169.error_count == 0


def test_media_catches_non_square_sar_low_fps_loudness_and_safe_zone_occlusion(tmp_path: Path) -> None:
    rep = check_media(
        tmp_path / "bad_promo.mp4",
        aspect="9:16",
        min_fps=60,
        ui_boxes=[
            parse_ui_box_spec("bottom_caption:60,1100,560,120"),
            parse_ui_box_spec("outside_box:80,1750,900,140"),
        ],
        probe_override={
            "width": 720,
            "height": 1280,
            "sar_num": 81,
            "sar_den": 256,
            "fps": 24.0,
            "avg_fps": 19.5,
            "video_codec": "hevc",
            "pix_fmt": "yuv444p",
            "has_audio": True,
            "integrated_lufs": -6.5,
            "true_peak_dbtp": 0.3,
        },
    )
    rules = {f.rule_id for f in rep.findings}
    assert "MEDIA_SAR_NOT_SQUARE" in rules
    assert "MEDIA_FPS_TOO_LOW" in rules
    assert "MEDIA_VARIABLE_FRAMERATE" in rules
    assert "MEDIA_CODEC_COMPATIBILITY" in rules
    assert "MEDIA_PIX_FMT_INCOMPATIBLE" in rules
    assert "MEDIA_LOUDNESS_TOO_LOUD" in rules
    assert "MEDIA_TRUE_PEAK_CLIPPING" in rules
    assert "SAFE_ZONE_OCCLUSION" in rules
    assert "SAFE_ZONE_OUT_OF_FRAME" in rules
    assert rep.exit_code() == 1


def test_media_odd_dimensions_aspect_mismatch_quiet_audio_and_portrait_20x9(tmp_path: Path) -> None:
    rep_odd = check_media(
        tmp_path / "odd.mp4",
        aspect="16:9",
        probe_override={
            "width": 1081,
            "height": 1920,
            "sar_num": 1,
            "sar_den": 1,
            "fps": 30.0,
            "avg_fps": 30.0,
            "video_codec": "h264",
            "pix_fmt": "yuv420p",
            "has_audio": False,
        },
    )
    rules = {f.rule_id for f in rep_odd.findings}
    assert "MEDIA_ASPECT_MISMATCH" in rules
    assert "MEDIA_ODD_DIMENSIONS" in rules
    assert "MEDIA_AUDIO_MISSING" in rules

    rep_p209 = check_media(
        tmp_path / "p209.mp4",
        aspect="20:9",
        probe_override={
            "width": 1080,
            "height": 2400,
            "sar_num": 1,
            "sar_den": 1,
            "fps": 60.0,
            "avg_fps": 60.0,
            "video_codec": "h264",
            "pix_fmt": "yuv420p",
            "has_audio": True,
            "integrated_lufs": -38.0,
        },
    )
    assert rep_p209.targets == ["20:9-portrait"]
    assert any(f.rule_id == "MEDIA_LOUDNESS_TOO_QUIET" for f in rep_p209.findings)


def test_real_ffmpeg_or_stdlib_mp4_roundtrip(tmp_path: Path) -> None:
    import shutil
    import subprocess

    ffmpeg = shutil.which("ffmpeg")
    clip = tmp_path / "roundtrip_16x9.mp4"
    if ffmpeg:
        subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=1.2",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.2",
                "-vf", "setsar=1:1",
                "-af", "volume=-12dB",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
                "-c:a", "aac", "-b:a", "128k",
                str(clip),
            ],
            check=True,
        )
        rep = check_media(clip, aspect="16:9")
        assert rep.error_count == 0
        assert rep.metrics["probe_backend"] == "ffprobe"
        assert rep.metrics["loudness"] is not None
    else:
        clip.write_bytes(build_synthetic_mp4(1280, 720, fps=30, sar=(1, 1), with_audio=False))
        rep = check_media(clip, aspect="16:9", require_audio=False)
        assert rep.error_count == 0
        assert rep.metrics["probe_backend"] == "stdlib_mp4"
