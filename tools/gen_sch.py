"""Readable multi-page KiCad schematic for the Trigger brain board.

Source of truth stays hw/trigger.py (SKiDL) -> hw/trigger.net. This script reads the netlist and lays it out
as a root page plus one page per block. Every pin gets a short wire stub ending in a power symbol or a global
net label, so connectivity is by name; decoupling caps sit in a row under the chip they serve.

Run inside KiCad 9's container (needs its symbol libraries):
    docker run --rm -u root -v $PWD:/w -w /w kicad/kicad:9.0 python3 tools/gen_sch.py
"""
import os, re, uuid, math

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.normpath(os.path.join(HERE, "..", "hw"))
SYS_SYM = os.environ.get("KICAD9_SYMBOL_DIR", "/usr/share/kicad/symbols")
BOARD = os.environ.get("BOARD", "trigger")   # "trigger" (brain board) or "xlr" (XLR jack board)
PROJECT = BOARD
G = 2.54


def uid(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, ("trigger/" if BOARD == "trigger" else BOARD + "/") + "/".join(map(str, parts))))


# ------------------------------------------------------------------ s-expressions
def parse(text):
    toks = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    pos = 0

    def rd():
        nonlocal pos
        t = toks[pos]; pos += 1
        if t == "(":
            out = []
            while toks[pos] != ")":
                out.append(rd())
            pos += 1
            return out
        return t
    return rd()


def dump(e, ind=0):
    if not isinstance(e, list):
        return e
    if all(not isinstance(x, list) for x in e):
        return "(" + " ".join(e) + ")"
    pad = "\t" * (ind + 1)
    head = [x for x in e[:2] if not isinstance(x, list)] if not isinstance(e[0], list) else []
    s = "(" + " ".join(head)
    rest = e[len(head):]
    for x in rest:
        s += "\n" + pad + dump(x, ind + 1) if isinstance(x, list) else " " + x
    return s + "\n" + "\t" * ind + ")"


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def unq(s):
    return s[1:-1].replace('\\"', '"').replace("\\\\", "\\") if s.startswith('"') else s


def find(e, key):
    return [x for x in e if isinstance(x, list) and x and x[0] == key]


# ------------------------------------------------------------------ netlist
def parse_netlist(path):
    s = re.sub(r"\s+", " ", open(path).read())
    comps = {}
    cpart = s[s.index("(components"):s.index("(libparts") if "(libparts" in s else s.index("(nets")]
    for blk in cpart.split("(comp (ref ")[1:]:
        ref = re.match(r'"([^"]+)"', blk).group(1)
        g = lambda pat: (re.search(pat, blk).group(1) if re.search(pat, blk) else "")
        comps[ref] = {
            "value": g(r'\(value "((?:[^"\\]|\\.)*)"\)'),
            "fp": g(r'\(footprint "([^"]+)"\)'),
            "ds": g(r'\(name "Datasheet"\) "([^"]*)"'),
            "note": g(r'\(name "Note"\) "((?:[^"\\]|\\.)*)"'),
            "lib": g(r'\(libsource \(lib "([^"]+)"\)'),
            "part": g(r'\(part "([^"]+)"\)'),
        }
    nets = {}
    for blk in s[s.index("(nets"):].split("(net (code ")[1:]:
        name = re.search(r'\(name "([^"]*)"\)', blk).group(1)
        nets[name] = re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', blk)
    return comps, nets


comps, nets = parse_netlist(os.path.join(HW, BOARD + ".net"))
pin_net = {(r, p): n for n, nodes in nets.items() for r, p in nodes}

# ------------------------------------------------------------------ symbol libraries
_libcache = {}


