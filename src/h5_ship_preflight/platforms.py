"""Platform packaging rule profiles for multi-portal HTML5 and mini-game releases."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

MB = 1024 * 1024


@dataclass(frozen=True)
class PlatformProfile:
    key: str
    display_name: str
    entry_files: tuple[str, ...]
    max_total_uncompressed_bytes: int
    warn_total_uncompressed_bytes: int
    max_zip_bytes: int
    max_single_file_bytes: int
    max_file_count: int
    max_single_image_bytes: int
    max_single_audio_bytes: int
    max_image_dimension_px: int
    allowed_external_domains: tuple[str, ...] = ()
    allow_single_top_dir_in_zip: bool = True
    require_posix_zip_paths: bool = True
    forbid_external_scripts: bool = True
    forbidden_api_tokens: tuple[str, ...] = ()
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "display_name": self.display_name,
            "entry_files": list(self.entry_files),
            "max_total_uncompressed_mb": round(self.max_total_uncompressed_bytes / MB, 2),
            "warn_total_uncompressed_mb": round(self.warn_total_uncompressed_bytes / MB, 2),
            "max_zip_mb": round(self.max_zip_bytes / MB, 2),
            "max_single_file_mb": round(self.max_single_file_bytes / MB, 2),
            "max_file_count": self.max_file_count,
            "max_single_image_mb": round(self.max_single_image_bytes / MB, 2),
            "max_single_audio_mb": round(self.max_single_audio_bytes / MB, 2),
            "max_image_dimension_px": self.max_image_dimension_px,
            "allowed_external_domains": list(self.allowed_external_domains),
            "allow_single_top_dir_in_zip": self.allow_single_top_dir_in_zip,
            "require_posix_zip_paths": self.require_posix_zip_paths,
            "forbid_external_scripts": self.forbid_external_scripts,
            "notes": self.notes,
        }


PLATFORMS: dict[str, PlatformProfile] = {
    "crazygames": PlatformProfile(
        key="crazygames",
        display_name="CrazyGames",
        entry_files=("index.html",),
        max_total_uncompressed_bytes=250 * MB,
        warn_total_uncompressed_bytes=50 * MB,
        max_zip_bytes=250 * MB,
        max_single_file_bytes=100 * MB,
        max_file_count=1500,
        max_single_image_bytes=4 * MB,
        max_single_audio_bytes=8 * MB,
        max_image_dimension_px=4096,
        allowed_external_domains=("sdk.crazygames.com",),
        notes="HTML5 bundle served under a subpath iframe; keep initial load <20-50 MB and avoid external trackers.",
    ),
    "poki": PlatformProfile(
        key="poki",
        display_name="Poki",
        entry_files=("index.html",),
        max_total_uncompressed_bytes=100 * MB,
        warn_total_uncompressed_bytes=20 * MB,
        max_zip_bytes=100 * MB,
        max_single_file_bytes=30 * MB,
        max_file_count=1000,
        max_single_image_bytes=3 * MB,
        max_single_audio_bytes=5 * MB,
        max_image_dimension_px=4096,
        allowed_external_domains=("game-cdn.poki.com",),
        notes="Strict fast-boot web portal; only official Poki SDK external script allowed.",
    ),
    "playgama": PlatformProfile(
        key="playgama",
        display_name="Playgama (incl. YouTube Playables / MSN distribution)",
        entry_files=("index.html",),
        max_total_uncompressed_bytes=30 * MB,
        warn_total_uncompressed_bytes=15 * MB,
        max_zip_bytes=30 * MB,
        max_single_file_bytes=15 * MB,
        max_file_count=800,
        max_single_image_bytes=2 * MB,
        max_single_audio_bytes=4 * MB,
        max_image_dimension_px=4096,
        allowed_external_domains=("bridge.playgama.com",),
        notes="Strict <30 MiB total uncompressed budget and zero external telemetry for YouTube Playables distribution.",
    ),
    "itchio": PlatformProfile(
        key="itchio",
        display_name="itch.io HTML5",
        entry_files=("index.html",),
        max_total_uncompressed_bytes=500 * MB,
        warn_total_uncompressed_bytes=100 * MB,
        max_zip_bytes=500 * MB,
        max_single_file_bytes=200 * MB,
        max_file_count=1000,
        max_single_image_bytes=8 * MB,
        max_single_audio_bytes=15 * MB,
        max_image_dimension_px=4096,
        allowed_external_domains=(),
        forbid_external_scripts=False,
        notes="itch.io enforces <=1,000 files in HTML5 ZIP uploads and serves from a subpath on Linux case-sensitive CDNs.",
    ),
    "wechat-minigame": PlatformProfile(
        key="wechat-minigame",
        display_name="WeChat MiniGame",
        entry_files=("game.js", "game.json"),
        max_total_uncompressed_bytes=30 * MB,
        warn_total_uncompressed_bytes=4 * MB,
        max_zip_bytes=20 * MB,
        max_single_file_bytes=4 * MB,
        max_file_count=1200,
        max_single_image_bytes=2 * MB,
        max_single_audio_bytes=3 * MB,
        max_image_dimension_px=2048,
        allowed_external_domains=(),
        forbid_external_scripts=True,
        forbidden_api_tokens=("wx.navigateToMiniProgram",),
        notes="Main package <=4 MiB (total subpackages <=30 MiB); requires game.js + game.json and prohibits remote script execution.",
    ),
    "taptap-h5": PlatformProfile(
        key="taptap-h5",
        display_name="TapTap H5",
        entry_files=("index.html",),
        max_total_uncompressed_bytes=40 * MB,
        warn_total_uncompressed_bytes=15 * MB,
        max_zip_bytes=20 * MB,
        max_single_file_bytes=10 * MB,
        max_file_count=1000,
        max_single_image_bytes=2 * MB,
        max_single_audio_bytes=4 * MB,
        max_image_dimension_px=4096,
        allowed_external_domains=(),
        forbid_external_scripts=True,
        forbidden_api_tokens=("wx.login", "wx.navigateToMiniProgram", "wx.requestPayment"),
        notes="POSIX '/' ZIP <20 MiB; prohibits residual WeChat MiniGame wx.* API calls and external script dependencies.",
    ),
}

PLATFORM_ALIASES: dict[str, str] = {
    "cg": "crazygames",
    "crazy": "crazygames",
    "poki-web": "poki",
    "itch": "itchio",
    "itch.io": "itchio",
    "wechat": "wechat-minigame",
    "wx": "wechat-minigame",
    "wx-minigame": "wechat-minigame",
    "minigame": "wechat-minigame",
    "taptap": "taptap-h5",
    "tap": "taptap-h5",
}


def resolve_platforms(spec: str | list[str]) -> list[PlatformProfile]:
    if isinstance(spec, str):
        tokens = [t.strip().lower() for t in spec.split(",") if t.strip()]
    else:
        tokens = []
        for item in spec:
            tokens.extend(t.strip().lower() for t in item.split(",") if t.strip())

    if not tokens or "all" in tokens:
        return list(PLATFORMS.values())

    expanded: list[str] = []
    for tok in tokens:
        if tok == "web":
            expanded.extend(["crazygames", "poki", "playgama", "itchio", "taptap-h5"])
        else:
            expanded.append(tok)
    tokens = expanded

    resolved: list[PlatformProfile] = []
    seen: set[str] = set()
    for tok in tokens:
        canonical = PLATFORM_ALIASES.get(tok, tok)
        if canonical not in PLATFORMS:
            valid = ", ".join(["all", *PLATFORMS.keys()])
            raise ValueError(f"Unknown platform '{tok}'. Expected one of: {valid}")
        if canonical not in seen:
            seen.add(canonical)
            resolved.append(PLATFORMS[canonical])
    return resolved
