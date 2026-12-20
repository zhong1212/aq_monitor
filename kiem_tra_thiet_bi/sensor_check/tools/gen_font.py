import sys
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SIZES = [("f16", 8, 16, 13), ("f24", 12, 24, 20), ("f40", 20, 40, 33)]
CHARS = [chr(c) for c in range(32, 127)]


def glyph_rows(font, ch, w, h):
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    asc, desc = font.getmetrics()
    top = (h - (asc + desc)) // 2
    left, _, right, _ = d.textbbox((0, 0), ch, font=font)
    x = (w - (right - left)) // 2 - left
    d.text((x, top), ch, font=font, fill=255)
    bpr = (w + 7) // 8
    out = []
    for y in range(h):
        row = [0] * bpr
        for xx in range(w):
            if img.getpixel((xx, y)) >= 110:
                row[xx // 8] |= 0x80 >> (xx % 8)
        out.extend(row)
    return out


def main(path):
    lines = ["#pragma once", "#include <stdint.h>", "",
             "typedef struct { uint8_t w; uint8_t h; const uint8_t *data; } lcd_font_t;", ""]
    for name, w, h, size in SIZES:
        font = ImageFont.truetype(FONT, size)
        data = []
        for ch in CHARS:
            data.extend(glyph_rows(font, ch, w, h))
        body = ",".join(str(b) for b in data)
        lines.append(f"static const uint8_t {name}_data[{len(data)}] = {{{body}}};")
        lines.append(f"static const lcd_font_t {name} = {{ {w}, {h}, {name}_data }};")
        lines.append("")
    open(path, "w").write("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1])