def lib_symbol(libname, part):
    """Return (lib_id, flattened symbol s-expr renamed to lib_id)."""
    nick = "trigger" if libname.endswith(".kicad_sym") else libname
    path = os.path.join(HW, "lib", libname) if libname.endswith(".kicad_sym") else os.path.join(SYS_SYM, libname + ".kicad_sym")
    if path not in _libcache:
        _libcache[path] = {unq(x[1]): x for x in find(parse(open(path).read()), "symbol")}
    syms = _libcache[path]
    sym = [x if not isinstance(x, list) else x for x in syms[part]]
    ext = find(sym, "extends")
    if ext:   # flatten: take parent's graphics/pins, child's properties
        parent = syms[unq(ext[0][1])]
        pname = unq(parent[1])
        sym = [x for x in sym if not (isinstance(x, list) and x[0] == "extends")]
        props = {unq(p[1]) for p in find(sym, "property")}
        for x in parent[2:]:
            if isinstance(x, list) and x[0] == "symbol":
                x = [x[0], q(unq(x[1]).replace(pname, part, 1))] + x[2:]
                sym.append(x)
            elif isinstance(x, list) and x[0] == "property" and unq(x[1]) not in props:
                sym.append(x)
            elif isinstance(x, list) and x[0] in ("pin_names", "pin_numbers") and not find(sym, x[0]):
                sym.insert(2, x)
    lib_id = f"{nick}:{part}"
    return lib_id, [sym[0], q(lib_id)] + sym[2:]


def pins_of(sym):
    """{number: (x, y, angle, name)} in symbol coordinates (unit 1 / common)."""
    out = {}

    def walk(e):
        for x in e:
            if isinstance(x, list):
                if x[0] == "pin":
                    at = find(x, "at")[0]
                    num = unq(find(x, "number")[0][1])
                    name = unq(find(x, "name")[0][1])
                    out[num] = (float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0, name)
                elif x[0] == "symbol":
                    walk(x)
    walk(sym)
    return out


def bbox_of(sym):
    xs, ys = [], []
    for num, (x, y, a, n) in pins_of(sym).items():
        xs.append(x); ys.append(y)

    def walk(e):
        for x in e:
            if isinstance(x, list):
                if x[0] in ("start", "end", "xy", "center"):
                    try:
                        xs.append(float(x[1])); ys.append(float(x[2]))
                    except ValueError:
                        pass
                walk(x)
    walk([x for x in sym if isinstance(x, list) and x[0] == "symbol"])
    if not xs:
        return (-2.54, -2.54, 2.54, 2.54)
    return (min(xs), min(ys), max(xs), max(ys))


# ------------------------------------------------------------------ readable names for SKiDL auto nets (N$12)
def _rename_auto_nets():
    global nets, pin_net
    used = set(nets)
    ren = {}
    for n, nodes in nets.items():
        if not n.startswith("N$"):
            continue
        cands = sorted(nodes, key=lambda rp: (rp[0][0] != "U", rp[0][0] not in "JY", rp[0]))
        ref, pin = cands[0]
        c = comps[ref]
        _, sym = lib_symbol(c["lib"], c["part"])
        pname = pins_of(sym).get(pin, (0, 0, 0, pin))[3]
        if pname in ("~", "") or len(pins_of(sym)) <= 3:
            pname = "P" + pin
        base = re.sub(r"[^A-Za-z0-9_+]", "_", f"{ref}_{pname}")
        new, k = base, 2
        while new in used:
            new, k = f"{base}_{k}", k + 1
        used.add(new)
        ren[n] = new
    nets = {ren.get(n, n): v for n, v in nets.items()}
    pin_net = {(r, p): n for n, nodes in nets.items() for r, p in nodes}
    return ren


RENAMED = _rename_auto_nets()

# ------------------------------------------------------------------ net classification
POWER_NETS = {n for n in nets if n.startswith("+") or n in ("GND", "VSYS", "VBAT", "VBUS")}
FLAG_NETS = [n for n in ["GND", "+1V8", "+3V3", "VBAT", "VBUS"] if n in nets] + sorted(n for n in nets if n.startswith("B1_VDD_") or n.endswith("AVDD"))

