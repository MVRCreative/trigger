# Trigger brain board, rev 0: design notes

Status: **draft schematic, not reviewed, do not fabricate.** No PCB layout yet.

Source of truth is `hw/trigger.py` (SKiDL). It generates `hw/trigger.net` (KiCad netlist) and
`hw/trigger.kicad_sch` (schematic, drawn with net labels rather than wires).

## Power architecture

| Rail | Source | Loads | Why |
| --- | --- | --- | --- |
| VBUS 5 V | USB-C | nPM1300 VBUS, Balletto USB_VBUS sense (via 10 k) | |
| VBAT | 1-cell LiPo, 400 to 500 mAh, 10 k NTC | nPM1300 VBAT, IR LED anodes (VLED) | LED pins on the ADPD4100 must stay below 3.6 V; 4.2 V minus an IR LED drop is fine |
| VSYS | nPM1300 | PVDD (both bucks), charge LED, carrier UI connector | |
| +1V8 | nPM1300 BUCK1 (VSET1 = 47 k) | Balletto VDD_MAIN, VDD_BUCK, VDD_IO_1V8; codec IOVDD; ADPD4100 (all supplies); LIS2DW12; W25Q512NW; I2C pull-ups | Alif AAPN0041 4.3 "1.8 V powered system": avoids Balletto power-sequencing issues |
| +3V3 | nPM1300 BUCK2 (VSET2 = 330 k) | Codec AVDD (through ferrite), source for +3V3_USB | TAC5112 needs AVDD 3.0 to 3.6 V for 2 Vrms differential output. In dropout below about 3.4 V battery the rail tracks the battery and stays in spec down to about 3.05 V |
| +3V3_USB | nPM1300 load switch 1 from +3V3 | Balletto VDD_USB_3V3 | Firmware turns it on after the Balletto has booted, so no Balletto pin is powered before VDD_MAIN |
| +0V8_CORE | Balletto internal buck (VSW, 2.2 uH DFE252012F) | VDD_CORE_0V8, VDD_LNAPA_0V8 (ferrite + 1 R), VDD_SX_0V8 (10 R) | AAPN0041 4.1 |
| MICBIAS | TAC5112 MICBIAS, set to 2.75 V | IM70A135 VDD | Mic VDD max is 3.0 V, so it can't sit on +3V3 |

Reset: TI TPS389001 (WSON-6) on +1V8 drives POR_N (AAPN0041 section 5, mandatory). A 464k/1M 0.1 % divider sets the trip at about 1.68 V falling (1.666 to 1.701 V worst case), so reset asserts before the 1.65 V limit in ADTS0009 and releases by 1.715 V. MR is tied high and CT is open (about 25 µs delay). NSRST 20 k and POR_N 100 k pull-ups, SEUART_RX 100 k pull-up.

## Balletto B1 pin map (FBGA120)

| Function | Balletto pin (ball) | Mux function | Connects to |
| --- | --- | --- | --- |
| SWDIO | P1_0 (D8) | 1 JTAG_TMS | TC2030 pin 2 |
| SWCLK | P0_7 (J4) | 1 JTAG_TCK | TC2030 pin 4 |
| NSRST | P2_2 (M8) | (AAPN0041 4.6) | TC2030 pin 3 |
| SEUART RX / TX | P0_0 (H13) / P0_1 (J13) | 1 | J4 (1.8 V FTDI) |
| I2C0 SDA / SCL | P7_0 (D9) / P7_1 (A5) | 4 (group C) | nPM1300, TAC5112 (0x50), LIS2DW12 (0x18) |
| I2S0 SDI / SDO / SCLK / WS | P2_4 (N7) / P2_5 (M7) / P2_6 (N6) / P2_7 (M6) | 2 (group B) | TAC5112 DOUT / DIN / BCLK / FSYNC |
| SPI1 MISO / MOSI / SCLK / SS0 | P6_1 (B11) / P6_2 (A11) / P6_3 (A10) / P6_4 (B10) | 3 (group B) | ADPD4100 |
| OSPI0 SS0 / SCLK / D0 to D3 | P0_2 (J12) / P4_2 (F4) / P3_0 to P3_3 (E2, E4, F2, G2) | 2 / 2 / 1 | W25Q512NW (group A, as AAPN0041 recommends for 80 MHz) |
| ADPD interrupt | P0_4 (H6) | GPIO | ADPD4100 GPIO0 |
| Accelerometer INT1 | P0_5 (H10) | GPIO | LIS2DW12 INT1 |
| PMIC interrupt | P0_6 (H8) | GPIO | nPM1300 GPIO0 |
| Codec IRQ | P4_4 (A6) | GPIO | TAC5112 GPIO1 |
| Encoder A / B | P4_0 (K2) / P4_1 (J1) | 4 UT0_T0/T1 (quadrature) | J7 |
| Encoder switch | P4_3 (F6) | GPIO | J7 |
| LED data (1.8 V) | P4_5 (B6) | GPIO | J7 (level-shift on carrier) |
| USB | USB_DP (A8), USB_DM (B8), USB_REXT (B9) 200 R 1 % | | USB-C via USBLC6-2 |
| BLE | RFIO_TRX (C1), low-power mode | | Pi matches at MCU and antenna, Johanson 2450AT43A100 |

