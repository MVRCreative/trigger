"""First-pass placement for the XLR jack board (hw/xlr.net -> hw/xlr.kicad_pcb).

Runs inside KiCad 9's Python:  docker run --rm -u root -v $PWD:/w -w /w kicad/kicad:9.0 python3 tools/place_xlr.py
2 layers, about 30 x 47.5 mm. The Neutrik NC3MAH sits on the bottom edge (its panel line is the board edge),
the GH clip from the brain board is on the top edge, and the four 8 x 10 mm DC-block caps sit in between.
"""
import os, re
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.join(HERE, "..", "hw")
SYS_FP = os.environ.get("KICAD9_FOOTPRINT_DIR", "/usr/share/kicad/footprints")
OX, OY = 100.0, 100.0
W, H = 30.0, 47.5
mm = pcbnew.FromMM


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
        nets[name] = re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', blk)
    return comps, nets


NETFILE = os.path.join(HW, "xlr_sch.net")
if not os.path.exists(NETFILE):
    NETFILE = os.path.join(HW, "xlr.net")
comps, nets = parse_netlist(NETFILE)
comps = {r: c for r, c in comps.items() if not r.startswith("#")}
pin_net = {(r, p): n for n, nodes in nets.items() for r, p in nodes}
nets_of = lambda ref: {n for (r, p), n in pin_net.items() if r == ref}

board = pcbnew.BOARD()
ds = board.GetDesignSettings()
ncd = ds.m_NetSettings.GetDefaultNetclass()
ncd.SetClearance(mm(0.2))
ncd.SetTrackWidth(mm(0.3))
ncd.SetViaDiameter(mm(0.6))
ncd.SetViaDrill(mm(0.3))
edge = pcbnew.PCB_SHAPE(board)
edge.SetShape(pcbnew.SHAPE_T_RECT)
edge.SetStart(pcbnew.VECTOR2I(mm(OX), mm(OY)))
edge.SetEnd(pcbnew.VECTOR2I(mm(OX + W), mm(OY + H)))
edge.SetLayer(pcbnew.Edge_Cuts)
edge.SetWidth(mm(0.1))
board.Add(edge)

netinfo = {}
for name in nets:
    ni = pcbnew.NETINFO_ITEM(board, name)
    board.Add(ni)
    netinfo[name] = ni

fps = {}
for ref, c in sorted(comps.items()):
    lib, name = c["fp"].split(":", 1)
    fp = pcbnew.FootprintLoad(os.path.join(SYS_FP, lib + ".pretty"), name)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    fp.SetReference(ref)
    if c.get("path"):
        fp.SetPath(pcbnew.KIID_PATH(c["path"]))
    fp.SetValue(c["value"])
    fp.Value().SetVisible(False)
    fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
    fp.Reference().SetTextThickness(mm(0.12))
    if c["value"].upper().startswith("DNP"):
        fp.SetDNP(True)
    board.Add(fp)
    for pad in fp.Pads():
        n = pin_net.get((ref, pad.GetNumber()))
        if n:
            pad.SetNet(netinfo[n])
    fps[ref] = fp


def find(prefix, *want):
    hits = [r for r in comps if re.match(prefix + r"\d", r) and set(want) <= nets_of(r)]
    assert len(hits) == 1, (prefix, want, hits)
    return hits[0]


pos = {"J1": (15.0, 3.6, 180), "J2": (11.34, 29.7, 0)}   # GH clip on the top edge; XLR panel line on the bottom edge
for row, leg in ((12.0, "HOT"), (22.0, "COLD")):
    pos[find("C", f"PAD_{leg}", f"MID_{leg}")] = (6.5, row, 0)      # + (pad 1) faces left, to the pad resistor
    pos[find("C", f"XLR_{leg}", f"MID_{leg}")] = (18.5, row, 180)   # + faces right, to the XLR side
    pos[find("R", f"MID_{leg}", "GND")] = (12.5, row, 90)
    pos[find("D", f"XLR_{leg}", "GND")] = (26.8, row - 2.5, 90)
    pos[find("R", f"XLR_{leg}", "GND")] = (26.8, row + 2.5, 90)
    pos[find("R", f"IN_{leg}", f"PAD_{leg}")] = (6.0, 2.2 if leg == "HOT" else 5.0, 0)
pos[find("R", "PAD_HOT", "PAD_COLD")] = (2.4, 3.6, 90)
pos[find("R", "XLR_SHELL", "GND")] = (25.0, 3.6, 0)

for ref, (x, y, rot) in pos.items():
    fps[ref].SetOrientationDegrees(rot)
    fps[ref].SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))
missing = set(fps) - set(pos)

for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(netinfo["GND"])
    zo = z.Outline()
    zo.NewOutline()
    for x, y in ((0, 0), (W, 0), (W, H), (0, H)):
        zo.Append(mm(OX + x), mm(OY + y))
    z.SetZoneName("GND_" + ("TOP" if layer == pcbnew.F_Cu else "BOT"))
    board.Add(z)

board.Save(os.path.join(HW, "xlr.kicad_pcb"))
print("placed", len(pos), "of", len(fps), "unplaced:", sorted(missing))
