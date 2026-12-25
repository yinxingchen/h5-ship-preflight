"""Short-video and portal promo video safe-zone presets, geometry, and SVG guide export."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MediaPreset:
    key: str
    aspect_label: str
    aspect_ratio: float
    min_width: int
    min_height: int
    recommended_resolution: str
    min_fps: float
    margin_top: float
    margin_bottom: float
    margin_left: float
    margin_right: float
    description: str

    def compute_safe_box(self, width: int, height: int) -> dict[str, Any]:
        top_px = int(round(height * self.margin_top))
        bottom_px = int(round(height * self.margin_bottom))
        left_px = int(round(width * self.margin_left))
        right_px = int(round(width * self.margin_right))
        safe_w = max(0, width - left_px - right_px)
        safe_h = max(0, height - top_px - bottom_px)
        return {
            "x": left_px,
            "y": top_px,
            "width": safe_w,
            "height": safe_h,
            "x2": left_px + safe_w,
            "y2": top_px + safe_h,
            "unsafe_margins_px": {
                "top": top_px,
                "bottom": bottom_px,
                "left": left_px,
                "right": right_px,
            },
            "safe_area_ratio": round((safe_w * safe_h) / max(1, width * height), 4),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "aspect_label": self.aspect_label,
            "recommended_resolution": self.recommended_resolution,
            "min_resolution": f"{self.min_width}x{self.min_height}",
            "min_fps": self.min_fps,
            "unsafe_margins_pct": {
                "top": round(self.margin_top * 100, 1),
                "bottom": round(self.margin_bottom * 100, 1),
                "left": round(self.margin_left * 100, 1),
                "right": round(self.margin_right * 100, 1),
            },
            "description": self.description,
        }


MEDIA_PRESETS: dict[str, MediaPreset] = {
    "9:16": MediaPreset(
        key="9:16",
        aspect_label="9:16",
        aspect_ratio=9.0 / 16.0,
        min_width=720,
        min_height=1280,
        recommended_resolution="1080x1920",
        min_fps=30.0,
        margin_top=0.125,
        margin_bottom=0.220,
        margin_left=0.045,
        margin_right=0.140,
        description="Vertical short-video feed (TikTok, Shorts, Reels, WeChat Channels, TapTap feed).",
    ),
    "20:9": MediaPreset(
        key="20:9",
        aspect_label="20:9",
        aspect_ratio=20.0 / 9.0,
        min_width=1600,
        min_height=720,
        recommended_resolution="2400x1080",
        min_fps=30.0,
        margin_top=0.050,
        margin_bottom=0.070,
        margin_left=0.060,
        margin_right=0.060,
        description="Ultrawide 20:9 mobile landscape capture (punch-hole & home-bar clearance).",
    ),
    "20:9-portrait": MediaPreset(
        key="20:9-portrait",
        aspect_label="9:20",
        aspect_ratio=9.0 / 20.0,
        min_width=720,
        min_height=1600,
        recommended_resolution="1080x2400",
        min_fps=30.0,
        margin_top=0.080,
        margin_bottom=0.180,
        margin_left=0.045,
        margin_right=0.130,
        description="Portrait 9:20 full-screen mobile gameplay capture.",
    ),
    "16:9": MediaPreset(
        key="16:9",
        aspect_label="16:9",
        aspect_ratio=16.0 / 9.0,
        min_width=1280,
        min_height=720,
        recommended_resolution="1920x1080",
        min_fps=30.0,
        margin_top=0.050,
        margin_bottom=0.100,
        margin_left=0.050,
        margin_right=0.050,
        description="Landscape storefront trailer & portal hover preview (CrazyGames, Poki, TapTap, WeChat MP).",
    ),
}


def detect_media_preset(width: int, height: int, requested_aspect: str = "auto") -> MediaPreset:
    req = requested_aspect.strip().lower()
    if req and req != "auto":
        if req == "20:9" and height > width:
            return MEDIA_PRESETS["20:9-portrait"]
        if req in MEDIA_PRESETS:
            return MEDIA_PRESETS[req]
        raise ValueError(f"Unsupported aspect '{requested_aspect}'. Valid options: auto, 9:16, 20:9, 16:9")
    if width <= 0 or height <= 0:
        return MEDIA_PRESETS["9:16"]
    ratio = width / height
    return min(MEDIA_PRESETS.values(), key=lambda p: abs(p.aspect_ratio - ratio))


def evaluate_ui_box(
    label: str,
    rect: tuple[int, int, int, int],
    safe_box: dict[str, Any],
    frame_w: int,
    frame_h: int,
) -> dict[str, Any]:
    x, y, w, h = rect
    x2, y2 = x + w, y + h
    out_of_frame = x < 0 or y < 0 or x2 > frame_w or y2 > frame_h
    ix1, iy1 = max(x, safe_box["x"]), max(y, safe_box["y"])
    ix2, iy2 = min(x2, safe_box["x2"]), min(y2, safe_box["y2"])
    inter_area = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    occluded_ratio = round(1.0 - (inter_area / max(1, w * h)), 4)

    breached: list[str] = []
    if x < safe_box["x"]:
        breached.append("left")
    if y < safe_box["y"]:
        breached.append("top")
    if x2 > safe_box["x2"]:
        breached.append("right")
    if y2 > safe_box["y2"]:
        breached.append("bottom")

    return {
        "label": label,
        "rect": {"x": x, "y": y, "width": w, "height": h},
        "inside_safe_zone": (len(breached) == 0 and not out_of_frame),
        "out_of_frame": out_of_frame,
        "occluded_ratio": occluded_ratio,
        "breached_edges": breached,
    }


def render_safe_guide_svg(
    width: int,
    height: int,
    preset: MediaPreset,
    ui_results: list[dict[str, Any]] | None = None,
) -> str:
    sb = preset.compute_safe_box(width, height)
    sx, sy, sw, sh = sb["x"], sb["y"], sb["width"], sb["height"]
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        f'  <title>h5-ship-preflight Safe Zone Guide ({preset.aspect_label} {width}x{height})</title>',
        f'  <rect x="0" y="0" width="{width}" height="{sy}" fill="#ef4444" fill-opacity="0.28" />',
        f'  <rect x="0" y="{sy + sh}" width="{width}" height="{height - (sy + sh)}" fill="#ef4444" fill-opacity="0.28" />',
        f'  <rect x="0" y="{sy}" width="{sx}" height="{sh}" fill="#f59e0b" fill-opacity="0.24" />',
        f'  <rect x="{sx + sw}" y="{sy}" width="{width - (sx + sw)}" height="{sh}" fill="#ef4444" fill-opacity="0.28" />',
        f'  <rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="none" stroke="#22c55e" stroke-width="3" stroke-dasharray="12,8" />',
        f'  <text x="{sx + 16}" y="{sy + 32}" fill="#22c55e" font-family="monospace" font-size="22" font-weight="bold">SAFE ZONE {preset.aspect_label} ({sw}x{sh} @ {sx},{sy})</text>',
    ]
    for item in ui_results or []:
        r = item["rect"]
        color = "#22c55e" if item["inside_safe_zone"] else "#ef4444"
        lines.append(
            f'  <rect x="{r["x"]}" y="{r["y"]}" width="{r["width"]}" height="{r["height"]}" fill="{color}" fill-opacity="0.18" stroke="{color}" stroke-width="3" />'
        )
        lines.append(
            f'  <text x="{r["x"] + 8}" y="{max(20, r["y"] + 22)}" fill="{color}" font-family="monospace" font-size="18">{item["label"]}</text>'
        )
    lines.append("</svg>\n")
    return "\n".join(lines)