# ------------------------------------------------------------------ page assignment
PAGES = [
    ("power", "Power: USB-C, charger/PMIC, battery"),
    ("mcu", "MCU: Balletto B1, clocks, radio, flash, debug"),
    ("audio", "Audio: TAC5112 codec, mic, XLR line out with phantom protection"),
    ("sensors", "Sensors: ADPD4100 optical front end, IR head pigtails, accelerometer"),
    ("ui", "User interface: knob and LEDs"),
]
MAIN_PAGE = {"U2": "power", "J1": "power", "D1": "power", "J2": "power", "SW1": "power",
             "U1": "mcu", "U6": "mcu", "U7": "mcu", "J3": "mcu", "J4": "mcu", "AE1": "mcu",
             "U3": "audio", "MK1": "audio", "J5": "audio",
             "U4": "sensors", "U5": "sensors", "J6": "sensors", "J8": "sensors", "J9": "sensors", "J10": "audio",
             "J7": "ui"}
BIG = {"GND", "+1V8", "VSYS", "VBAT"}
if BOARD == "xlr":
    PAGES = [("xlr_jack", "XLR jack board: phantom-rated DC block, 58 V TVS, bleed, -20 dB pad option")]
    MAIN_PAGE = {"J1": "xlr_jack", "J2": "xlr_jack"}
if BOARD == "irhead":
    PAGES = [("ir_head", "IR sensor head: CW IR LED, photodiode TIA, line driver, ID chip, standard head plug")]
    MAIN_PAGE = {"J1": "ir_head", "U1": "ir_head", "U2": "ir_head", "D1": "ir_head", "D2": "ir_head"}
    FLAG_NETS = FLAG_NETS + ["V_HEAD", "V_AMP"]


def owner(ref):
    best = None
    for (r, p), n in pin_net.items():
        if r != ref or n in BIG:
            continue
        others = [x for x, _ in nets[n] if x in MAIN_PAGE and x != ref]
        if others and (best is None or len(nets[n]) < best[0]):
            best = (len(nets[n]), others[0])
    if best:
        return best[1]
    for (r, p), n in pin_net.items():
        if r == ref and n != "GND":
            others = [x for x, _ in nets[n] if x in MAIN_PAGE]
            if others:
                return "U1" if "U1" in others else others[0]
    return "U1" if "U1" in MAIN_PAGE else next(iter(MAIN_PAGE))


page_of, owner_of = {}, {}
for ref in comps:
    if ref in MAIN_PAGE:
        page_of[ref] = MAIN_PAGE[ref]
    else:
        owner_of[ref] = owner(ref)
        page_of[ref] = MAIN_PAGE[owner_of[ref]]

# ------------------------------------------------------------------ drawing helpers
ROOT_UUID = uid("root")


