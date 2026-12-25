"""Command-line interface for h5-ship-preflight."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .build_checker import check_build
from .media_checker import check_media, parse_ui_box_spec
from .models import CheckReport
from .platforms import PLATFORMS
from .safe_zones import MEDIA_PRESETS


def _render_text_report(report: CheckReport, strict: bool) -> str:
    passed = report.passed(strict=strict)
    status = "PASS" if passed else "FAIL"
    lines = [
        f"[h5-ship-preflight v{__version__}] {report.command} -> {status} (exit={report.exit_code(strict=strict)})",
        f"  Input   : {report.input_path}",
        f"  Targets : {', '.join(report.targets)}",
    ]
    m = report.metrics
    if report.command == "check-build":
        zip_part = f", zip={m['zip_size_mb']} MiB" if m.get("zip_size_mb") is not None else ""
        lines.append(
            f"  Bundle  : kind={m['input_kind']}, files={m['file_count']}, uncompressed={m['total_uncompressed_mb']} MiB{zip_part}"
        )
        lines.append(
            f"  Assets  : images={m['image_count']} ({m['image_total_mb']} MiB), audio={m['audio_count']} ({m['audio_total_mb']} MiB)"
        )
    elif report.command == "check-media":
        loud = m.get("loudness")
        loud_s = f", loudness={loud['integrated_lufs']} LUFS" if loud else ""
        sz = m["safe_zone"]
        lines.append(
            f"  Stream  : {m['width']}x{m['height']} ({m['aspect_label']}), SAR={m['sar']}, {m['fps']} fps, codec={m['video_codec']}/{m['pix_fmt']}{loud_s}"
        )
        lines.append(
            f"  SafeBox : x={sz['x']}..{sz['x2']}, y={sz['y']}..{sz['y2']} ({sz['width']}x{sz['height']}px, {sz['safe_area_ratio']*100:.1f}% area)"
        )

    lines.append(
        f"  Summary : {report.error_count} error(s), {report.warning_count} warning(s), {report.info_count} info(s)"
    )
    if report.findings:
        lines.append("  Findings:")
        for f in report.findings:
            tag = f.severity.value.upper()
            loc = f" [{f.target}]" if f.target else ""
            lines.append(f"    - [{tag}] ({f.platform}) {f.rule_id}{loc}: {f.message}")
            if f.remediation:
                lines.append(f"      fix: {f.remediation}")
    return "\n".join(lines)


def _emit(payload_text: str, output_file: str | None) -> None:
    if output_file:
        out_p = Path(output_file)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(payload_text + "\n", encoding="utf-8", newline="\n")
    print(payload_text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="h5-ship-preflight",
        description="Zero-dependency preflight validator for multi-portal HTML5 game builds and promo videos.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_build = sub.add_parser("check-build", help="Validate an H5 game build directory or .zip bundle across portals.")
    p_build.add_argument("path", help="Path to static build folder or .zip archive.")
    p_build.add_argument(
        "--platform", "-p",
        default="auto",
        help="Target platform(s): 'auto' (default), 'web' (all 5 HTML5 web portals), 'all' (all 6 incl. wechat-minigame), or comma-separated keys.",
    )
    p_build.add_argument("--allow-script-domain", action="append", default=[], help="Extra allowed external script domain.")
    p_build.add_argument("--max-zip-mb", type=float, default=None, help="Override maximum ZIP size in MiB.")
    p_build.add_argument("--strict", action="store_true", help="Treat warnings as non-zero exit code (2).")
    p_build.add_argument("--format", choices=("text", "json"), default="text", help="Output format.")
    p_build.add_argument("--output", "-o", default=None, help="Write report output to file.")

    p_media = sub.add_parser("check-media", help="Validate promo video resolution, SAR 1:1, FPS, loudness, and safe zones.")
    p_media.add_argument("path", help="Path to promo video (.mp4, .mov, .webm).")
    p_media.add_argument("--aspect", default="auto", help="Target aspect preset: auto, 9:16, 20:9, 16:9.")
    p_media.add_argument("--min-fps", type=float, default=None, help="Minimum required frame rate (e.g. 30 or 60).")
    p_media.add_argument("--lufs-min", type=float, default=-24.0, help="Minimum integrated loudness in LUFS.")
    p_media.add_argument("--lufs-max", type=float, default=-10.0, help="Maximum integrated loudness in LUFS.")
    p_media.add_argument("--max-true-peak", type=float, default=-1.0, help="Maximum true peak in dBTP.")
    p_media.add_argument("--allow-silent", action="store_true", help="Allow videos without an audio stream.")
    p_media.add_argument(
        "--ui-box",
        action="append",
        default=[],
        help="Check critical HUD/caption bounding box 'label:x,y,width,height' against safe zone (repeatable).",
    )
    p_media.add_argument("--export-safe-guide", default=None, help="Export an SVG safe-zone overlay guide to this path.")
    p_media.add_argument("--strict", action="store_true", help="Treat warnings as non-zero exit code (2).")
    p_media.add_argument("--format", choices=("text", "json"), default="text", help="Output format.")
    p_media.add_argument("--output", "-o", default=None, help="Write report output to file.")

    p_lp = sub.add_parser("list-platforms", help="List supported H5 game portals and packaging limits.")
    p_lp.add_argument("--format", choices=("text", "json"), default="text")

    p_lm = sub.add_parser("list-media-presets", help="List supported video aspect ratios and safe-zone margins.")
    p_lm.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.subcommand == "list-platforms":
            items = [p.to_dict() for p in PLATFORMS.values()]
            if args.format == "json":
                print(json.dumps({"platforms": items}, indent=2))
            else:
                for it in items:
                    print(
                        f"- {it['key']:16s} ({it['display_name']}): entry={','.join(it['entry_files'])}, "
                        f"max_zip={it['max_zip_mb']} MiB, max_total={it['max_total_uncompressed_mb']} MiB, max_file={it['max_single_file_mb']} MiB"
                    )
            return 0

        if args.subcommand == "list-media-presets":
            items = [p.to_dict() for p in MEDIA_PRESETS.values()]
            if args.format == "json":
                print(json.dumps({"media_presets": items}, indent=2))
            else:
                for it in items:
                    m = it["unsafe_margins_pct"]
                    print(
                        f"- {it['key']:14s} ({it['recommended_resolution']}, >={it['min_fps']}fps): "
                        f"unsafe margins top={m['top']}%, bottom={m['bottom']}%, left={m['left']}%, right={m['right']}%"
                    )
            return 0

        if args.subcommand == "check-build":
            report = check_build(
                args.path,
                platforms=args.platform,
                extra_allowed_domains=args.allow_script_domain,
                max_zip_mb_override=args.max_zip_mb,
            )
        elif args.subcommand == "check-media":
            boxes = [parse_ui_box_spec(raw) for raw in args.ui_box]
            report = check_media(
                args.path,
                aspect=args.aspect,
                min_fps=args.min_fps,
                lufs_min=args.lufs_min,
                lufs_max=args.lufs_max,
                max_true_peak_dbtp=args.max_true_peak,
                require_audio=not args.allow_silent,
                ui_boxes=boxes,
                export_safe_guide=args.export_safe_guide,
            )
        else:
            parser.print_help()
            return 2

        out = (
            json.dumps(report.to_dict(strict=args.strict), indent=2)
            if args.format == "json"
            else _render_text_report(report, strict=args.strict)
        )
        _emit(out, args.output)
        return report.exit_code(strict=args.strict)
    except ValueError as exc:
        if getattr(args, "format", "text") == "json":
            print(json.dumps({"tool": "h5-ship-preflight", "error": str(exc), "exit_code": 2}, indent=2))
        else:
            print(f"[h5-ship-preflight] ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
