"""
gen_sch.py - Sinh hardware/do_nhiet.kicad_sch tu mo ta mach ben duoi.

Chay bang python cua KiCad:
    "D:\\KiCad\\bin\\python.exe" hardware\\scripts\\gen_sch.py

CANH BAO: script GHI DE do_nhiet.kicad_sch. Neu ban da sua schematic trong
KiCad thi dung chay lai script (hoac chep thay doi vao day truoc).

Quy uoc:
  - Moi linh kien dat goc 0 (tru LED xoay 90 do de dung doc).
  - Chan noi bang net label dat ngay dau chan; +5V/+3V3/GND dung power symbol.
  - 'NC' = co khong noi (no_connect); '-' = chan duoc noi bang day (WIRES).
"""
import math
import os
import uuid

import sexp
from sexp import QStr

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
PROJECT = "do_nhiet"
OUT = os.environ.get("GEN_SCH_OUT") or os.path.join(HW, PROJECT + ".kicad_sch")

NS = uuid.UUID("6f1c2b1e-9d3a-4a51-8c55-0d0e1a7c3c11")


def uid(key):
    """UUID co dinh theo ten -> chay lai script khong lam doi file vo ich."""
    return str(uuid.uuid5(NS, key))


ROOT_UUID = uid("root")

POWER_NETS = {"+3V3": "power:+3V3", "+5V": "power:+5V", "GND": "power:GND"}

# Footprint dung chung: UU TIEN LINH KIEN CAM (THT) de han tay va lam cau cho mach mot mat
FP_R = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"   # 1/4 W
FP_C = "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm"                       # tu gom
FP_CP = "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm"                          # tu hoa
FP_LED = "LED_THT:LED_D3.0mm"
FP_SW = "Button_Switch_THT:SW_PUSH_6mm"
FP_SOCK4 = "Connector_PinSocket_2.54mm:PinSocket_1x04_P2.54mm_Vertical"
FP_HDR4 = "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical"
FP_HOLE = "MountingHole:MountingHole_3.2mm_M3"

# Thu tu chan module (nguoi dung xac nhan tren module that, 2026-12-06).
# Doi o day neu lo hang khac.
GY906_PINS = ["+3V3", "GND", "I2C_SCL", "I2C_SDA"]   # VIN, GND, SCL, SDA
OLED_PINS = ["GND", "+3V3", "I2C_SCL", "I2C_SDA"]    # GND, VCC, SCL, SDA

PARTS = []
WIRES = []
TEXTS = []
RECTS = []


def part(lib_id, ref, value, fp, x, y, nets=None, rot=0, dnp=False, desc=None, ref_xy=None, val_xy=None):
    PARTS.append(dict(lib_id=lib_id, ref=ref, value=value, fp=fp, x=x, y=y, rot=rot,
                      nets=nets or {}, dnp=dnp, desc=desc, ref_xy=ref_xy, val_xy=val_xy))


def r_pullup(ref, value, x, y, net, dnp=False, desc=None):
    """Dien tro dung: chan 1 (tren) len +3V3, chan 2 (duoi) ra net."""
    part("Device:R", ref, value, FP_R, x, y, {"1": "+3V3", "2": net}, dnp=dnp, desc=desc,
         ref_xy=(x + 2.54, y - 1.27), val_xy=(x + 2.54, y + 1.27))


def cap(ref, value, x, y, top="+3V3", bot="GND", desc=None, polar=False):
    """polar=True: tu hoa, chan 1 (+) o tren."""
    part("Device:C_Polarized" if polar else "Device:C", ref, value, FP_CP if polar else FP_C,
         x, y, {"1": top, "2": bot}, desc=desc)


def r_led(rref, rval, dref, dval, x, y, top_net, desc_r=None, desc_d=None):
    """Dien tro (tren) noi tiep LED (duoi, anode len tren), cathode xuong GND."""
    part("Device:R", rref, rval, FP_R, x, y, {"1": top_net, "2": "-"}, desc=desc_r,
         ref_xy=(x + 2.54, y - 1.27), val_xy=(x + 2.54, y + 1.27))
    # R chan 2 o y+3.81; day 2.54 mm; LED xoay 90: A o tren (cy-3.81), K o duoi
    cy = y + 3.81 + 2.54 + 3.81
    part("Device:LED", dref, dval, FP_LED, x, cy, {"2": "-", "1": "GND"}, rot=90, desc=desc_d,
         ref_xy=(x + 3.81, cy - 1.27), val_xy=(x + 3.81, cy + 1.27))
    WIRES.append(((x, y + 3.81), (x, y + 6.35)))


