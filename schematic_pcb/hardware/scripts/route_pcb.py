"""
route_pcb.py - Buoc 2b: tu di day mach MOT LOP (dong mat duoi B.Cu).

Cach lam (de hoc / van dap):
  - Chia mach thanh luoi o vuong 0.25 mm. Moi duong day la chuoi o noi tiep nhau.
  - Tim duong bang A* (thuat toan tim duong ngan nhat co "uoc luong" khoang cach con lai).
  - Nhieu duong tranh cho nhau bang "PathFinder" (negotiated congestion):
      vong 1 cho phep cac net de len nhau nhung bi phat; vong sau tang tien phat o cho
      bi tranh chap -> net nao co duong khac re hon se tu ne ra. Lap den khi khong con de.
  - Chi khi that su khong ne duoc moi dung "khuy": via (lo khoan 0.9 mm) + doan F.Cu
      = day cau han tay o mat tren. Via ton rat dat nen thuat toan chi dung khi bat buoc.
  - Cap USB D+/D- va +5V (chan Micro-USB buoc 0.65 mm) duoc ve TAY bang toa do co dinh
      (song song, ngan, dai bang nhau, khong khuy).
  - GND CUNG duoc di day (0.5 mm) de chac chan moi chan GND noi voi nhau; sau do do
      dong GND phu len (dong do tu noi vao cac duong GND nay).

Chay (DONG KiCad truoc):
    "D:\\KiCad\\bin\\python.exe" hardware\\scripts\\route_pcb.py
Chay lai se XOA toan bo duong day / via cu roi di lai tu dau.
"""
import heapq
import json
import math
import os
import subprocess
import sys
import time

import numpy as np
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
PCB = os.path.join(HW, "do_nhiet.kicad_pcb")
KICAD_CLI = r"D:\KiCad\bin\kicad-cli.exe"

# ------------------------------------------------------------ thong so
G = 0.25                      # buoc luoi (mm)
W_BOARD, H_BOARD, R_CORNER = 64.0, 68.0, 3.0
CLR = 0.4                     # khoang cach dong-dong toi thieu
EDGE_CLR = 0.5                # dong cach mep mach
M = 0.1                       # bien an toan cho sai so luoi
VIA_D, VIA_DRILL = 1.8, 0.9   # khuy
VIA_COST = 80.0               # 1 khuy "dat" bang di vong 20 mm
F_COST = 3.0                  # di day cau dat gap 3 lan dong mat duoi
KO = (16.75, -1.0, 45.25, 6.25)   # vung cam anten (x0, y0, x1, y1)

WIDTH = {"+3V3": 0.8}         # con lai 0.5 mm
DEFAULT_W = 0.5
SKIP_NETS = {"+5V", "/USB_D+", "/USB_D-", ""}   # 3 net ve tay
# Chan khong lam dich: J1.5 (GND) da noi vo kim loai bang doan ve tay
SKIP_PADS = {("J1", "5")}

# Duong ve tay: (net, be rong, [diem...]) - tat ca o B.Cu
FIXED = [
    # cap USB: D+ tren, D- duoi, cach nhau >= 1.0 mm sau khi toe ra khoi chan J1
    ("/USB_D+", 0.4, [(4.15, 14.53), (5.6, 14.53), (6.6, 13.53), (20.0, 13.53), (20.43, 13.1), (22.25, 13.1)]),
    ("/USB_D-", 0.4, [(4.15, 15.18), (6.2, 15.18), (6.78, 14.6), (22.25, 14.6)]),
    # +5V: chan nho 0.4 mm ra khoi J1, roi 0.8 mm xuong C1 va U2.IN
    ("+5V", 0.4, [(4.15, 15.82), (5.6, 15.82), (6.0, 16.22)]),
    ("+5V", 0.8, [(6.0, 16.22), (6.0, 20.5), (6.0, 28.0)]),
    # GND chan 5 J1 noi thang vo kim loai
    ("GND", 0.4, [(4.15, 13.22), (4.15, 12.03)]),
]
# Vung nho quanh chan J1: cho phep khe 0.2 mm (chan connector da sat nhau 0.25 mm)
USB_FANOUT = (3.0, 13.75, 6.45, 16.3)

