"""First-pass PCB placement for the Trigger brain board.

Runs inside KiCad 9's Python (pcbnew). Reads hw/trigger.net, builds hw/trigger.kicad_pcb:
70 x 20 mm, 4 copper layers, main parts at fixed spots, passives packed next to the part they serve.
This is a starting point for hand placement and routing, not a finished layout.

    docker run --rm -u root -v $PWD:/w -w /w kicad/kicad:9.0 python3 tools/place.py
"""
import os, re, math
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.join(HERE, "..", "hw")
SYS_FP = os.environ.get("KICAD9_FOOTPRINT_DIR", "/usr/share/kicad/footprints")
OX, OY = 100.0, 100.0          # board origin on the sheet (mm)
W, H = 70.0, 20.0              # board size (mm)
KEEPOUT_X = 7.0                # antenna end: no copper, no parts beyond the antenna itself

mm = pcbnew.FromMM


# ------------------------------------------------------------------ netlist
def parse_netlist(path):
    s = re.sub(r"\s+", " ", open(path).read())
    comps = {}
    cpart = s[s.index("(components"):s.index("(libparts") if "(libparts" in s else s.index("(nets")]
    for blk in cpart.split("(comp (ref ")[1:]:
        ref = re.match(r'"([^"]+)"', blk).group(1)
        val = re.search(r'\(value "([^"]*)"\)', blk)
        fp = re.search(r'\(footprint "([^"]+)"\)', blk)
        sp = re.search(r'\(sheetpath \(names "[^"]*"\) \(tstamps "([^"]*)"\)\) \(tstamps "([^"]+)"\)', blk)
        comps[ref] = {"value": val.group(1) if val else "", "fp": fp.group(1) if fp else None,
                      "path": (sp.group(1).rstrip("/") + "/" + sp.group(2)) if sp else None}
    nets = {}
    for blk in s[s.index("(nets"):].split("(net (code ")[1:]:
        name = re.search(r'\(name "([^"]*)"\)', blk).group(1)
        nodes = re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', blk)
        nets[name] = nodes
    return comps, nets


# netlist exported by KiCad from the generated schematic (carries symbol links), falling back to SKiDL's
NETFILE = os.path.join(HW, "trigger_sch.net")
if not os.path.exists(NETFILE):
    NETFILE = os.path.join(HW, "trigger.net")
comps, nets = parse_netlist(NETFILE)
comps = {r: c for r, c in comps.items() if not r.startswith("#")}

# ------------------------------------------------------------------ board
board = pcbnew.BOARD()
board.SetCopperLayerCount(4)
ds = board.GetDesignSettings()
ds.SetCopperLayerCount(4)
# JLCPCB 4-layer capability-ish defaults: 0.1 mm track/space, 0.3/0.15 via (via-in-pad under the BGA is expected)
ds.m_TrackMinWidth = mm(0.09)
ds.m_MinClearance = mm(0.09)
ds.m_ViasMinSize = mm(0.25)
ds.m_MinThroughDrill = mm(0.15)
nc_default = ds.m_NetSettings.GetDefaultNetclass()
nc_default.SetClearance(mm(0.1))
nc_default.SetTrackWidth(mm(0.1))
nc_default.SetViaDiameter(mm(0.3))
nc_default.SetViaDrill(mm(0.15))

edge = pcbnew.PCB_SHAPE(board)
edge.SetShape(pcbnew.SHAPE_T_RECT)
edge.SetStart(pcbnew.VECTOR2I(mm(OX), mm(OY)))
edge.SetEnd(pcbnew.VECTOR2I(mm(OX + W), mm(OY + H)))
edge.SetLayer(pcbnew.Edge_Cuts)
edge.SetWidth(mm(0.1))
board.Add(edge)

# antenna keep-out: rule area with no copper on all layers
ko = pcbnew.ZONE(board)
ko.SetIsRuleArea(True)
ko.SetDoNotAllowTracks(True)
ko.SetDoNotAllowVias(True)
ko.SetDoNotAllowPads(False)
ko.SetDoNotAllowCopperPour(True)
ko.SetDoNotAllowFootprints(False)
ls = pcbnew.LSET()
for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
    ls.AddLayer(l)
ko.SetLayerSet(ls)
ol = ko.Outline()
ol.NewOutline()
for x, y in ((0, 0), (KEEPOUT_X - 2.0, 0), (KEEPOUT_X - 2.0, H), (0, H)):
    ol.Append(mm(OX + x), mm(OY + y))