def frame(x1, y1, x2, y2, title):
    RECTS.append((x1, y1, x2, y2))
    TEXTS.append((title, x1 + 2.54, y1 + 6.35, 3.0, True))


def note(text, x, y):
    TEXTS.append((text, x, y, 1.5, False))


# =====================================================================
# KHOI 1: NGUON & USB
# =====================================================================
frame(15.24, 20.32, 195.58, 134.62, "1. NGUỒN & USB")

part("Connector:USB_B_Micro", "J1", "Micro-USB (Molex 105017-0001)",
     "Connector_USB:USB_Micro-B_Molex-105017-0001", 35.56, 66.04,
     {"1": "+5V", "2": "USB_D-", "3": "USB_D+", "4": "NC", "5": "GND", "6": "-"},
     desc="Cong Micro-USB: cap nguon 5V va noi USB truc tiep vao ESP32-C3")
WIRES.append(((33.02, 76.2), (35.56, 76.2)))   # Shield (chan 6) noi sang GND (chan 5)
cap("C1", "10uF/16V", 83.82, 68.58, top="+5V", polar=True, desc="Tu hoa loc dau vao on ap")
part("Regulator_Linear:LD1117V33", "U2", "LD1117V33",
     "Package_TO_SOT_THT:TO-220-3_Vertical", 101.6, 60.96,
     {"3": "+5V", "2": "+3V3", "1": "GND"})
cap("C2", "22uF/16V", 121.92, 68.58, polar=True, desc="Tu hoa dau ra on ap (LD1117 can >=10uF de on dinh)")
cap("C3", "100nF", 134.62, 68.58, desc="Tu loc nhieu cao tan dau ra")
r_led("R3", "1k", "D1", "LED_RED", 162.56, 58.42, "+3V3",
      desc_d="LED bao nguon 3V3 (do, Vf~2V)")

note("Micro-USB không có chân CC nên không cần điện trở 5.1k.\n"
     "J1 chân 4 (ID) để trống. Vỏ (Shield) nối GND.", 22.86, 101.6)
note("LD1117V33 (TO-220): 5V -> 3.3V, dòng tối đa 800 mA.\n"
     "C1 sát chân VI, C2 + C3 sát chân VO.", 22.86, 116.84)

# =====================================================================
# KHOI 2: ESP32-C3
# =====================================================================
frame(205.74, 20.32, 403.86, 152.4, "2. ESP32-C3-WROOM-02")

part("RF_Module:ESP32-C3-WROOM-02", "U1", "ESP32-C3-WROOM-02",
     "RF_Module:ESP32-C3-WROOM-02", 266.7, 81.28,
     {"1": "+3V3", "2": "EN", "18": "NC", "17": "NC", "16": "IO2_STRAP", "15": "NC",
      "3": "I2C_SDA", "4": "I2C_SCL", "5": "BTN_HOLD", "6": "BTN_MODE",
      "7": "IO8_STRAP", "8": "IO9_BOOT", "10": "LED_WIFI",
      "13": "USB_D-", "14": "USB_D+", "9": "GND", "19": "GND",
      "11": "UART_RXD", "12": "UART_TXD"})
cap("C4", "10uF/16V", 304.8, 50.8, polar=True, desc="Tu hoa khoi 3V3 sat chan 1 cua U1")
cap("C5", "100nF", 314.96, 50.8, desc="Tu loc cao tan sat chan 1 cua U1")

# EN / RESET
r_pullup("R4", "10k", 337.82, 50.8, "EN", desc="Keo EN len 3V3")
cap("C6", "1uF", 353.06, 50.8, top="EN", desc="Tre reset: RC = 10k x 1uF = 10 ms")
part("Switch:SW_Push", "SW1", "RESET", FP_SW, 375.92, 50.8, {"1": "EN", "2": "GND"})

# BOOT (IO9)
r_pullup("R5", "10k", 337.82, 83.82, "IO9_BOOT", desc="Strapping IO9 = 1: chay chuong trinh")
part("Switch:SW_Push", "SW2", "BOOT", FP_SW, 375.92, 91.44, {"1": "IO9_BOOT", "2": "GND"})

