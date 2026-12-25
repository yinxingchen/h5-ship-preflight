# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-26

### Added
- `check-build` subcommand for static HTML5 folders and `.zip` archives across **CrazyGames**, **Poki**, **Playgama**, **itch.io**, **WeChat MiniGame**, and **TapTap H5**.
  - Total uncompressed/ZIP size, file-count, and per-file size checks.
  - Relative path trap detection (root-absolute `/assets/...`, Windows `\` separators in code and ZIP headers, `file://` URLs, bundle-root escape `../`, case-sensitivity mismatches, missing referenced assets).
  - External `<script>` and stylesheet sandboxing against portal SDK allowlists.
  - Sensitive file & credential leak scanning (`.env`, `.git/`, `*.pem`/`*.key`, `*.map`, `.DS_Store`, design source files, token patterns, and local workstation paths).
  - Zero-dependency binary image header parser (`PNG`, `JPEG`, `WebP`, `GIF`, `BMP`) for mobile WebGL texture dimension limits (`2048px` / `4096px`) and uncompressed asset warnings.
- `check-media` subcommand for `9:16`, `20:9`, and `16:9` game promo videos:
  - Resolution, aspect ratio, even-dimension, `SAR 1:1` square-pixel, constant frame rate (`FPS`), H.264 `yuv420p`, and EBU R128 (`LUFS` & True Peak `dBTP`) validation.
  - Short-video UI chrome safe-zone calculator, `--ui-box` occlusion checker, and `--export-safe-guide` SVG overlay generator.
  - Automatic pure-Python ISO-BMFF (`.mp4` / `.mov`) fallback parser when `ffprobe` is unavailable.
- `list-platforms` and `list-media-presets` inspection commands, `--format json` CI output, and deterministic exit codes (`0` / `1` / `2`).
