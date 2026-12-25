"""Multi-portal HTML5 and mini-game package validator (directory or .zip)."""

from __future__ import annotations

import json
from pathlib import Path
import posixpath
import re

from .build_rules import (
    AUDIO_EXTENSIONS,
    CSS_URL_RE,
    HTMLReferenceExtractor,
    IMAGE_EXTENSIONS,
    JS_ASSET_REF_RE,
    SECRET_REGEXES,
    SENSITIVE_DIR_SEGMENTS,
    SENSITIVE_EXACT_NAMES,
    SENSITIVE_EXTENSIONS,
    classify_local_ref_trap,
    domain_is_allowed,
    extract_hostname,
    is_external_url,
)
from .bundle_loader import load_bundle
from .image_probe import parse_image_dimensions
from .models import CheckReport, Severity
from .platforms import MB, PlatformProfile, resolve_platforms


def check_build(
    target_path: str | Path,
    platforms: str | list[str] = "auto",
    *,
    extra_allowed_domains: list[str] | None = None,
    max_zip_mb_override: float | None = None,
) -> CheckReport:
    path = Path(target_path)
    vfiles, zip_size, raw_backslashes, unwrapped_top_dir = load_bundle(path)
    if platforms == "auto" or platforms == ["auto"]:
        names = {f.rel_path for f in vfiles}
        auto_spec = "wechat-minigame" if ("game.json" in names and "index.html" not in names) else "web"
        profiles: list[PlatformProfile] = resolve_platforms(auto_spec)
    else:
        profiles = resolve_platforms(platforms)
    report = CheckReport(command="check-build", input_path=str(path), targets=[p.key for p in profiles])
    total_uncompressed = sum(f.size_bytes for f in vfiles)
    largest = max(vfiles, key=lambda f: f.size_bytes, default=None)
    img_files = [f for f in vfiles if posixpath.splitext(f.rel_path)[1].lower() in IMAGE_EXTENSIONS]
    aud_files = [f for f in vfiles if posixpath.splitext(f.rel_path)[1].lower() in AUDIO_EXTENSIONS]

    report.metrics = {
        "input_kind": "zip" if zip_size is not None else "directory",
        "file_count": len(vfiles),
        "total_uncompressed_bytes": total_uncompressed,
        "total_uncompressed_mb": round(total_uncompressed / MB, 3),
        "zip_size_bytes": zip_size,
        "zip_size_mb": round(zip_size / MB, 3) if zip_size is not None else None,
        "unwrapped_top_dir": unwrapped_top_dir or None,
        "largest_file": {"path": largest.rel_path, "size_mb": round(largest.size_bytes / MB, 3)} if largest else None,
        "image_count": len(img_files),
        "image_total_mb": round(sum(f.size_bytes for f in img_files) / MB, 3),
        "audio_count": len(aud_files),
        "audio_total_mb": round(sum(f.size_bytes for f in aud_files) / MB, 3),
    }

    if raw_backslashes:
        report.add(
            "ZIP_WINDOWS_BACKSLASH",
            Severity.ERROR,
            f"ZIP header contains Windows backslash path separators ({len(raw_backslashes)} entries, e.g. '{raw_backslashes[0]}').",
            target=raw_backslashes[0],
            remediation="Create ZIP archives with POSIX '/' separators.",
        )

    inventory_exact = {f.rel_path for f in vfiles}
    inventory_lower_map: dict[str, str] = {}
    for f in vfiles:
        low = f.rel_path.lower()
        if low in inventory_lower_map and inventory_lower_map[low] != f.rel_path:
            report.add(
                "PATH_CASE_COLLISION",
                Severity.ERROR,
                f"Case-colliding files '{inventory_lower_map[low]}' and '{f.rel_path}'.",
                target=f.rel_path,
                remediation="Rename colliding files to unique lowercase paths.",
            )
        inventory_lower_map[low] = f.rel_path

    external_refs: list[tuple[str, str, str]] = []
    image_dims: dict[str, tuple[int, int]] = {}

    for vf in vfiles:
        parts_low = [seg.lower() for seg in vf.rel_path.split("/")]
        base_low = parts_low[-1]
        ext_low = posixpath.splitext(base_low)[1]

        bad_seg = next((seg for seg in parts_low[:-1] if seg in SENSITIVE_DIR_SEGMENTS), None)
        if bad_seg:
            report.add(
                "SENSITIVE_DIRECTORY",
                Severity.WARNING if bad_seg == "__macosx" else Severity.ERROR,
                f"Disallowed directory '{bad_seg}/' packaged inside bundle ('{vf.rel_path}').",
                target=vf.rel_path,
                remediation=f"Exclude '{bad_seg}/' from build output.",
            )
            continue

        if base_low in SENSITIVE_EXACT_NAMES:
            sev_s, msg = SENSITIVE_EXACT_NAMES[base_low]
            report.add("SENSITIVE_FILE", Severity.ERROR if sev_s == "error" else Severity.WARNING, msg, target=vf.rel_path)
        elif ext_low in SENSITIVE_EXTENSIONS:
            sev_s, msg = SENSITIVE_EXTENSIONS[ext_low]
            report.add("SENSITIVE_EXTENSION", Severity.ERROR if sev_s == "error" else Severity.WARNING, msg, target=vf.rel_path)

        if ext_low in (".wav", ".bmp", ".tiff", ".tif") and vf.size_bytes > 256 * 1024:
            report.add(
                "ASSET_UNCOMPRESSED_FORMAT",
                Severity.WARNING,
                f"Uncompressed asset '{vf.rel_path}' ({vf.size_bytes / MB:.2f} MiB) slows cold boot.",
                target=vf.rel_path,
                remediation="Transcode WAV to OGG/MP3/M4A and BMP/TIFF to WebP/PNG.",
            )

        if ext_low in IMAGE_EXTENSIONS:
            dims = parse_image_dimensions(vf.header_bytes)
            if dims:
                image_dims[vf.rel_path] = dims

        if vf.text_content is not None:
            for label, pattern in SECRET_REGEXES:
                if pattern.search(vf.text_content):
                    report.add(
                        "SECRET_OR_PRIVATE_PATH_LEAK",
                        Severity.ERROR,
                        f"Potential {label} pattern detected in '{vf.rel_path}'.",
                        target=vf.rel_path,
                        remediation="Strip credentials and local machine paths before packaging.",
                    )

            if ext_low in (".html", ".htm"):
                parser = HTMLReferenceExtractor()
                parser.feed(vf.text_content)
                if vf.rel_path == "index.html" and not parser.has_viewport_meta:
                    report.add("HTML_MISSING_VIEWPORT", Severity.WARNING, "index.html lacks <meta name=\"viewport\">.", target=vf.rel_path)
                for kind, refs in (("script", parser.scripts), ("stylesheet", parser.stylesheets), ("media", parser.media_refs)):
                    for ref in refs:
                        if is_external_url(ref):
                            if kind in ("script", "stylesheet"):
                                external_refs.append((kind, vf.rel_path, ref))
                        else:
                            trap = classify_local_ref_trap(ref, vf.rel_path, inventory_exact, inventory_lower_map)
                            if trap:
                                report.add(trap[0], Severity.ERROR, trap[1], target=vf.rel_path)
            elif ext_low == ".css":
                for m in CSS_URL_RE.finditer(vf.text_content):
                    raw_u = m.group(1)
                    if is_external_url(raw_u):
                        external_refs.append(("css_url", vf.rel_path, raw_u))
                    else:
                        trap = classify_local_ref_trap(raw_u, vf.rel_path, inventory_exact, inventory_lower_map)
                        if trap:
                            report.add(trap[0], Severity.ERROR, trap[1], target=vf.rel_path)
            elif ext_low in (".js", ".mjs", ".cjs"):
                for m in JS_ASSET_REF_RE.finditer(vf.text_content):
                    cand = m.group(1)
                    if cand.startswith(("/", "file://")) or "\\" in cand or re.match(r"^[a-zA-Z]:[\\/]", cand):
                        trap = classify_local_ref_trap(cand, vf.rel_path, inventory_exact, inventory_lower_map)
                        if trap and trap[0] != "PATH_MISSING_ASSET":
                            report.add(trap[0], Severity.ERROR, trap[1], target=vf.rel_path)

    extra_domains = tuple(extra_allowed_domains or ())
    for prof in profiles:
        _check_platform_rules(report, prof, vfiles, inventory_exact, image_dims, external_refs, total_uncompressed, zip_size, extra_domains, max_zip_mb_override)
    return report