# Strapping IO8, IO2
r_pullup("R6", "10k", 337.82, 116.84, "IO8_STRAP", desc="Strapping IO8 = 1 (bat buoc khi nap)")
r_pullup("R7", "10k", 350.52, 116.84, "IO2_STRAP", desc="Strapping IO2 = 1")

# UART du phong
part("Connector_Generic:Conn_01x04", "J6", "UART (GND TXD RXD 3V3)", FP_HDR4, 238.76, 129.54,
     {"1": "GND", "2": "UART_TXD", "3": "UART_RXD", "4": "+3V3"},
     desc="Header UART du phong: noi CHEO voi mach nap (TXD->RX, RXD->TX)")

note("C4, C5 đặt sát chân 3V3 (chân 1) của U1.", 294.64, 30.48)
note("Giữ RESET: EN = 0. Nhả ra: tụ C6 nạp qua R4,\nEN lên 1 sau ~10 ms (nguồn đã ổn định).", 330.2, 71.12)
note("Vào chế độ nạp: giữ BOOT, nhấn-nhả RESET.\n(Qua USB, ESP32-C3 thường tự vào chế độ nạp.)", 330.2, 106.68)
note("Chân strapping: IO2, IO8 phải = 1 lúc khởi động.\nKhông nối thêm thứ gì vào IO2, IO8.", 330.2, 144.78)
note("IO18 = USB_D-, IO19 = USB_D+\n(USB Serial/JTAG có sẵn trong chip).", 213.36, 109.22)

# =====================================================================
# KHOI 3: NGOAI VI
# =====================================================================
frame(15.24, 160.02, 403.86, 279.4, "3. NGOẠI VI")

r_pullup("R1", "4.7k", 35.56, 190.5, "I2C_SDA", dnp=True, desc="Keo len SDA (DNP: module thuong da co)")
r_pullup("R2", "4.7k", 48.26, 190.5, "I2C_SCL", dnp=True, desc="Keo len SCL (DNP: module thuong da co)")

def header4(ref, value, x, y, nets, fp=FP_SOCK4, desc=None):
    part("Connector_Generic:Conn_01x04", ref, value, fp, x, y,
         {str(i + 1): n for i, n in enumerate(nets)}, desc=desc)

header4("J3", "GY-906 (VIN GND SCL SDA)", 99.06, 190.5, GY906_PINS,
        desc="Cam bien nhiet do hong ngoai MLX90614")
cap("C7", "100nF", 86.36, 213.36, desc="Tu loc nguon sat J3")
header4("J4", "OLED (GND VCC SCL SDA)", 152.4, 190.5, OLED_PINS,
        desc="Man hinh OLED SSD1306 I2C")
cap("C8", "100nF", 139.7, 213.36, desc="Tu loc nguon sat J4")
header4("J5", "I2C_EXT (3V3 GND SCL SDA)", 205.74, 190.5, ["+3V3", "GND", "I2C_SCL", "I2C_SDA"],
        desc="Header I2C du phong")

part("Switch:SW_Push", "SW3", "HOLD", FP_SW, 254.0, 190.5, {"1": "BTN_HOLD", "2": "GND"})
part("Switch:SW_Push", "SW4", "MODE", FP_SW, 254.0, 205.74, {"1": "BTN_MODE", "2": "GND"})

r_led("R8", "1k", "D2", "LED_YELLOW", 299.72, 185.42, "LED_WIFI",
      desc_d="LED bao WiFi (vang, Vf~2V)")

for i, (hx, hy) in enumerate([(342.9, 190.5), (358.14, 190.5), (342.9, 210.82), (358.14, 210.82)]):
    part("Mechanical:MountingHole", f"H{i + 1}", "M3", FP_HOLE, hx, hy)

note("I2C: SDA = IO4, SCL = IO5.\nR1, R2 = DNP: chỉ hàn khi module chưa có trở kéo lên.", 22.86, 238.76)
note("C7 sát chân J3, C8 sát chân J4.\nThứ tự chân J3/J4 theo module thật (kiểm tra trước khi hàn!).", 22.86, 251.46)
note("Nút nối xuống GND,\nfirmware bật pull-up nội cho IO6, IO7.", 241.3, 238.76)
note("D2: IO10 = 1 -> LED sáng.", 287.02, 251.46)
note("H1-H4: lỗ vít M3 ở 4 góc mạch.", 337.82, 238.76)


