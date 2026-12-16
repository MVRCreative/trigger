"""Generate the custom KiCad symbol library and footprints for the trigger board.

Every pin number here comes from the vendor datasheet named next to each part.
Footprints marked VERIFY are drafted from package outlines and must be checked
against the vendor land pattern before fabrication.

Run:  python tools/gen_lib.py
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "hw", "lib")
PRETTY = os.path.join(LIB, "trigger.pretty")
os.makedirs(PRETTY, exist_ok=True)

G = 2.54  # pin pitch on symbols (mm)


# ---------------------------------------------------------------- symbols
def sym(name, ref, left, right, footprint, datasheet, descr, value=None):
    """Box symbol. left/right: lists of (num, name, etype) or None for a gap."""
    n = max(len(left), len(right))
    maxname = max([len(p[1]) for p in left + right if p] + [4])
    w = max(15.24, round((maxname * 1.27 * 2 + 5.08) / G) * G)
    h = (n + 1) * G
    top = h / 2
    out = []
    out.append(f'  (symbol "{name}" (in_bom yes) (on_board yes)')
    out.append(f'    (property "Reference" "{ref}" (at 0 {top + 2.54:.2f} 0) (effects (font (size 1.27 1.27))))')
    out.append(f'    (property "Value" "{value or name}" (at 0 {-top - 2.54:.2f} 0) (effects (font (size 1.27 1.27))))')
    out.append(f'    (property "Footprint" "{footprint}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
    out.append(f'    (property "Datasheet" "{datasheet}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
    out.append(f'    (property "Description" "{descr}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
    out.append(f'    (symbol "{name}_0_1" (rectangle (start {-w/2:.2f} {top:.2f}) (end {w/2:.2f} {-top:.2f}) (stroke (width 0.254) (type default)) (fill (type background))))')
    out.append(f'    (symbol "{name}_1_1"')
    for side, pins in (("L", left), ("R", right)):
        for i, p in enumerate(pins):
            if not p:
                continue
            num, pname, et = p
            y = top - G * (i + 1)
            if side == "L":
                x, ang = -w / 2 - 5.08, 0
            else:
                x, ang = w / 2 + 5.08, 180
            out.append(f'      (pin {et} line (at {x:.2f} {y:.2f} {ang}) (length 5.08) (name "{pname}" (effects (font (size 1.016 1.016)))) (number "{num}" (effects (font (size 1.016 1.016)))))')
    out.append("    )")
    out.append("  )")
    return "\n".join(out)


def P(num, name, et="passive"):
    return (str(num), name, et)


symbols = []

# --- Alif Balletto B1, FBGA120 (ADTS0009 v1.9 Figure 4-2 and Table 4-1)
balls = {}
for line in open(os.path.join(ROOT, "tools", "b1_fbga120_balls.txt")):
    b, n = line.split(None, 1)
    balls[b] = n.strip()
power_in = {"VDD_MAIN", "VDD_BUCK", "VDD_IO_1V8", "VDD_IO_FLEX", "VDD_USB_3V3", "VDD_CORE_0V8",
            "VDD_LNAPA_0V8", "VDD_SX_0V8", "VDD_TRX_0V8", "VDD_MIPI_0V8"}
power_out = {"VREG_CORE_0V8", "VREG_DIG_1V8", "VREG_LP_1V8", "VREG_MIPI_1V8", "VREG_AON", "VSW"}
gnd = {"VSS", "VSS_ANA", "VSS_BUCK"}
left, right = [], []
order = sorted(balls.items(), key=lambda kv: (kv[1], kv[0]))
for b, n in order:
    if n.startswith("GPIO"):
        continue
    if n in power_in:
        et = "power_in"
    elif n in power_out:
        et = "power_out"
    elif n in gnd:
        et = "power_in"
    elif n == "N.C.":
        et = "no_connect" if b != "C2" else "passive"
        n = "AMUX_P" if b == "C2" else "NC"
    elif n in ("HFXO_N", "LFXO_N", "RFOUT_HPTX"):
        et = "output"
    elif n in ("USB_DP", "USB_DM", "RFIO_TRX"):
        et = "bidirectional"
    else:
        et = "input" if n in ("POR_N", "USB_VBUS") else "passive"
    if n == "VSS" and b == "H7":
        n = "VSS_TEST"
    left.append(P(b, n, et))
gpios = sorted([(b, n) for b, n in balls.items() if n.startswith("GPIO")],
               key=lambda kv: (int(re.findall(r"\d+", kv[1].replace("GPIOV", "GPIO15"))[0]),
                               int(re.findall(r"\d+", kv[1].replace("GPIOV", "GPIO15"))[1])))
for b, n in gpios:
    pn = n.replace("GPIOV_", "P15_").replace("GPIO", "P")
    right.append(P(b, pn, "bidirectional"))
symbols.append(sym("AB1C1F4M51820PH0", "U", left, right, "trigger:Alif_FBGA120_6.6x6.6mm_P0.5mm",
                   "https://alifsemi.com/download/ADTS0009", "Alif Balletto B1 BLE MCU, Cortex-M55 + Ethos-U55, FBGA120"))

# --- Nordic nPM1300 QFN32 (nPM1300 PS, QFN32 pin assignments)
npm_l = [P(21, "VBUS", "power_in"), P(22, "VBUSOUT", "power_out"), P(23, "CC1", "bidirectional"), P(24, "CC2", "bidirectional"), None,
         P(19, "VBAT", "power_in"), P(18, "NTC", "input"), P(20, "VSYS", "power_out"), P(4, "PVDD", "power_in"), None,
         P(17, "VSET1", "input"), P(16, "VSET2", "input"), P(15, "SHPHLD", "input"), None,
         P(12, "VDDIO", "power_in"), P(13, "SDA", "bidirectional"), P(14, "SCL", "input"), None,
         P(2, "PVSS1", "power_in"), P(6, "PVSS2", "power_in"), P(33, "AVSS", "power_in")]
npm_r = [P(3, "SW1", "output"), P(1, "VOUT1", "input"), P(5, "SW2", "output"), P(32, "VOUT2", "input"), None,
         P(28, "LSIN1/VINLDO1", "power_in"), P(29, "LSOUT1/VOUTLDO1", "power_out"), P(30, "LSIN2/VINLDO2", "power_in"), P(31, "LSOUT2/VOUTLDO2", "power_out"), None,
         P(25, "LED0", "open_collector"), P(26, "LED1", "open_collector"), P(27, "LED2", "open_collector"), None,
         P(7, "GPIO0", "bidirectional"), P(8, "GPIO1", "bidirectional"), P(9, "GPIO2", "bidirectional"), P(10, "GPIO3", "bidirectional"), P(11, "GPIO4", "bidirectional")]
symbols.append(sym("nPM1300-QEAA", "U", npm_l, npm_r, "Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm",
                   "https://docs.nordicsemi.com/bundle/ps_npm1300", "Nordic nPM1300 PMIC: charger, 2x buck, 2x LDO/load switch, fuel gauge"))

# --- TI TAC5112 VQFN-24 RGE (SLASF24A Table 5-1)
tac_l = [P(23, "AVDD", "power_in"), P(6, "IOVDD", "power_in"), P(1, "DREG", "power_out"), P(24, "VREF", "power_out"), P(14, "MICBIAS", "power_out"), None,
         P(15, "IN1P", "input"), P(16, "IN1M", "input"), P(17, "IN2P", "input"), P(18, "IN2M", "input"), None,
         P(13, "ADDR", "input"), None,
         P("A1", "VSS", "power_in"), P("A2", "VSS", "power_in"), P("A3", "VSS", "power_in"), P("A4", "VSS", "power_in"), P(25, "VSS_EP", "power_in")]
tac_r = [P(2, "BCLK", "bidirectional"), P(3, "FSYNC", "bidirectional"), P(4, "DOUT", "output"), P(5, "DIN", "input"), None,
         P(7, "SCL", "input"), P(8, "SDA", "bidirectional"), None,
         P(9, "GPIO1", "bidirectional"), P(10, "GPIO2", "bidirectional"), P(11, "GPO1", "output"), P(12, "GPI1", "input"), None,
         P(20, "OUT1P", "output"), P(19, "OUT1M", "output"), P(21, "OUT2P", "output"), P(22, "OUT2M", "output")]
symbols.append(sym("TAC5112IRGER", "U", tac_l, tac_r, "trigger:TI_VQFN-24-1EP_4x4mm_P0.5mm_CornerPins",
                   "https://www.ti.com/lit/gpn/tac5112", "TI TAC5112 stereo audio codec, 2 ADC + 2 DAC, differential I/O"))

# --- ADI ADPD4100 WLCSP-35 (datasheet pin configuration, ball map; VERIFY)
adpd_l = [P("D5", "AVDD", "power_in"), P("E1", "DVDD1", "power_in"), P("D4", "DVDD2", "power_in"), P("D3", "IOVDD", "power_in"), P("E5", "VREF", "power_out"), None,
          P("F5", "VC1", "power_out"), P("G5", "VC2", "power_out"), None,
          P("F4", "IN1", "input"), P("G4", "IN2", "input"), P("F3", "IN3", "input"), P("G3", "IN4", "input"),
          P("F2", "IN5", "input"), P("G2", "IN6", "input"), P("F1", "IN7", "input"), P("G1", "IN8", "input"), None,
          P("E4", "AGND", "power_in"), P("E2", "DGND", "power_in"), P("E3", "IOGND", "power_in"), P("B5", "LGND", "power_in")]
adpd_r = [P("C2", "SCLK", "input"), P("D1", "MOSI", "input"), P("C1", "MISO", "output"), P("D2", "CS_N", "input"), None,
          P("C5", "GPIO0", "bidirectional"), P("C4", "GPIO1", "bidirectional"), P("B1", "GPIO2", "bidirectional"), P("C3", "GPIO3", "bidirectional"), None,
          P("A5", "LED1A", "passive"), P("B4", "LED1B", "passive"), P("A4", "LED2A", "passive"), P("B3", "LED2B", "passive"),
          P("A3", "LED3A", "passive"), P("B2", "LED3B", "passive"), P("A2", "LED4A", "passive"), P("A1", "LED4B", "passive")]
symbols.append(sym("ADPD4100BCBZR7", "U", adpd_l, adpd_r, "trigger:ADI_WLCSP-35_3.11x2.14mm_P0.4mm",
                   "https://www.analog.com/media/en/technical-documentation/data-sheets/adpd4100-4101.pdf",
                   "ADI ADPD4100 multimodal optical AFE, 8 LED drivers, 8 PD inputs, SPI"))

# --- ST LIS2DW12 LGA-12 (DS11811 Table 1)
lis_l = [P(9, "VDD", "power_in"), P(10, "VDD_IO", "power_in"), None, P(6, "GND", "power_in"), P(8, "GND", "power_in"), P(7, "RES", "passive"), P(5, "NC", "passive")]
lis_r = [P(1, "SCL/SPC", "input"), P(4, "SDA/SDI/SDO", "bidirectional"), P(3, "SDO/SA0", "bidirectional"), P(2, "CS", "input"), None,
         P(12, "INT1", "output"), P(11, "INT2", "output")]
symbols.append(sym("LIS2DW12TR", "U", lis_l, lis_r, "Package_LGA:LGA-12_2x2mm_P0.5mm",
                   "https://www.st.com/resource/en/datasheet/lis2dw12.pdf", "ST LIS2DW12 3-axis accelerometer, I2C/SPI"))

# --- Winbond W25Q512NWEIQ WSON-8 8x6 (W25Q512NW Rev G, pad description)
fl_l = [P(8, "VCC", "power_in"), P(4, "GND", "power_in"), P(9, "EP", "passive")]
fl_r = [P(1, "CS_N", "input"), P(6, "CLK", "input"), P(5, "DI/IO0", "bidirectional"), P(2, "DO/IO1", "bidirectional"),
        P(3, "/WP/IO2", "bidirectional"), P(7, "/HOLD/IO3", "bidirectional")]
symbols.append(sym("W25Q512NWEIQ", "U", fl_l, fl_r, "Package_SON:WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm",
                   "https://www.winbond.com/hq/support/documentation/levelOne.jsp?__locale=en&DocNo=DA00-W25Q512NW",
                   "Winbond 512 Mbit 1.8 V QSPI NOR flash"))

# --- Infineon IM70A135V01 (datasheet Table 6)
mic_l = [P(1, "VDD", "power_in"), P(2, "GND", "power_in"), P(5, "GND", "power_in")]
mic_r = [P(3, "OUT+", "output"), P(4, "OUT-", "output")]
symbols.append(sym("IM70A135V01", "MK", mic_l, mic_r, "trigger:Infineon_PG-TLGA-5-5_3.5x2.65mm",
                   "https://www.infineon.com/dgdl/Infineon-IM70A135-DataSheet-v01_00-EN.pdf",
                   "Infineon IM70A135 analog differential MEMS mic, 135 dB SPL AOP"))

# --- ST STM1061N17WX6F SOT23-3 (datasheet Figure 3)
sup_l = [P(3, "VCC", "power_in"), P(2, "VSS", "power_in")]
sup_r = [P(1, "OUT", "open_collector")]
symbols.append(sym("STM1061N17WX6F", "U", sup_l, sup_r, "Package_TO_SOT_SMD:SOT-23-3",
                   "https://www.st.com/resource/en/datasheet/stm1061.pdf", "ST STM1061 1.7 V voltage detector, open drain"))

# --- Johanson 2450AT43A100 chip antenna (2 terminals: feed, NC/mount)
ant_l = [P(1, "FEED", "passive")]
ant_r = [P(2, "NC", "passive")]
symbols.append(sym("2450AT43A100", "AE", ant_l, ant_r, "RF_Antenna:Johanson_2450AT43F0100",
                   "https://www.johansontechnology.com", "Johanson 2.45 GHz chip antenna (footprint VERIFY vs 2450AT43A100 drawing)"))

with open(os.path.join(LIB, "trigger.kicad_sym"), "w") as f:
    f.write("(kicad_symbol_lib (version 20220914) (generator trigger_gen_lib)\n")
    f.write("\n".join(symbols))
    f.write("\n)\n")


# ---------------------------------------------------------------- footprints
def fp_header(name, descr):
    return [f'(footprint "{name}" (version 20221018) (generator trigger_gen_lib) (layer "F.Cu")',
            f'  (descr "{descr}")', '  (attr smd)',
            f'  (fp_text reference "REF**" (at 0 -4) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
            f'  (fp_text value "{name}" (at 0 4) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))']


def rect(layer, w, h, width=0.05):
    return f'  (fp_rect (start {-w/2:.3f} {-h/2:.3f}) (end {w/2:.3f} {h/2:.3f}) (stroke (width {width}) (type solid)) (fill none) (layer "{layer}"))'


def write_fp(name, lines):
    with open(os.path.join(PRETTY, name + ".kicad_mod"), "w") as f:
        f.write("\n".join(lines + [")"]) + "\n")


# Balletto FBGA120: 13x13 grid, 0.5 mm pitch, 6.6 x 6.6 mm body, depopulated per ball map.
rows = "ABCDEFGHJKLMN"  # 13 rows (Alif skips I)
L = fp_header("Alif_FBGA120_6.6x6.6mm_P0.5mm", "Alif Balletto B1 FBGA120, 0.5 mm pitch, NSMD 0.25 mm pads. VERIFY vs ADTS0009 Fig 6-6")
for b in balls:
    r = rows.index(b[0]); c = int(b[1:]) - 1
    x = (c - 6) * 0.5; y = (r - 6) * 0.5
    L.append(f'  (pad "{b}" smd circle (at {x:.3f} {y:.3f}) (size 0.25 0.25) (layers "F.Cu" "F.Paste" "F.Mask"))')
L += [rect("F.Fab", 6.6, 6.6, 0.1), rect("F.CrtYd", 7.2, 7.2), rect("F.SilkS", 6.8, 6.8, 0.12),
      '  (fp_circle (center -3.6 -3.6) (end -3.5 -3.6) (stroke (width 0.2) (type solid)) (fill solid) (layer "F.SilkS"))']
write_fp("Alif_FBGA120_6.6x6.6mm_P0.5mm", L)

# ADPD4100 WLCSP-35: rows A-G (7) x cols 1-5, 0.4 mm pitch, 3.11 x 2.14 mm body.
L = fp_header("ADI_WLCSP-35_3.11x2.14mm_P0.4mm", "ADPD4100 35-ball WLCSP 0.4 mm pitch, 0.2 mm pads. VERIFY vs ADI land pattern")
for ri, r in enumerate("ABCDEFG"):
    for c in range(1, 6):
        x = (c - 3) * 0.4; y = (ri - 3) * 0.4
        L.append(f'  (pad "{r}{c}" smd circle (at {x:.3f} {y:.3f}) (size 0.2 0.2) (layers "F.Cu" "F.Paste" "F.Mask"))')
L += [rect("F.Fab", 2.14, 3.11, 0.1), rect("F.CrtYd", 2.7, 3.7), rect("F.SilkS", 2.3, 3.3, 0.12)]
write_fp("ADI_WLCSP-35_3.11x2.14mm_P0.4mm", L)

# TAC5112 VQFN-24 4x4 with 4 grounded corner pads A1-A4. VERIFY vs TI RGE land pattern.
L = fp_header("TI_VQFN-24-1EP_4x4mm_P0.5mm_CornerPins", "TI RGE VQFN-24 4x4 0.5 mm, EP 2.7 mm, corner pins A1-A4. VERIFY vs TI land pattern")
n = 1
for side in range(4):
    for k in range(6):
        t = (k - 2.5) * 0.5
        if side == 0: x, y, w, h = -1.95, t, 0.8, 0.25        # pins 1-6 left, top to bottom
        elif side == 1: x, y, w, h = t, 1.95, 0.25, 0.8        # pins 7-12 bottom, left to right
        elif side == 2: x, y, w, h = 1.95, -t, 0.8, 0.25       # pins 13-18 right, bottom to top
        else: x, y, w, h = -t, -1.95, 0.25, 0.8                 # pins 19-24 top, right to left
        L.append(f'  (pad "{n}" smd roundrect (at {x:.3f} {y:.3f}) (size {w} {h}) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.25))')
        n += 1
for name, (x, y) in {"A1": (-1.9, -1.9), "A2": (-1.9, 1.9), "A3": (1.9, 1.9), "A4": (1.9, -1.9)}.items():
    L.append(f'  (pad "{name}" smd rect (at {x} {y}) (size 0.3 0.3) (layers "F.Cu" "F.Paste" "F.Mask"))')
L.append('  (pad "25" smd rect (at 0 0) (size 2.7 2.7) (layers "F.Cu" "F.Mask"))')
L += [rect("F.Fab", 4, 4, 0.1), rect("F.CrtYd", 4.9, 4.9)]
write_fp("TI_VQFN-24-1EP_4x4mm_P0.5mm_CornerPins", L)

# IM70A135 PG-TLGA-5-5 placeholder. Pads MUST be redrawn from Infineon Figure 13.
L = fp_header("Infineon_PG-TLGA-5-5_3.5x2.65mm", "PLACEHOLDER, DO NOT FAB: redraw pads from Infineon IM70A135 Fig 13; 0.6 mm sound port")
for num, (x, y) in {"1": (-1.2, -0.75), "2": (-1.2, 0.75), "3": (1.2, -0.75), "4": (1.2, 0.75), "5": (0, 0.9)}.items():
    L.append(f'  (pad "{num}" smd rect (at {x} {y}) (size 0.6 0.5) (layers "F.Cu" "F.Paste" "F.Mask"))')
L.append('  (pad "" np_thru_hole circle (at 0 -0.3) (size 0.6 0.6) (drill 0.6) (layers "*.Cu" "*.Mask"))')
L += [rect("F.Fab", 3.5, 2.65, 0.1), rect("F.CrtYd", 4.0, 3.2),
      '  (fp_text user "VERIFY PADS" (at 0 2.2) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08))))']
write_fp("Infineon_PG-TLGA-5-5_3.5x2.65mm", L)

print("symbols:", len(symbols), "footprints:", len(os.listdir(PRETTY)))
