from __future__ import annotations

from pathlib import Path
import struct
import zipfile
import zlib

import pytest

from h5_ship_preflight.build_checker import check_build


def _make_png(width: int, height: int) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress((b"\x00" + b"\x20\x80\xff" * width) * min(height, 4), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def test_clean_example_passes_web_portals() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    report = check_build(
        repo_root / "examples" / "clean-h5-game",
        platforms="crazygames,poki,playgama,itchio,taptap-h5",
    )
    assert report.error_count == 0
    assert report.warning_count == 0
    assert report.exit_code(strict=True) == 0


def test_clean_wechat_minigame_passes() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    report = check_build(repo_root / "examples" / "wechat-minigame-clean", platforms="wechat-minigame")
    assert report.error_count == 0
    assert report.exit_code(strict=True) == 0


def test_flawed_example_catches_all_expected_issues() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    report = check_build(repo_root / "examples" / "flawed-h5-game", platforms="crazygames,taptap-h5")
    rules = {f.rule_id for f in report.findings}
    assert "SENSITIVE_FILE" in rules
    assert "SENSITIVE_EXTENSION" in rules
    assert "PATH_ROOT_ABSOLUTE" in rules
    assert "EXTERNAL_INSECURE_HTTP" in rules
    assert "FORBIDDEN_PLATFORM_API" in rules
    assert "HTML_MISSING_VIEWPORT" in rules
    assert report.exit_code() == 1


def test_portal_sdk_allowlist_and_disallowed_third_party(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(
        '<!doctype html><meta name="viewport" content="width=device-width">'
        '<script src="https://sdk.crazygames.com/crazygames-sdk-v3.js"></script>'
        '<script src="./main.js"></script>',
        encoding="utf-8",
    )
    (tmp_path / "main.js").write_text("console.log('ok');", encoding="utf-8")

    cg_report = check_build(tmp_path, platforms="crazygames")
    assert cg_report.error_count == 0

    poki_report = check_build(tmp_path, platforms="poki")
    assert any(f.rule_id == "EXTERNAL_DEPENDENCY_DISALLOWED" for f in poki_report.findings)

    poki_custom = check_build(tmp_path, platforms="poki", extra_allowed_domains=["sdk.crazygames.com"])
    assert poki_custom.error_count == 0


def test_relative_path_traps_and_case_mismatch(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "Hero.png").write_bytes(_make_png(32, 32))
    (tmp_path / "index.html").write_text(
        '<!doctype html><meta name="viewport" content="width=device-width">'
        '<img src="./assets/hero.png">'
        '<img src="file:///C:/secret/a.png">'
        '<img src="../outside.png">'
        '<script src=".\\game.js"></script>',
        encoding="utf-8",
    )
    (tmp_path / "game.js").write_text("console.log(1);", encoding="utf-8")

    report = check_build(tmp_path, platforms="itchio")
    rules = {f.rule_id for f in report.findings}
    assert "PATH_CASE_MISMATCH" in rules
    assert "PATH_LOCAL_FILESYSTEM" in rules
    assert "PATH_ESCAPES_BUNDLE_ROOT" in rules
    assert "PATH_WINDOWS_BACKSLASH" in rules


def test_secret_detection_and_uncompressed_wav_and_texture_dimension(tmp_path: Path) -> None:
    fake_aws = "AK" + "IA" + "0123456789ABCDEF"
    fake_gh = "gh" + "p_" + ("a1B2c3" * 6)
    (tmp_path / "index.html").write_text(
        '<!doctype html><meta name="viewport" content="width=device-width"><script src="./app.js"></script>',
        encoding="utf-8",
    )
    (tmp_path / "app.js").write_text(f"const k1='{fake_aws}'; const k2='{fake_gh}';", encoding="utf-8")
    (tmp_path / "big.wav").write_bytes(b"RIFF" + b"\x00" * (300 * 1024))
    # Header claims 4097x64 (>4096px WebGL limit)
    (tmp_path / "huge.png").write_bytes(_make_png(4097, 64))

    report = check_build(tmp_path, platforms="playgama")
    rules = {f.rule_id for f in report.findings}
    assert "SECRET_OR_PRIVATE_PATH_LEAK" in rules
    assert "ASSET_UNCOMPRESSED_FORMAT" in rules
    assert "IMAGE_DIMENSION_TOO_LARGE" in rules


def test_zip_wrapper_unwrap_backslash_and_zip_slip(tmp_path: Path) -> None:
    # 1. Clean single-top-dir ZIP passes
    clean_zip = tmp_path / "clean.zip"
    with zipfile.ZipFile(clean_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("my-game/index.html", '<!doctype html><meta name="viewport" content="width=device-width"><script src="./g.js"></script>')
        zf.writestr("my-game/g.js", "console.log('ready');")
    rep_ok = check_build(clean_zip, platforms="taptap-h5")
    assert rep_ok.error_count == 0
    assert rep_ok.metrics["unwrapped_top_dir"] == "my-game"

    # 2. Windows backslash in ZIP entry fails
    bs_zip = tmp_path / "backslash.zip"
    with zipfile.ZipFile(bs_zip, "w") as zf:
        zf.writestr("index.html", '<!doctype html><meta name="viewport" content="width=device-width">')
        zi = zipfile.ZipInfo("assets/sprite.png")
        zi.filename = "assets\\sprite.png"
        zf.writestr(zi, _make_png(16, 16))
    rep_bs = check_build(bs_zip, platforms="taptap-h5")
    assert any(f.rule_id == "ZIP_WINDOWS_BACKSLASH" for f in rep_bs.findings)

    # 3. Zip-Slip traversal raises ValueError
    slip_zip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip_zip, "w") as zf:
        zf.writestr("../../evil.js", "alert(1)")
    with pytest.raises(ValueError, match="Unsafe ZIP entry"):
        check_build(slip_zip, platforms="crazygames")


def test_size_and_single_file_overrides(tmp_path: Path) -> None:
    zpath = tmp_path / "oversized.zip"
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("index.html", '<!doctype html><meta name="viewport" content="width=device-width">')
        zf.writestr("blob.bin", b"x" * (5 * 1024 * 1024))
    rep = check_build(zpath, platforms="wechat-minigame", max_zip_mb_override=1.0)
    rules = {f.rule_id for f in rep.findings}
    assert "PACKAGE_ZIP_TOO_LARGE" in rules
    assert "SINGLE_FILE_TOO_LARGE" in rules
    assert "ENTRY_FILE_MISSING" in rules


def test_platform_aliases_and_unknown_platform(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text('<!doctype html><meta name="viewport" content="width=device-width">', encoding="utf-8")
    rep = check_build(tmp_path, platforms="cg,itch.io,taptap")
    assert rep.targets == ["crazygames", "itchio", "taptap-h5"]
    with pytest.raises(ValueError, match="Unknown platform"):
        check_build(tmp_path, platforms="nonexistent-portal")


def test_wechat_game_json_validation_and_2048_texture_cap(tmp_path: Path) -> None:
    (tmp_path / "game.js").write_text("console.log('boot');", encoding="utf-8")
    (tmp_path / "game.json").write_text("{broken json", encoding="utf-8")
    rep_bad = check_build(tmp_path, platforms="wx")
    assert any(f.rule_id == "WX_GAME_JSON_INVALID" for f in rep_bad.findings)

    (tmp_path / "game.json").write_text('{"subpackages": []}', encoding="utf-8")
    (tmp_path / "atlas.png").write_bytes(_make_png(2049, 64))
    rep_warn = check_build(tmp_path, platforms="wechat-minigame")
    rules = {f.rule_id for f in rep_warn.findings}
    assert "WX_GAME_JSON_ORIENTATION" in rules
    assert "IMAGE_DIMENSION_TOO_LARGE" in rules


def test_css_traps_git_dir_and_case_collision_zip(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[core]", encoding="utf-8")
    (tmp_path / "index.html").write_text(
        '<!doctype html><meta name="viewport" content="width=device-width"><link rel="stylesheet" href="./ui.css">',
        encoding="utf-8",
    )
    (tmp_path / "ui.css").write_text("body { background: url('/bg/sky.png'); }", encoding="utf-8")
    rep = check_build(tmp_path, platforms="crazygames")
    rules = {f.rule_id for f in rep.findings}
    assert "SENSITIVE_DIRECTORY" in rules
    assert "PATH_ROOT_ABSOLUTE" in rules

    czip = tmp_path / "collide.zip"
    with zipfile.ZipFile(czip, "w") as zf:
        zf.writestr("index.html", '<!doctype html><meta name="viewport" content="width=device-width">')
        zf.writestr("assets/Icon.png", _make_png(16, 16))
        zf.writestr("assets/icon.png", _make_png(16, 16))
    rep_c = check_build(czip, platforms="itchio")
    assert any(f.rule_id == "PATH_CASE_COLLISION" for f in rep_c.findings)


def test_auto_and_web_platform_resolution() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    rep_web = check_build(repo_root / "examples" / "clean-h5-game")
    assert rep_web.error_count == 0
    assert rep_web.targets == ["crazygames", "poki", "playgama", "itchio", "taptap-h5"]

    rep_wx = check_build(repo_root / "examples" / "wechat-minigame-clean")
    assert rep_wx.error_count == 0
    assert rep_wx.targets == ["wechat-minigame"]
