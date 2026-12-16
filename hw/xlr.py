"""XLR jack board, rev 0 (draft): schematic source in SKiDL.

A small board that sits behind the male XLR jack at the end of the J5 audio pigtail from the brain board.
It holds everything that has to stand off 48 V phantom power, so the brain board, the JST GH clip and the
pigtail only ever see audio. The fast clamps that protect the codec stay on the brain board (hw/trigger.py).

Per leg:  J1 (pigtail) -> pad series R (0R, or 680R for -20 dB) -> 47u/63V + 47u/63V back-to-back
          (minus ends joined, 100k to GND, so neither cap is ever reverse biased: phantom on or off)
          -> 58 V bidirectional TVS + 1M bleed -> XLR pin 2/3.
DC block per leg is 23.5 uF. Two legs in series into a 1.2 kohm mic input: corner about 11 Hz.

Run:  python hw/xlr.py   (writes hw/xlr.net)
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("KICAD7_SYMBOL_DIR", "/usr/share/kicad/symbols")
os.environ.setdefault("KICAD7_FOOTPRINT_DIR", "/usr/share/kicad/footprints")

from skidl import *  # noqa: E402

set_default_tool(KICAD7)
R0603 = "Resistor_SMD:R_0603_1608Metric"
CP = "Capacitor_SMD:CP_Elec_8x10"


def R(value, a, b, fp=R0603, note=""):
    r = Part("Device", "R_Small", value=value, footprint=fp)
    if note:
        r.fields["Note"] = note
    r[1] += a
    r[2] += b
    return r


gnd = Net("GND")
gnd.drive = POWER

# J1: JST GH 3-pin from the brain board J5 (1 GND, 2 HOT, 3 COLD: same order as the XLR)
j1 = Part("Connector_Generic_MountingPin", "Conn_01x03_MountingPin", ref="J1", value="FROM BRAIN J5",
          footprint="Connector_JST:JST_GH_SM03B-GHS-TB_1x03-1MP_P1.25mm_Horizontal")
j1[1] += gnd
j1["MP"] += gnd

# J2: Neutrik NC3MAH male XLR, horizontal PCB mount. Pin 1 ground, 2 hot, 3 cold, G shell/panel
j2 = Part("Connector_Audio", "XLR3_Ground", ref="J2", value="NC3MAH",
          footprint="Connector_Audio:Jack_XLR_Neutrik_NC3MAH_Horizontal")
j2[1] += gnd
shell = Net("XLR_SHELL")
j2["G"] += shell
R("0R", shell, gnd, note="shell bond: swap for 10R || 10nF if a ground loop shows up when charging over USB")

pads = {}
for pin, leg in ((2, "HOT"), (3, "COLD")):
    inp, pad, mid, out = Net(f"IN_{leg}"), Net(f"PAD_{leg}"), Net(f"MID_{leg}"), Net(f"XLR_{leg}")
    j1[pin] += inp
    R("0R", inp, pad, note="pad series: 680R with the 150R shunt fitted gives about -20 dB into a mic input")
    for a in (pad, out):
        c = Part("Device", "C_Polarized_Small", value="47u/63V e.g. Panasonic EEE-1JA470UP", footprint=CP)
        c.fields["Note"] = "back-to-back pair: + to the outside, - to the 100k midpoint"
        c[1] += a     # + terminal
        c[2] += mid   # - terminal
    R("100k", mid, gnd, note="holds the minus ends at 0 V so the codec bias and phantom both forward-bias the caps")
    R("1M", out, gnd, note="bleeds phantom charge when unplugged")
    tvs = Part("Device", "D_TVS", value="SMF58CA", footprint="Diode_SMD:D_SOD-123F")
    tvs.fields["Note"] = "58 V standoff bidirectional TVS (phantom max 52.8 V)"
    tvs[1] += out
    tvs[2] += gnd
    j2[pin] += out
    pads[leg] = pad
R("DNP 150R", pads["HOT"], pads["COLD"], note="pad shunt: fit with 680R series parts for a mic-level output")

if __name__ == "__main__":
    generate_netlist(file_=os.path.join(HERE, "xlr.net"))
