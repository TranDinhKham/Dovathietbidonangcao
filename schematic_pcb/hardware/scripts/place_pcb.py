"""
place_pcb.py - Buoc 2: dat linh kien, vien mach, vung cam anten, do dong GND, luat thiet ke.

MACH MOT MAT (tu gia cong):
  - Dong chi o mat DUOI (B.Cu). Linh kien dan (SMD) nam o mat duoi, cung mat voi dong.
  - Linh kien cam (header, nut) nam o mat tren, chan han o mat duoi.
  - Lop F.Cu CHI dung lam "ban do day cau": via = khuy (lo khoan), track F.Cu = day cau
    o mat tren. F.Cu khong dem di an mon.

Chay (DONG file .kicad_pcb trong KiCad truoc):
    "D:\\KiCad\\bin\\python.exe" hardware\\scripts\\place_pcb.py

KHONG di day tin hieu. Script chi dat linh kien va thiet lap.
"""
import os
import sys

import pcbnew
from pcbnew import FromMM, VECTOR2I

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
PCB = os.path.join(HW, "do_nhiet.kicad_pcb")

W, H, R_CORNER = 62.0, 64.0, 3.0          # kich thuoc mach (mm)
UX, UY = 31.0, 13.1                        # tam module: mep tren module trung mep mach

def P(x, y):
    return VECTOR2I(FromMM(x), FromMM(y))


def mm(v):
    return pcbnew.ToMM(v)


# ------------------------------------------------------------ xoa do cu cua script
def strip_old(path):
    """Xoa vien mach / vung / chu do script tao lan truoc (de chay lai nhieu lan).
    Chay trong TIEN TRINH RIENG: sau Remove(), wrapper SWIG cua KiCad 9 doi khi hong."""
    b = pcbnew.LoadBoard(path)
    zones = [b.GetArea(i) for i in range(b.GetAreaCount())]
    drawings = list(b.GetDrawings())
    for z in zones:
        if z.GetZoneName() in ("GND_BOT", "KEEPOUT_ANTEN"):
            b.Remove(z)
    for d in drawings:
        if d.GetLayer() == pcbnew.Edge_Cuts or (isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.F_SilkS):
            b.Remove(d)
    pcbnew.SaveBoard(path, b)


if len(sys.argv) > 1 and sys.argv[1] == "--strip":
    strip_old(PCB)
    sys.exit(0)

import subprocess
subprocess.run([sys.executable, os.path.abspath(__file__), "--strip"], check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
board = pcbnew.LoadBoard(PCB)

# ------------------------------------------------------------ vien mach bo goc
def edge_line(a, b):
    s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
    s.SetLayer(pcbnew.Edge_Cuts)
    s.SetStart(P(*a))
    s.SetEnd(P(*b))
    s.SetWidth(FromMM(0.1))
    board.Add(s)


def edge_arc(start, mid, end):
    s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
    s.SetLayer(pcbnew.Edge_Cuts)
    s.SetArcGeometry(P(*start), P(*mid), P(*end))
    s.SetWidth(FromMM(0.1))
    board.Add(s)


r = R_CORNER
k = r * (1 - 0.70710678)
edge_line((r, 0), (W - r, 0))
edge_line((W, r), (W, H - r))
edge_line((W - r, H), (r, H))
edge_line((0, H - r), (0, r))
edge_arc((W - r, 0), (W - k, k), (W, r))
edge_arc((W, H - r), (W - k, H - k), (W - r, H))
edge_arc((r, H), (k, H - k), (0, H - r))
edge_arc((0, r), (k, k), (r, 0))

# ------------------------------------------------------------ dat linh kien
FP = {fp.GetReference(): fp for fp in board.GetFootprints()}


def pad_pos(fp, num):
    ps = [p for p in fp.Pads() if p.GetNumber() == num]
    xs = sum(mm(p.GetPosition().x) for p in ps) / len(ps)
    ys = sum(mm(p.GetPosition().y) for p in ps) / len(ps)
    return xs, ys


def place(ref, x, y, bottom, angle=0.0):
    fp = FP[ref]
    if fp.IsFlipped() != bottom:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    # KiCad: footprint lat sang mat duoi (LEFT_RIGHT) co goc "tu nhien" la 180 do
    fp.SetOrientationDegrees((angle + 180) % 360 if bottom else angle)
    fp.SetPosition(P(x, y))
    return fp


DIRS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}


