# SSTV for the Baofeng UV-5R Mini

**You need a wire soldered inside the radio.** Without the [receive-audio wire](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/RX-WIRE.md)
to PC6 the app receives nothing.

An app for radios with the [Open UV-5R Mini](https://github.com/MegaTheLEGEND/Open-UV5R-Mini) firmware or its
[SQ3A Edition](https://github.com/kosonowski/Open-UV5R-Mini-SQ3A). It receives SSTV pictures in Robot 36 and PD120, as sent by the ISS, shows them on
the display and sends them over Bluetooth to a [web page](https://uv5r-sstv.ok1cdj.com/) that keeps them. It only receives.

## 📺 [Open the web app: uv5r-sstv.ok1cdj.com](https://uv5r-sstv.ok1cdj.com/)

It takes the pictures from the radio over Bluetooth and keeps them. Chrome on Android or on a computer, nothing to install.

## 📻 [Install SSTV on the radio](https://uv5r.sq3a.pl/remote.html?add=ok1cdj/UV-5R-Mini-SSTV#apps)

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-ffdd00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://www.buymeacoffee.com/ok1cdj)

[Česky](README.cs.md) · [How it works](INSIDE.md)

| Received by the radio | The radio |
| --- | --- |
| <img src="testcard/received.png" width="400" alt="The test card with OK1CDJ, received"> | <img src="testcard/radio.jpg" width="220" alt="The radio with the received test card"> |

Left: version 1.0 on a radio, Robot 36 from an IC-705 on 437.550 MHz into a dummy load, as the page saved it over Bluetooth on 2026-12-24.
Right: the same picture on the radio.

**This is a beta.** It was tried on one radio (NRFB, SQ3A Edition 2.2.9b) with a signal from an IC-705, and with the page on a computer and on
a phone. It has not been tried on a pass of the ISS, on an NRF radio or on the original Open UV-5R Mini firmware.

## Install

1. Solder the wire. You open the radio and solder next to two chips, at your own risk.
2. Put the firmware for your kind of radio on it, if it is not there yet.
3. Open the [Apps page with this repository filled in](https://uv5r.sq3a.pl/remote.html?add=ok1cdj/UV-5R-Mini-SSTV#apps). Under *Apps from other people* press Add,
   connect the radio and install SSTV. The same by hand: paste `https://github.com/ok1cdj/UV-5R-Mini-SSTV`.
4. Open SSTV on the radio. For the pictures on a phone or a computer open <https://uv5r-sstv.ok1cdj.com/> in Chrome and connect. iPhones and Firefox
   have no Web Bluetooth.

## Try it without the ISS

Play [testcard/robot36.wav](testcard/robot36.wav) (38 s) or [testcard/pd120.wav](testcard/pd120.wav) (2 min) through an FM transmitter you may use, with low power
into a dummy load. The radio should show the test card with OK1CDJ, as above. The coloured specks come with Bluetooth, which takes 1 to 2 % of the samples.

## Keys

| Key | What |
| --- | --- |
| V/M | ISS on 437.550 MHz, ISS on 145.800 MHz, the VFO, the typed frequency |
| UP, DOWN | tune by 2.5 kHz for the Doppler shift; a picture under way goes on |
| six digits | a frequency in kHz |
| MENU | receive filters: ST normal, FL off |
| `#` | 128 or 320 points a row for the page; 320 is experimental |
| A/B | how the app keeps up |
| `*` | clears the picture |
| EXIT | leaves; the radio goes back to its settings |

## A pass of the ISS

ARISS announces the events and their times: [upcoming SSTV events](https://www.ariss.org/upcoming-sstv-events.html). Series 36 is to start on 2026-12-31 with
Robot 36 on 437.550 MHz, 36 s of picture and 2 minutes of pause.

On 437.550 MHz the signal is up to 10 kHz off. Three settings do for a pass:

- **+7.5** (UP three times) while the ISS comes closer,
- **0** around the highest point,
- **-7.5** at the end.

With a strong signal noise began at 10 kHz off. A weak signal may bear less: if there is noise, try a step either way. A Robot 36 picture goes on after up to
12 s without a signal. A directional antenna for 70 cm helps.

The radio keeps a picture only until the next one begins, so leave the page connected.

## Tell me how it went

Open an [issue](https://github.com/ok1cdj/UV-5R-Mini-SSTV/issues) with the kind of radio (NRF or NRFB), the firmware version, the frequency, and the picture if there is one. If the
picture is bad, press A/B while receiving and write down both lines. Changes are welcome too: [INSIDE.md](INSIDE.md) says how to build and test it.

## Licence

The [Open UV-5R Mini licence](LICENSE.md): MIT with the Commons Clause and a credit condition. You may use, change and share this, but not sell it.
This app is made for and uses the interface of [Open UV-5R Mini](https://github.com/MegaTheLEGEND/Open-UV5R-Mini) by MegaTheLEGEND and contributors.

73, OK1CDJ
