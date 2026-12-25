"""Directory and ZIP bundle loader with zip-slip, zip-bomb, and raw header backslash detection."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import posixpath
import struct
import zipfile

from .build_rules import TEXT_SCAN_EXTENSIONS
from .platforms import MB

MAX_ARCHIVE_UNCOMPRESSED = 1024 * MB
MAX_TEXT_READ_BYTES = 4 * MB


@dataclass
class VirtualFile:
    rel_path: str
    raw_archive_name: str
    size_bytes: int
    header_bytes: bytes
    text_content: str | None


def _scan_raw_zip_backslashes(path: Path) -> list[str]:
    """Inspect raw ZIP Central Directory (PK\\x01\\x02) bytes because Python's zipfile normalizes '\\\\' on Windows."""
    found: list[str] = []
    try:
        file_size = path.stat().st_size
        tail_read = min(file_size, 4 * MB)
        with path.open("rb") as fh:
            fh.seek(file_size - tail_read)
            buf = fh.read(tail_read)
    except OSError:
        return found

    eocd_pos = buf.rfind(b"PK\x05\x06")
    if eocd_pos == -1 or eocd_pos + 22 > len(buf):
        return found
    cd_size, cd_offset = struct.unpack_from("<II", buf, eocd_pos + 12)
    if cd_offset == 0xFFFFFFFF or cd_size == 0xFFFFFFFF:
        return found
    try:
        with path.open("rb") as fh:
            fh.seek(cd_offset)
            cd_buf = fh.read(min(cd_size, 8 * MB))
    except OSError:
        return found

    pos = 0
    limit = len(cd_buf)
    while pos + 46 <= limit and cd_buf[pos : pos + 4] == b"PK\x01\x02":
        fname_len, extra_len, comment_len = struct.unpack_from("<HHH", cd_buf, pos + 28)
        raw_fn = cd_buf[pos + 46 : pos + 46 + fname_len]
        if b"\\" in raw_fn:
            found.append(raw_fn.decode("utf-8", errors="replace"))
        pos += 46 + fname_len + extra_len + comment_len
    return found


def load_bundle(path: Path) -> tuple[list[VirtualFile], int | None, list[str], str]:
    """Return (files, zip_size_bytes, raw_backslash_entries, unwrapped_prefix)."""
    if path.is_dir():
        vfiles: list[VirtualFile] = []
        for item in sorted(path.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(path).as_posix()
            size = item.stat().st_size
            ext = item.suffix.lower()
            with item.open("rb") as fh:
                head = fh.read(MAX_TEXT_READ_BYTES if ext in TEXT_SCAN_EXTENSIONS else 65536)
            txt = (
                head.decode("utf-8", errors="replace")
                if (ext in TEXT_SCAN_EXTENSIONS and size <= MAX_TEXT_READ_BYTES)
                else None
            )
            vfiles.append(VirtualFile(rel, rel, size, head[:65536], txt))
        return vfiles, None, [], ""

    if path.is_file() and path.suffix.lower() == ".zip":
        zip_size = path.stat().st_size
        raw_backslashes = _scan_raw_zip_backslashes(path)
        entries: list[tuple[str, str, zipfile.ZipInfo]] = []
        total_uncompressed = 0
        with zipfile.ZipFile(path, "r") as zf:
            for zinfo in zf.infolist():
                raw_name = zinfo.filename
                if "\\" in raw_name and raw_name not in raw_backslashes:
                    raw_backslashes.append(raw_name)
                norm = raw_name.replace("\\", "/")
                if norm.endswith("/"):
                    continue
                cleaned = posixpath.normpath(norm)
                if cleaned.startswith("../") or cleaned.startswith("/"):
                    raise ValueError(f"Unsafe ZIP entry path traversal detected: {raw_name}")
                total_uncompressed += zinfo.file_size
                if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED:
                    raise ValueError("ZIP uncompressed payload exceeds 1 GiB safety ceiling.")
                entries.append((cleaned, raw_name, zinfo))

            content_paths = [c for c, _, _ in entries if not c.lower().startswith("__macosx/")]
            top_dirs = {c.split("/", 1)[0] for c in content_paths if "/" in c}
            root_files = [c for c in content_paths if "/" not in c]
            unwrap_prefix = (next(iter(top_dirs)) + "/") if (not root_files and len(top_dirs) == 1) else ""

            vfiles = []
            for cleaned, raw_name, zinfo in sorted(entries, key=lambda x: x[0]):
                rel = cleaned[len(unwrap_prefix) :] if (unwrap_prefix and cleaned.startswith(unwrap_prefix)) else cleaned
                ext = posixpath.splitext(rel)[1].lower()
                read_cap = MAX_TEXT_READ_BYTES if ext in TEXT_SCAN_EXTENSIONS else 65536
                with zf.open(zinfo, "r") as fh:
                    head = fh.read(read_cap)
                txt = (
                    head.decode("utf-8", errors="replace")
                    if (ext in TEXT_SCAN_EXTENSIONS and zinfo.file_size <= MAX_TEXT_READ_BYTES)
                    else None
                )
                vfiles.append(VirtualFile(rel, raw_name, zinfo.file_size, head[:65536], txt))
        return vfiles, zip_size, raw_backslashes, unwrap_prefix.rstrip("/")

    raise ValueError(f"Target '{path}' must be an existing build directory or .zip archive.")
