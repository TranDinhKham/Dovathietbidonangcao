"""
model_3d.py - Mo hinh 3D cho 2 module cam vao header: GY-906 (J3) va OLED SSD1306 0.96" (J4).

Thu vien KiCad khong co san 2 module nay, nen script tu dung mo hinh bang cac khoi hop /
hinh tru (file VRML .wrl), roi gan vao footprint J3, J4 trong do_nhiet.kicad_pcb.
Mo hinh chi de HINH DUNG (kich thuoc gan dung theo module thuong ban), khong dung de gia cong.

Cach cam (theo README, muc "Bo tri"):
  - GY-906 (J3): DUNG THANG, mat co cam bien nhin ra MEP DUOI mach. Module phai han
    HEADER DUC CONG 90 do.
  - OLED (J4): NAM NGANG song song mach, cao ~11 mm, man hinh huong len. Module han
    header duc THANG (loai kem theo khi mua). Day chan o mep Nam (phia cam bien).
  - Man OLED hien dung trang do cua firmware (dung font trong src/font.h).

Chay (khong can mo KiCad, dung Python nao cung duoc; DONG file .kicad_pcb trong KiCad truoc):
    python scripts\\model_3d.py
Chay lai bao nhieu lan cung duoc: script xoa mo hinh cu cua no roi gan lai.
Xem: mo PCB Editor -> View -> 3D Viewer (Alt+3).
"""
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(HW))
PCB = os.path.join(HW, "do_nhiet.kicad_pcb")
OUT_DIR = os.path.join(HW, "3d")
FONT_H = os.path.join(ROOT, "src", "font.h")
SSD1306_C = os.path.join(ROOT, "src", "ssd1306.c")

# ============================================================ hinh hoc chung (mm)
# He toa do mo hinh = he toa do footprint PinSocket_1x04 (chua xoay):
#   goc = chan 1, cac chan 2..4 nam theo -Y (moi chan 2.54 mm), Z huong len khoi mat mach.
# KiCad tu xoay mo hinh theo footprint: J3 (xoay 90) va J4 (xoay -90) deu co huong -X
# cua mo hinh la: J3 -> ra mep duoi mach (mat cam bien), J4 -> ve phia Bac (than OLED).
PITCH = 2.54
YC = -1.5 * PITCH            # tam day 4 chan
SOCKET_TOP = 8.5             # chieu cao than header cai 1x04 (mo hinh KiCad)
Z_BEND = 11.0                # do cao doan chan duc cong 90 do
X_BACK = -3.0                # mat sau PCB module (phia header)
PIN_EDGE = 1.5               # tam lo chan cach mep PCB module

# Mau (r, g, b)
BLUE_PCB = (0.05, 0.22, 0.55)
BLACK = (0.08, 0.08, 0.08)
GOLD = (0.85, 0.68, 0.25)
SILVER = (0.78, 0.78, 0.80)
GLASS = (0.02, 0.02, 0.03)
ORANGE = (0.80, 0.45, 0.10)
WHITE = (0.92, 0.92, 0.90)