def place2(ref, x, y, bottom, pad, direction):
    """Linh kien 2 chan: xoay sao cho 'pad' nam ve phia 'direction' (N/S/E/W) so voi tam."""
    dx, dy = DIRS[direction]
    for ang in (0, 90, 180, 270):
        fp = place(ref, x, y, bottom, ang)
        px, py = pad_pos(fp, pad)
        if (px - x) * dx + (py - y) * dy > 0.5:
            return fp
    raise SystemExit(f"Khong xoay duoc {ref}")


BOT, TOP = True, False

# --- Module ESP32-C3 (mat duoi), anten huong len mep tren
u1 = place("U1", UX, UY, BOT, 0)
x1, _ = pad_pos(u1, "1")
assert x1 > UX, "Sau khi lat, chan 1 (3V3) phai o ben phai (nhin tu tren)"

# --- Cong Micro-USB J1 (mat duoi), mieng cong quay ra mep TRAI
#     Footprint goc: mieng cong o phia +y, mep mach o y = +2.6875 (chu "PCB Edge").
EDGE_OFF = 2.6875
for ang in (0, 90, 180, 270):
    j1 = place("J1", 10, 14, BOT, ang)
    sig = [pad_pos(j1, n) for n in "12345"]
    shell = [mm(p.GetPosition().x) for p in j1.Pads() if p.GetNumber() == "6"]
    # mieng cong quay tay (W): chan tin hieu nam ben phai (x lon hon) so voi tam
    if all(s[0] > 10 + 0.5 for s in sig):
        break
dpy = (pad_pos(j1, "3")[1] + pad_pos(j1, "2")[1]) / 2 - 14
place("J1", EDGE_OFF, 14 - dpy + 0.75 + 0.1, BOT, ang)   # cap D+/D- ngang tam chan 13/14
dp, dm, vb = pad_pos(j1, "3"), pad_pos(j1, "2"), pad_pos(j1, "1")
usb_order_ok = dp[1] < dm[1] < vb[1]

# --- Nguon
place2("C1", 12.0, 21.2, BOT, "1", "W")          # +5V phia Tay, GND phia Dong
u2 = None
for ang in (0, 90, 180, 270):
    u2 = place("U2", 8.5, 27.5, BOT, ang)
    vi, gnd = pad_pos(u2, "3"), pad_pos(u2, "1")
    # hang chan (VI, GND) quay len tren (phia J1), tab VO quay xuong (phia duong 3V3)
    if vi[1] < 27.5 - 1 and gnd[1] < 27.5 - 1:
        break
place2("C2", 5.5, 34.5, BOT, "1", "E")
place2("C3", 10.5, 34.5, BOT, "1", "E")
place2("R3", 3.5, 39.0, BOT, "1", "N")
place2("D1", 3.5, 43.0, BOT, "2", "N")          # anode len tren

# --- UART + LED WiFi (ben trai module)
place("J6", 16.2, 19.5, TOP, 0)                  # chan 1 (GND) tren cung, xuong duoi
place2("R8", 20.5, 24.5, BOT, "1", "N")
place2("D2", 20.5, 28.5, BOT, "2", "N")

# --- Duoi module: dien tro keo len / tu EN, nut RESET, BOOT
place2("R7", 24.5, 24.0, BOT, "2", "N")          # IO2 o tren, 3V3 o duoi
place2("C6", 30.5, 24.0, BOT, "1", "N")          # EN o tren, GND o duoi
place2("R4", 33.5, 24.0, BOT, "2", "N")          # EN o tren
place2("R6", 36.5, 24.0, BOT, "2", "N")          # IO8 o tren
place2("R5", 39.5, 24.0, BOT, "2", "N")          # IO9 o tren
place("SW1", 29.0, 28.5, TOP, 0)                 # RESET
place("SW2", 40.5, 28.5, TOP, 0)                 # BOOT

# --- Tu 3V3 sat chan 1 cua module (ben phai, ngay duoi vung cam anten)
x_c = UX + 9.5 + 1.04 + 0.6 + 0.75
place2("C5", x_c, UY - 5.85, BOT, "1", "W")      # 100 nF, ngang chan 1 (sat vung cam anten)
place2("C4", x_c, UY - 3.8, BOT, "1", "W")       # 10 uF, ngay duoi C5 (SDA ne xuong mot chut)

