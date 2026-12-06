"""
gen_font.py - Sinh src/font.h (bitmap font cho OLED) tu font TrueType DejaVu Sans Mono.

Vi sao dung script thay vi chep bang bitmap tren mang: biet ro nguon goc va giay phep
cua font (DejaVu: giay phep Bitstream Vera, cho phep dung/chuyen the), va co the sinh lai
khi muon doi co chu.

Cach chay:  python tools/gen_font.py <duong_dan_DejaVuSansMono.ttf> > src/font.h
Can thu vien Pillow (pip install pillow). Chi chay tren may tinh, KHONG lien quan firmware.

Dinh dang bitmap (theo hang, de doc va de giai thich):
  - Font nho 8x16: moi ky tu 16 byte, moi byte la 1 hang, bit 7 = diem anh ben trai.
  - So to 16x32: moi ky tu 32 hang x 2 byte (byte dau la 8 diem trai).
"""
import sys
from PIL import Image, ImageDraw, ImageFont

_args = [a for a in sys.argv[1:] if not a.startswith("--")]
TTF = _args[0] if _args else "C:/Windows/Fonts/DejaVuSansMono.ttf"
PREVIEW = "--preview" in sys.argv


def render(ch, w, h, size, baseline, gap=0):
    """Ve 1 ky tu vao o w x h, tra ve list hang, moi hang la list 0/1.

    Ve len mot canvas lon truoc, lay khung bao (bbox) cua cac diem anh THAT,
    roi can giua glyph theo chieu ngang trong o w. Chieu doc giu nguyen
    duong chan chu (baseline) de cac ky tu thang hang voi nhau.
    """
    font = ImageFont.truetype(TTF, size)
    W, H = w * 4, h * 2
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    d.fontmode = "1"   # tat khu rang cua: dung hinting cua font cho net chu 1 bit ro rang
    d.text((w, baseline), ch, fill=1, font=font, anchor="ls")
    rows = [[0] * w for _ in range(h)]
    box = img.getbbox()
    if box is None:          # dau cach
        return rows
    x0, _, x1, _ = box
    gw = x1 - x0
    if gw > w - gap:   # gap = so cot trong toi thieu de 2 ky tu canh nhau khong dinh
        raise SystemExit("glyph %r rong %d > %d, giam co chu" % (ch, gw, w - gap))
    dx = (w - gw) // 2 - x0
    for r in range(h):
        for c in range(x0, x1):
            if img.getpixel((c, r)):
                rows[r][c + dx] = 1
    return rows


def degree(w, h, top, size):
    """Ky hieu do (vong tron nho) ve tay de ro net hon ban render."""
    rows = [[0] * w for _ in range(h)]
    pat = ["0110", "1001", "1001", "0110"] if size == 4 else \
          ["001100", "010010", "100001", "100001", "010010", "001100"]
    x0 = (w - len(pat[0])) // 2
    for r, line in enumerate(pat):
        for c, v in enumerate(line):
            rows[top + r][x0 + c] = int(v)
    return rows


def rows_to_bytes(rows):
    out = []
    for row in rows:
        for b in range(0, len(row), 8):
            v = 0
            for i in range(8):
                v = (v << 1) | row[b + i]
            out.append(v)
    return out


def show(ch, rows):
    print("'%s'" % ch, file=sys.stderr)
    for r in rows:
        print("  " + "".join("#" if p else "." for p in r), file=sys.stderr)


small = []
for code in range(32, 127):
    small.append((chr(code), render(chr(code), 8, 16, 14, 12)))
small.append(("deg", degree(8, 16, 2, 4)))            # ma 127 = dau do

BIG_CHARS = "0123456789.- "
SIZE_BIG = 28   # lon nhat ma moi chu so van chua >= 2 cot trong
big = [(c, render(c, 16, 32, SIZE_BIG, 26, gap=2)) for c in BIG_CHARS]

if PREVIEW:
    for ch, rows in small[16:30] + small[33:40] + big:
        show(ch, rows)
    sys.exit(0)

o = []
o.append("/*")
o.append(" * font.h - Bitmap font cho SSD1306. FILE SINH TU DONG boi tools/gen_font.py, khong sua tay.")
o.append(" * Nguon: DejaVu Sans Mono (giay phep Bitstream Vera / DejaVu, cho phep chuyen the).")
o.append(" *")
o.append(" * FONT8X16: ASCII 32..126 va ma 127 = dau do (degree). Moi ky tu 16 byte = 16 hang,")
o.append(" *           bit 7 cua moi byte la diem anh ben trai.")
o.append(" * FONT_BIG: so to 16x32 cho nhiet do, chi gom cac ky tu trong FONT_BIG_CHARS.")
o.append(" *           Moi ky tu 32 hang x 2 byte.")
o.append(" * Luu y: mang de 'static const' nen nam trong flash, khong ton RAM.")
o.append(" */")
o.append("#pragma once")
o.append("#include <stdint.h>")
o.append("")
o.append("#define FONT8X16_FIRST  32")
o.append("#define FONT8X16_LAST   127")
o.append("")
o.append("static const uint8_t FONT8X16[%d][16] = {" % len(small))
for ch, rows in small:
    label = {"\\": "backslash", "deg": "degree"}.get(ch, ch)
    o.append("    { " + ", ".join("0x%02X" % b for b in rows_to_bytes(rows)) + " }, /* %s */" % label)
o.append("};")
o.append("")
o.append('#define FONT_BIG_CHARS  "%s"' % BIG_CHARS)
o.append("")
o.append("static const uint8_t FONT_BIG[%d][64] = {" % len(big))
for ch, rows in big:
    b = rows_to_bytes(rows)
    o.append("    { /* '%s' */" % ch)
    for i in range(0, 64, 16):
        o.append("        " + ", ".join("0x%02X" % x for x in b[i:i + 16]) + ",")
    o.append("    },")
o.append("};")
print("\n".join(o))
