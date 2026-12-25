from __future__ import annotations

import struct

from h5_ship_preflight.image_probe import parse_image_dimensions


def test_parse_gif_bmp_jpeg_and_webp_headers() -> None:
    gif = b"GIF89a" + struct.pack("<HH", 320, 180) + b"\x00" * 16
    assert parse_image_dimensions(gif) == (320, 180)

    bmp = b"BM" + struct.pack("<IHHI", 54, 0, 0, 54) + struct.pack("<Iii", 40, 512, -256) + b"\x00" * 24
    assert parse_image_dimensions(bmp) == (512, 256)

    # Minimal JPEG with SOF0 (0xFFC0)
    sof0 = b"\xff\xc0\x00\x11\x08" + struct.pack(">HH", 720, 1280) + b"\x03" + b"\x00" * 9
    jpeg = b"\xff\xd8\xff\xe0\x00\x04\x00\x00" + sof0 + b"\xff\xd9"
    assert parse_image_dimensions(jpeg) == (1280, 720)

    # WebP VP8X extended header (width-1 at 24..27, height-1 at 27..30)
    w_m1 = (1920 - 1).to_bytes(3, "little")
    h_m1 = (1080 - 1).to_bytes(3, "little")
    webp = b"RIFF" + struct.pack("<I", 22) + b"WEBPVP8X" + struct.pack("<I", 10) + b"\x00\x00\x00\x00" + w_m1 + h_m1
    assert parse_image_dimensions(webp) == (1920, 1080)