NX = int(round(W_BOARD / G)) + 1
NY = int(round(H_BOARD / G)) + 1
N = NX * NY
XS = np.arange(NX, dtype=np.float32) * G
YS = np.arange(NY, dtype=np.float32) * G
X, Y = np.meshgrid(XS, YS)          # mang (NY, NX)
INF = float("inf")
LAY_B, LAY_F = 0, 1


def cell(x, y):
    return int(round(y / G)) * NX + int(round(x / G))


def cxy(idx):
    return (idx % NX) * G, (idx // NX) * G


# ------------------------------------------------------------ xoa day cu (tien trinh rieng)
def jumper_silk_items(b):
    """Net ve day cau tren lop chu mat tren (do script nay tao): duong + so thu tu."""
    out = []
    for d in b.GetDrawings():
        if d.GetLayer() != pcbnew.F_SilkS:
            continue
        if isinstance(d, pcbnew.PCB_TEXT):
            if d.GetText().isdigit() or d.GetText().startswith("CAU"):   # so thu tu day cau
                out.append(d)
        elif isinstance(d, pcbnew.PCB_SHAPE):
            out.append(d)
    return out


def strip_tracks(path, silk_only=False):
    b = pcbnew.LoadBoard(path)
    # lay het danh sach TRUOC khi xoa (sau Remove, wrapper SWIG cua KiCad 9 hay hong)
    silk = jumper_silk_items(b)
    zones = [] if silk_only else [z for z in (b.GetArea(i) for i in range(b.GetAreaCount()))
                                  if z.GetZoneName() == "USB_FANOUT"]
    tracks = [] if silk_only else list(b.GetTracks())
    for item in silk + zones + tracks:
        b.Remove(item)
    pcbnew.SaveBoard(path, b)


# ------------------------------------------------------------ ve day cau len lop chu mat tren
SILK_W = 0.3          # be rong net ve
SILK_GAP = VIA_D / 2 + 0.25   # net ve dung cach tam khuy


def draw_jumpers(b):
    """Moi doan F.Cu = 1 day cau. Ve net trang (F.Silkscreen) noi 2 khuy + so thu tu n
    de nhin thang tren mach la biet cau day o dau. Tra ve danh sach day cau."""
    vias = [(ToMM(v.GetPosition().x), ToMM(v.GetPosition().y)) for v in b.GetTracks()
            if isinstance(v, pcbnew.PCB_VIA)]
    segs = [((ToMM(t.GetStart().x), ToMM(t.GetStart().y)), (ToMM(t.GetEnd().x), ToMM(t.GetEnd().y)), t.GetNetname())
            for t in b.GetTracks() if not isinstance(t, pcbnew.PCB_VIA) and t.GetLayer() == pcbnew.F_Cu]
    # vat can cho chu so: chan linh kien, khuy, net ve / chu silkscreen mat tren
    def rect(bb):
        return (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
    obstacles = []
    for fp in b.GetFootprints():
        obstacles += [rect(p.GetBoundingBox()) for p in fp.Pads()]
        if not fp.IsFlipped():
            obstacles += [rect(g.GetBoundingBox()) for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.F_SilkS]
            obstacles.append(rect(fp.Reference().GetBoundingBox()))
    obstacles += [rect(d.GetBoundingBox()) for d in b.GetDrawings() if d.GetLayer() == pcbnew.F_SilkS]
    obstacles += [(x - VIA_D / 2, y - VIA_D / 2, x + VIA_D / 2, y + VIA_D / 2) for x, y in vias]

    def at_via(pt):
        return any(math.hypot(pt[0] - vx, pt[1] - vy) < 0.05 for vx, vy in vias)

    # gom cac doan F.Cu noi tiep nhau thanh tung day
    # (mot doan moi co the noi 2 chuoi da co -> gop ca hai, de day gap khuc chi co 1 so)
    chains = []
    for a, c, net in segs:
        hit = [ch for ch in chains if ch["net"] == net and (a in ch["pts"] or c in ch["pts"])]
        merged = dict(net=net, segs=[(a, c)], pts={a, c})
        for ch in hit:
            merged["segs"] += ch["segs"]
            merged["pts"] |= ch["pts"]
            chains.remove(ch)
        chains.append(merged)
    chains.sort(key=lambda ch: (min(p[1] for p in ch["pts"]), min(p[0] for p in ch["pts"])))

    for k, ch in enumerate(chains, 1):
        for a, c in ch["segs"]:
            L = math.hypot(c[0] - a[0], c[1] - a[1])
            ux, uy = (c[0] - a[0]) / L, (c[1] - a[1]) / L
            ga = SILK_GAP if at_via(a) else 0
            gc = SILK_GAP if at_via(c) else 0
            if L - ga - gc < 0.5:
                continue
            s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
            s.SetLayer(pcbnew.F_SilkS)
            s.SetStart(VECTOR2I(FromMM(a[0] + ux * ga), FromMM(a[1] + uy * ga)))
            s.SetEnd(VECTOR2I(FromMM(c[0] - ux * gc), FromMM(c[1] - uy * gc)))
            s.SetWidth(FromMM(SILK_W))
            b.Add(s)
        # so thu tu: thu vai cho (2 ben day, 2 dau day), chon cho xa chu / chan linh kien nhat
        a, c = max(ch["segs"], key=lambda sc: math.hypot(sc[1][0] - sc[0][0], sc[1][1] - sc[0][1]))
        L = math.hypot(c[0] - a[0], c[1] - a[1])
        ux, uy = (c[0] - a[0]) / L, (c[1] - a[1]) / L
        hw, hh = 1.0 * 0.45 + 0.2, 0.7
        mx, my = (a[0] + c[0]) / 2, (a[1] + c[1]) / 2
        off_end = SILK_GAP + 0.3 + (hw if abs(ux) > abs(uy) else hh)
        cands = [(mx - uy * 1.3 * sg, my + ux * 1.3 * sg) for sg in (1, -1)]
        cands += [(a[0] - ux * off_end, a[1] - uy * off_end), (c[0] + ux * off_end, c[1] + uy * off_end)]

        def gap(q):
            x0, y0, x1, y1 = q[0] - hw, q[1] - hh, q[0] + hw, q[1] + hh
            if x0 < 0.5 or y0 < 0.5 or x1 > W_BOARD - 0.5 or y1 > H_BOARD - 0.5:
                return -1
            g = 1e9
            for r in obstacles:
                dx = max(r[0] - x1, x0 - r[2], 0)
                dy = max(r[1] - y1, y0 - r[3], 0)
                g = min(g, math.hypot(dx, dy))
            return g
        tx, ty = max(cands, key=gap)
        t = pcbnew.PCB_TEXT(b)
        t.SetText(f"{k}")
        t.SetPosition(VECTOR2I(FromMM(tx), FromMM(ty)))
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(VECTOR2I(FromMM(1.0), FromMM(1.0)))
        t.SetTextThickness(FromMM(0.18))
        b.Add(t)
        ch["label"] = (round(tx, 1), round(ty, 1))
        ch["k"] = k
    return chains


# ------------------------------------------------------------ hinh hoc
def dist_rect(x0, y0, x1, y1):
    dx = np.maximum(np.maximum(x0 - X, X - x1), 0)
    dy = np.maximum(np.maximum(y0 - Y, Y - y1), 0)
    return np.hypot(dx, dy)


def dist_seg(ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    L2 = vx * vx + vy * vy
    if L2 == 0:
        return np.hypot(X - ax, Y - ay)
    t = np.clip(((X - ax) * vx + (Y - ay) * vy) / L2, 0, 1)
    return np.hypot(X - (ax + t * vx), Y - (ay + t * vy))


def edge_inside():
    """Khoang cach tu tam o den mep mach (duong ben trong)."""
    r = R_CORNER
    qx = np.abs(X - W_BOARD / 2) - (W_BOARD / 2 - r)
    qy = np.abs(Y - H_BOARD / 2) - (H_BOARD / 2 - r)
    outside = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
    return -outside


def pad_dist(p):
    x0, y0, x1, y1 = p["bb"]
    w, h = x1 - x0, y1 - y0
    if p["sh"] == pcbnew.PAD_SHAPE_CIRCLE:
        return np.hypot(X - p["x"], Y - p["y"]) - w / 2
    if p["sh"] == pcbnew.PAD_SHAPE_OVAL:
        if w >= h:
            r = h / 2
            return dist_seg(x0 + r, p["y"], x1 - r, p["y"]) - r
        r = w / 2
        return dist_seg(p["x"], y0 + r, p["x"], y1 - r) - r
    return dist_rect(x0, y0, x1, y1)


def disk(R):
    r = int(math.ceil(R))
    return [(dx, dy) for dy in range(-r, r + 1) for dx in range(-r, r + 1) if dx * dx + dy * dy < R * R]


DISKS = {}


def dilate(mask, R):
    out = np.zeros((NY, NX), dtype=bool)
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return out
    key = round(R, 3)
    if key not in DISKS:
        DISKS[key] = disk(R)
    for dx, dy in DISKS[key]:
        yy, xx = ys + dy, xs + dx
        ok = (yy >= 0) & (yy < NY) & (xx >= 0) & (xx < NX)
        out[yy[ok], xx[ok]] = True
    return out


# ------------------------------------------------------------ doc linh kien
def read_pads(b):
    pads = []
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        for p in fp.Pads():
            ls = p.GetLayerSet()
            onF, onB = ls.Contains(pcbnew.F_Cu), ls.Contains(pcbnew.B_Cu)
            if not (onF or onB):
                continue
            bb = p.GetBoundingBox()
            net = p.GetNetname() or f"_lo_{ref}"
            pads.append(dict(ref=ref, num=p.GetNumber(), net=net,
                             x=ToMM(p.GetPosition().x), y=ToMM(p.GetPosition().y),
                             bb=(ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())),
                             sh=p.GetShape(pcbnew.B_Cu if onB else pcbnew.F_Cu), F=onF, B=onB))
    return pads


def read_bodies(b, bottom=False):
    """Vung than (courtyard) linh kien mat TREN: khuy va day cau khong duoc nam duoi than
    linh kien, vi linh kien cam vao se che lo, khong luon day duoc.
    bottom=True: than linh kien mat DUOI (module U1, cong J1). Khuy khong duoc nam duoi
    chung: module che mat duoi, khong han duoc day cau (va chan khuy cham vao module)."""
    rects = []
    for fp in b.GetFootprints():
        if fp.IsFlipped() != bottom:
            continue
        fp.BuildCourtyardCaches()
        bb = fp.GetCourtyard(pcbnew.B_CrtYd if bottom else pcbnew.F_CrtYd).BBox()
        if bb.GetWidth() > 0:
            rects.append((ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())))
    return rects


# ------------------------------------------------------------ bo dinh tuyen
class Router:
    def __init__(self, pads, fixed, bodies=(), bodies_bot=()):
        self.pads = pads
        self.body = (np.minimum.reduce([dist_rect(*r) for r in bodies]) if bodies
                     else np.full((NY, NX), 1e9, np.float32))
        self.body_bot = (np.minimum.reduce([dist_rect(*r) for r in bodies_bot]) if bodies_bot
                         else np.full((NY, NX), 1e9, np.float32))
        for p in pads:
            p["d"] = pad_dist(p).astype(np.float32)
        self.edge = edge_inside()
        self.ko = dist_rect(*KO)
        self.nets = sorted({p["net"] for p in pads})
        # khoang cach nho nhat toi pad cua tung net, tung lop
        self.mind = {}
        for n in self.nets:
            for lay, key in ((LAY_B, "B"), (LAY_F, "F")):
                ds = [p["d"] for p in pads if p["net"] == n and p[key]]
                self.mind[(n, lay)] = np.minimum.reduce(ds) if ds else np.full((NY, NX), 1e9, np.float32)
        self.all_pads_F = np.minimum.reduce([p["d"] for p in pads if p["F"]])
        # duong ve tay: khoang cach toi mep dong cua tung net (B.Cu)
        # fixed: (net, be rong, [diem], lop) ; lop = LAY_B / LAY_F / "via" (ca 2 lop)
        self.fixed_d = {}
        for item in fixed:
            net, w, pts = item[:3]
            lay = item[3] if len(item) > 3 else LAY_B
            if len(pts) == 1:
                d = np.hypot(X - pts[0][0], Y - pts[0][1]) - w / 2
            else:
                d = np.minimum.reduce([dist_seg(*a, *b2) for a, b2 in zip(pts, pts[1:])]) - w / 2
            for l in ((LAY_B, LAY_F) if lay == "via" else (lay,)):
                self.fixed_d[(net, l)] = np.minimum(self.fixed_d.get((net, l), 1e9), d)

    def static_block(self, net, lay, q):
        """O nao CAM tam duong day ban kinh q cua 'net' tren lop 'lay'."""
        blk = (self.edge < EDGE_CLR + q + M) | (self.ko < q + M)
        need = CLR + q + M
        if lay == LAY_F:
            blk = blk | (self.all_pads_F < need) | (self.body < q + 0.05)
        else:
            for n in self.nets:
                if n != net:
                    blk |= self.mind[(n, LAY_B)] < need
        for (n, l), d in self.fixed_d.items():
            if n != net and l == lay:
                blk |= d < need
        return blk

    # --------------------------------------------------------
    def setup(self, route_nets):
        self.rnets = route_nets
        self.hw = {n: WIDTH.get(n, DEFAULT_W) / 2 for n in route_nets}
        self.Q = sorted(set(self.hw.values()) | {VIA_D / 2})
        self.blk = {}
        for n in route_nets:
            q = self.hw[n]
            bB = self.static_block(n, LAY_B, q)
            bF = self.static_block(n, LAY_F, q)
            vq = VIA_D / 2
            bV = self.static_block(n, LAY_B, vq) | self.static_block(n, LAY_F, vq)
            bV |= self.body_bot < vq + 0.05     # khong dat khuy duoi U1 / J1 (mat duoi)
            self.blk[n] = (bB, bF, bV)
        self.dil = {}
        self.tot = {(l, q): np.zeros((NY, NX), np.int16) for l in (0, 1) for q in self.Q}
        self.hist = [np.zeros((NY, NX), np.float32), np.zeros((NY, NX), np.float32)]
        self.paths = {}

    def targets_of(self, net):
        """Moi pad = 1 nhom dich. Mat F khong lam dich (day cau chi bat dau tu khuy)."""
        groups = []
        for p in self.pads:
            if p["net"] != net or not p["B"] or (p["ref"], p["num"]) in SKIP_PADS:
                continue
            inside = np.nonzero((p["d"] <= -0.02).ravel())[0]
            if len(inside) == 0:
                inside = np.array([cell(p["x"], p["y"])])
            groups.append((p, set(int(i) for i in inside)))
        return groups

    def add_dil(self, net, sign):
        if net not in self.paths:
            return
        if sign > 0:
            cells, vias = self.paths[net]["cells"], self.paths[net]["vias"]
            T = [np.zeros(N, bool), np.zeros(N, bool)]
            for l, i in cells:
                T[l][i] = True
            V = np.zeros(N, bool)
            V[list(vias)] = True if vias else False
            d = {}
            for l in (0, 1):
                for q in self.Q:
                    a = dilate(T[l].reshape(NY, NX), (self.hw[net] + CLR + q + M) / G)
                    if vias:
                        a |= dilate(V.reshape(NY, NX), (VIA_D / 2 + CLR + q + M) / G)
                    d[(l, q)] = a
            self.dil[net] = d
        for k, a in self.dil[net].items():
            self.tot[k] += sign * a.astype(np.int16)

    def occ(self, net, l, q):
        o = self.tot[(l, q)].copy()
        if net in self.dil:
            o -= self.dil[net][(l, q)].astype(np.int16)
        return o

    def route_net(self, net, pres, hard=False):
        q = self.hw[net]
        bB, bF, bV = self.blk[net]
        costs = []
        for l, blk, base in ((0, bB, 1.0), (1, bF, F_COST)):
            o = self.occ(net, l, q).astype(np.float32)
            c = base * (1 + self.hist[l]) * (1 + pres * o)
            if hard:
                c[o > 0] = INF
            c[blk] = INF
            costs.append(c.ravel().tolist())
        ov = (self.occ(net, 0, VIA_D / 2) + self.occ(net, 1, VIA_D / 2)).astype(np.float32)
        vc = VIA_COST * (1 + pres * ov)
        if hard:
            vc[ov > 0] = INF
        vc[bV] = INF
        vcost = vc.ravel().tolist()

        groups = self.targets_of(net)
        # bat dau tu pad gan tam nhat cua net
        cx = sum(p["x"] for p, _ in groups) / len(groups)
        cy = sum(p["y"] for p, _ in groups) / len(groups)
        groups.sort(key=lambda g: (g[0]["x"] - cx) ** 2 + (g[0]["y"] - cy) ** 2)
        tree = set((0, i) for i in groups[0][1])
        remaining = groups[1:]
        cells, vias, branches = set(), set(), []
        while remaining:
            centers = np.array([(p["x"], p["y"]) for p, _ in remaining], np.float32)
            dmin = np.min(np.hypot(X.ravel()[:, None] - centers[None, :, 0],
                                   Y.ravel()[:, None] - centers[None, :, 1]), axis=1)
            h = np.maximum(dmin / G - 4.0, 0).tolist()
            tgt = {}
            for gi, (p, s) in enumerate(remaining):
                for i in s:
                    tgt[i] = gi
            path = astar(tree, tgt, costs, vcost, h)
            if path is None:
                return False
            gi = tgt[path[-1][1]]
            p, s = remaining.pop(gi)
            branches.append((path, p))
            for k, (l, i) in enumerate(path):
                cells.add((l, i))
                if k and path[k - 1][0] != l:
                    vias.add(i)
            tree |= set(path)
            tree |= set((0, i) for i in s)
        self.paths[net] = dict(cells=cells, vias=vias, branches=branches)
        return True

    def conflicts(self, net):
        q = self.hw[net]
        bad = []
        occs = [self.occ(net, 0, q).ravel(), self.occ(net, 1, q).ravel()]
        for l, i in self.paths[net]["cells"]:
            if occs[l][i] > 0:
                bad.append((l, i))
        ov = (self.occ(net, 0, VIA_D / 2) + self.occ(net, 1, VIA_D / 2)).ravel()
        for i in self.paths[net]["vias"]:
            if ov[i] > 0:
                bad.append((0, i))
                bad.append((1, i))
        return bad

    def pathfinder(self, order, iters=40, log=print):
        pres = 0.5
        todo = list(order)
        for it in range(iters):
            t0 = time.time()
            for n in todo:
                self.add_dil(n, -1) if n in self.dil else None
                self.dil.pop(n, None)
                if not self.route_net(n, pres):
                    log(f"  !! {n}: khong tim duoc duong")
                    return False
                self.add_dil(n, +1)
            bad = {n: self.conflicts(n) for n in order}
            nbad = {n: len(v) for n, v in bad.items() if v}
            nv = sum(len(self.paths[n]["vias"]) for n in order)
            log(f"  vong {it + 1}: {len(todo)} net, tranh chap {nbad or 'khong'}, khuy {nv}, {time.time() - t0:.1f}s")
            if not nbad:
                return True
            for n, v in bad.items():
                for l, i in v:
                    self.hist[l].ravel()[i] += 0.6
            todo = [n for n in order if n in nbad]
            # net bi tranh chap + cac net quanh do
            pres *= 1.6
        return False


DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
STEP = [1.0, 1.4142, 1.0, 1.4142, 1.0, 1.4142, 1.0, 1.4142]
TURN = {0: 0.0, 1: 0.3, 2: 1.0}


def astar(sources, targets, costs, vcost, h):
    """A* tren luoi 2 lop, trang thai = (lop, o, huong). Re ngoat bi phat, cam re > 90 do."""
    best = {}
    parent = {}
    heap = []
    for l, i in sources:
        s = (l, i, 8)
        best[s] = 0.0
        heap.append((h[i], 0.0, s))
    heapq.heapify(heap)
    didx = [dx + dy * NX for dx, dy in DIRS]
    while heap:
        f, g, s = heapq.heappop(heap)
        if g > best.get(s, INF):
            continue
        l, i, d = s
        if i in targets and l == 0 and g > 0:
            path = [(l, i)]
            while s in parent:
                s = parent[s]
                if (s[0], s[1]) != path[-1]:
                    path.append((s[0], s[1]))
            return path[::-1]
        cl = costs[l]
        x = i % NX
        for nd in range(8):
            if d != 8:
                k = (nd - d) % 8
                k = min(k, 8 - k)
                if k > 2:
                    continue
                tp = TURN[k]
            else:
                tp = 0.0
            dx = DIRS[nd][0]
            if (dx == 1 and x == NX - 1) or (dx == -1 and x == 0):
                continue
            j = i + didx[nd]
            if j < 0 or j >= N:
                continue
            c = cl[j]
            if c == INF:
                continue
            ng = g + STEP[nd] * c + tp
            ns = (l, j, nd)
            if ng < best.get(ns, INF):
                best[ns] = ng
                parent[ns] = s
                heapq.heappush(heap, (ng + h[j], ng, ns))
        vc = vcost[i]
        if vc != INF:
            ns = (1 - l, i, 8)
            ng = g + vc
            if ng < best.get(ns, INF):
                best[ns] = ng
                parent[ns] = s
                heapq.heappush(heap, (ng + h[i], ng, ns))
    return None


# ------------------------------------------------------------ doi duong o luoi -> doan thang
def to_segments(path, pad_end):
    """path: [(lop, o)] -> [(lop, [diem])], diem dau/cuoi keo vao tam pad neu nam trong pad."""
    runs, cur = [], [path[0]]
    for a in path[1:]:
        if a[0] != cur[-1][0]:
            runs.append(cur)
            cur = [a]
        else:
            cur.append(a)
    runs.append(cur)
    out = []
    for run in runs:
        pts = [cxy(i) for _, i in run]
        simp = [pts[0]]
        for k in range(1, len(pts) - 1):
            ax, ay = simp[-1]
            bx, by = pts[k]
            cx_, cy_ = pts[k + 1]
            if abs((bx - ax) * (cy_ - by) - (by - ay) * (cx_ - bx)) > 1e-6:
                simp.append(pts[k])
        if len(pts) > 1:
            simp.append(pts[-1])
        out.append((run[0][0], simp))
    if pad_end is not None and out[-1][0] == LAY_B:
        out[-1][1].append((pad_end["x"], pad_end["y"]))
    return out


# ------------------------------------------------------------ ghi vao board
def add_track(b, net, w, lay, pts):
    ni = b.FindNet(net)
    for a, c in zip(pts, pts[1:]):
        if abs(a[0] - c[0]) < 1e-6 and abs(a[1] - c[1]) < 1e-6:
            continue
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(VECTOR2I(FromMM(a[0]), FromMM(a[1])))
        t.SetEnd(VECTOR2I(FromMM(c[0]), FromMM(c[1])))
        t.SetWidth(FromMM(w))
        t.SetLayer(pcbnew.B_Cu if lay == LAY_B else pcbnew.F_Cu)
        t.SetNet(ni)
        b.Add(t)


def add_via(b, net, x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(VECTOR2I(FromMM(x), FromMM(y)))
    v.SetWidth(FromMM(VIA_D))
    v.SetDrill(FromMM(VIA_DRILL))
    v.SetNet(b.FindNet(net))
    b.Add(v)


def write_routes(b, router, nets, width_of):
    nvia = 0
    for n in nets:
        for path, pad in router.paths[n]["branches"]:
            for lay, pts in to_segments(path, pad):
                add_track(b, n, width_of(n), lay, pts)
        for i in router.paths[n]["vias"]:
            add_via(b, n, *cxy(i))
            nvia += 1
    return nvia


def add_fanout_area(b):
    z = pcbnew.ZONE(b)
    ls = pcbnew.LSET()
    ls.AddLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    ol = z.Outline()
    ol.NewOutline()
    x0, y0, x1, y1 = USB_FANOUT
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        ol.Append(FromMM(x), FromMM(y))
    z.SetIsRuleArea(True)
    z.SetZoneName("USB_FANOUT")
    z.SetDoNotAllowCopperPour(False)
    z.SetDoNotAllowTracks(False)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    b.Add(z)


DRU_RULE = (
    "# Vung toe chan Micro-USB (rule area USB_FANOUT): D+/D-/+5V ra khoi chan buoc 0.65 mm\n"
    '(rule "USB toe chan"\n'
    "  (condition \"A.intersectsArea('USB_FANOUT') && B.intersectsArea('USB_FANOUT')"
    " && A.Type != 'Zone' && B.Type != 'Zone'\")\n"
    "  (constraint clearance (min 0.2mm)))\n")


def ensure_dru_rule():
    path = os.path.join(HW, "do_nhiet.kicad_dru")
    txt = open(path, encoding="utf-8").read() if os.path.exists(path) else "(version 1)\n"
    if "USB_FANOUT" not in txt:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(txt.rstrip("\n") + "\n" + DRU_RULE)


def fill_save(b):
    # Vo kim loai J1 noi DAC vao dong GND (khong dung thermal): chac ve co khi,
    # va pad vo nam sat mep nen thermal chi ra duoc 1 nan -> DRC bao starved_thermal.
    for fp in b.GetFootprints():
        if fp.GetReference() == "J1":
            fp.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    b.BuildConnectivity()          # can co de bo do dong biet manh nao noi voi chan GND
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)


def drc_json():
    out = os.path.join(HW, "drc.json")
    subprocess.run([KICAD_CLI, "pcb", "drc", "--format", "json", "--severity-all", "-o", out, PCB],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(out, encoding="utf-8") as f:
        d = json.load(f)
    os.remove(out)
    return d


# ------------------------------------------------------------ chuong trinh chinh
def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--strip":
        strip_tracks(PCB)
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--strip-silk":
        strip_tracks(PCB, silk_only=True)
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--silk":
        # chi ve lai net day cau tren lop chu, giu nguyen duong day
        subprocess.run([sys.executable, os.path.abspath(__file__), "--strip-silk"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        b = pcbnew.LoadBoard(PCB)
        report_jumpers(draw_jumpers(b))
        pcbnew.SaveBoard(PCB, b)
        return
    subprocess.run([sys.executable, os.path.abspath(__file__), "--strip"], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0 = time.time()
    b = pcbnew.LoadBoard(PCB)
    pads = read_pads(b)
    r = Router(pads, FIXED, read_bodies(b), read_bodies(b, bottom=True))
    nets = [n for n in r.nets if n not in SKIP_NETS and not n.startswith("_lo_")
            and not n.startswith("unconnected-")]
    # net nhieu chan / dai di truoc
    nets.sort(key=lambda n: (-sum(1 for p in pads if p["net"] == n), n))
    print("Di day", len(nets), "net:", ", ".join(nets))
    r.setup(nets)
    ok = r.pathfinder(nets)
    print("PathFinder:", "XONG" if ok else "CON TRANH CHAP")
    if not ok:
        sys.exit(1)

    for net, w, pts in FIXED:
        add_track(b, net, w, LAY_B, pts)
    nvia = write_routes(b, r, nets, lambda n: WIDTH.get(n, DEFAULT_W))
    add_fanout_area(b)
    ensure_dru_rule()
    report_jumpers(draw_jumpers(b))
    fill_save(b)
    print(f"Tin hieu: {nvia} khuy. Thoi gian {time.time() - t0:.0f}s")


def report_jumpers(chains):
    for ch in chains:
        ends = sorted(ch["pts"])
        print(f"  Day cau {ch['k']} ({ch['net']}): {ends[0]} -> {ends[-1]}, so ghi tai {ch['label']}")


if __name__ == "__main__":
    main()