class Sheet:
    def __init__(self, name, title, page_no, paper="A3"):
        self.name, self.title, self.page_no, self.paper = name, title, page_no, paper
        self.uuid = uid("sheet", name)
        self.items, self.libs = [], {}
        self.n = 0

    def nid(self, *k):
        self.n += 1
        return uid(self.name, self.n, *k)

    def path(self):
        return f"/{ROOT_UUID}/{self.uuid}"

    def wire(self, x1, y1, x2, y2):
        self.items.append(["wire", ["pts", ["xy", f"{x1:.2f}", f"{y1:.2f}"], ["xy", f"{x2:.2f}", f"{y2:.2f}"]],
                           ["stroke", ["width", "0"], ["type", "default"]], ["uuid", q(self.nid("w"))]])

    def text(self, x, y, s, size=2.0):
        self.items.append(["text", q(s), ["exclude_from_sim", "no"], ["at", f"{x:.2f}", f"{y:.2f}", "0"],
                           ["effects", ["font", ["size", str(size), str(size)], ["bold", "yes"]], ["justify", "left", "bottom"]],
                           ["uuid", q(self.nid("t"))]])

    def note(self, x, y, s):
        self.items.append(["text", q(s), ["exclude_from_sim", "no"], ["at", f"{x:.2f}", f"{y:.2f}", "0"],
                           ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "top"]],
                           ["uuid", q(self.nid("n"))]])

    def glabel(self, x, y, net, out_angle):
        ang = {0: 0, 90: 90, 180: 180, 270: 270}[out_angle]
        just = "left" if ang in (0, 90) else "right"
        self.items.append(["global_label", q(net), ["shape", "passive"], ["at", f"{x:.2f}", f"{y:.2f}", str(ang)],
                           ["fields_autoplaced", "yes"],
                           ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", just]],
                           ["uuid", q(self.nid("gl", net))],
                           ["property", q("Intersheetrefs"), q("${INTERSHEET_REFS}"), ["at", f"{x:.2f}", f"{y:.2f}", "0"],
                            ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]]])

    def noconn(self, x, y):
        self.items.append(["no_connect", ["at", f"{x:.2f}", f"{y:.2f}"], ["uuid", q(self.nid("nc"))]])

    def add_lib(self, lib_id, sym):
        self.libs.setdefault(lib_id, sym)

    def symbol(self, lib_id, x, y, rot, ref, value, fp="", ds="", note="", pins=(), dnp=False, power=False, in_bom=True,
               ref_at=None, val_at=None):
        # field placement: (x, y, angle, justify). Field angles are stored relative to the symbol, so a
        # horizontal label on a 90/270-rotated symbol needs angle 90.
        fa = "90" if rot in (90, 270) else "0"
        rx, ry, ra, rj = ref_at or (x, y - 3, fa, None)
        vx, vy, va, vj = val_at or (x, y + 3, fa, None)
        fx = lambda j: [["justify", j]] if j else []
        props = [["property", q("Reference"), q(ref), ["at", f"{rx:.2f}", f"{ry:.2f}", ra],
                  ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]] if power else ["effects", ["font", ["size", "1.27", "1.27"]]] + fx(rj)],
                 ["property", q("Value"), q(value), ["at", f"{vx:.2f}", f"{vy:.2f}", va], ["effects", ["font", ["size", "1.27", "1.27"]]] + fx(vj)],
                 ["property", q("Footprint"), q(fp), ["at", f"{x:.2f}", f"{y:.2f}", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
                 ["property", q("Datasheet"), q(ds or "~"), ["at", f"{x:.2f}", f"{y:.2f}", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]]]
        if note:
            props.append(["property", q("Note"), q(note), ["at", f"{x:.2f}", f"{y:.2f}", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]])
        self.items.append(["symbol", ["lib_id", q(lib_id)], ["at", f"{x:.2f}", f"{y:.2f}", str(rot)], ["unit", "1"],
                           ["exclude_from_sim", "no"], ["in_bom", "no" if (power or not in_bom) else "yes"], ["on_board", "no" if power else "yes"],
                           ["dnp", "yes" if dnp else "no"], ["uuid", q(uid(self.name, "sym", ref, x, y))]] + props +
                          [["pin", q(p), ["uuid", q(uid(self.name, ref, "pin", p, x, y))]] for p in pins] +
                          [["instances", ["project", q(PROJECT), ["path", q(self.path()), ["reference", q(ref)], ["unit", "1"]]]]])

    def write(self, extra_head=()):
        e = ["kicad_sch", ["version", "20250114"], ["generator", q("trigger_gen_sch")], ["generator_version", q("9.0")],
             ["uuid", q(self.uuid)], ["paper", q(self.paper)],
             ["title_block", ["title", q(self.title)], ["date", q("2026-12-16")], ["rev", q("0 draft")],
              ["company", q("Trigger")], ["comment", "1", q(f"Generated by tools/gen_sch.py from hw/{BOARD}.net (SKiDL source hw/{BOARD}.py)")]],
             ["lib_symbols"] + list(self.libs.values())] + list(extra_head) + self.items
        with open(os.path.join(HW, self.name + ".kicad_sch"), "w") as f:
            f.write(dump(e) + "\n")


# power symbols: one per power net, cloned from power:+3V3 (rail up) or power:GND (rail down)
_pw = {}


def power_symbol(net):
    if net in _pw:
        return _pw[net]
    base = "GND" if net == "GND" else "+3V3"
    lib_id, sym = lib_symbol("power", base)
    name = "GND" if net == "GND" else net
    sym = parse(dump(sym).replace('"+3V3', '"' + name).replace('"power:+3V3"', q("power:" + name)))
    new_id = "power:" + name
    sym[1] = q(new_id)
    for p in find(sym, "property"):
        if unq(p[1]) == "Value":
            p[2] = q(net)
    _pw[net] = (new_id, sym, net == "GND")
    return _pw[net]


def rot_pt(x, y, rot):
    r = math.radians(rot)
    return (x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r))