Flex I/O (P1_3 to P1_7, P15_0) is unused, but VDD_IO_FLEX is tied to +1V8 with 100 nF (ADTS0009 note 3). VDD_TRX_0V8 is fed from VREG_CORE_0V8 through 0 R (ADTS0009; AAPN0041 shows it DNI). VREG_DIG_1V8 has 10 R in series with 1 µF and VREG_LP_1V8 has 1 µF (ADTS0009 notes 4 and 6). MIPI is unused and its pins are left floating per AAPN0041. TEST (H7) is grounded; AMUX_P (C2) goes to ground through 0 R.

## Pigtail connectors (rev 0: JST GH 1.25 mm, latching)

Everything that leaves the board plugs into a white latching JST GH header (SM0xB-GHS-TB), so the XLR jack, the sensor heads, the knob and the battery can move around the enclosure on short pigtails.

| Ref | Pins | Contents |
| --- | --- | --- |
| J2 | 3 | Battery: 1 VBAT+, 2 GND, 3 NTC |
| J5 | 3 | XLR out: 1 GND/shield, 2 HOT, 3 COLD (numbered like the XLR). Goes to the XLR jack board. |
| J6, J8, J9 | 5 each | IR heads rim, centre, spare: 1 VLED, 2 LED cathode, 3 photodiode anode, 4 PD bias (VC1), 5 GND |
| J10 | 4 | Off-board mic option: MICBIAS, MIC+, MIC−, GND (fit either MK1 or this) |
| J7 | 8 | Knob and LEDs: ENC_A, ENC_B, ENC_SW, LED_DIN, PMIC LED1, PMIC LED2, VSYS_UI (fused), GND |
| J3 | TC2030 | SWD: 1V8, SWDIO, NSRST, SWCLK, GND |
| J4 | 3 | SEUART: TX, RX, GND |

Off-board power is protected. VLED comes from nPM1300 load switch 2 (battery in, off in standby) through a 50 mA PTC, and the 22 µF reservoir supplies the LED pulses. VSYS to the knob goes through a 200 mA PTC.

XLR output chain per leg, brain board: codec → 47 R → BAT54S clamp → 22 R pulse-rated → BAV99 surge clamp → J5. A 3.6 V TVS on CODEC_AVDD absorbs the charge the clamps dump into the rail when phantom is switched on.

## XLR jack board (hw/xlr.py, about 30 x 47.5 mm, 2 layers)

A separate small board sits behind a Neutrik NC3MAH male XLR at the end of the J5 pigtail. It holds every part that has to stand off 48 V phantom, so the brain board, the GH clip and the pigtail only carry audio. Per leg: J1 → pad series R (0 R; 680 R plus the 150 R shunt gives about −20 dB) → 47 µF/63 V + 47 µF/63 V electrolytics back to back, minus ends joined and held at 0 V by 100 k → 58 V TVS and 1 M bleed → XLR. Neither cap is ever reverse biased, with phantom on or off. The DC block is 23.5 µF per leg, which gives a corner of about 11 Hz into a 1.2 kΩ mic input. The XLR shell bonds to GND through a 0 R that can become 10 R with 10 nF if a ground loop shows up.

## Open items