ko.SetZoneName("ANTENNA_KEEPOUT")
board.Add(ko)

# nets
netinfo = {}
for name in nets:
    ni = pcbnew.NETINFO_ITEM(board, name)
    board.Add(ni)
    netinfo[name] = ni
pin_net = {}
for name, nodes in nets.items():
    for ref, pin in nodes:
        pin_net[(ref, pin)] = name


def load_fp(fpid):
    lib, name = fpid.split(":", 1)
    path = os.path.join(HW, "lib", "trigger.pretty") if lib == "trigger" else os.path.join(SYS_FP, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise RuntimeError("footprint not found: " + fpid)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


fps = {}
for ref, c in sorted(comps.items()):
    if not c["fp"]:
        continue
    fp = load_fp(c["fp"])
    fp.SetReference(ref)
    if c.get("path"):
        fp.SetPath(pcbnew.KIID_PATH(c["path"]))
    fp.SetValue(c["value"])
    fp.Value().SetVisible(False)
    fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
    fp.Reference().SetTextThickness(mm(0.12))
    if re.match(r"(R|C|L|FB)\d", ref):
        fp.Reference().SetLayer(pcbnew.F_Fab)      # dense passives: refdes on the assembly drawing, not silk
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.4), mm(0.4)))
        fp.Reference().SetTextThickness(mm(0.06))
    if c["value"].upper().startswith("DNP"):
        fp.SetDNP(True)
    board.Add(fp)
    for pad in fp.Pads():
        n = pin_net.get((ref, pad.GetNumber()))
        if n:
            pad.SetNet(netinfo[n])
    fps[ref] = fp

# ------------------------------------------------------------------ fixed placement (x, y from board top-left; rot deg; side)
FIXED = {
    "AE1": (3.0, 10.0, 90, "F"),     # antenna across the short end, feed toward the MCU
    "U1": (16.0, 10.0, 0, "F"),      # Balletto
    "L3": (16.0, 15.5, 0, "F"),      # Balletto core buck inductor
    "Y1": (11.5, 4.0, 0, "F"),
    "Y2": (20.5, 4.0, 0, "F"),
    "U7": (21.5, 16.8, 0, "F"),      # reset supervisor
    # middle band, between the two rows of pigtail connectors
    "MK1": (27.2, 10.6, 0, "F"),     # on-board mic, port hole through board
    "U5": (30.8, 10.0, 0, "F"),      # accelerometer
    "U4": (35.0, 10.0, 90, "F"),     # ADPD4100, under the IR connectors
    "U3": (41.0, 10.0, 0, "F"),      # TAC5112 codec
    "L1": (46.3, 10.0, 90, "F"),
    "U2": (51.3, 10.0, 0, "F"),      # nPM1300
    "L2": (56.3, 10.0, 90, "F"),
    "U6": (36.5, 10.0, 90, "B"),     # flash on the back, clear of the mic port
    "D1": (61.0, 3.8, 0, "B"),       # USB ESD
    "J1": (66.3, 10.0, 90, "F"),     # USB-C, mouth out the right edge
    "J2": (58.5, 10.0, 270, "B"),    # battery, back side
    "J3": (23.4, 10.0, 90, "B"),     # TC2030 pads, back side; its alignment holes need a clear spot on top too
    "J4": (47.5, 10.0, 90, "B"),     # SEUART header, back side
    # top edge: IR sensor pigtails (JST GH, cables exit the top edge)
    "J6": (29.6, 3.6, 180, "F"),     # IR head 1 (rim)
    "J8": (40.6, 3.6, 180, "F"),     # IR head 2 (centre)
    "J9": (51.6, 3.6, 180, "F"),     # IR head 3 (spare)
    # bottom edge: knob/LEDs, mic option, XLR
    "J7": (31.0, 16.6, 0, "F"),      # knob + LEDs (JST SH)
    "J10": (43.4, 16.4, 0, "F"),     # off-board mic option
    "J5": (53.2, 16.4, 0, "F"),      # XLR pigtail
    "SW1": (63.0, 17.4, 0, "B"),     # wake button, bottom edge
}

# RF chain in a straight 50-ohm line from the Balletto RFIO toward the antenna feed
RF_CHAIN = ["RFIO_TRX", "RF_A", "RF_B", "RF_C", "RF_ANT"]


def place(fp, x, y, rot=0, side="F"):
    if side == "B" and not fp.IsFlipped():
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT if hasattr(pcbnew, "FLIP_DIRECTION_LEFT_RIGHT") else False)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))


