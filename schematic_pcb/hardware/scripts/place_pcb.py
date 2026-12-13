"""
place_pcb.py - Buoc 2: dat linh kien, vien mach, vung cam anten, do dong GND, luat thiet ke.

MACH MOT MAT (tu gia cong):
  - Dong chi o mat DUOI (B.Cu). Chi 2 linh kien dan: module U1 va cong Micro-USB J1,
    nam o mat duoi, cung mat voi dong.
  - Moi linh kien con lai la linh kien CAM (THT), nam mat tren, chan han o mat duoi.
    Than dien tro / tu / nut bam o mat tren nen duong dong mat duoi chay qua GIUA
    2 chan cua chung duoc ("cau" tu nhien, khong can khuy).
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

W, H, R_CORNER = 64.0, 68.0, 3.0          # kich thuoc mach (mm)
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
    # Linh kien da bo khoi schematic (vd. J5) thi xoa khoi PCB (thay cho F8 trong KiCad)
    import re
    sch = open(os.path.join(HW, "do_nhiet.kicad_sch"), encoding="utf-8").read()
    refs = set(re.findall(r'\(property "Reference" "([^"#]+)"', sch))
    for fp in [f for f in b.GetFootprints() if f.GetReference() not in refs]:
        print("Xoa footprint khong con trong schematic:", fp.GetReference())
        b.Remove(fp)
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
               stderr=subprocess.DEVNULL)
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


BOT, TOP = True, False


def place_tht(ref, x1, y1, direction, last="2"):
    """Linh kien cam mat TREN. Goc footprint = chan 1 dat tai (x1, y1);
    'direction' la huong tu chan 1 sang chan 'last' (E/N/W/S)."""
    dx, dy = DIRS[direction]
    for ang in (0, 90, 180, 270):
        fp = place(ref, x1, y1, TOP, ang)
        px, py = pad_pos(fp, last)
        if (px - x1) * dx + (py - y1) * dy > 1.0:
            return fp
    raise SystemExit(f"{ref}: khong xoay duoc")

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

# Toan bo linh kien con lai la linh kien CAM, nam mat TREN; toa do = vi tri CHAN 1.
# Duong 3V3 chinh (TRUNK, y = 30.54): U2.OUT -> sang Dong -> x = 37.5 -> chui duoi module
# len chan 1. Ke hoach di day chi tiet: README, muc "Buoc 2".
Y_TRUNK = 30.54

# --- Nguon (cot trai, ngay duoi J1). VBUS di thang xuong theo x = 6.
place_tht("C1", 6.0, 20.5, "W")                  # + tren duong VBUS, - (GND) phia mep trai
place_tht("U2", 6.0, Y_TRUNK + 2.54, "N", last="3")  # GND duoi, OUT giua (= trunk), IN tren
place_tht("C2", 12.5, Y_TRUNK, "S")              # 22 uF: + tren trunk, - xuong duoi
place_tht("C3", 17.0, Y_TRUNK, "S")              # 100 nF: tren trunk

# --- Vung giua module va trunk: UART, LED WiFi, R7 (IO2 chui duoi module xuong)
place_tht("J6", 11.7, 23.0, "E", last="4")       # GND TXD RXD 3V3 tu Tay sang Dong
place_tht("R8", 21.5, 27.5, "E")                 # IO10 -> R8 -> D2
place_tht("D2", 35.0, 24.96, "S")                # K (GND) tren, A duoi noi R8
place_tht("R7", 35.16, 22.0, "W")                # 3V3 (canh duong chui) <- R7 -> IO2 (x = 25)

# --- Ben phai module: tu 3V3 sat chan 1, duong 3V3 phu (RAIL) xuong theo x = 53
place_tht("C5", 46.5, 2.7, "E")                  # 100 nF: 3V3 tai x 46.5 (ngoai vung cam anten)
place_tht("C4", 53.0, 7.1, "E")                  # 10 uF: + tren rail, - phia Dong
# Dien tro keo len lam "cau": than dien tro bac qua cac duong tin hieu o mat duoi
place_tht("R5", 52.16, 23.0, "W")                # 3V3 (rail) -> IO9 (x = 42)
place_tht("R6", 53.76, 26.5, "W")                # 3V3 (rail) -> IO8 (x = 43.6)
place_tht("R4", 60.66, 30.0, "W")                # 3V3 -> EN (x = 50.5)
place_tht("C6", 50.5, 34.5, "S")                 # EN -> GND
# --- Cot phai: RESET - MODE - BOOT (giu BOOT, nhan RESET de vao che do nap: 2 nut sat nhau)
place("SW1", 54.0, 34.5, TOP, 0)                 # RESET
place("SW4", 53.5, 45.0, TOP, 0)                 # MODE, ben phai man hinh
place("SW2", 53.5, 55.0, TOP, 0)                 # BOOT

# --- OLED NAM NGANG, cao ~11 mm tren mat mach (header cai 8.5 mm + nhua header duc 2.5 mm).
#     Module 27.3 x 27.8 mm phu vung x 17.35..44.65, y 31.8..59.6: ben duoi CHI dat linh kien
#     thap (dien tro, tu gom). Day chan o mep Nam (phia cam bien): cam may chia cam bien vao vat
#     thi chu tren man hinh dung chieu voi nguoi cam, firmware khong can lat hinh.
#     Chan 1 (GND) phia Dong, day chan chay sang Tay (dung thu tu GND VCC SCL SDA cua module
#     khi nhin man hinh dung chieu).
place_tht("J4", 34.81, 58.0, "W", last="4")
place_tht("C8", 38.0, 54.3, "E")                 # 100 nF sat chan nguon OLED (duoi man hinh)
place_tht("R1", 41.5, 41.0, "S")                 # SDA (DNP), duoi man hinh
place_tht("R2", 21.0, 41.0, "S")                 # SCL (DNP), duoi man hinh
# --- Cot trai: HOLD ben trai man hinh, LED nguon ben duoi
place("SW3", 4.0, 44.5, TOP, 0)                  # HOLD
place_tht("D1", 4.76, 56.0, "E")                 # K (chan 1) phia mep, A noi R3
place_tht("R3", 20.0, 56.0, "W")                 # 3V3 (x = 20) -> R3 -> D1
# J3 GY-906: chan 1 (VIN) phia Tay, day chan chay sang Dong -> mat co chu huong ra mep duoi
place_tht("J3", 27.19, H - 4.0, "E", last="4")
place_tht("C7", 20.0, 61.5, "W")

# --- Vi tri chu ten linh kien (Reference) tren lop silkscreen mat tren
def ref_at(ref, x, y, angle=0):
    t = FP[ref].Reference()
    t.SetPosition(P(x, y))
    t.SetTextAngleDegrees(angle)


# Dien tro, tu gom: chu nam giua than linh kien (giua 2 chan)
for ref, fp in FP.items():
    if ref[0] in "RC" and "C_Disc" in fp.GetFPIDAsString() or ref[0] == "R" and ref[1:].isdigit():
        (x1, y1), (x2, y2) = pad_pos(fp, "1"), pad_pos(fp, "2")
        ref_at(ref, (x1 + x2) / 2, (y1 + y2) / 2, 90 if abs(x1 - x2) < 0.1 else 0)
ref_at("C1", 8.6, 18.0)        # tranh day cau 1 (y = 24.25) va chu UART
ref_at("C2", 12.5, 35.8)
ref_at("J4", 31.0, 60.9)
for ref in ("SW1", "SW2", "SW3", "SW4"):
    FP[ref].Reference().SetVisible(False)   # ten nut da ghi chung voi chuc nang (TEXTS)

# --- Lo vit M3
for ref, (hx, hy) in zip(("H1", "H2", "H3", "H4"), ((3.5, 3.5), (W - 3.5, 3.5), (3.5, H - 3.5), (W - 3.5, H - 3.5))):
    place(ref, hx, hy, TOP, 0)
    FP[ref].Reference().SetVisible(False)     # chu H1/H2 nam ngoai mep mach -> an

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
            '# (khong ap cho dong do GND: dong van cach chan J1 0.5 mm, de an mon)\n'
            '(rule "J1 buoc chan nho"\n'
            '  (condition "(A.memberOfFootprint(\'J1\') || B.memberOfFootprint(\'J1\')) && A.Type != \'Zone\' && B.Type != \'Zone\'")\n'
            '  (constraint clearance (min 0.2mm)))\n'
            '# Vung toe chan Micro-USB (rule area USB_FANOUT, do route_pcb.py tao): D+/D-/+5V ra khoi chan buoc 0.65 mm\n'
            '(rule "USB toe chan"\n'
            '  (condition "A.intersectsArea(\'USB_FANOUT\') && B.intersectsArea(\'USB_FANOUT\') && A.Type != \'Zone\' && B.Type != \'Zone\'")\n'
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
    ("MAT CHU GY-906 -> MEP DUOI", 31.0, H - 1.3, 0.8),
    ("VUNG OLED", 31.0, 46.0, 1.0),
    ("SW1 RESET", 57.25, 32.2, 0.8),
    ("SW4 MODE", 56.75, 42.6, 0.8),
    ("SW2 BOOT", 56.75, 52.6, 0.8),
    ("SW3 HOLD", 7.25, 42.1, 0.8),
    ("USB", 3.5, 8.0, 0.8),
    ("UART:G TX RX 3V3", 15.5, 19.8, 0.8),
    ("PWR", 6.0, 59.4, 0.8),
    ("WIFI", 31.0, 29.9, 0.8),
    ("DO NHIET v1.1", 54.5, 15.0, 1.0),
]
for t, x, y, s, *ang in TEXTS:
    silk(t, x, y, s, *ang)

# ------------------------------------------------------------ do dong + luu
filler = pcbnew.ZONE_FILLER(board)
filler.Fill(board.Zones())
pcbnew.SaveBoard(PCB, board)

# ------------------------------------------------------------ bao cao
print("Da luu", PCB)
print(f"Mach {W} x {H} mm, module tai ({UX}, {UY})")
print("J1 thu tu chan (tren -> duoi): D+ y=%.2f, D- y=%.2f, VBUS y=%.2f -> %s"
      % (dp[1], dm[1], vb[1], "OK (khong cheo voi module)" if usb_order_ok else "CAN KIEM TRA"))
print("U1: bo", removed, "lo 0.2 mm o pad day;", "da co san" if have_hole else "them", "1 lo %.1f mm" % EPAD_HOLE_DRILL)
for ref in ("U1", "J1", "U2"):
    fp = FP[ref]
    print(ref, "mat", "duoi" if fp.IsFlipped() else "tren", "goc", fp.GetOrientationDegrees(),
          {n: tuple(round(v, 2) for v in pad_pos(fp, n)) for n in sorted({p.GetNumber() for p in fp.Pads() if p.GetNumber()})})