def pin_points(sym, X, Y, rot):
    """{num: (px, py, outward_angle_deg_schematic)} for a symbol placed at X, Y, rot."""
    out = {}
    for num, (x, y, a, name) in pins_of(sym).items():
        rx, ry = rot_pt(x, y, rot)
        out[num] = (X + rx, Y - ry, (a + 180 + rot) % 360)
    return out


# outward angle (symbol frame, y up) -> step direction in schematic coords (y down)
OUTDIR = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}
LABEL_ANG = {(-1, 0): 180, (1, 0): 0, (0, -1): 90, (0, 1): 270}


def snap(v):
    return round(v / 1.27) * 1.27


def place_part(sh, ref, X, Y, rot=0, stub=2.54):
    c = comps[ref]
    lib_id, sym = lib_symbol(c["lib"], c["part"])
    sh.add_lib(lib_id, sym)
    pts = pin_points(sym, X, Y, rot)
    dnp = c["value"].upper().startswith("DNP")
    x0, ymin, x1, ymax = bbox_of(sym)
    if len(pts) > 3 or ref[0] in "UJ" or ref in ("MK1", "AE1"):
        ref_at, val_at = (X, Y - ymax - 1.8, "0", None), (X, Y - ymin + 1.8, "0", None)
        if rot in (90, 270):
            ref_at, val_at = None, None
    elif rot in (90, 270):
        ref_at, val_at = (X, Y - 2.0, "90", None), (X, Y + 2.0, "90", None)
    else:
        ref_at, val_at = (X + 1.8, Y - 0.9, "0", "left"), (X + 1.8, Y + 0.9, "0", "left")
    sh.symbol(lib_id, X, Y, rot, ref, c["value"], c["fp"], c["ds"], c["note"], pins=sorted(pts), dnp=dnp,
              ref_at=ref_at, val_at=val_at, in_bom="Tag-Connect" not in c["fp"])
    for num, (px, py, oa) in pts.items():
        dx, dy = OUTDIR[int(round(oa)) % 360]
        net = pin_net.get((ref, num))
        if net is None:
            sh.noconn(px, py)
            continue
        ex, ey = px + dx * stub, py + dy * stub
        sh.wire(px, py, ex, ey)
        if net in POWER_NETS:
            pid, psym, is_gnd = power_symbol(net)
            sh.add_lib(pid, psym)
            # rail symbols point outward: +V body up at rot 0, GND body down at rot 0
            if is_gnd:
                prot = {(0, 1): 0, (0, -1): 180, (-1, 0): 270, (1, 0): 90}[(dx, dy)]
            else:
                prot = {(0, -1): 0, (0, 1): 180, (-1, 0): 90, (1, 0): 270}[(dx, dy)]
            sh.pwr_count = getattr(sh, "pwr_count", 0) + 1
            flip = prot == 90          # field drawn at 180 deg: KiCad mirrors the justification
            if (dx, dy) == (-1, 0):
                vat = (ex - 4.6, ey, "90", "left" if flip else "right")
            elif (dx, dy) == (1, 0):
                vat = (ex + 4.6, ey, "90", "right" if flip else "left")
            else:
                vat = (ex, ey + (3.6 if (dy > 0) == (not is_gnd) or is_gnd and dy > 0 else -3.6), "0", None)
                vat = (ex, ey + (3.8 if dy > 0 else -3.8), "0", None)
            sh.symbol(pid, ex, ey, prot, f"#PWR{sh.page_no}{sh.pwr_count:03d}", net, power=True, pins=["1"], val_at=vat)
        else:
            sh.glabel(ex, ey, net, LABEL_ANG[(dx, dy)])
    return bbox_of(sym)


def comps_pins(ref):
    c = comps[ref]
    return pins_of(lib_symbol(c["lib"], c["part"])[1])


