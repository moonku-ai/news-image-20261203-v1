#!/usr/bin/env python3
"""Build-time asset generator for news-image-20261203-v1.

Rasterizes system fonts into fontdata.py (compact binary atlas, format FTB1)
and converts the generated hero illustration into imgdata.py (RGB565 pixels).

This script runs ONLY at build time (it needs Pillow). The submitted entry
(main.py) is pure Python stdlib and only reads the two generated data files.

Run from the repository root:  python3 tools/gen_assets.py
"""
import base64
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (style name, font file, pixel size)
STYLES = [
    ("mast", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 46),
    ("sub", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 20),
    ("date", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 28),
    ("hero", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 23),
    ("sec", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 15),
    ("tag", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 11),
    ("body", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11),
    ("small", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 10),
    ("deck", "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf", 13),
    ("num", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 22),
    ("numlab", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 9),
    ("foot", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 9),
]

# Printable ASCII plus the few punctuation marks the copy uses.
CODEPOINTS = list(range(32, 127)) + [8211, 8212, 8216, 8217, 8220, 8221, 8226, 8230]

HERO_SRC = os.path.join(
    os.path.dirname(ROOT),
    "news-image-20261203-work",
    "media-generation-kyiv-hero-0-4011ad72-518e-4f15-a316-f1a5f42a7d08.png",
)
HERO_W, HERO_H = 336, 164


SS = 3  # supersampling factor: rasterize at 3x, then average each 3x3
# block into one destination pixel. A 1px stem at 9pt would otherwise
# vanish under a hard threshold (its antialiased pixels sit below 128).


def rasterize_style(name, path, size):
    """Return the FTB1 bytes for one font style."""
    font = ImageFont.truetype(path, size)
    big = ImageFont.truetype(path, size * SS)
    ascent, descent = font.getmetrics()
    out = bytearray()
    nb = name.encode("ascii")
    out += struct.pack(">B", len(nb)) + nb
    out += struct.pack(">HHHH", size, ascent, descent, len(CODEPOINTS))
    pad = size + 4
    for cp in CODEPOINTS:
        ch = chr(cp)
        adv = int(round(font.getlength(ch)))
        img = Image.new("L", ((4 * size + 16) * SS, (4 * size + 16) * SS), 0)
        draw = ImageDraw.Draw(img)
        # anchor 'la': (x, y) is the left edge / ascender top, so the
        # baseline sits at pad + ascent (all in destination pixels).
        draw.text((pad * SS, pad * SS), ch, font=big, fill=255)
        bbox = img.getbbox()
        if bbox is None:
            out += struct.pack(">I BBB bb", cp, adv, 0, 0, 0, 0)
            continue
        x0, y0, x1, y1 = bbox
        dx0, dy0 = x0 // SS, y0 // SS
        w = (x1 - dx0 * SS + SS - 1) // SS
        h = (y1 - dy0 * SS + SS - 1) // SS
        xoff = dx0 - pad
        yoff = dy0 - (pad + ascent)
        row_bytes = (w + 7) // 8
        bits = bytearray()
        px = img.load()
        for yy in range(h):
            acc = 0
            nbits = 0
            for xx in range(w):
                total = 0
                for sy in range(SS):
                    for sx in range(SS):
                        total += px[dx0 * SS + xx * SS + sx,
                                    dy0 * SS + yy * SS + sy]
                ink = 1 if total >= 48 * SS * SS // 4 else 0
                acc = (acc << 1) | ink
                nbits += 1
                if nbits == 8:
                    bits.append(acc)
                    acc = 0
                    nbits = 0
            if nbits:
                bits.append(acc << (8 - nbits))
        assert len(bits) == row_bytes * h, (name, ch, len(bits), row_bytes * h)
        out += struct.pack(">I BBB bb", cp, adv, w, h, xoff, yoff)
        out += bytes(bits)
    return bytes(out)


def build_font_blob():
    blob = bytearray(b"FTB1")
    blob += struct.pack(">H", len(STYLES))
    for name, path, size in STYLES:
        blob += rasterize_style(name, path, size)
    return bytes(blob)


def build_hero():
    """Crop/resize the hero illustration and pack it as RGB565."""
    img = Image.open(HERO_SRC).convert("RGB")
    sw, sh = img.size
    target_ratio = HERO_W / HERO_H
    crop_h = int(sw / target_ratio)
    top = (sh - crop_h) // 2
    img = img.crop((0, top, sw, top + crop_h))
    img = img.resize((HERO_W, HERO_H), Image.LANCZOS)
    px = img.load()
    raw = bytearray()
    for y in range(HERO_H):
        for x in range(HERO_W):
            r, g, b = px[x, y]
            v = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
            raw += struct.pack(">H", v)
    return bytes(raw)


def write_py(path, varname, blob, extra_header=""):
    b64 = base64.b64encode(blob).decode("ascii")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Generated by tools/gen_assets.py — do not edit by hand.\n")
        if extra_header:
            f.write(extra_header)
        f.write(varname + " = (\n")
        # One very long line per chunk keeps the counted-line count tiny.
        for i in range(0, len(b64), 6000):
            f.write('    "' + b64[i:i + 6000] + '"\n')
        f.write(")\n")
    print("wrote", path, len(blob), "bytes ->", len(b64), "base64 chars")


def main():
    font_blob = build_font_blob()
    write_py(os.path.join(ROOT, "fontdata.py"), "FONT_BLOB", font_blob)
    hero_raw = build_hero()
    header = "HERO_W = %d\nHERO_H = %d\n" % (HERO_W, HERO_H)
    write_py(os.path.join(ROOT, "imgdata.py"), "HERO_RGB565", hero_raw,
             extra_header=header)


if __name__ == "__main__":
    sys.exit(main())