# --- Ngoai vi (phia duoi mach)
place("SW3", 39.0, 40.0, TOP, 0)                 # HOLD
place("SW4", 48.5, 40.0, TOP, 0)                 # MODE
# J4 OLED: chan 1 (GND) phia Dong, day chan chay sang Tay -> mat co chu huong len tren (Bac)
place("J4", 34.81, 51.0, TOP, 270)
place2("C8", 32.27, 48.0, BOT, "1", "S")
# J3 GY-906: chan 1 (VIN) phia Tay, day chan chay sang Dong -> mat co chu huong ra mep duoi
place("J3", 27.19, 59.0, TOP, 90)
place2("C7", 27.19, 56.0, BOT, "1", "S")
place("J5", 59.5, 47.5, TOP, 0)
place2("R2", 54.5, 50.5, BOT, "1", "E")          # SCL
place2("R1", 54.5, 53.5, BOT, "1", "E")          # SDA

# --- Lo vit M3
for ref, (hx, hy) in zip(("H1", "H2", "H3", "H4"), ((3.5, 3.5), (W - 3.5, 3.5), (3.5, H - 3.5), (W - 3.5, H - 3.5))):
    place(ref, hx, hy, TOP, 0)

# ------------------------------------------------------------ pad GND day module: lo de han tu mat tren
EPAD_HOLE_DRILL, EPAD_HOLE_SIZE = 1.2, 2.2
all_pads = [u1.Pads()[i] for i in range(len(u1.Pads()))]
tiny = [p for p in all_pads if p.GetNumber() == "19" and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
        and mm(p.GetDrillSize().x) < 0.5]
epad = next(p for p in all_pads if p.GetNumber() == "19" and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD)
have_hole = any(p.GetNumber() == "19" and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
                and mm(p.GetDrillSize().x) >= 0.5 for p in all_pads)
for p in tiny:
    u1.Remove(p)
removed = len(tiny)
if not have_hole:
    h = pcbnew.PAD(u1)
    h.SetNumber("19")
    h.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
    h.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
    h.SetSize(VECTOR2I(FromMM(EPAD_HOLE_SIZE), FromMM(EPAD_HOLE_SIZE)))
    h.SetDrillSize(VECTOR2I(FromMM(EPAD_HOLE_DRILL), FromMM(EPAD_HOLE_DRILL)))
    h.SetLayerSet(pcbnew.PAD.PTHMask())
    u1.Add(h)
    h.SetPosition(epad.GetPosition())
    h.SetNet(epad.GetNet())

# ------------------------------------------------------------ vung cam duoi anten (ca 2 lop)
def poly_zone(pts, layers):
    z = pcbnew.ZONE(board)
    ls = pcbnew.LSET()
    for l in layers:
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    ol = z.Outline()
    ol.NewOutline()
    for x, y in pts:
        ol.Append(FromMM(x), FromMM(y))
    return z


# Theo footprint KiCad (ve theo datasheet): vung cam = vung anten module (18 mm)
# mo rong 5.25 mm moi ben, tu mep tren mach xuong y = UY - 6.85.
KO_X1, KO_X2, KO_Y2 = UX - 14.25, UX + 14.25, UY - 6.85
ko = poly_zone([(KO_X1, -1), (KO_X2, -1), (KO_X2, KO_Y2), (KO_X1, KO_Y2)], [pcbnew.F_Cu, pcbnew.B_Cu])
ko.SetIsRuleArea(True)
ko.SetZoneName("KEEPOUT_ANTEN")
ko.SetDoNotAllowCopperPour(True)
ko.SetDoNotAllowTracks(True)
ko.SetDoNotAllowVias(True)
ko.SetDoNotAllowPads(True)
ko.SetDoNotAllowFootprints(False)
board.Add(ko)

# ------------------------------------------------------------ do dong GND mat duoi
gnd_net = board.FindNet("GND")
gz = poly_zone([(0, 0), (W, 0), (W, H), (0, H)], [pcbnew.B_Cu])
gz.SetZoneName("GND_BOT")
gz.SetNet(gnd_net)
gz.SetLocalClearance(FromMM(0.5))
gz.SetMinThickness(FromMM(0.5))
gz.SetThermalReliefGap(FromMM(0.5))
gz.SetThermalReliefSpokeWidth(FromMM(0.8))
gz.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
gz.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
board.Add(gz)

# ------------------------------------------------------------ luat thiet ke (tu an mon)
ds = board.GetDesignSettings()
ds.m_TrackMinWidth = FromMM(0.4)
ds.m_MinClearance = FromMM(0.4)
ds.m_CopperEdgeClearance = FromMM(0.5)
ds.m_HoleClearance = FromMM(0.4)
ds.m_HoleToHoleMin = FromMM(0.5)
ds.m_ViasMinSize = FromMM(1.6)
ds.m_ViasMinAnnularWidth = FromMM(0.25)   # lo vo Micro-USB (thu vien) co vanh 0.29 mm
ds.m_MinThroughDrill = FromMM(0.6)
ds.m_MinConn = FromMM(0.4)