def _check_platform_rules(
    report,
    prof,
    vfiles,
    inventory_exact,
    image_dims,
    external_refs,
    total_uncompressed,
    zip_size,
    extra_domains,
    max_zip_mb_override,
) -> None:
    for req_entry in prof.entry_files:
        if req_entry not in inventory_exact:
            report.add(
                "ENTRY_FILE_MISSING",
                Severity.ERROR,
                f"{prof.display_name} requires '{req_entry}' at bundle root.",
                target=req_entry,
                platform=prof.key,
                remediation=f"Place '{req_entry}' at the root of the build output.",
            )

    if prof.key == "wechat-minigame" and "game.json" in inventory_exact:
        gjson_vf = next((f for f in vfiles if f.rel_path == "game.json"), None)
        if gjson_vf and gjson_vf.text_content:
            try:
                parsed = json.loads(gjson_vf.text_content)
                if not isinstance(parsed, dict) or "deviceOrientation" not in parsed:
                    report.add(
                        "WX_GAME_JSON_ORIENTATION",
                        Severity.WARNING,
                        "WeChat game.json should explicitly declare 'deviceOrientation'.",
                        target="game.json",
                        platform=prof.key,
                    )
            except json.JSONDecodeError as exc:
                report.add("WX_GAME_JSON_INVALID", Severity.ERROR, f"Invalid JSON in game.json: {exc}", target="game.json", platform=prof.key)

    max_zip = int(max_zip_mb_override * MB) if max_zip_mb_override is not None else prof.max_zip_bytes
    if zip_size is not None and zip_size > max_zip:
        report.add(
            "PACKAGE_ZIP_TOO_LARGE",
            Severity.ERROR,
            f"ZIP size {zip_size / MB:.2f} MiB exceeds {prof.display_name} limit ({max_zip / MB:.1f} MiB).",
            platform=prof.key,
        )

    if total_uncompressed > prof.max_total_uncompressed_bytes:
        report.add(
            "PACKAGE_TOTAL_TOO_LARGE",
            Severity.ERROR,
            f"Total uncompressed size {total_uncompressed / MB:.2f} MiB exceeds {prof.display_name} cap ({prof.max_total_uncompressed_bytes / MB:.1f} MiB).",
            platform=prof.key,
        )
    elif total_uncompressed > prof.warn_total_uncompressed_bytes:
        report.add(
            "PACKAGE_TOTAL_WARN",
            Severity.WARNING,
            f"Uncompressed size {total_uncompressed / MB:.2f} MiB exceeds {prof.display_name} fast-boot target ({prof.warn_total_uncompressed_bytes / MB:.1f} MiB).",
            platform=prof.key,
        )

    if len(vfiles) > prof.max_file_count:
        report.add(
            "PACKAGE_TOO_MANY_FILES",
            Severity.ERROR,
            f"Bundle file count ({len(vfiles)}) exceeds {prof.display_name} limit ({prof.max_file_count}).",
            platform=prof.key,
        )

    for vf in vfiles:
        ext_low = posixpath.splitext(vf.rel_path)[1].lower()
        if vf.size_bytes > prof.max_single_file_bytes:
            report.add(
                "SINGLE_FILE_TOO_LARGE",
                Severity.ERROR,
                f"File '{vf.rel_path}' ({vf.size_bytes / MB:.2f} MiB) exceeds {prof.display_name} single-file limit ({prof.max_single_file_bytes / MB:.1f} MiB).",
                target=vf.rel_path,
                platform=prof.key,
            )
        if ext_low in IMAGE_EXTENSIONS and vf.size_bytes > prof.max_single_image_bytes:
            report.add(
                "IMAGE_FILE_TOO_LARGE",
                Severity.WARNING,
                f"Image '{vf.rel_path}' ({vf.size_bytes / MB:.2f} MiB) exceeds {prof.display_name} image budget ({prof.max_single_image_bytes / MB:.1f} MiB).",
                target=vf.rel_path,
                platform=prof.key,
            )
        if vf.rel_path in image_dims:
            w, h = image_dims[vf.rel_path]
            if max(w, h) > prof.max_image_dimension_px:
                report.add(
                    "IMAGE_DIMENSION_TOO_LARGE",
                    Severity.WARNING,
                    f"Image '{vf.rel_path}' ({w}x{h}) exceeds {prof.display_name} safe GPU texture limit ({prof.max_image_dimension_px}px).",
                    target=vf.rel_path,
                    platform=prof.key,
                )
        if ext_low in AUDIO_EXTENSIONS and vf.size_bytes > prof.max_single_audio_bytes:
            report.add(
                "AUDIO_FILE_TOO_LARGE",
                Severity.WARNING,
                f"Audio '{vf.rel_path}' ({vf.size_bytes / MB:.2f} MiB) exceeds {prof.display_name} audio budget ({prof.max_single_audio_bytes / MB:.1f} MiB).",
                target=vf.rel_path,
                platform=prof.key,
            )
        if prof.forbidden_api_tokens and ext_low in (".js", ".mjs", ".cjs", ".html") and vf.text_content:
            for tok in prof.forbidden_api_tokens:
                if tok in vf.text_content:
                    report.add(
                        "FORBIDDEN_PLATFORM_API",
                        Severity.ERROR,
                        f"Forbidden API call '{tok}' detected in '{vf.rel_path}' for {prof.display_name}.",
                        target=vf.rel_path,
                        platform=prof.key,
                    )

    allowlist = prof.allowed_external_domains + extra_domains
    for kind, src_file, url in external_refs:
        host = extract_hostname(url)
        if url.lower().startswith("http://"):
            report.add(
                "EXTERNAL_INSECURE_HTTP",
                Severity.ERROR,
                f"Insecure HTTP {kind} '{url}' in '{src_file}' will be blocked as mixed content.",
                target=src_file,
                platform=prof.key,
            )
        elif not domain_is_allowed(host, allowlist):
            sev = Severity.ERROR if (prof.forbid_external_scripts and kind == "script") else Severity.WARNING
            report.add(
                "EXTERNAL_DEPENDENCY_DISALLOWED",
                sev,
                f"External {kind} '{url}' (host '{host}') in '{src_file}' is not allowlisted for {prof.display_name}.",
                target=src_file,
                platform=prof.key,
            )
