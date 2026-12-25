"""Zero-dependency binary header inspection for common web game image formats."""

from __future__ import annotations

import struct


def parse_image_dimensions(data: bytes) -> tuple[int, int] | None:
    """Extract (width, height) in pixels from PNG, GIF, JPEG, WebP, or BMP headers."""
    if len(data) < 16:
        return None

    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24 and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
        return (int(width), int(height))

    if data[:6] in (b"GIF87a", b"GIF89a"):
        width, height = struct.unpack("<HH", data[6:10])
        return (int(width), int(height))

    if data[:2] == b"BM" and len(data) >= 26:
        dib_size = struct.unpack("<I", data[14:18])[0]
        if dib_size >= 12:
            if dib_size == 12:
                width, height = struct.unpack("<HH", data[18:22])
            else:
                width, height = struct.unpack("<ii", data[18:26])
                height = abs(height)
            if width > 0 and height > 0:
                return (int(width), int(height))

    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        chunk_type = data[12:16]
        if chunk_type == b"VP8 " and len(data) >= 30:
            if data[23:26] == b"\x9d\x01\x2a":
                raw_w, raw_h = struct.unpack("<HH", data[26:30])
                return (raw_w & 0x3FFF, raw_h & 0x3FFF)
        elif chunk_type == b"VP8L" and len(data) >= 25:
            if data[20] == 0x2F:
                b0, b1, b2, b3 = data[21:25]
                width = 1 + (((b1 & 0x3F) << 8) | b0)
                height = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
                return (int(width), int(height))
        elif chunk_type == b"VP8X" and len(data) >= 30:
            w_minus_1 = int.from_bytes(data[24:27], "little")
            h_minus_1 = int.from_bytes(data[27:30], "little")
            return (w_minus_1 + 1, h_minus_1 + 1)

    if data[:2] == b"\xff\xd8":
        idx = 2
        length = len(data)
        sof_markers = {
            0xC0, 0xC1, 0xC2, 0xC3,
            0xC5, 0xC6, 0xC7,
            0xC9, 0xCA, 0xCB,
            0xCD, 0xCE, 0xCF,
        }
        while idx < length - 8:
            if data[idx] != 0xFF:
                idx += 1
                continue
            while idx < length and data[idx] == 0xFF:
                idx += 1
            if idx >= length:
                break
            marker = data[idx]
            idx += 1
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                continue
            if idx + 2 > length:
                break
            seg_len = struct.unpack(">H", data[idx : idx + 2])[0]
            if seg_len < 2:
                break
            if marker in sof_markers and idx + 7 <= length:
                height, width = struct.unpack(">HH", data[idx + 3 : idx + 7])
                return (int(width), int(height))
            idx += seg_len

    return None