### Closed (Dec 16)
- **Balletto FBGA120 footprint:** checked against ADTS0009 v1.9 Fig 6-6 (13x13 grid, 0.5 mm pitch, ball 0.25 mm nominal, body 6.6 mm). 0.25 mm NSMD pads kept.
- **TAC5112 footprint:** corrected to TI land pattern 4225246/A. The thermal pad is 2.1 mm (it was 2.7 mm). Signal pads are 0.6 x 0.24 mm and corner pads 0.25 mm square, all at 1.6 mm from centre. There are now four paste windows on the thermal pad.
- **IM70A135 mic footprint:** the placeholder is replaced with Infineon Fig 13 (four 0.75 x 0.54 mm pads, a GND ring with 1.725 mm OD and 0.985 mm ID, a three-segment stencil, and a 0.6 mm sound port hole).
- **ADPD4100 ball map:** a second independent read of ADI Table 12 matches the symbol ball for ball.
- **RF matching:** values copied from Alif AAPN0041 v1.4 Fig 12B (DK-B1 rev D, low-power mode): C29 16 pF series, C30 DNI, L3 3.7 nH, C31 1.2 pF shunt, L4 4.0 nH, L5 13 nH shunt, C32 1.2 pF series, C33 DNI. All parts are 0201 on a 50 ohm line. The antenna-side L5/C32/C33 must be retuned on the real board with a VNA.
- **Antenna:** kept the Johanson 2450AT43A100 (7.0 x 2.0 x 0.8 mm), the antenna on Alif's DK-B1. It now has its own footprint.
- **Crystals:** 38.4 MHz is Abracon ABM11W-38.4000MHZ-6-D1X-T3 (2016, 6 pF, ±10 ppm, 40 ohm). 32.768 kHz is ECS-327-6-12R-TR (2012, 6 pF, ±20 ppm, 70 kohm). Both match AAPN0041 §6.3.
- **nPM1300 passives:** checked against Nordic reference Configuration 2 BOM (VBUS 1 µF/25 V, 10 µF on VSYS/VBAT/VOUT, 2.2 µH ≤400 mΩ, 2.2 µF on LSOUT, 100 nF on VDDIO). They match or exceed it.
- **ADPD LED reservoir:** 22 µF on VLED. Three LEDs at 100 mA for back-to-back 2 µs pulses draw about 0.6 µC, which sags the rail by under 30 mV. That's adequate.

### Still open
1. **Antenna pads:** the 1.25 x 2.0 mm pads at 5.5 mm inner spacing were read from Johanson's evaluation-board drawing. Check them against the PDF drawing before fab. Keep a no-copper zone on all layers under and around the antenna.
2. **XLR jack board caps:** Panasonic EEE-1JA470UP (8 x 10.2 mm, polar) is the placeholder. Check stock and the GH/pigtail voltage rating no longer matters because phantom stops at this board.
3. **Balletto USB_VBUS** is now sensed from +3V3_USB through 1 k. Firmware must turn LS1 on from the nPM1300 VBUS interrupt.
4. **IR head architecture:** keep the photodiode on a long analog pigtail, or move the ADPD onto each head (stress test #6).
5. **RF test point:** Alif uses a U.FL switch (MM8130-2600) between the two matching networks. It is left out here to save space. Add a test pad or the switch if you plan to do conducted RF testing.
6. Firmware notes: set TAC5112 MICBIAS to 2.75 V before enabling the mic path; enable +3V3_USB only after boot; the flex I/O rail is unused.

## Schematic (Dec 16)

- The schematic has a cover page plus five pages: power, MCU, audio, sensors, and user interface.
- Every pin has a short wire to a power symbol or a global net label, so pages connect by net name.
- Decoupling capacitors sit in a row under the chip they serve, and other passives are in a grid beside it.
- SKiDL's auto-named nets (N$1 and so on) get readable names from the chip pin they touch, for example U1_HFXO_P and U3_OUT1P.
- Checks:
  - The netlist exported from this schematic matches the SKiDL netlist exactly: 103 parts and 99 multi-pin nets.
  - KiCad 9 ERC shows 0 errors.
  - The board footprints link to the schematic symbols, and the PCB parity check shows 0 errors.

## Layout status (first pass, Dec 16)

- The board is 70 x 20 mm with 4 layers. Layer 2 is a solid GND pour. Rules use JLCPCB 4-layer limits: 0.1 mm track and space, 0.3/0.15 mm vias. Escaping the BGA needs via-in-pad.
- The antenna sits across the left short edge. The first 5 mm of the board is a no-copper rule area on all layers.
- The RF match runs in a straight line from the Balletto toward the antenna.
- The Balletto sits near the left end, with its crystals and buck inductor next to it.
- The codec, ADPD4100 and mic are in the middle. The PMIC and USB-C are at the right end.
- The IR and audio connectors are on the top edge, and the knob/LED connector is on the bottom edge.
- The flash, battery connector, TC2030 programming pads, UART header and wake button are on the back.
- KiCad 9 DRC finds 0 errors apart from the 304 unrouted connections.
- **Next steps:** move parts by hand to tighten the decoupling caps around the Balletto and PMIC, then route. Do the 50 ohm RF line, USB pair and BGA escape by hand. An autorouter (Freerouting or Quilter) can handle the rest.

## Sources

- Alif ADTS0009 v1.9 (Balletto B1 datasheet) and AAPN0041 v1.4 (PCB layout guidelines)
- Nordic nPM1300 product specification (QFN32 pin assignment, BUCK VSET table, reference circuit BOM)
- TI TAC5112 datasheet SLASF24A
- ADI ADPD4100/ADPD4101 datasheet
- ST LIS2DW12 DS11811, ST STM1061 datasheet
- Winbond W25Q512NW Rev G
- Infineon IM70A135V01 datasheet v1.0
- Flux schematic build handoff (project files, flux-export folder)
