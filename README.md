# h5-ship-preflight

[![Release](https://img.shields.io/github/v/release/yinxingchen/h5-ship-preflight)](https://github.com/yinxingchen/h5-ship-preflight/releases/tag/v0.1.0)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)

![H5 Ship Preflight 8秒红绿对比实测：前4秒红字拦截错包与9:16安全区越界，后4秒6个平台全绿通过](dist-media/preflight-8s-compare.gif)

`h5-ship-preflight` 是一款按 MIT 协议免费开源的 H5 游戏发版预检工具。发包前在本地跑一遍，可查出包体体积、路径大小写、贴图超限和外链问题。它也支持检查短视频安全区，减少平台提审后的来回返工。

- **在线拖拽试检（GitHub Pages）**：<https://yinxingchen.github.io/h5-ship-preflight/>
- **itch.io 在线试跑页**：<https://fenghou-games.itch.io/h5-ship-preflight>
- **免费与隐私说明**：采用 [MIT License](LICENSE) 开源，个人与商业项目均免费，0 元无收款门槛。网页端与命令行全在本地运行，工程代码和美术素材 0 字节上传。

手头没有现成构建包时，可直接打开上方在线页。点击内置样例按钮就能试跑一份被打回的 H5 坏包，几毫秒给出红字报错与修复建议。

---

## 6 大 H5 渠道 ZIP 提审常见报错对照

把一款 H5 或 WebGL 游戏发往多个渠道时，退件大多出在路径、包体、贴图和脚本限制。下面列出内置的 6 个渠道上限与常见报错原因：

| 渠道标识 | 必需入口文件 | ZIP 上限 | 解压上限 / 预警线 | 单文件上限 | 贴图边长上限 | 允许的外链脚本域名 | 高频提审退件报错 |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `crazygames` | `index.html` | 250 MiB | 250 MiB（>50 预警） | 100 MiB | 4096 px | `sdk.crazygames.com` | 根目录缺 `index.html`、引用了未放行的第三方 CDN 脚本 |
| `poki` | `index.html` | 100 MiB | 100 MiB（>20 预警） | 30 MiB | 4096 px | `game-cdn.poki.com` | `/assets/...` 根绝对路径在子目录下 404、图集超 4096 px 移动端黑块 |
| `playgama` | `index.html` | 30 MiB | 30 MiB（>15 预警） | 15 MiB | 4096 px | `bridge.playgama.com` | 未压缩音频或大图撑爆 30 MiB 总包预算（含 YouTube Playables 规范） |
| `itchio` | `index.html` | 500 MiB | 500 MiB（<=1000 文件） | 200 MiB | 4096 px | 外部脚本仅给警告 | Windows 打包带入反斜杠 `\`、Linux 服务器上文件名大小写不匹配 404 |
| `wechat-minigame` | `game.js`, `game.json` | 20 MiB | 30 MiB（主包 >4 预警） | 4 MiB | 2048 px | 无（禁止远程脚本） | 主包超过 4 MiB、单张贴图超 2048 px、误打入 `.env` 或 `.map` 调试文件 |
| `taptap-h5` | `index.html` | 20 MiB | 40 MiB（>15 预警） | 10 MiB | 4096 px | 无（禁止远程脚本） | 代码里残留 `wx.*` 微信专有接口、总包或单文件超出 20 MiB / 10 MiB |

扫描 `.zip` 或构建目录时，工具还会检查 ZIP 路径穿越、本机绝对路径、私钥与 `.git` 泄露。针对 `9:16`、`20:9`、`16:9` 宣传视频，也支持核验分辨率、方形像素（`SAR 1:1`）、帧率、响度（`LUFS`）与安全区遮挡。

---

## 两种使用方式

### 方式一：浏览器直接拖拽检测（零安装）

打开 [GitHub Pages 在线预检页](https://yinxingchen.github.io/h5-ship-preflight/) 或 [itch.io 商店页](https://fenghou-games.itch.io/h5-ship-preflight)：

1. 拖入本地 `.zip` 发布包或单文件 `.html`，也可先点首屏内置坏包样例体验。
2. 几毫秒内查看 6 个平台的通过情况、红字阻断项、9:16 竖屏安全区叠加预览和修复建议。
3. 导出本地 JSON 或离线 HTML 自检报告。全部转绿通过后，可直接复制 README 过检徽章。

### 方式二：命令行与 CI 接入（纯 Python 标准库）

命令行版仅需 Python 3.10+，无第三方运行时依赖。如需完整视频流与音频响度检查，可额外在系统 `PATH` 中安装 `ffmpeg`。

```bash
# 克隆并安装
git clone https://github.com/yinxingchen/h5-ship-preflight.git
cd h5-ship-preflight
python -m pip install .

# 查看内置渠道与视频安全区预设
h5-ship-preflight list-platforms
h5-ship-preflight list-media-presets

# 检查单个或多个渠道的构建目录 / ZIP 包
h5-ship-preflight check-build examples/clean-h5-game --platform crazygames,poki,playgama,itchio,taptap-h5
h5-ship-preflight check-build examples/wechat-minigame-clean --platform wechat-minigame
h5-ship-preflight check-build examples/flawed-h5-game --platform crazygames,taptap-h5

# 输出结构化 JSON 供 CI 使用
h5-ship-preflight check-build dist/my-game.zip --platform playgama --strict --format json --output reports/build-preflight.json
```

检查宣传视频与 9:16 字幕/HUD 安全区并导出 SVG 辅助框：

```bash
h5-ship-preflight check-media promo_9x16_1080x1920_60fps.mp4 \
  --aspect 9:16 \
  --min-fps 60 \
  --ui-box "subtitle:100,1300,760,140" \
  --ui-box "score_hud:120,260,320,90" \
  --export-safe-guide safe_guide_9x16.svg
```

---

## 短视频与商店预览图安全区预设

| 预设 | 推荐分辨率 | 最低分辨率 | 顶部禁区 | 底部禁区 | 左侧禁区 | 右侧禁区 | 适用场景 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `9:16` | `1080x1920` | `720x1280` | `12.5%` | `22.0%` | `4.5%` | `14.0%` | 抖音、视频号、TikTok、YouTube Shorts、TapTap 竖版流 |
| `20:9` | `2400x1080` | `1600x720` | `5.0%` | `7.0%` | `6.0%` | `6.0%` | 全面屏手机横版录屏（避让挖孔与底部手势条） |
| `16:9` | `1920x1080` | `1280x720` | `5.0%` | `10.0%` | `5.0%` | `5.0%` | 商店横版宣传片与悬停预览视频 |

---

## 命令行退出码与 GitHub Actions 示例

| 退出码 | 含义 |
| :---: | :--- |
| `0` | 全部检查通过（未开启 `--strict` 时允许保留 warning）。 |
| `1` | 存在至少 1 项 `error` 级别阻断问题。 |
| `2` | `--strict` 模式下存在 `warning`，或命令行参数与目标路径无效。 |

```yaml
- name: Preflight H5 bundle and trailer
  run: |
    pip install git+https://github.com/yinxingchen/h5-ship-preflight.git@v0.1.0
    h5-ship-preflight check-build dist/web-bundle.zip --platform crazygames,poki,playgama,taptap-h5 --strict
    h5-ship-preflight check-media promo/trailer_16x9.mp4 --aspect 16:9 --min-fps 60
```

---

## English Overview

`h5-ship-preflight` is a free, MIT-licensed offline linter for HTML5 game ZIP bundles and promo videos.

- Online drag-and-drop checker (0 bytes uploaded): <https://yinxingchen.github.io/h5-ship-preflight/>
- itch.io live page: <https://fenghou-games.itch.io/h5-ship-preflight>
- Zero-dependency Python 3.10+ CLI (`check-build` for CrazyGames, Poki, Playgama, itch.io, WeChat MiniGame, and TapTap H5; `check-media` for `9:16`, `20:9`, and `16:9` safe zones, `SAR 1:1`, FPS, and EBU R128 loudness).

## Author and License

Created and maintained by Xingchen Yin ([@yinxingchen](https://github.com/yinxingchen)).
Released under the [MIT License](LICENSE).
