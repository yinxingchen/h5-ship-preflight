# h5-ship-preflight

[![Release](https://img.shields.io/github/v/release/yinxingchen/h5-ship-preflight)](https://github.com/yinxingchen/h5-ship-preflight/releases/tag/v0.1.0)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)

**Zero-dependency Python CLI & library to catch multi-portal HTML5 game packaging rejections and short-video promo media mistakes before you upload.**

Shipping one HTML5 / WebGL game across **CrazyGames**, **Poki**, **Playgama**, **itch.io**, **WeChat MiniGame**, and **TapTap H5** repeatedly fails on subtle, portal-specific traps: root-absolute `/assets/...` paths breaking under portal subpaths, Windows `\` separators inside `.zip` headers failing on Linux CDNs, unapproved third-party `<script>` tags blocked by sandbox CSP, accidentally bundled `.env` / `.map` files, oversized `>4096px` sprite atlases turning black on mobile GPUs, or promo videos rejected due to non-square `SAR` (`!= 1:1`), clipped audio, and subtitles hidden behind `9:16` feed buttons.

`h5-ship-preflight` validates both **static build bundles** (`check-build`) and **promo videos** (`check-media`) locally in milliseconds—with **zero third-party Python dependencies**, structured JSON output, and CI-ready exit codes.

---

## 中文简介 (Chinese Overview)

`h5-ship-preflight` 是一款**纯 Python 标准库（零第三方运行时重依赖）**的 H5 游戏多平台发版合规预检与短视频画幅安全区校验命令行工具，专为独立游戏开发者与 CI/CD 流水线设计：

- **`check-build`（多渠道包体静态合规预检）**：直接扫描构建目录或 `.zip` 发布包，内置 **CrazyGames**、**Poki**、**Playgama**（含 YouTube Playables 分发预算）、**itch.io**、**微信小游戏（WeChat MiniGame）** 与 **TapTap H5** 六大渠道规则——一次性拦截总包/单文件超限、ZIP 内 Windows 反斜杠 `\`、根目录绝对路径 `/assets/...`、Linux CDN 大小写不一致 404、违规外链脚本、跨端残留 API（如 `wx.navigateToMiniProgram`）、敏感文件与密钥泄露（`.env` / `.git` / `.map` / 私钥 / 本机绝对路径）以及超限音图与超大贴图尺寸。
- **`check-media`（宣传视频规格与短视频安全区校验）**：支持 **`9:16`**（竖版短视频流）、**`20:9`**（全面屏手机实机宽画幅）与 **`16:9`**（商店横版宣传片/悬停预览片）分辨率校验、强制 **`SAR 1:1` 方形像素**检测、帧率（FPS 与 VFR 变帧率预警）、EBU R128 音频响度（`LUFS` / `dBTP` 真峰值）检测、UI/字幕安全区遮挡计算，并支持一键导出 SVG 安全区参考蒙版（`--export-safe-guide`）。内置纯 Python MP4 容器兜底解析器，在无 `ffprobe` 环境下仍可完成基础流校验。

---

## Key Features

1. **Multi-Portal Build Linter (`check-build`)**
   - Works directly on an unpacked build folder or a `.zip` archive (in-memory stream inspection with Zip-Slip and decompression-bomb guards).
   - **6 Built-in Portal Profiles**: `crazygames`, `poki`, `playgama`, `itchio`, `wechat-minigame`, `taptap-h5` (or `--platform all`).
   - **Relative Path Trap Detection**: Flags `/assets/...` root-absolute URLs, Windows `\` backslashes in HTML/CSS/JS and raw ZIP headers, `file://` paths, `../` bundle escapes, unencoded spaces, missing local assets, and case-mismatched filenames (`hero.png` vs `Hero.png`).
   - **Sandbox & External Script Gate**: Flags mixed-content `http://` and third-party scripts while honoring official portal SDK domains (`sdk.crazygames.com`, `game-cdn.poki.com`, `bridge.playgama.com`) and custom `--allow-script-domain` flags.
   - **Leak & Asset Hygiene**: Catches `.env`, `.git/`, `*.pem`/`*.key`, `*.map`, `.DS_Store`, `.psd`/`.blend`, credential tokens, local workstation paths, uncompressed `.wav`/`.bmp` bloat, and `>4096px` (`>2048px` on MiniGame) textures via a built-in binary image header parser.

2. **Promo Media & Short-Video Safe-Zone Validator (`check-media`)**
   - Supports **`9:16`**, **`20:9`** (landscape & `9:20` portrait), and **`16:9`** presets (or `--aspect auto`).
   - Verifies **resolution**, **even pixel dimensions**, **`SAR 1:1` (square pixels)**, **minimum FPS & VFR drift**, and **H.264 `yuv420p`** compatibility.
   - Measures **EBU R128 integrated loudness (`LUFS`)** and **True Peak (`dBTP`)** when `ffmpeg` is available on `PATH`, with an automatic pure-stdlib `.mp4` / `.mov` parser fallback when `ffprobe` is not installed.
   - Validates HUD/caption bounding boxes (`--ui-box label:x,y,w,h`) against short-video UI chrome margins and exports visual **SVG safe-zone guides** (`--export-safe-guide guide.svg`).

---

## Installation

Requires **Python 3.10+**. Optional: install `ffmpeg` (`ffprobe` + `ffmpeg`) on `PATH` for full stream & EBU R128 loudness analysis.

```bash
git clone https://github.com/yinxingchen/h5-ship-preflight.git
cd h5-ship-preflight
python -m pip install .
```

---

## Quickstart

### 1. Inspect Supported Portals & Video Presets

```bash
h5-ship-preflight list-platforms
h5-ship-preflight list-media-presets
```

### 2. Validate an HTML5 Build Folder or `.zip` Archive

```bash
# Validate a clean web build across web portals
h5-ship-preflight check-build examples/clean-h5-game --platform crazygames,poki,playgama,itchio,taptap-h5

# Validate a WeChat MiniGame package
h5-ship-preflight check-build examples/wechat-minigame-clean --platform wechat-minigame

# Run on the intentionally flawed sample to see diagnostics & exit code 1
h5-ship-preflight check-build examples/flawed-h5-game --platform crazygames,taptap-h5

# Emit structured JSON for CI pipelines
h5-ship-preflight check-build dist/my-game.zip --platform playgama --strict --format json --output reports/build-preflight.json
```

### 3. Validate `9:16`, `20:9`, and `16:9` Promo Videos & Safe Zones

```bash
# Optional: generate demo MP4 clips locally (requires ffmpeg)
python examples/generate_demo_videos.py --out-dir build/demo-media

# Check a 9:16 short video (60fps, SAR 1:1, LUFS window) + verify subtitle & HUD boxes + export SVG safe guide
h5-ship-preflight check-media build/demo-media/promo_9x16_1080x1920_60fps.mp4 \
  --aspect 9:16 \
  --min-fps 60 \
  --ui-box "subtitle:100,1300,760,140" \
  --ui-box "score_hud:120,260,320,90" \
  --export-safe-guide build/demo-media/safe_guide_9x16.svg

# Check 20:9 mobile ultrawide capture and 16:9 store trailer
h5-ship-preflight check-media build/demo-media/promo_20x9_2400x1080_60fps.mp4 --aspect 20:9 --min-fps 60
h5-ship-preflight check-media build/demo-media/promo_16x9_1920x1080_60fps.mp4 --aspect 16:9 --format json
```

---

## Built-in Platform Matrix

| Platform Key | Entry Files | Max ZIP | Max Uncompressed | Max Single File | Max Texture | Default Allowed External SDK Host |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `crazygames` | `index.html` | 250 MiB | 250 MiB *(warn >50)* | 100 MiB | 4096 px | `sdk.crazygames.com` |
| `poki` | `index.html` | 100 MiB | 100 MiB *(warn >20)* | 30 MiB | 4096 px | `game-cdn.poki.com` |
| `playgama` | `index.html` | 30 MiB | 30 MiB *(warn >15)* | 15 MiB | 4096 px | `bridge.playgama.com` |
| `itchio` | `index.html` | 500 MiB | 500 MiB *(<=1000 files)* | 200 MiB | 4096 px | *(custom external scripts warn only)* |
| `wechat-minigame` | `game.js`, `game.json` | 20 MiB | 30 MiB *(warn >4 main)* | 4 MiB | 2048 px | *(none — remote scripts prohibited)* |
| `taptap-h5` | `index.html` | 20 MiB | 40 MiB *(warn >15)* | 10 MiB | 4096 px | *(none — blocks residual `wx.*` calls)* |

---

## Short-Video & Storefront Safe-Zone Presets

| Preset | Recommended Resolution | Min Resolution | Unsafe Top | Unsafe Bottom | Unsafe Left | Unsafe Right | Primary Use Case |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `9:16` | `1080x1920` | `720x1280` | `12.5%` | `22.0%` | `4.5%` | `14.0%` | TikTok, YouTube Shorts, Reels, WeChat Channels, TapTap feed |
| `20:9` | `2400x1080` | `1600x720` | `5.0%` | `7.0%` | `6.0%` | `6.0%` | Modern mobile full-screen landscape gameplay (camera punch-hole & home bar) |
| `16:9` | `1920x1080` | `1280x720` | `5.0%` | `10.0%` | `5.0%` | `5.0%` | Landscape store trailers & portal hover previews |

---

## CI Exit Codes & GitHub Actions Integration

| Exit Code | Meaning |
| :---: | :--- |
| `0` | All checks passed (warnings permitted unless `--strict` is set). |
| `1` | One or more `error`-severity compliance violations were found. |
| `2` | `--strict` mode failed on `warning`-severity findings, or invalid CLI arguments / missing target path. |

Example GitHub Actions step:

```yaml
- name: Preflight H5 bundle & trailer
  run: |
    pip install git+https://github.com/yinxingchen/h5-ship-preflight.git@v0.1.0
    h5-ship-preflight check-build dist/web-bundle.zip --platform crazygames,poki,playgama,taptap-h5 --strict
    h5-ship-preflight check-media promo/trailer_16x9.mp4 --aspect 16:9 --min-fps 60
```

## Author & License

Created and maintained by **Xingchen Yin** ([@yinxingchen](https://github.com/yinxingchen)).  
Released under the [MIT License](LICENSE).
