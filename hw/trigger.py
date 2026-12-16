"""Trigger brain board, rev 0 (draft): schematic source in SKiDL.

Generates hw/trigger.net (KiCad netlist) and the KiCad schematic.
Every power-pin treatment follows the vendor guides cited in docs/design-notes.md.

Run:  python hw/trigger.py
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("KICAD7_SYMBOL_DIR", "/usr/share/kicad/symbols")
os.environ.setdefault("KICAD7_FOOTPRINT_DIR", "/usr/share/kicad/footprints")

from skidl import *  # noqa: E402

set_default_tool(KICAD7)
lib_search_paths[KICAD7].append(os.path.join(HERE, "lib"))
TRG = "trigger.kicad_sym"

R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1210 = "Capacitor_SMD:C_1210_3225Metric"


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


def nc(*pins):
    for p in pins:
        p += NC


# ------------------------------------------------------------------ nets
gnd = Net("GND")
vbus = Net("VBUS")            # USB 5 V
vsys = Net("VSYS")            # nPM1300 system rail (battery or USB)
vbat = Net("VBAT")            # battery +
v1v8 = Net("+1V8")            # BUCK1: Balletto (all inputs), all logic
v3v3 = Net("+3V3")            # BUCK2: codec AVDD; source for USB PHY switch
v3v3_usb = Net("+3V3_USB")    # LSOUT1: Balletto VDD_USB_3V3, enabled by firmware after boot
v0v8 = Net("+0V8_CORE")       # Balletto internal buck output
for n in (gnd, vbus, vsys, vbat, v1v8, v3v3, v3v3_usb, v0v8):
    n.drive = POWER

sda, scl = Net("I2C_SDA"), Net("I2C_SCL")
usb_dp, usb_dm = Net("USB_DP"), Net("USB_DM")
por_n = Net("POR_N")

# ------------------------------------------------------------------ USB-C
j_usb = Part("Connector", "USB_C_Receptacle_USB2.0_16P", ref="J1",
             footprint="Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal")
j_usb["VBUS"] += vbus
j_usb["GND"] += gnd
j_usb["SHIELD"] += gnd
cc1, cc2 = Net("USB_CC1"), Net("USB_CC2")
j_usb["CC1"] += cc1
j_usb["CC2"] += cc2
j_usb["D+"] += usb_dp
j_usb["D-"] += usb_dm
nc(j_usb["SBU1"], j_usb["SBU2"])

esd = Part("Power_Protection", "USBLC6-2SC6", ref="D1", footprint="Package_TO_SOT_SMD:SOT-23-6")
esd["I/O1"] += usb_dp
esd["I/O2"] += usb_dm
esd["VBUS"] += vbus
esd["GND"] += gnd

# ------------------------------------------------------------------ PMIC (nPM1300)
pm = Part(TRG, "nPM1300-QEAA", ref="U2")
pm["VBUS"] += vbus
C("1u/25V", vbus, fp=C0603)
pm["VBUSOUT"] += Net("VBUSOUT")
C("1u/10V", pm["VBUSOUT"], fp=C0603, note="VBUSOUT decoupling (flagged by Flux review)")
pm["CC1"] += cc1
pm["CC2"] += cc2
pm["VBAT"] += vbat
C("10u", vbat, fp=C0603)
pm["VSYS"] += vsys
pm["PVDD"] += vsys
C("10u", vsys, fp=C0603)
C("10u", pm["PVDD"], fp=C0603)
pm["PVSS1"] += gnd
pm["PVSS2"] += gnd
pm["AVSS"] += gnd

sw1, sw2 = Net("PMIC_SW1"), Net("PMIC_SW2")
pm["SW1"] += sw1
pm["SW2"] += sw2
l1 = Part("Device", "L_Small", value="2.2uH DCR<400m", footprint="Inductor_SMD:L_0805_2012Metric")
l1[1] += sw1
l1[2] += v1v8
l2 = Part("Device", "L_Small", value="2.2uH DCR<400m", footprint="Inductor_SMD:L_0805_2012Metric")
l2[1] += sw2
l2[2] += v3v3
pm["VOUT1"] += v1v8
pm["VOUT2"] += v3v3
C("10u", v1v8, fp=C0603)
C("10u", v3v3, fp=C0603)
R("47k 1%", pm["VSET1"], gnd, note="BUCK1 = 1.8 V")
R("330k 1%", pm["VSET2"], gnd, note="BUCK2 = 3.3 V (dropout below ~3.4 V battery; codec AVDD min 3.0 V)")

pm["LSIN1/VINLDO1"] += v3v3
pm["LSOUT1/VOUTLDO1"] += v3v3_usb
C("2.2u", v3v3_usb, fp=C0603)
# LS2 switches the IR-head LED supply so the off-board heads can be powered down completely
vled_sw = Net("VLED_SW")
pm["LSIN2/VINLDO2"] += vbat
pm["LSOUT2/VOUTLDO2"] += vled_sw
C("1u", vbat, note="LS2 input")

pm["VDDIO"] += v1v8
C("100n", v1v8)
pm["SDA"] += sda
pm["SCL"] += scl
pmic_int = Net("PMIC_INT")
pm["GPIO0"] += pmic_int
nc(pm["GPIO1"], pm["GPIO2"], pm["GPIO3"], pm["GPIO4"])

ntc = Net("BAT_NTC")
pm["NTC"] += ntc
shphld = Net("SHPHLD")
pm["SHPHLD"] += shphld
sw_wake = Part("Switch", "SW_Push", ref="SW1", value="WAKE", footprint="Button_Switch_SMD:Panasonic_EVQPUL_EVQPUC")
sw_wake[1] += shphld
sw_wake[2] += gnd

# Charge LED on LED0 (sink), powered from VSYS
led_chg = Part("Device", "LED_Small", value="CHG red", footprint="LED_SMD:LED_0402_1005Metric")
led_chg_a = Net("LED_CHG_A")
R("1k", vsys, led_chg_a)
led_chg["A"] += led_chg_a
led_chg["K"] += pm["LED0"]
led1, led2 = Net("PMIC_LED1"), Net("PMIC_LED2")
pm["LED1"] += led1
pm["LED2"] += led2

# Battery connector: 1 VBAT+, 2 GND, 3 NTC (10k 3380K in pack)
j_bat = Part("Connector_Generic_MountingPin", "Conn_01x03_MountingPin", ref="J2", value="BATTERY",
             footprint="Connector_JST:JST_GH_SM03B-GHS-TB_1x03-1MP_P1.25mm_Horizontal")
j_bat[1] += vbat
j_bat[2] += gnd
j_bat[3] += ntc

# ------------------------------------------------------------------ Balletto B1
u = Part(TRG, "AB1C1F4M51820PH0", ref="U1")
vss_names = ["VSS", "VSS_ANA", "VSS_BUCK", "VSS_TEST"]
for nm in vss_names:
    u[nm] += gnd

# 1.8 V-only system (AAPN0041 4.3, Fig 6): VDD_MAIN, VDD_BUCK, VDD_IO_1V8 on the same rail
u["VDD_MAIN"] += v1v8
u["VDD_BUCK"] += v1v8
u["VDD_IO_1V8"] += v1v8
C("1u X7R", u["VDD_MAIN"], note="VDD_MAIN")
C("100n X7R", u["VDD_BUCK"], note="VDD_BUCK")
C("10u X5R", u["VDD_BUCK"], fp=C0603, note="VDD_BUCK bulk")
C("100n X7R", u["VDD_IO_1V8"], note="VDD_IO_1V8")
u["VDD_IO_FLEX"] += v1v8   # ADTS0009 note 3: tie to VDD_IO_1V8 in 1.8 V mode
C("100n X7R", u["VDD_IO_FLEX"], note="VDD_IO_FLEX")

# Internal 0.8 V buck (AAPN0041 4.1)
vsw = Net("B1_VSW")
u["VSW"] += vsw
lb = Part("Device", "L_Small", value="2.2uH 1.5A Murata DFE252012F-2R2M=P2", footprint="Inductor_SMD:L_1008_2520Metric")
lb[1] += vsw
lb[2] += v0v8
u["VREG_CORE_0V8"] += v0v8
C("10u X5R", v0v8, fp=C0603, note="VREG_CORE_0V8 bulk")
u["VDD_CORE_0V8"] += v0v8
C("100n X7R", v0v8, note="VDD_CORE_0V8 F7")
C("100n X7R", v0v8, note="VDD_CORE_0V8 N3")

lna = Net("B1_VDD_LNAPA_0V8")
u["VDD_LNAPA_0V8"] += lna
fb = Part("Device", "FerriteBead_Small", value="BLM15EG121SN1D", footprint="Inductor_SMD:L_0402_1005Metric")
fb[1] += v0v8
fb[2] += lna
R("1R", v0v8, lna, note="in parallel with ferrite (AAPN0041)")
C("4.7u X5R", lna, fp=C0603)

sx = Net("B1_VDD_SX_0V8")
u["VDD_SX_0V8"] += sx
R("10R", v0v8, sx)
C("2.2u X5R", sx, fp=C0603)

trx = Net("B1_VDD_TRX_0V8")
u["VDD_TRX_0V8"] += trx
R("0R", v0v8, trx, note="ADTS0009: VDD_TRX_0V8 connects to VREG_CORE_0V8 (AAPN0041 shows a DNI choke; 0R until Alif confirms)")
C("DNP", trx, note="DNI per AAPN0041")

vdig, vdig_rc = Net("B1_VREG_DIG_1V8"), Net("B1_VREG_DIG_RC")
u["VREG_DIG_1V8"] += vdig
R("10R", vdig, vdig_rc, note="ADTS0009 note 4: 1 uF in series with 10 ohm")
C("1u X7R", vdig_rc)
u["VREG_LP_1V8"] += Net("B1_VREG_LP_1V8")
C("1u X7R", u["VREG_LP_1V8"], note="ADTS0009 note 6: 1 uF")
aon = Net("B1_VREG_AON")
aon_rc = Net("B1_AON_RC")
u["VREG_AON"] += aon
R("1k", aon, aon_rc)
C("1u X7R", aon_rc)
u["VREF_P"] += Net("B1_VREF_P")
C("1u X7R", u["VREF_P"])
nc(u["VDD_MIPI_0V8"], u["VREG_MIPI_1V8"], u["MIPI_REXT"], u["MIPIDSI_0_P"], u["MIPIDSI_0_N"],
   u["MIPIDSI_C_P"], u["MIPIDSI_C_N"], u["NC"], u["RFOUT_HPTX"])
R("0R", u["AMUX_P"], gnd, note="AMUX_P to GND through 0R (AAPN0041 4.8)")

# Reset: BOR supervisor on VDD_MAIN (AAPN0041 5)
sup = Part(TRG, "TPS389001DSER", ref="U7")
sup["VDD"] += v1v8
sup["GND"] += gnd
sup["~{MR}"] += v1v8
sup["~{RESET}"] += por_n
sense = Net("POR_SENSE")
sup["SENSE"] += sense
R("464k 0.1%", v1v8, sense, note="trip ~1.68 V falling (1.157 V x 1.464); must assert before 1.65 V (ADTS0009)")
R("1M 0.1%", sense, gnd)
C("DNP", sup["CT"], note="reset delay cap; open = ~25 us")
C("100n X7R", v1v8, note="U7 VDD")
u["POR_N"] += por_n
R("100k", por_n, v1v8)

# Crystals: 38.4 MHz and 32.768 kHz, 6 pF load, no external load caps (internal trim)
y1 = Part("Device", "Crystal_GND24", ref="Y1", value="38.4MHz 6pF ABM11W-38.4000MHZ-6-D1X-T3",
          footprint="Crystal:Crystal_SMD_2016-4Pin_2.0x1.6mm")
y1[1] += u["HFXO_P"]
y1[3] += u["HFXO_N"]
y1[2] += gnd
y1[4] += gnd
y2 = Part("Device", "Crystal", ref="Y2", value="32.768kHz 6pF ECS-327-6-12R-TR", footprint="Crystal:Crystal_SMD_2012-2Pin_2.0x1.2mm")
y2[1] += u["LFXO_P"]
y2[2] += u["LFXO_N"]

# RF: low-power mode on RFIO_TRX (HPTX left floating). Values copied from Alif AAPN0041 v1.4
# Figure 12B (DK-B1 220-00315-D): C29 16p series, C30 DNI shunt, L3 3n7, C31 1p2 shunt, L4 4n0,
# [U.FL switch omitted], L5 13n shunt, C32 1p2 series, C33 DNI shunt, antenna 2450AT43A100. All 0201, 50 ohm line.
C0201, L0201 = "Capacitor_SMD:C_0201_0603Metric", "Inductor_SMD:L_0201_0603Metric"
def Lr(value, a, b, note=""):
    l = Part("Device", "L_Small", value=value, footprint=L0201)
    if note:
        l.fields["Note"] = note
    l[1] += a
    l[2] += b
    return l
rf_pin, rf0, rf1, rf2, rf3 = Net("RFIO_TRX"), Net("RF_A"), Net("RF_B"), Net("RF_C"), Net("RF_ANT")
u["RFIO_TRX"] += rf_pin
C("16pF 1%", rf_pin, rf0, fp=C0201, note="C29: DC block (AAPN0041 Fig 12B)")
C("DNP", rf0, fp=C0201, note="C30: DNI shunt (AAPN0041 Fig 12B)")
Lr("3.7nH 0.1nH", rf0, rf1, note="L3 (AAPN0041 Fig 12B)")
C("1.2pF 0.1pF", rf1, fp=C0201, note="C31 shunt (AAPN0041 Fig 12B)")
Lr("4.0nH 0.1nH", rf1, rf2, note="L4 (AAPN0041 Fig 12B)")
Lr("13nH 3%", rf2, gnd, note="L5 antenna match shunt (AAPN0041 Fig 12B); retune on final board")
C("1.2pF 0.1pF", rf2, rf3, fp=C0201, note="C32 antenna match series; retune on final board")
C("DNP", rf3, fp=C0201, note="C33: antenna match shunt, tune on final board")
ant = Part(TRG, "2450AT43A100", ref="AE1")
ant["FEED"] += rf3
ant["NC"] += NC

# USB device
u["USB_DP"] += usb_dp
u["USB_DM"] += usb_dm
R("1k", v3v3_usb, u["USB_VBUS"], note="VBUS sense from +3V3_USB: firmware turns LS1 on from the nPM1300 VBUS interrupt, so the pin never sees voltage before its 3.3 V domain")
R("200R 1%", u["USB_REXT"], gnd, note="USB PHY calibration (ADTS0009)")
u["VDD_USB_3V3"] += v3v3_usb
C("1u X7R", v3v3_usb)

# Debug: Tag-Connect TC2030 (SWD) + SEUART pads
swdio, swclk, nsrst = Net("SWDIO"), Net("SWCLK"), Net("NSRST")
se_rx, se_tx = Net("SEUART_RX"), Net("SEUART_TX")
u["P1_0"] += swdio   # JTAG_TMS / SWDIO (function 1)
u["P0_7"] += swclk   # JTAG_TCK / SWCLK (function 1)
u["P2_2"] += nsrst   # NSRST (AAPN0041 4.6)
R("20k", nsrst, v1v8)
u["P0_0"] += se_rx   # SEUART_RX_A (function 1)
u["P0_1"] += se_tx   # SEUART_TX_A (function 1)
R("100k", se_rx, v1v8)
tc = Part("Connector_Generic", "Conn_02x03_Odd_Even", ref="J3", value="TC2030 SWD",
          footprint="Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical")
tc[1] += v1v8
tc[2] += swdio
tc[3] += nsrst
tc[4] += swclk
tc[5] += gnd
tc[6] += NC
j_se = Part("Connector_Generic", "Conn_01x03", ref="J4", value="SEUART 1V8",
            footprint="Connector_PinHeader_1.00mm:PinHeader_1x03_P1.00mm_Vertical_SMD_Pin1Left")
j_se[1] += se_tx
j_se[2] += se_rx
j_se[3] += gnd

# I2C0 group C (P7_0 SDA, P7_1 SCL, function 4)
u["P7_0"] += sda
u["P7_1"] += scl
R("4.7k", sda, v1v8)
R("4.7k", scl, v1v8)

# Interrupts / GPIO
adpd_int, acc_int, codec_irq = Net("ADPD_INT"), Net("ACC_INT1"), Net("CODEC_IRQ")
u["P0_4"] += adpd_int
u["P0_5"] += acc_int
u["P0_6"] += pmic_int
u["P4_4"] += codec_irq
R("100k", pmic_int, v1v8)

# ------------------------------------------------------------------ Audio codec TAC5112
cod = Part(TRG, "TAC5112IRGER", ref="U3")
avdd = Net("CODEC_AVDD")
fbA = Part("Device", "FerriteBead_Small", value="600R@100MHz", footprint="Inductor_SMD:L_0402_1005Metric")
fbA[1] += v3v3
fbA[2] += avdd
cod["AVDD"] += avdd
C("100n", avdd)
C("10u", avdd, fp=C0603)
cod["IOVDD"] += v1v8
C("100n", cod["IOVDD"])
C("10u", cod["IOVDD"], fp=C0603)
cod["DREG"] += Net("CODEC_DREG")
C("100n", cod["DREG"])
C("10u", cod["DREG"], fp=C0603)
cod["VREF"] += Net("CODEC_VREF")
C("1u", cod["VREF"])
micbias = Net("MICBIAS")
cod["MICBIAS"] += micbias
C("1u", micbias, note="MICBIAS set to 2.75 V in firmware: powers the mic (IM70A135 VDD max 3.0 V)")
cod["ADDR"] += gnd   # I2C address 0x50
cod["VSS"] += gnd
cod["VSS_EP"] += gnd
cod["SCL"] += scl
cod["SDA"] += sda
# I2S0 group B: P2_4 SDI, P2_5 SDO, P2_6 SCLK, P2_7 WS (function 2)
i2s_bclk, i2s_fs, i2s_to_mcu, i2s_to_codec = Net("I2S_BCLK"), Net("I2S_FSYNC"), Net("I2S_CODEC_DOUT"), Net("I2S_CODEC_DIN")
cod["BCLK"] += i2s_bclk
cod["FSYNC"] += i2s_fs
cod["DOUT"] += i2s_to_mcu
cod["DIN"] += i2s_to_codec
u["P2_6"] += i2s_bclk
u["P2_7"] += i2s_fs
u["P2_4"] += i2s_to_mcu
u["P2_5"] += i2s_to_codec
cod["GPIO1"] += codec_irq
nc(cod["GPIO2"], cod["GPO1"], cod["GPI1"])

# Gating mic, differential into IN1
mic = Part(TRG, "IM70A135V01", ref="MK1")
mic["VDD"] += micbias
C("100n", micbias, note="at mic VDD pin")
mic["GND"] += gnd
mp, mm = Net("MIC_P"), Net("MIC_M")
mic["OUT+"] += mp
mic["OUT-"] += mm
C("1u C0G/film-like low-Vcoeff", mp, cod["IN1P"], fp=C0603)
C("1u C0G/film-like low-Vcoeff", mm, cod["IN1M"], fp=C0603)
nc(cod["IN2P"], cod["IN2M"])   # spare input; bring out on rev 1 if wanted

# Balanced line out (OUT1) to the XLR pigtail. The XLR jack can land on a mixer or interface mic input
# with 48 V phantom switched on, so the protection lives on this board:
#   codec OUTx -> 47R build-out -> BAT54S Schottky clamp (fine) -> 22R pulse-rated -> BAV99 clamp (surge,
#   IFSM ~4 A) -> 2x 10u/100V DC block -> 58 V bidirectional TVS + 1M bleed at the connector.
#   A 3.6 V TVS on CODEC_AVDD soaks up the charge the clamps dump into the rail on a hot-plug.
outs = {}
for ch, leg in (("OUT1P", "HOT"), ("OUT1M", "COLD")):
    a = Net("AUD_" + ch)
    R("47R", cod[ch], a, note="build-out; raise to ~680R with the pad shunt fitted for a -20 dB mic-level pad")
    cl = Part("Diode", "BAT54S", value="BAT54S", footprint="Package_TO_SOT_SMD:SOT-23")
    cl.fields["Note"] = f"XLR {leg}: clamps phantom hot-plug transients to AVDD/GND on the codec side"
    cl["A"] += gnd
    cl["K"] += avdd
    cl["COM"] += a
    b = Net("AUD_SURGE_" + leg)
    R("22R pulse-rated", a, b, fp="Resistor_SMD:R_0805_2012Metric",
      note="limits hot-plug discharge current into the fine clamp (stress test #3)")
    sc = Part("Diode", "BAV99", value="BAV99 (IFSM>=4A)", footprint="Package_TO_SOT_SMD:SOT-23")
    sc.fields["Note"] = f"XLR {leg}: surge clamp; pin 1 anode to GND, pin 2 cathode to AVDD, pin 3 common"
    sc[1] += gnd
    sc[2] += avdd
    sc[3] += b
    x = Net("XLR_" + leg)
    C("10u/100V X7R", b, x, fp=C1210, note="phantom DC block (100 V). X7R loses ~50% at 48 V bias")
    C("10u/100V X7R", b, x, fp=C1210, note="second block cap: keeps the corner under ~20 Hz into a 1.2k mic input with phantom on")
    R("1M", x, gnd, note="discharges the block cap when unplugged")
    tvs = Part("Device", "D_TVS", value="SMF58CA", footprint="Diode_SMD:D_SOD-123F")
    tvs.fields["Note"] = "58 V standoff bidirectional TVS (phantom max 52.8 V)"
    tvs[1] += x
    tvs[2] += gnd
    outs[leg] = x
rt = Part("Device", "D_TVS", value="SMF3.6A (uni)", footprint="Diode_SMD:D_SOD-123F")
rt.fields["Note"] = "CODEC_AVDD rail clamp for phantom hot-plug charge dump"
rt[1] += gnd
rt[2] += avdd
R("DNP", outs["HOT"], outs["COLD"], note="pad shunt: fit ~150R with 680R series for -20 dB into mic inputs")
nc(cod["OUT2P"], cod["OUT2M"])   # second output unused on rev 0

# ------------------------------------------------------------------ Optical AFE ADPD4100
ad = Part(TRG, "ADPD4100BCBZR7", ref="U4")
for p in ("AVDD", "DVDD1", "DVDD2", "IOVDD"):
    ad[p] += v1v8
    C("100n", ad[p], note=f"ADPD {p}")
C("10u", v1v8, fp=C0603, note="ADPD bulk")
ad["VREF"] += Net("ADPD_VREF")
C("1u", ad["VREF"])
for p in ("AGND", "DGND", "IOGND", "LGND"):
    ad[p] += gnd
# SPI1 group B: P6_1 MISO, P6_2 MOSI, P6_3 SCLK, P6_4 SS0 (function 3)
for b1pin, adpin, name in (("P6_1", "MISO", "ADPD_MISO"), ("P6_2", "MOSI", "ADPD_MOSI"),
                           ("P6_3", "SCLK", "ADPD_SCLK"), ("P6_4", "CS_N", "ADPD_CS_N")):
    n = Net(name)
    u[b1pin] += n
    ad[adpin] += n
ad["GPIO0"] += adpd_int
nc(ad["GPIO1"], ad["GPIO2"], ad["GPIO3"])
# IR heads: LED anodes from VBAT (LEDxx pin stays < 3.6 V), cathodes to LED1A/LED2A/LED3A,
# photodiode anodes to IN1/IN2/IN3, cathodes to VC1 bias. Zone 3 is a spare head.
vled = Net("VLED")
pf = Part("Device", "Polyfuse_Small", value="PTC 50mA hold", footprint="Fuse:Fuse_0603_1608Metric")
pf.fields["Note"] = "off-board VLED: a pinched pigtail trips this, not the battery (LED pulses come from the 22u below)"
pf[1] += vled_sw
pf[2] += vled
C("22u", vled, fp=C0805, note="LED pulse reservoir (size per ADPD Eq. 1)")
ir_nets = {}
for z, (ledpin, inpin) in enumerate((("LED1A", "IN1"), ("LED2A", "IN2"), ("LED3A", "IN3")), start=1):
    k = Net(f"IR{z}_LED_K")
    a = Net(f"IR{z}_PD_A")
    ad[ledpin] += k
    ad[inpin] += a
    hp = Net(f"IR{z}_PD_HEAD")
    R("100R", hp, a, note=f"IR{z} photodiode series R: limits ESD current into IN{z}; noise negligible vs TIA")
    ir_nets[z] = (k, hp)
nc(ad["LED1B"], ad["LED2B"], ad["LED3B"], ad["LED4A"], ad["LED4B"],
   ad["IN4"], ad["IN5"], ad["IN6"], ad["IN7"], ad["IN8"], ad["VC2"])
vc1 = Net("PD_BIAS_VC1")
ad["VC1"] += vc1
# ESD on the off-board sensor lines (each head is on a pigtail). LED cathode lines are low impedance: fitted.
# Photodiode lines feed a nA-level TIA: fitted with a low-leakage part (<1 nA at 1 V) behind a 100R series R.
ESD = "Diode_SMD:D_SOD-923"
for z, (k, a) in ir_nets.items():
    for net, fitted in ((k, True), (a, False)):   # a = head-side PD net
        e = Part("Device", "D_TVS", value="ESD 5V 0.5pF" if fitted else "ESD 5V low-leakage <1nA", footprint=ESD)
        e.fields["Note"] = f"IR{z} pigtail ESD" + ("" if fitted else " (pick a part with <1 nA leakage, e.g. a low-leakage TVS; confirm vs PD current)")
        e[1] += net
        e[2] += gnd

# ------------------------------------------------------------------ Accelerometer LIS2DW12 (I2C)
acc = Part(TRG, "LIS2DW12TR", ref="U5")
acc["VDD"] += v1v8
acc["VDD_IO"] += v1v8
C("100n", acc["VDD"], note="LIS2DW12 VDD")
acc["GND"] += gnd
acc["RES"] += gnd
acc["NC"] += gnd
acc["CS"] += v1v8         # I2C mode
acc["SDO/SA0"] += gnd     # address 0x18
acc["SCL/SPC"] += scl
acc["SDA/SDI/SDO"] += sda
acc["INT1"] += acc_int
nc(acc["INT2"])

# ------------------------------------------------------------------ QSPI flash W25Q512NW (OSPI0 group A)
fl = Part(TRG, "W25Q512NWEIQ", ref="U6")
fl["VCC"] += v1v8
C("100n", fl["VCC"], note="flash VCC")
fl["GND"] += gnd
fl["EP"] += gnd
# OSPI0_A: P0_2 SS0 (f2), P4_2 SCLK (f2), P3_0..P3_3 D0..D3 (f1)
for b1pin, flpin, name in (("P0_2", "CS_N", "FLASH_CS_N"), ("P4_2", "CLK", "FLASH_CLK"),
                           ("P3_0", "DI/IO0", "FLASH_IO0"), ("P3_1", "DO/IO1", "FLASH_IO1"),
                           ("P3_2", "/WP/IO2", "FLASH_IO2"), ("P3_3", "/HOLD/IO3", "FLASH_IO3")):
    n = Net(name)
    u[b1pin] += n
    fl[flpin] += n
R("10k", fl["CS_N"], v1v8)

# ------------------------------------------------------------------ Pigtail connectors
# Off-board parts plug in with JST GH (1.25 mm, white, positive latch: holds under drum-shell vibration
# where friction-lock PH/XH can walk out). Right-angle SMD so cables leave along the board.
GH = "Connector_JST:JST_GH_SM{n:02d}B-GHS-TB_1x{n:02d}-1MP_P1.25mm_Horizontal"
def gh(ref, value, pins):
    j = Part("Connector_Generic_MountingPin", f"Conn_01x{len(pins):02d}_MountingPin", ref=ref, value=value,
             footprint=GH.format(n=len(pins)))
    for i, n in enumerate(pins, start=1):
        j[i] += n
    return j
# J5 XLR pigtail: pin numbers match XLR (1 shield/ground, 2 hot, 3 cold)
j_aud = gh("J5", "XLR OUT", (gnd, outs["HOT"], outs["COLD"]))
# J6/J8/J9 IR heads: 1 VLED (LED anode), 2 LED cathode, 3 photodiode anode, 4 photodiode cathode (VC1 bias), 5 GND/drain
j_ir = [gh(ref, f"IR HEAD {z} ({name})", (vled, ir_nets[z][0], ir_nets[z][1], vc1, gnd))
        for ref, z, name in (("J6", 1, "rim"), ("J8", 2, "centre"), ("J9", 3, "spare"))]
# J10 off-board mic option: fit either MK1 (on board) or a mic pigtail here, not both
j_mic = gh("J10", "MIC (off-board option)", (micbias, mp, mm, gnd))
# J7 knob + LEDs: ENC_A, ENC_B, ENC_SW, LED_DIN, PMIC_LED1, PMIC_LED2, VSYS, GND
enc_a, enc_b, enc_sw, led_din = Net("ENC_A"), Net("ENC_B"), Net("ENC_SW"), Net("LED_DIN")
u["P4_0"] += enc_a     # UT0_T0_A (QEC, function 4)
u["P4_1"] += enc_b     # UT0_T1_A (QEC, function 4)
u["P4_3"] += enc_sw
u["P4_5"] += led_din   # 1.8 V: level-shift on carrier for addressable LEDs
for n in (enc_a, enc_b, enc_sw):
    R("100k", n, v1v8, note="100k: switch held closed costs 18 uA, not 180 uA")
j_ui = Part("Connector_Generic_MountingPin", "Conn_01x08_MountingPin", ref="J7", value="KNOB + LEDS",
            footprint=GH.format(n=8))
vsys_ui = Net("VSYS_UI")
pf2 = Part("Device", "Polyfuse_Small", value="PTC 200mA hold", footprint="Fuse:Fuse_0603_1608Metric")
pf2.fields["Note"] = "off-board knob/LED supply fuse"
pf2[1] += vsys
pf2[2] += vsys_ui
for i, n in enumerate((enc_a, enc_b, enc_sw, led_din, led1, led2, vsys_ui, gnd), start=1):
    j_ui[i] += n

for j in [j_bat, j_aud, j_ui, j_mic] + j_ir:
    for pin in j.pins:
        if pin.num == "MP":
            pin += gnd

# Unused Balletto GPIOs
used = {p.name for p in u.pins if p.nets and p.name.startswith("P")}
for p in u.pins:
    if p.name.startswith("P") and not p.nets:
        p += NC

if __name__ == "__main__":
    # The netlist is the hand-off. The readable schematic pages are drawn from it by tools/gen_sch.py,
    # and the board by tools/place.py (see README).
    generate_netlist(file_=os.path.join(HERE, "trigger.net"))