class Mesh:
    """Gom cac mat cung mau vao mot Shape VRML."""

    def __init__(self):
        self.parts = {}   # (mau, phat sang) -> (diem, mat)

    def _get(self, color, emissive):
        return self.parts.setdefault((color, emissive), ([], []))

    def poly(self, pts, outward, color, emissive=False):
        """Them mot da giac phang. 'outward' = huong phap tuyen mong muon (de sap thu tu dinh)."""
        ax, ay, az = (pts[1][i] - pts[0][i] for i in range(3))
        bx, by, bz = (pts[2][i] - pts[0][i] for i in range(3))
        n = (ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx)
        if sum(n[i] * outward[i] for i in range(3)) < 0:
            pts = pts[::-1]
        verts, faces = self._get(color, emissive)
        base = len(verts)
        verts.extend(pts)
        faces.append(list(range(base, base + len(pts))))

    def box(self, x0, x1, y0, y1, z0, z1, color, emissive=False):
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        z0, z1 = sorted((z0, z1))
        P = lambda x, y, z: (x, y, z)
        self.poly([P(x0, y0, z0), P(x0, y1, z0), P(x0, y1, z1), P(x0, y0, z1)], (-1, 0, 0), color, emissive)
        self.poly([P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)], (1, 0, 0), color, emissive)
        self.poly([P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)], (0, -1, 0), color, emissive)
        self.poly([P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y1, z1)], (0, 1, 0), color, emissive)
        self.poly([P(x0, y0, z0), P(x1, y0, z0), P(x1, y1, z0), P(x0, y1, z0)], (0, 0, -1), color, emissive)
        self.poly([P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)], (0, 0, 1), color, emissive)

    def cyl_x(self, xa, xb, y, z, r, color, n=32):
        """Hinh tru nam doc truc X, tu xa toi xb."""
        ring = [(y + r * math.cos(2 * math.pi * k / n), z + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
        for k in range(n):
            (y1, z1), (y2, z2) = ring[k], ring[(k + 1) % n]
            mid = 2 * math.pi * (k + 0.5) / n
            self.poly([(xa, y1, z1), (xb, y1, z1), (xb, y2, z2), (xa, y2, z2)], (0, math.cos(mid), math.sin(mid)), color)
        lo, hi = sorted((xa, xb))
        self.poly([(lo, yy, zz) for yy, zz in ring], (-1, 0, 0), color)
        self.poly([(hi, yy, zz) for yy, zz in ring], (1, 0, 0), color)

    def write_wrl(self, path):
        # Don vi VRML cua KiCad: 1 don vi = 0.1 inch = 2.54 mm
        s = 1 / 2.54
        out = ["#VRML V2.0 utf8", "# Sinh boi scripts/model_3d.py - khong sua tay", ""]
        for (color, emissive), (verts, faces) in self.parts.items():
            em = color if emissive else (0, 0, 0)
            out.append("Shape {")
            out.append("  appearance Appearance { material Material {")
            out.append("    diffuseColor %.3f %.3f %.3f" % color)
            out.append("    emissiveColor %.3f %.3f %.3f" % em)
            out.append("    specularColor 0.2 0.2 0.2  shininess 0.3  ambientIntensity 0.3")
            out.append("  } }")
            out.append("  geometry IndexedFaceSet {")
            out.append("    solid FALSE  creaseAngle 0.6")
            out.append("    coord Coordinate { point [")
            out.append(",\n".join("      %.4f %.4f %.4f" % (x * s, y * s, z * s) for x, y, z in verts))
            out.append("    ] }")
            out.append("    coordIndex [")
            out.append(",\n".join("      " + ", ".join(map(str, f)) + ", -1" for f in faces))
            out.append("    ]")
            out.append("  }")
            out.append("}")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(out) + "\n")


def right_angle_header(m):
    """Header duc cong 90 do han tren module: doan dung cam vao header cai, doan ngang
    xuyen qua PCB module, than nhua den ap vao mat sau module."""
    for i in range(4):
        y = -i * PITCH
        m.box(-0.32, 0.32, y - 0.32, y + 0.32, SOCKET_TOP - 6.0, Z_BEND + 0.32, GOLD)     # doan dung
        m.box(X_BACK - 2.0, 0.32, y - 0.32, y + 0.32, Z_BEND - 0.32, Z_BEND + 0.32, GOLD)  # doan ngang
    m.box(X_BACK, -0.6, PITCH / 2, YC * 2 - PITCH / 2, Z_BEND - 1.27, Z_BEND + 1.27, BLACK)


def module_pcb(m, width, height, thick, color):
    """PCB module dung thang. Tra ve (x mat truoc, z mep duoi)."""
    z0 = Z_BEND - PIN_EDGE
    xf = X_BACK - thick
    m.box(xf, X_BACK, YC - width / 2, YC + width / 2, z0, z0 + height, color)
    for i in range(4):                                     # moi han o mat truoc
        y = -i * PITCH
        m.cyl_x(xf, xf - 0.35, y, Z_BEND, 0.8, SILVER, n=12)
    return xf, z0


# ============================================================ GY-906 (MLX90614)
def build_gy906():
    m = Mesh()
    right_angle_header(m)
    xf, z0 = module_pcb(m, 11.5, 17.0, 1.6, BLUE_PCB)
    # Cam bien MLX90614 vo TO-39: vanh 9.1 mm, than 8.2 mm, cua so loc hong ngoai o dinh
    zc = z0 + 11.3
    m.cyl_x(xf, xf - 0.6, YC, zc, 4.55, SILVER)
    m.cyl_x(xf - 0.6, xf - 4.2, YC, zc, 4.1, SILVER)
    m.cyl_x(xf - 4.2, xf - 4.25, YC, zc, 1.8, GLASS)
    # Linh kien dan nho: on ap 3.3 V (SOT-23), 2 dien tro keo len, 1 tu
    m.box(xf, xf - 1.1, YC + 1.0, YC + 3.9, z0 + 3.2, z0 + 4.8, BLACK)
    m.box(xf, xf - 0.5, YC - 1.0, YC - 2.6, z0 + 3.4, z0 + 4.2, BLACK)
    m.box(xf, xf - 0.5, YC - 3.0, YC - 4.6, z0 + 3.4, z0 + 4.2, BLACK)
    m.box(xf, xf - 0.6, YC + 0.8, YC - 0.8, z0 + 5.4, z0 + 6.2, (0.6, 0.45, 0.3))
    return m


# ============================================================ OLED SSD1306 0.96"
def load_fonts():
    src = open(FONT_H, encoding="utf-8").read()
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)      # bo chu thich (co ky tu { } ben trong)

    def table(name):
        body = re.search(r"%s\[\d+\]\[\d+\]\s*=\s*\{(.*?)\n\s*\};" % name, src, re.S).group(1)
        rows = re.findall(r"\{([^}]*)\}", body)
        return [[int(v, 16) for v in r.split(",") if v.strip()] for r in rows]

    big_chars = re.search(r'#define FONT_BIG_CHARS\s+"([^"]*)"', src).group(1)
    return table("FONT8X16"), table("FONT_BIG"), big_chars


