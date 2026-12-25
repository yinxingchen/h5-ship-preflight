from __future__ import annotations

import json
from pathlib import Path

import pytest

from h5_ship_preflight.cli import main
from tests.test_media_checker import build_synthetic_mp4


def test_cli_list_commands_json(capsys: pytest.CaptureFixture[str]) -> None:
    rc1 = main(["list-platforms", "--format", "json"])
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)
    keys = {p["key"] for p in out1["platforms"]}
    assert keys == {"crazygames", "poki", "playgama", "itchio", "wechat-minigame", "taptap-h5"}

    rc2 = main(["list-media-presets", "--format", "json"])
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    pkeys = {p["key"] for p in out2["media_presets"]}
    assert {"9:16", "20:9", "16:9"}.issubset(pkeys)


def test_cli_check_build_exit_codes_and_json_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    out_json = tmp_path / "report.json"

    rc_clean = main([
        "check-build",
        str(repo_root / "examples" / "clean-h5-game"),
        "--platform", "crazygames,poki,playgama,itchio,taptap-h5",
        "--format", "json",
        "--output", str(out_json),
    ])
    assert rc_clean == 0
    capsys.readouterr()
    saved = json.loads(out_json.read_text(encoding="utf-8"))
    assert saved["passed"] is True
    assert saved["exit_code"] == 0

    rc_flawed = main([
        "check-build",
        str(repo_root / "examples" / "flawed-h5-game"),
        "--platform", "taptap-h5",
        "--format", "json",
    ])
    assert rc_flawed == 1
    flawed_payload = json.loads(capsys.readouterr().out)
    assert flawed_payload["passed"] is False
    assert flawed_payload["summary"]["errors"] >= 3

    # Strict mode returns exit code 2 when only warnings exist
    warn_dir = tmp_path / "warn_game"
    warn_dir.mkdir()
    (warn_dir / "index.html").write_text("<!doctype html><title>No Viewport</title>", encoding="utf-8")
    rc_non_strict = main(["check-build", str(warn_dir), "--platform", "itchio"])
    assert rc_non_strict == 0
    capsys.readouterr()

    rc_strict = main(["check-build", str(warn_dir), "--platform", "itchio", "--strict"])
    assert rc_strict == 2
    capsys.readouterr()


def test_cli_check_media_with_synthetic_mp4_and_invalid_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mp4_path = tmp_path / "clip_9x16.mp4"
    mp4_path.write_bytes(build_synthetic_mp4(1080, 1920, fps=60, sar=(1, 1), with_audio=False))

    rc_ok = main([
        "check-media",
        str(mp4_path),
        "--aspect", "9:16",
        "--min-fps", "60",
        "--allow-silent",
        "--ui-box", "title:120,300,700,120",
        "--format", "json",
    ])
    assert rc_ok == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is True
    assert payload["metrics"]["sar"] == "1:1"

    rc_missing = main(["check-media", str(tmp_path / "does_not_exist.mp4"), "--format", "json"])
    assert rc_missing == 2
    capsys.readouterr()