def grid_rot(ref):
    """Rotate so the two signal pins run left-right."""
    pins = comps_pins(ref)
    angs = [a for (x, y, a, n) in pins.values()]
    sig = [pins[p][2] for p in ("1", "2") if p in pins] or angs
    return 0 if all(int(a) % 180 == 0 for a in sig) else 90


def is_decoupling(ref):
    ns = {pin_net.get((ref, p)) for p in ("1", "2")}
    return ref[0] in "C" and ns <= POWER_NETS and len(ns) == 2


# ------------------------------------------------------------------ build pages
sheets = []
for i, (name, title) in enumerate(PAGES):
    sh = Sheet(name, title, i + 2)
    sheets.append(sh)
    mains = [r for r in MAIN_PAGE if MAIN_PAGE[r] == name]
    sh.text(20, 22, title, 3.0)
    # plan each group (main part + its passives) as a box, then flow boxes into bands
    groups = []
    for m in mains:
        c = comps[m]
        lib_id, sym = lib_symbol(c["lib"], c["part"])
        x0, ymin, x1, ymax = bbox_of(sym)
        mine = sorted([r for r in owner_of if owner_of[r] == m], key=lambda r: r)
        dec = [r for r in mine if is_decoupling(r)]
        oth = [r for r in mine if not is_decoupling(r)]
        cols = 1 if len(oth) <= 12 else 2 if len(oth) <= 30 else 3
        rows = (len(oth) + cols - 1) // cols
        sym_w, sym_h = x1 - x0, ymax - ymin
        left_pad = 25.0
        grid_x = left_pad + sym_w + 40.0
        w = max(grid_x + (60.96 * cols if oth else 0), left_pad + 10.16 * min(len(dec), 12)) + 15
        dec_rows = (len(dec) + 11) // 12
        h = max(sym_h + 20 + 22.86 * dec_rows, 10.16 * rows) + 20
        groups.append((m, sym, x0, ymin, x1, ymax, dec, oth, cols, left_pad, grid_x, w, h))
    page_w = 420.0
    sh.paper = "A3"
    cx, cy, band_h = 20.0, 35.0, 0.0
    for (m, sym, x0, ymin, x1, ymax, dec, oth, cols, left_pad, grid_x, w, h) in groups:
        if cx + w > page_w - 15 and cx > 20.0:
            cx, cy, band_h = 20.0, cy + band_h + 10, 0.0
        X = snap(cx + left_pad - x0)
        Y = snap(cy + 10 + ymax)
        place_part(sh, m, X, Y)
        by = Y - ymin + 18
        for k, r in enumerate(dec):
            place_part(sh, r, snap(cx + left_pad + 10.16 * (k % 12)), snap(by + 22.86 * (k // 12)), 0)
        slot = [0] * cols
        for k, r in enumerate(oth):
            col = min(range(cols), key=lambda i: slot[i])
            rr = grid_rot(r)
            tall = len(comps_pins(r)) > 2
            if tall:
                slot[col] += 0.5
            place_part(sh, r, snap(cx + grid_x + 60.96 * col), snap(cy + 10 + 10.16 * slot[col]), rr)
            slot[col] += 1.5 if tall else 1
        cx += w
        band_h = max(band_h, h)
    sh.bottom = cy + band_h
    if sh.bottom > 297 - (75 if name == "power" else 40):
        sh.paper = "A2"

# PWR_FLAGs on the power page (no-footprint symbols tell ERC these nets are driven)
ps = sheets[0]
flag_lib, flag_sym = lib_symbol("power", "PWR_FLAG")
ps.add_lib(flag_lib, flag_sym)
fx = 40.0
fy = ps.bottom + 15
ps.text(30, fy, "Power flags (tell ERC these rails are driven)", 2.0)
for k, net in enumerate(FLAG_NETS):
    X, Y = snap(fx + 25.4 * k), snap(fy + 15)
    ps.symbol(flag_lib, X, Y, 0, f"#FLG{k + 1:02d}", "PWR_FLAG", power=True, pins=["1"])
    ps.wire(X, Y, X, Y + 5.08)
    if net in POWER_NETS:
        pid, psym, is_gnd = power_symbol(net)
        ps.add_lib(pid, psym)
        ps.pwr_count = getattr(ps, "pwr_count", 0) + 1
        ps.symbol(pid, X, Y + 5.08, 0 if is_gnd else 180, f"#PWR2{ps.pwr_count:03d}", net, power=True, pins=["1"])
    else:
        ps.glabel(X, Y + 5.08, net, 270)

for sh in sheets:
    sh.write()

# ------------------------------------------------------------------ root page with sheet symbols and a block summary
ROOT_TITLE = {"trigger": ("Trigger brain board rev 0 (draft)", "Trigger brain board, rev 0 (draft: do not fabricate)",
                           "70 x 20 mm, 4 layers. Alif Balletto B1 (M55 + BLE), TAC5112 codec, ADPD4100 optical AFE, nPM1300 PMIC.\n"
                           "Connections between pages are by global net label; power rails by power symbol.\n"
                           "Design source: hw/trigger.py (SKiDL). This drawing is generated by tools/gen_sch.py; see docs/design-notes.md."),
              "irhead": ("Trigger IR sensor head rev 0 (draft)", "Trigger IR sensor head, rev 0 (draft: reference design)",
                         "Standard head plug (JST GH 5): 1 V_HEAD 2.8 V, 2 SIG+, 3 SIG-, 4 ID, 5 GND. Sends line-level audio of the drum to the brain board.\n"
                         "Design source: hw/irhead.py (SKiDL). This drawing is generated by tools/gen_sch.py (BOARD=irhead); see docs/design-notes.md."),
              "xlr": ("Trigger XLR jack board rev 0 (draft)", "Trigger XLR jack board, rev 0 (draft: do not fabricate)",
                      "Sits behind the male XLR on the end of the brain board's J5 audio pigtail. Holds every part that must stand off 48 V phantom.\n"
                      "Design source: hw/xlr.py (SKiDL). This drawing is generated by tools/gen_sch.py (BOARD=xlr); see docs/design-notes.md.")}[BOARD]
root = Sheet(BOARD, ROOT_TITLE[0], 1)
root.uuid = ROOT_UUID
root.text(25, 25, ROOT_TITLE[1], 3.5)
root.note(25, 32, ROOT_TITLE[2])
for k, sh in enumerate(sheets):
    X, Y = 30 + 75 * (k % 5), 70
    root.items.append(["sheet", ["at", f"{X}", f"{Y}"], ["size", "60", "25"], ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"],
                       ["fields_autoplaced", "yes"], ["stroke", ["width", "0.1524"], ["type", "solid"]], ["fill", ["color", "0", "0", "0", "0.0000"]],
                       ["uuid", q(sh.uuid)],
                       ["property", q("Sheetname"), q(sh.name.upper() if sh.name != "mcu" else "MCU"), ["at", f"{X}", f"{Y - 0.7}", "0"],
                        ["effects", ["font", ["size", "1.6", "1.6"]], ["justify", "left", "bottom"]]],
                       ["property", q("Sheetfile"), q(sh.name + ".kicad_sch"), ["at", f"{X}", f"{Y + 25.6}", "0"],
                        ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "top"]]],
                       ["instances", ["project", q(PROJECT), ["path", q("/" + ROOT_UUID), ["page", q(str(sh.page_no))]]]]])
    root.note(X + 2, Y + 3, "\n".join(re.findall(r".{1,34}(?:\s|$)", sh.title)))
root.write(extra_head=())
# root needs sheet_instances
p = os.path.join(HW, BOARD + ".kicad_sch")
txt = open(p).read().rstrip()
assert txt.endswith(")")
txt = txt[:-1] + '\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)\n'
open(p, "w").write(txt)
print("renamed nets:", RENAMED)
print("pages:", [(s.name, sum(1 for i in s.items if i[0] == "symbol")) for s in sheets])
print("parts per page:", {n: sum(1 for r in page_of if page_of[r] == n) for n, _ in PAGES}, "total", len(page_of))