# =====================================================================
# Sinh file
# =====================================================================
def fmt(v):
    s = f"{round(v, 4):.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def rot_pt(px, py, r):
    """Xoay diem (truc Y len) nguoc chieu kim dong ho r do."""
    a = math.radians(r)
    return (px * math.cos(a) - py * math.sin(a), px * math.sin(a) + py * math.cos(a))


def to_sch(x, y, px, py, r):
    rx, ry = rot_pt(px, py, r)
    return (round(x + rx, 4), round(y - ry, 4))


DIRV = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}  # huong tren man hinh (Y xuong)


def effects(size=1.27, justify=None, hide=False, bold=False):
    font = ["font", ["size", fmt(size), fmt(size)]]
    if bold:
        font += [["thickness", fmt(size * 0.2)], ["bold", "yes"]]
    e = ["effects", font]
    if justify:
        e.append(["justify"] + justify.split())
    if hide:
        e.append(["hide", "yes"])
    return e


def prop(name, value, x, y, hide=False, justify=None, angle=0):
    return ["property", QStr(name), QStr(value), ["at", fmt(x), fmt(y), fmt(angle)],
            effects(justify=justify, hide=hide)]


lib_syms = {}
items = []
pwr_count = [0]


def get_lib(lib_id):
    if lib_id not in lib_syms:
        lib_syms[lib_id] = sexp.get_symbol(lib_id)
    return lib_syms[lib_id]


def sym_instance(lib_id, ref, value, fp, x, y, rot, dnp=False, desc=None, props_xy=None, hide_ref=False):
    lib = get_lib(lib_id)
    lprops = {p[1]: p for p in sexp.find_all(lib, "property")}
    flag = lambda k, d="yes": (sexp.find(lib, k) or [k, d])[1]
    node = ["symbol", ["lib_id", QStr(lib_id)], ["at", fmt(x), fmt(y), fmt(rot)], ["unit", "1"],
            ["exclude_from_sim", flag("exclude_from_sim", "no")], ["in_bom", flag("in_bom")],
            ["on_board", flag("on_board")], ["dnp", "yes" if dnp else "no"],
            ["uuid", QStr(uid("sym:" + ref))]]
    vals = {"Reference": ref, "Value": value, "Footprint": fp or "",
            "Datasheet": lprops.get("Datasheet", [0, 0, ""])[2],
            "Description": desc if desc is not None else lprops.get("Description", [0, 0, ""])[2]}
    for name in ["Reference", "Value", "Footprint", "Datasheet", "Description"]:
        lp = lprops.get(name)
        at = sexp.find(lp, "at") if lp else None
        px, py = (float(at[1]), float(at[2])) if at else (0, 0)
        sx, sy = to_sch(x, y, px, py, rot)
        just = None
        ang = 0
        if props_xy and name in props_xy and props_xy[name]:
            sx, sy, just = props_xy[name][:3]
            # KiCad ve goc cua field CONG voi goc xoay symbol -> bu lai de chu nam ngang
            ang = 90 if rot in (90, 270) else 0
            if ang:
                just = None   # can giua: khong bi dao chieu khi xoay
        hide = name in ("Footprint", "Datasheet", "Description") or (name == "Reference" and hide_ref)
        if lp is not None and name in ("Reference", "Value"):
            eff = sexp.find(lp, "effects")
            if eff is not None and sexp.find(eff, "hide") is not None and sexp.find(eff, "hide")[1] == "yes":
                hide = True
            if just is None and eff is not None and sexp.find(eff, "justify") is not None and rot == 0:
                just = " ".join(sexp.find(eff, "justify")[1:])
        node.append(prop(name, vals[name], sx, sy, hide=hide, justify=just, angle=ang))
    seen = set()
    for num, *_ in sexp.pins(lib):
        if num not in seen:
            seen.add(num)
            node.append(["pin", QStr(num), ["uuid", QStr(uid(f"pin:{ref}:{num}"))]])
    node.append(["instances", ["project", QStr(PROJECT),
                               ["path", QStr("/" + ROOT_UUID), ["reference", QStr(ref)], ["unit", "1"]]]])
    items.append(node)


def power_symbol(net, px, py, away):
    """Dat power symbol tai (px,py), than symbol huong 'away' (0/90/180/270)."""
    lib_id = POWER_NETS[net]
    default = 270 if net == "GND" else 90
    rot = (away - default) % 360
    pwr_count[0] += 1
    ref = f"#PWR{pwr_count[0]:02d}"
    dx, dy = DIRV[away]
    if dx == 0:
        vxy = (px, py + dy * 3.81, None)
    else:
        vxy = (px + dx * (3.3 + 0.45 * len(net)), py, None)
    sym_instance(lib_id, ref, net, "", px, py, rot, props_xy={"Value": vxy}, hide_ref=True)


