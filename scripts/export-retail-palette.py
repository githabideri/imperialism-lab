#!/usr/bin/env python3
"""Derive the retail 950.BMP DIB palette as JSON (256 RGB triples).

The GOB-extracted 950.BMP (Data/pictenu.gob in the GOG install) carries the
256-entry palette the game used for its map surfaces. This script only reads
the palette entries; the output is written to the art directory OUTSIDE git.
The BMP/DIB format is documented by Microsoft; this is a plain reader.
"""
import json
import struct
import sys

def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "/srv/imperialism-lab-assets/art/pictenu_950.BMP.bmp"
    dst = sys.argv[2] if len(sys.argv) > 2 else "/srv/imperialism-lab-assets/art/palette950.json"
    b = open(src, "rb").read()
    assert b[:2] == b"BM", "not a BMP"
    dib = 14  # DIB follows the 14-byte file header
    hdr_size = struct.unpack_from("<I", b, dib)[0]
    if hdr_size < 40:
        sys.exit(f"unsupported DIB header {hdr_size}")
    bit_count = struct.unpack_from("<H", b, dib + 14)[0]
    if bit_count != 8:
        sys.exit(f"expected 8-bpp, got {bit_count}")
    colors_used = struct.unpack_from("<I", b, dib + 32)[0]
    count = colors_used or 256
    rgb = []
    for i in range(count):
        # RGBQUAD is stored B,G,R,A
        q, g, r, _a = struct.unpack_from("<4B", b, dib + 40 + i * 4)
        rgb.append([r, g, q])
    json.dump(rgb, open(dst, "w"))
    print(f"wrote {len(rgb)} palette entries to {dst}")

if __name__ == "__main__":
    main()