def oled_frame():
    """Ve lai trang do (draw_measure_page trong src/main.c) vao bo dem 128x64."""
    small, big, big_chars = load_fonts()
    fb = [[False] * 128 for _ in range(64)]

    def px(x, y):
        if 0 <= x < 128 and 0 <= y < 64:
            fb[y][x] = True

    def text(x, y, s):
        for ch in s:
            c = ord(ch) if 32 <= ord(ch) <= 127 else ord("?")
            g = small[c - 32]
            for row in range(16):
                for col in range(8):
                    if (g[row] >> (7 - col)) & 1:
                        px(x + col, y + row)
            x += 8
        return x

    def big_text(x, y, s):
        for ch in s:
            if ch in big_chars:
                g = big[big_chars.index(ch)]
                for row in range(32):
                    bits = (g[row * 2] << 8) | g[row * 2 + 1]
                    for col in range(16):
                        if (bits >> (15 - col)) & 1:
                            px(x + col, y + row)
            x += 16
        return x

    DEG = "\x7f"
    text(0, 0, "STA 192.168.1.23")
    x = big_text(0, 16, "36.5")
    text(x, 20, DEG + "C")
    text(0, 48, "Amb 28.1" + DEG + "C")
    return fb


def firmware_flips_oled():
    """Doc lenh khoi tao trong src/ssd1306.c: 0xA1 + 0xC8 = hinh dung chieu khi day chan o
    PHIA TREN man hinh (mac dinh module); 0xA0 + 0xC0 = lat 180 do."""
    code = re.sub(r"/\*.*?\*/", "", open(SSD1306_C, encoding="utf-8").read(), flags=re.S)
    return re.search(r"\b0xA0\s*,", code) is not None and re.search(r"\b0xC0\s*,", code) is not None


OLED_SPACER = 2.5            # than nhua cua header duc thang (giua header cai va PCB OLED)
OLED_PIN_EDGE = 1.6          # tam day chan cach mep PCB OLED