def label(name, px, py, away):
    just = {0: "left bottom", 90: "left bottom", 180: "right bottom", 270: "right bottom"}[away]
    items.append(["label", QStr(name), ["at", fmt(px), fmt(py), fmt(away)],
                  ["fields_autoplaced", "yes"], effects(justify=just),
                  ["uuid", QStr(uid(f"label:{name}:{px}:{py}"))]])


placed_points = {}
for p in PARTS:
    lib = get_lib(p["lib_id"])
    pxy = {}
    for key, fld, txt in (("ref_xy", "Reference", p["ref"]), ("val_xy", "Value", p["value"])):
        if p[key]:
            fx, fy = p[key]
            if p["rot"] in (90, 270):      # chu can giua -> dich sang phai nua do dai
                fx += 0.45 * len(txt)
            pxy[fld] = (fx, fy, "left")
    sym_instance(p["lib_id"], p["ref"], p["value"], p["fp"], p["x"], p["y"], p["rot"],
                 dnp=p["dnp"], desc=p["desc"], props_xy=pxy)
    done = set()
    for num, name, ptype, lx, ly, ang, unit in sexp.pins(lib):
        net = p["nets"].get(num)
        if net is None:
            raise SystemExit(f"{p['ref']} chan {num} ({name}) chua gan net")
        sx, sy = to_sch(p["x"], p["y"], lx, ly, p["rot"])
        key = (sx, sy)
        if key in done:          # chan chong nhau (vd GND 9 va 19 cua U1)
            continue
        done.add(key)
        away = int((ang + p["rot"] + 180) % 360)
        if net == "NC":
            items.append(["no_connect", ["at", fmt(sx), fmt(sy)], ["uuid", QStr(uid(f"nc:{p['ref']}:{num}"))]])
        elif net == "-":
            pass
        elif net in POWER_NETS:
            power_symbol(net, sx, sy, away)
        else:
            label(net, sx, sy, away)
    unused = set(p["nets"]) - {n for n, *_ in sexp.pins(lib)}
    if unused:
        raise SystemExit(f"{p['ref']}: chan khong ton tai {unused}")

for (x1, y1), (x2, y2) in WIRES:
    items.append(["wire", ["pts", ["xy", fmt(x1), fmt(y1)], ["xy", fmt(x2), fmt(y2)]],
                  ["stroke", ["width", "0"], ["type", "default"]],
                  ["uuid", QStr(uid(f"wire:{x1}:{y1}:{x2}:{y2}"))]])

for (x1, y1, x2, y2) in RECTS:
    items.append(["rectangle", ["start", fmt(x1), fmt(y1)], ["end", fmt(x2), fmt(y2)],
                  ["stroke", ["width", "0.3"], ["type", "dash"]], ["fill", ["type", "none"]],
                  ["uuid", QStr(uid(f"rect:{x1}:{y1}"))]])

for (t, x, y, size, bold) in TEXTS:
    items.append(["text", QStr(t), ["exclude_from_sim", "no"], ["at", fmt(x), fmt(y), "0"],
                  effects(size=size, justify="left bottom", bold=bold),
                  ["uuid", QStr(uid(f"text:{t}"))]])

doc = ["kicad_sch", ["version", "20250114"], ["generator", QStr("eeschema")],
       ["generator_version", QStr("9.0")], ["uuid", QStr(ROOT_UUID)], ["paper", QStr("A3")],
       ["title_block", ["title", QStr("Thiết bị đo nhiệt độ không tiếp xúc")],
        ["date", QStr("2026-12-06")], ["rev", QStr("1.0")],
        ["comment", "1", QStr("ESP32-C3-WROOM-02 + MLX90614 (GY-906) + OLED SSD1306")],
        ["comment", "2", QStr("Sinh bằng hardware/scripts/gen_sch.py")]],
       ["lib_symbols"] + [lib_syms[k] for k in sorted(lib_syms)]]
doc += items
doc += [["sheet_instances", ["path", QStr("/"), ["page", QStr("1")]]], ["embedded_fonts", "no"]]

with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write(sexp.dump(doc) + "\n")
print("Da ghi", OUT, "-", len(PARTS), "linh kien,", pwr_count[0], "power symbol")