ns = ds.m_NetSettings
dflt = ns.GetDefaultNetclass()
for nc_obj, (tw, cl, vd, vdr) in ((dflt, (0.5, 0.4, 1.8, 0.9)),):
    nc_obj.SetTrackWidth(FromMM(tw))
    nc_obj.SetClearance(FromMM(cl))
    nc_obj.SetViaDiameter(FromMM(vd))
    nc_obj.SetViaDrill(FromMM(vdr))


def netclass(name, tw, desc):
    nc = pcbnew.NETCLASS(name)
    nc.SetTrackWidth(FromMM(tw))
    nc.SetClearance(FromMM(0.4))
    nc.SetViaDiameter(FromMM(1.8))
    nc.SetViaDrill(FromMM(0.9))
    nc.SetDescription(desc)
    ns.SetNetclass(name, nc)


netclass("POWER", 0.8, "+5V, +3V3, GND")
netclass("USB", 0.4, "USB_D+ / USB_D- (vua pad Micro-USB 0.4 mm)")
ns.ClearNetclassPatternAssignments()
for pat, cls in (("+5V", "POWER"), ("+3V3", "POWER"), ("GND", "POWER"),
                 ("/USB_D+", "USB"), ("/USB_D-", "USB")):
    ns.SetNetclassPatternAssignment(pat, cls)
ns.RecomputeEffectiveNetclasses() if hasattr(ns, "RecomputeEffectiveNetclasses") else None

# Luat rieng: chan Micro-USB buoc 0.65 mm, khe giua pad chi 0.25 mm
with open(os.path.join(HW, "do_nhiet.kicad_dru"), "w", encoding="utf-8", newline="\n") as f:
    f.write('(version 1)\n'
            '# Chan tin hieu Micro-USB buoc 0.65 mm: khe giua 2 pad chi ~0.25 mm.\n'
            '(rule "J1 buoc chan nho"\n'
            '  (condition "A.memberOfFootprint(\'J1\') || B.memberOfFootprint(\'J1\')")\n'
            '  (constraint clearance (min 0.2mm)))\n')

# ------------------------------------------------------------ chu tren lop silkscreen mat tren
def silk(text, x, y, size=1.0, angle=0, layer=pcbnew.F_SilkS):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(P(x, y))
    t.SetLayer(layer)
    t.SetTextSize(VECTOR2I(FromMM(size), FromMM(size)))
    t.SetTextThickness(FromMM(size * 0.15))
    t.SetTextAngleDegrees(angle)
    board.Add(t)
    return t


# Moi chu tu do tren F.SilkS do script nay quan ly (chay lai se xoa va ve lai).
TEXTS = [
    ("ANTEN - KHONG DONG", UX, 3.0, 1.0),
    ("MAT CHU GY-906 -> MEP DUOI", 31.0, 62.2, 0.8),
    ("OLED: mat chu ^", 18.0, 51.0, 0.8),
    ("RESET", 32.3, 36.0, 0.8),
    ("BOOT", 43.8, 36.0, 0.8),
    ("HOLD", 42.3, 47.5, 0.8),
    ("MODE", 51.8, 47.5, 0.8),
    ("USB", 3.5, 8.0, 0.8),
    ("UART:G TX RX 3V3", 16.2, 29.6, 0.8),
    ("DO NHIET v1.0", 13.0, 56.0, 1.0),
]
for t, x, y, s in TEXTS:
    silk(t, x, y, s)

# ------------------------------------------------------------ do dong + luu
filler = pcbnew.ZONE_FILLER(board)
filler.Fill(board.Zones())
pcbnew.SaveBoard(PCB, board)

# ------------------------------------------------------------ bao cao
print("Da luu", PCB)
print(f"Mach {W} x {H} mm, module tai ({UX}, {UY})")
print("J1 thu tu chan (tren -> duoi): D+ y=%.2f, D- y=%.2f, VBUS y=%.2f -> %s"
      % (dp[1], dm[1], vb[1], "OK (khong cheo voi module)" if usb_order_ok else "CAN KIEM TRA"))
print("U1: bo", removed, "lo 0.2 mm o pad day, them 1 lo %.1f mm" % EPAD_HOLE_DRILL)
for ref in ("U1", "J1", "U2"):
    fp = FP[ref]
    print(ref, "mat", "duoi" if fp.IsFlipped() else "tren", "goc", fp.GetOrientationDegrees(),
          {n: tuple(round(v, 2) for v in pad_pos(fp, n)) for n in sorted({p.GetNumber() for p in fp.Pads() if p.GetNumber()})})