def build_oled():
    """OLED NAM NGANG: han header duc THANG o mat sau, cam vao J4 -> PCB OLED song song mach,
    mat kinh huong len. Trong he toa do mo hinh, module nam ve phia -X tinh tu day chan
    (= phia Bac tren mach, vi J4 xoay -90 do); day chan o mep tren cua man hinh."""
    m = Mesh()
    zb = SOCKET_TOP + OLED_SPACER          # mat duoi PCB OLED
    t = 1.2                                # day PCB OLED
    zt = zb + t
    x_top = OLED_PIN_EDGE                  # mep PCB phia day chan (mep "tren" cua man hinh)
    x_bot = x_top - 27.8
    w = 27.3
    # Header duc thang: chan cam vao J4, than nhua, chan nho len khoi mat tren PCB OLED
    for i in range(4):
        y = -i * PITCH
        m.box(-0.32, 0.32, y - 0.32, y + 0.32, SOCKET_TOP - 6.0, zt + 1.0, GOLD)
        m.box(-0.9, 0.9, y - 0.9, y + 0.9, zt, zt + 0.4, SILVER)       # moi han
    m.box(-1.27, 1.27, PITCH / 2, YC * 2 - PITCH / 2, SOCKET_TOP, zb, BLACK)
    # PCB OLED
    m.box(x_bot, x_top, YC - w / 2, YC + w / 2, zb, zt, BLUE_PCB)
    # Tam kinh 26.7 x 19.26 x 1.4 mm, cach mep phia chan 4.4 mm
    g_top = x_top - 4.4
    g_bot = g_top - 19.26
    zg = zt + 1.4
    m.box(g_bot, g_top, YC - 13.35, YC + 13.35, zt, zg, GLASS)
    # Cap FPC mau cam vat qua mep kinh xa day chan
    m.box(g_bot - 0.8, g_bot, YC - 6.0, YC + 6.0, zt, zg + 0.05, ORANGE)
    # Vung hien thi 128 x 64 diem, buoc 0.17 mm, cach mep kinh phia chan 2.6 mm.
    # Firmware 0xA1 + 0xC8: hang 0 sat day chan (+X), cot 0 o +Y. Firmware 0xA0 + 0xC0: xoay 180 do.
    p = 0.17
    x_aa = g_top - 2.6
    flip = firmware_flips_oled()
    fb = oled_frame()
    zs = zg + 0.02
    h = p * 0.45
    for py in range(64):
        for pxl in range(128):
            if fb[py][pxl]:
                r, c = (63 - py, 127 - pxl) if flip else (py, pxl)   # vi tri diem tren mat kinh
                x = x_aa - (r + 0.5) * p
                y = YC - (c - 63.5) * p
                m.poly([(x - h, y - h, zs), (x + h, y - h, zs), (x + h, y + h, zs), (x - h, y + h, zs)],
                       (0, 0, 1), WHITE, emissive=True)
    # 4 lo bat vit o goc (cham den tren mat PCB)
    for dx in (x_top - 2.0, x_bot + 2.0):
        for dy in (-11.65, 11.65):
            m.box(dx - 0.9, dx + 0.9, YC + dy - 0.9, YC + dy + 0.9, zt, zt + 0.02, BLACK)
    return m


# ============================================================ gan vao footprint
MODELS = {
    "J3": "gy906_dung.wrl",
    "J4": "oled_ssd1306_096_dung.wrl",
}


def model_block(fname):
    return ("\t\t(model \"${KIPRJMOD}/3d/%s\"\n"
            "\t\t\t(offset\n\t\t\t\t(xyz 0 0 0)\n\t\t\t)\n"
            "\t\t\t(scale\n\t\t\t\t(xyz 1 1 1)\n\t\t\t)\n"
            "\t\t\t(rotate\n\t\t\t\t(xyz 0 0 0)\n\t\t\t)\n"
            "\t\t)\n" % fname)


def attach(pcb_text):
    # Xoa cac khoi model do script nay them lan truoc
    pcb_text = re.sub(r"\t\t\(model \"\$\{KIPRJMOD\}/3d/[^\"]+\"\n(?:\t\t\t[^\n]*\n)*?\t\t\)\n", "", pcb_text)
    for ref, fname in MODELS.items():
        i = pcb_text.find('(property "Reference" "%s"' % ref)
        if i < 0:
            raise SystemExit("Khong thay footprint " + ref)
        start = pcb_text.rfind("\n\t(footprint ", 0, i)
        end = pcb_text.find("\n\t)\n", i)          # dong ')' ket thuc footprint
        assert start < i < end
        pcb_text = pcb_text[:end + 1] + model_block(fname) + pcb_text[end + 1:]
    return pcb_text


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    build_gy906().write_wrl(os.path.join(OUT_DIR, MODELS["J3"]))
    build_oled().write_wrl(os.path.join(OUT_DIR, MODELS["J4"]))
    with open(PCB, encoding="utf-8", newline="") as f:
        txt = f.read()
    crlf = "\r\n" in txt                       # file KiCad tren Windows dung CRLF
    new = attach(txt.replace("\r\n", "\n"))
    if crlf:
        new = new.replace("\n", "\r\n")
    if new != txt:
        with open(PCB, "w", encoding="utf-8", newline="") as f:
            f.write(new)
    print("Da sinh", ", ".join(MODELS.values()), "trong", OUT_DIR)
    print("Da gan mo hinh vao J3 (GY-906) va J4 (OLED) trong", PCB)
