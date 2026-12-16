# Stress test, rev 0 (Dec 16, 2026)

This is an independent review of hw/trigger.py and the board, done after the XLR and IR heads moved to pigtail connectors.
The findings are ranked by severity. **Verified** means I re-checked the finding against the datasheet text myself.

| # | Severity | Finding | Fix | Status |
|---|---|---|---|---|
| 1 | Blocker | VDD_TRX_0V8 (ball B1) is left unconnected. Its choke and cap are both DNP. The ADTS0009 v1.9 pin table says "connect to VREG_CORE_0V8", while AAPN0041 says "don't bypass, leave DNI choke and cap". | Fit the choke (0 Ω by default), keep the cap DNP, and confirm with Alif. | **Verified** (the two Alif documents disagree) |
| 2 | Blocker | The STM1061N17 reset supervisor on the 1.8 V rail has a release threshold of up to 1.87 V (VTH− 1.7 V +2 %, hysteresis up to 8 %), so reset may never release. | Use a supervisor with about ±1 % accuracy and low hysteresis, and a threshold that suits the Balletto minimum supply. | **Verified** (stm1061 table) |
| 3 | High | VREG_DIG_1V8 and VREG_LP_1V8 decoupling follows AAPN0041. The newer ADTS0009 v1.9 notes ask for 1 µF in series with 10 Ω on VREG_DIG_1V8, and 1 µF on VREG_LP_1V8. | Add a 0 Ω/10 Ω footprint option and 1 µF on both; ask Alif which document wins. | To check |
| 4 | High | Phantom protection fails in two fault cases. (a) Shorting a live phantom line drives the codec-side node to −48 V through the clamps with no current limit. (b) Phantom turn-on pushes about 1.9 mC of charge into AVDD through the upper clamp, which can raise the rail past the codec's 3.9 V maximum. The 58 V TVS does nothing for either case. | Add a 10-22 Ω series resistor on the connector side, use surge-rated clamp diodes, and add a low-voltage clamp on the rail (Hebert/Thomas "48 V Phantom Menace"). | Plausible, to rework |
| 5 | High | The 2 x 10 µF/100 V X7R block caps lose about 60 % of their capacitance at 48 V, which puts the corner near 33 Hz (it cuts kick drum lows). X7R is also piezoelectric, and the board sits on a drum, so every hit can come out as a click. | Use 47-100 µF/63 V aluminium or polymer caps. | Plausible |
| 6 | High | Each IR cable carries photodiode and LED-drive wires side by side. LED edges couple about 50 pC into a signal of only 2-20 pC, in sync with the pulses, so ambient subtraction can't remove it, and it changes as the cable flexes. | Put the optical front end on the sensor head and send digital data over the cable. Otherwise use shielded pairs with a new pinout and test a 1 m cable early. | **Needs your call** |
| 7 | High | Raw battery goes out to three pigtails (VLED) and the knob connector (VSYS) with no fuse. A crushed cable shorts the cell. | Feed VLED from the unused nPM1300 load switch 2 (this also turns it off in standby). Switch or fuse the knob power. | Agree |
| 8 | High | Battery life: about 23 mA while playing works out to about 16 h of play on a 450 mAh cell. Addressable LEDs that are always powered would empty it in about 5 days even unused. | Switch the LED power, use 100 kΩ encoder pull-ups, and auto-sleep on the accelerometer. | Estimate |
| 9 | High/Med | The codec's 3.3 V AVDD falls out of regulation below about 3.35 V of battery, and the IR LED pulses then show up in the audio. | Run the TAC5112 in its 1.8 V AVDD mode (1 Vrms, 109 dB SNR, about half the power) and power the mic from LDO2. | To check |
| 10 | Med | USB_VBUS is fed from 5 V through 10 kΩ while its 3.3 V domain is still off, which breaks Alif's power-sequencing rule. | Sense from +3V3_USB and use the nPM1300 VBUS interrupt. | Agree |
| 11 | Med | The mic clips at about 132-135 dB SPL. It needs a 25 kΩ+ load, but the codec's default input is 5 kΩ. A 1 µF C0G 0603 cap isn't a stocked part. | Set the codec input to 40 kΩ in firmware and use 100 nF C0G. | Agree |
| 12 | Med | Optical sensing is unproven across head types (coated, clear, mesh), at the rim, and under stage lighting. | Prototype with an EVAL-ADPD4100 board on a real drum. | Agree |
| 13 | Med | Sourcing and assembly: the Balletto is quote-only and a 0.5 mm BGA, the ADPD is a 0.4 mm WLCSP, and you own the RF certification. | Consider a certified nRF54L15/nRF5340 module (check RAM for reverb). | Needs your call later |
| 14 | Med | RF: there is no test point, the matching values come from a different board, and the link dies inside a metal shell. | Add a U.FL footprint and plan for an external or flex antenna. | Agree |
| 15 | Med | The battery and knob connectors are still friction-lock SH. GH and SH voltage ratings may be below phantom's 52.8 V maximum. | Use GH everywhere, check the ratings, and add strain relief. | To check |
| 16 | Med | The photodiode lines have no ESD protection. Leakage mostly reads as ambient light, which the AFE subtracts. | Fit a low-capacitance diode plus a 100-470 Ω series resistor. | Agree |
| 17 | Med | The default output is +8 dBu, which overloads many mic preamps. | Fit the pad by default, or make the level switchable. | Agree |
| 18 | Low/Med | A 0.3 mm via doesn't fit between the BGA balls at the 0.1 mm rule (0.25 mm does). Double-sided assembly adds cost. 0201 RF parts are hard to retune. | Use 0.25 mm vias, move parts to one side where possible, and use 0402 RF parts. | Agree |
| 19 | Low | VLED may bypass the fuel gauge, and the IR LEDs could back-power the ADPD. | Covered by item 7. | To check |
| 20 | Low | The design notes still describe the old connectors. Expect a ground loop when charging from a laptop while plugged into a mixer. | Update the notes. | Fixing |

The reviewer checked these and found them correct: the I2C, I2S, SPI, OSPI, SWD and UART pin muxing; the TAC5112, LIS2DW12, IM70A135 and W25Q512NW pinouts; the codec address; and the BUCK2 VSET.

Could not verify: the exact X7R bias derating, ADPD LED-pin behaviour when unpowered, nPM1300 quiescent and fuel-gauge path, Johanson clearance, JST voltage and current ratings, and JLC via-in-pad and 0201 pricing.
