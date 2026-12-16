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

Reset: STM1061N17 on VDD_MAIN drives POR_N (AAPN0041 section 5, mandatory). NSRST 20 k and POR_N 100 k pull-ups, SEUART_RX 100 k pull-up.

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

Flex I/O (P1_3 to P1_7, P15_0) is unused, so VDD_IO_FLEX is left floating. MIPI is unused and its pins are left floating per AAPN0041. TEST (H7) is grounded; AMUX_P (C2) goes to ground through 0 R.

## Carrier connectors (rev 0: JST-SH 1.0 mm)

| Ref | Pins | Contents |
| --- | --- | --- |
| J2 | 3 | Battery: 1 VBAT+, 2 GND, 3 NTC |
| J5 | 6 | Audio: OUT1P, OUT1M, GND, OUT2P, OUT2M, GND (47 R build-out on board; phantom protection goes on the carrier next to the XLR) |
| J6 | 8 | IR heads: VLED, IR1 LED cathode, IR1 PD anode, IR2 LED cathode, IR2 PD anode, IR3 LED cathode, IR3 PD anode, PD bias (VC1) |
| J7 | 8 | UI: ENC_A, ENC_B, ENC_SW, LED_DIN, PMIC LED1, PMIC LED2, VSYS, GND |
| J3 | TC2030 | SWD: 1V8, SWDIO, NSRST, SWCLK, GND |
| J4 | 3 | SEUART: TX, RX, GND |

## Open items (must close before ordering boards)

1. **Footprints to verify against vendor drawings:** Balletto FBGA120 pad size, ADPD4100 WLCSP ball orientation, TAC5112 corner pads and exposed pad, IM70A135 (current footprint is a placeholder), Johanson antenna (KiCad has the 2450AT43F0100 footprint, not the A100).
2. **ADPD4100 ball map** was taken from the datasheet through a text extraction tool; confirm every ball against the datasheet's pin configuration figure.
3. **RF matching values:** copy from Alif DK-B1 schematic 220-00315-D and Johanson's matching note.
4. **Crystals:** confirm the 38.4 MHz part (Abracon ABM11W candidate) and choose a 6 pF 32.768 kHz part; or copy both from the DK-B1 BOM.
5. **nPM1300:** confirm handling of unused load switch 2 pins, and capacitor values against Nordic's QFN32 reference schematic.
6. **Balletto USB_VBUS** sense through 10 k: confirm with Alif.
7. **ADPD LED reservoir capacitor:** size with the datasheet's Equation 1 once LED current and pulse width are chosen.
8. **Phantom-power protection** on the XLR carrier (63 to 100 V DC-blocking caps plus clamps).
9. Firmware notes: set TAC5112 MICBIAS to 2.75 V before enabling the mic path; enable +3V3_USB only after boot; the flex I/O rail is unused.

## Sources

- Alif ADTS0009 v1.9 (Balletto B1 datasheet) and AAPN0041 v1.4 (PCB layout guidelines)
- Nordic nPM1300 product specification (QFN32 pin assignment, BUCK VSET table, reference circuit BOM)
- TI TAC5112 datasheet SLASF24A
- ADI ADPD4100/ADPD4101 datasheet
- ST LIS2DW12 DS11811, ST STM1061 datasheet
- Winbond W25Q512NW Rev G
- Infineon IM70A135V01 datasheet v1.0
- Flux schematic build handoff (project files, flux-export folder)
