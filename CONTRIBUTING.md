# Contributing to `h5-ship-preflight`

Thank you for helping make multi-portal HTML5 game releases and promo asset pipelines more reliable!

## Development Setup

`h5-ship-preflight` keeps **zero runtime third-party Python dependencies** so it can run inside minimal CI containers and game build scripts with only Python 3.10+.

```bash
git clone https://github.com/yinxingchen/h5-ship-preflight.git
cd h5-ship-preflight
python -m pip install -e ".[dev]"
pytest -v
```

Optional media dependency:
- Install `ffmpeg` (which includes `ffprobe`) on your `PATH` to enable full stream inspection and EBU R128 (`LUFS` / `dBTP`) audio loudness verification in `check-media`. When `ffprobe` is absent, `h5-ship-preflight` automatically falls back to its pure-Python ISO-BMFF (`.mp4` / `.mov`) container parser.

## Adding or Updating a Portal Preset

1. Edit `src/h5_ship_preflight/platforms.py` and link or cite the public developer documentation for bundle size limits, entry requirements, or allowed SDK domains in your pull request description.
2. Add unit test coverage in `tests/test_build_checker.py`.
3. Keep runtime code 100% Python standard library (`>=3.10`).

## Pull Request Checklist

- [ ] `pytest -v` passes on Python 3.10+
- [ ] Zero third-party runtime dependencies added to `[project].dependencies`
- [ ] Clear remediation text included on any new `Finding` rule
- [ ] CLI `--format json` output remains deterministic and backward-compatible
