"""IR sensor head, rev 0 (draft): reference schematic in SKiDL.

The "vitamin" sensor: a steady (CW) IR LED lights the drum head or rim, a photodiode picks up the reflected light,
and a transimpedance amp turns the light changes into a line-level audio signal. That signal goes down the
standard head plug to the brain board, where the codec samples it at 48 kHz like a microphone that only hears the drum.

Standard head plug (JST GH 5-pin, same on every head type):
    1 V_HEAD 2.8 V   2 SIG+   3 SIG- (head signal ground)   4 ID (AT21CS01 single-wire)   5 GND
The ID chip's 64-bit serial plus a few bytes written at test (head type, LED current, gain, calibration) let the
brain recognise a rim head, a centre head, a marimba pickup or a sax clip automatically.

TIA: photodiode reverse-biased (cathode at V_HEAD, anode at the op-amp's virtual ground held at VREF = 1.4 V).
Vout = VREF - Ipd * Rf. Rf 47k || Cf 22p: ~150 kHz bandwidth. Tune Rf so the DC level from the LED sits around 0.7 V.
The LED and photodiode parts below are placeholders: use the emitter/detector pair proven on the original DremTrigger.

Run:  python hw/irhead.py   (writes hw/irhead.net)
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("KICAD7_SYMBOL_DIR", "/usr/share/kicad/symbols")
os.environ.setdefault("KICAD7_FOOTPRINT_DIR", "/usr/share/kicad/footprints")

from skidl import *  # noqa: E402

set_default_tool(KICAD7)
lib_search_paths[KICAD7].append(os.path.join(HERE, "lib"))
TRG = "trigger.kicad_sym"
R0402, C0402, C0603 = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0603_1608Metric"


def R(value, a, b, fp=R0402, note=""):
    r = Part("Device", "R_Small", value=value, footprint=fp)
    if note:
        r.fields["Note"] = note
    r[1] += a
    r[2] += b
    return r


def C(value, a, b=None, fp=C0402, note=""):
    c = Part("Device", "C_Small", value=value, footprint=fp)
    if note:
        c.fields["Note"] = note
    c[1] += a
    c[2] += b if b is not None else gnd
    return c


gnd, vh = Net("GND"), Net("V_HEAD")
gnd.drive = POWER
vh.drive = POWER
sigp, sigm, idn = Net("SIG_P"), Net("SIG_M"), Net("ID")

j1 = Part("Connector_Generic_MountingPin", "Conn_01x05_MountingPin", ref="J1", value="HEAD PLUG",
          footprint="Connector_JST:JST_GH_SM05B-GHS-TB_1x05-1MP_P1.25mm_Horizontal")
for i, n in enumerate((vh, sigp, sigm, idn, gnd), start=1):
    j1[i] += n
j1["MP"] += gnd
C("1u", vh, note="at the plug")

# Quiet op-amp rail: RC filter keeps LED current and cable noise off the TIA supply
va = Net("V_AMP")
R("10R", vh, va)
C("4.7u", va, fp=C0603)
C("100n", va)

# IR emitter, steady current ~10 mA: (2.8 V - 1.5 V) / 130R
led = Part("Device", "LED", ref="D1", value="IR 850nm e.g. Vishay VSMY1850 (use DremTrigger part)", footprint="LED_SMD:LED_0805_2012Metric")
led_a = Net("LED_A")
R("130R", vh, led_a, fp="Resistor_SMD:R_0603_1608Metric", note="LED current ~10 mA; raise for dark heads")
led["A"] += led_a
led["K"] += gnd

# Mid-rail reference
vref = Net("VREF")
R("100k", va, vref)
R("100k", vref, gnd)
C("1u", vref)

# Transimpedance amp
op = Part("Amplifier_Operational", "OPA376xxDBV", ref="U1", value="OPA376", footprint="Package_TO_SOT_SMD:SOT-23-5")
inv, out = Net("TIA_IN"), Net("TIA_OUT")
op[5] += va       # V+
op[2] += gnd      # V-
op[3] += vref     # +IN
op[4] += inv      # -IN
op[1] += out      # OUT
pd = Part("Device", "D_Photo", ref="D2", value="Si PIN photodiode e.g. Osram SFH 2701 (use DremTrigger part)",
          footprint="Diode_SMD:D_0805_2012Metric")
pd["K"] += va
pd["A"] += inv
R("47k", out, inv, note="Rf: sets gain; tune so the LED's DC level sits near 0.7 V")
C("22p C0G", out, inv, note="Cf: ~150 kHz bandwidth and TIA stability")

# Line driver out: matched 100R on both legs so SIG+/SIG- arrive as a pseudo-differential pair
R("100R", out, sigp)
R("100R", gnd, sigm, note="SIG-: head signal ground, sent back separately from the power GND")

# ID
idc = Part(TRG, "AT21CS01-STUM10", ref="U2")
idc["SI/O"] += idn
idc["GND"] += gnd
idc["NC"] += NC

if __name__ == "__main__":
    generate_netlist(file_=os.path.join(HERE, "irhead.net"))