for ref, (x, y, r, side) in FIXED.items():
    if ref in fps:
        place(fps[ref], x, y, r, side)

placed = set(FIXED)


def bbox(fp):
    b = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd).BBox()
    if b.GetWidth() == 0:
        b = fp.GetBoundingBox(False)
    return b


def overlaps(fp, side):
    b = bbox(fp)
    if b.GetLeft() < mm(OX + 0.3) or b.GetRight() > mm(OX + W - 0.3) or b.GetTop() < mm(OY + 0.3) or b.GetBottom() > mm(OY + H - 0.3):
        return True
    if b.GetLeft() < mm(OX + KEEPOUT_X):
        return True
    for r in placed:
        o = fps.get(r)
        if o is None or o is fp:
            continue
        if r in ("J1", "J3", "MK1", "SW1", "J4") or o.IsFlipped() == (side == "B"):
            if b.Intersects(bbox(o)):
                return True
    return False


# RF chain: series parts on y = 7.6 heading left from the Balletto, shunts hanging below each node
def nets_of(ref):
    return {n for (r, p), n in pin_net.items() if r == ref}
series_x = [11.6, 10.2, 8.8, 7.4]
shunt_x = {"RF_A": 10.9, "RF_B": 9.5, "RF_C": 8.1, "RF_ANT": 6.7}
i = 0
for a, bnet in zip(RF_CHAIN, RF_CHAIN[1:]):
    for ref in sorted(comps):
        if ref not in placed and nets_of(ref) == {a, bnet}:
            place(fps[ref], series_x[i], 7.6, 0, "F"); placed.add(ref); i += 1
for ref in sorted(comps):
    ns = nets_of(ref)
    if ref not in placed and "GND" in ns and len(ns) == 2:
        node = (ns - {"GND"}).pop()
        if node in shunt_x:
            place(fps[ref], shunt_x[node], 8.9, 90, "F"); placed.add(ref)

# owner assignment for the remaining parts: the main part that shares the most specific net
MAIN = [r for r in FIXED if r[0] in "UJ" or r in ("MK1", "AE1")]
BIG_NETS = {"GND", "+1V8", "VSYS", "VBAT"}


def owner(ref):
    best = None
    for (r, p), n in pin_net.items():
        if r != ref or n in BIG_NETS:
            continue
        others = [rr for rr, pp in nets[n] if rr in MAIN]
        if not others:
            continue
        score = len(nets[n])
        if best is None or score < best[0]:
            best = (score, others[0])
    if best:
        return best[1]
    for (r, p), n in pin_net.items():      # fall back to any net (power decoupling)
        if r == ref and n != "GND":
            others = [rr for rr, pp in nets[n] if rr in MAIN]
            if others:
                return "U1" if "U1" in others else others[0]
    return "U1"


rest = [r for r in sorted(fps) if r not in placed]
rest.sort(key=lambda r: (owner(r), r))
unplaced = []
for ref in rest:
    fp = fps[ref]
    o = fps[owner(ref)]
    ox, oy = pcbnew.ToMM(o.GetPosition().x) - OX, pcbnew.ToMM(o.GetPosition().y) - OY
    done = False
    for side in ("F", "B"):
        for rad in [i * 0.35 for i in range(4, 60)]:
            steps = max(8, int(2 * math.pi * rad / 0.6))
            for k in range(steps):
                a = 2 * math.pi * k / steps
                x, y = ox + rad * math.cos(a), oy + rad * math.sin(a)
                rot = 0 if abs(math.cos(a)) < 0.7 else 90
                place(fp, x, y, rot, side)
                if not overlaps(fp, side):
                    placed.add(ref)
                    done = True
                    break
            if done:
                break
        if done:
            break
        if fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    if not done:
        unplaced.append(ref)
        place(fp, W + 5, H / 2, 0, "F")

# ground pours on the inner layers (L2 solid GND, L3 power/GND) — filled later in KiCad
for layer in (pcbnew.In1_Cu,):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(netinfo["GND"])
    zo = z.Outline()
    zo.NewOutline()
    for x, y in ((KEEPOUT_X - 2.0, 0), (W, 0), (W, H), (KEEPOUT_X - 2.0, H)):
        zo.Append(mm(OX + x), mm(OY + y))
    z.SetZoneName("GND_L2")
    board.Add(z)

out = os.path.join(HW, "trigger.kicad_pcb")
board.Save(out)
print("placed", len(placed), "of", len(fps), "unplaced:", unplaced)
