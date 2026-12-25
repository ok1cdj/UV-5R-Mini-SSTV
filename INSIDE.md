# How it works

For those who want to change the app or the page. What it is and how to install it: [README](README.md).

## Build it yourself

`python3 mkapp.py` writes `build/sstv.app.txt`, all the files as one text. Open it in the [App builder](https://uv5r.sq3a.pl/remote.html#make) made for
the system version that is in the radio, change what you like, build it and upload it.

To share your own version, fork this repository, change `author` and raise `version` in `sstv/manifest.json` and `APP_VERSION` in
`sstv/sstv.c` together. The site reads two numbers only: 1.0, 1.1.

## Inside

- `sstv.c` empties the ring of 4096 samples (170 ms) first in every tick, then serves the phone, then draws one row of the picture or
  one line of text. A picture row that finds the last one still waiting is left out.
- With a Bluetooth link the wire loses 1 to 2 % of its samples, not evenly, and about 0.3 % while the app only advertises. `sstv.c` counts them against the clock and repeats the last
  sample for those that are missing, so that the rows stay in place.
- `sstv_ble.c` is the GATT server: four packets in the controller (six at 320 points), nothing waits.
- At 128 points `sstv_link.c` keeps the picture, the brightness of every point and the colours of every fourth, and sends rows from there
  when the queue of 16 frames has room. Rows left at the end of a picture go at the interval of 320 points. The next picture is received
  over the last one from the top while that is still being sent. A phone that connects gets the picture from its first row, unless it had
  been sent to its end. Without 19 KB of heap in one piece, rows are sent as they come.
- At 320 points there is no room for that: 96 frames are queued, 2.8 s of Robot 36 or 4.8 s of PD120, and without room the oldest LINE or
  STATUS goes, never START or END. It asks the phone for a 45 ms interval, where six packets an event make 133 a second; at 128 points
  for 80 to 100 ms. In format 2 Robot 36 needs about 105 packets a second and PD120 about 65. In format 1, up to 1.1, they needed 270 and
  150, so a third or more of a Robot 36 picture did not reach the page.
- Memory: about 19 KB from the heap for the ring, the decoder and the kept colours, about 15 KB of the scratch RAM for Bluetooth while the app is open.
- The id of the first picture is taken from the clock, so that a phone does not go on with the picture before the app was opened.

## What a sample costs

Measured on a radio with 2.2.9b on 2026-12-23, 128 points: 1873 ns a sample while waiting and 2401 ns during a picture, of 41,667 ns; the
longest 10 ms block took 3.5 ms. To measure it, `python3 mkapp.py --cpu` writes `build/sstvcpu.app.txt`. That app makes its own signal, needs no wire
and no phone, and shows the time a sample takes while waiting and during a picture, and the longest 10 ms block. `#` changes the points.
MENU shows the largest free blocks of the two heaps beside a block of the SSTV app's size, with its Bluetooth off, on and connected.
On the radio (2.2.9b, 2026-12-23, the system's Bluetooth on already): 11,648 bytes of the FM radio's heap in all three, and 8,768 of
Bluetooth's, 8,384 with the page connected.

## The link, version 0

`sstv/sstv_proto.h` (radio) and `docs/protocol.js` (page) hold the same constants.

**Transport.** An app's own GATT service, as TNC BLE does it, without pairing. The system's Nordic UART call waits up to 2 s for
room, and its version that does not wait is not open to apps.

| | UUID |
| --- | --- |
| Service | `00000001-9BCF-43B7-8BBB-013DC1A8CA2F` |
| TX, the radio notifies | `00000002-9BCF-43B7-8BBB-013DC1A8CA2F` |
| RX, the phone writes (not used) | `00000003-9BCF-43B7-8BBB-013DC1A8CA2F` |

A notification carries up to 20 bytes. Its limits are not a frame's limits, and it may be lost.

**Frame.** `FEND | type | data (at most 64 bytes) | CRC, low byte first | FEND`, with KISS escapes (`C0` as `DB DC`, `DB` as
`DB DD`), also in the CRC. The CRC is CRC-16/X.25 over type and data before escaping. A frame with a bad CRC is dropped and counted.
Numbers are little endian.

| Type | Name | Data |
| --- | --- | --- |
| `01` | START | id u8, mode u8, width u16, height u16, format u8 |
| `02` | LINE | id u8, row u16, plane u8, x u16, up to 58 bytes of points |
| `03` | END | id u8, rows sent u16, flags u8 |
| `04` | STATUS | state u8, RSSI i8, SNR u8 |

- Mode: 0 unknown, 1 PD120, 2 PD180, 3 Robot36.
- Format 0: RGB565, 2 bytes a point, plane 0. Format 1 (the app up to 1.1): 1 byte a point; row is the line pair, plane is 0 Y1, 1 R-Y, 2 B-Y, 3 Y2.
- Format 2 (from 1.2, 320 points): planes as in format 1, half a byte a point, and the colours have 160 points, x too. A LINE is the value before
  its first point, then two points a byte, the low half first. Bits 0 to 2 of a half are the step from the point before, of 0, 4, 10, 19,
  32, 50, 78 and 120; bit 3 set is down. The sum is held within 0 to 255. Every LINE can be read without the others. On the PC this costs an
  error of 38 to 42 dB on a good signal, well below the noise received. A page older than 1.2 does not know it.
- END flags: bit 0 sync was lost, bit 1 the beginning was missed.
- State: 0 waiting, 1 tone or VIS heard, 2 receiving. At most one STATUS a second.
- The radio repeats START with the same id every 5 s and after a phone connects. A START with the id already on the page does not
  clear the picture. Without the repeats one lost START would cost the whole picture.

## The decoder

`sstv_core.c` takes the wire's 24 000 samples a second and gives rows of points; `sstv_link.c` makes frames of them. Both are plain C
without system calls or floating point. Together they keep 4.4 KB, without the app's ring.

- **Frequency.** The samples are mixed with 1900 Hz, summed by four (6000 steps a second) and low-pass filtered. A point is the angle
  of the summed products of neighbouring steps, so every sample in it counts, by its strength. There is one division a point.
- **Sync.** 1200 Hz is looked for in 20 ms windows, for Robot 36 in 9 ms ones. The pulse's place comes from the balance between its two
  edges, and a line fitted to about the last 20 pulses (Robot 36: 32) gives the start and the period, in 1/65536 of a step. The period
  stays within 1 % of the mode's.
- **Start.** The VIS header (95, Robot 36: 8), or two pulses one to three periods apart (1 % tolerance). In the second case the rows count
  from 0 and END has bit 1. The header's bits are heard in three parts of 10 ms each and compared with the two codes as a whole; one
  unsure bit may be wrong. On the PC, with 1.5 % of the samples lost, 1.1 finds 200 of 200 headers and 1.0 found 189; with 5 % lost
  194 and 146. A pulse also needs a size: in the silence of a carrier without sound the converter's last bit alone looked like pulses.
- **End.** 248 pairs (Robot 36: 120), 4 s (Robot 36: 12 s, but 1.5 s before its 16th pulse) without a pulse, or a new VIS header. Up to then missing pulses
  are bridged, and the picture goes on in its place when the signal is back.
- **Robot 36** sends a row in 150 ms and the two colours in turn, with half the points. A pair of rows takes two pulses, so without the
  header the app has to tell which is which: four pulses in step are looked for, then the 1500 or 2300 Hz between Y and colour is
  heard in four rows. If it does not alternate, no picture is begun. That takes about 1.2 s. The display's 96 rows are the mean of
  two and a half each.
- **Another PD mode** is a row in `MODES`.
- Format 0 is the mean of 5 x 5 points of the picture, in both directions. At 320 points the display's picture is made from them.

Two pictures close together: each START has a new id. A picture whose sync was lost for longer than that goes on as a new picture that
starts at row 0.

### Why mixing

`tests/freq_methods.py` compares it with zero crossings behind a band-pass filter, with the timing known. PSNR of Y in dB:

| SNR in 3 kHz | 128 points: mixing | crossings | 320 points: mixing | crossings |
| --- | --- | --- | --- | --- |
| none | 29.4 | 31.6 | 25.9 | 26.3 |
| 20 dB | 28.6 | 30.4 | 24.8 | 25.1 |
| 10 dB | 24.3 | 25.3 | 20.3 | 20.1 |
| 5 dB | 19.7 | 20.4 | 16.3 | 15.8 |
| 0 dB | 13.6 | 12.4 | 11.3 | 10.4 |

Crossings are up to 2 dB better on a good signal at 128 points, mixing is better on a weak one. Mixing was chosen because it needs two
multiplications a sample where the band-pass needs about twenty, and because the sync detector uses the same steps.

### Measured on the PC

`tests/sstv_host.py`, RGB at 128 x 99 against the source:

| Signal | PSNR |
| --- | --- |
| clean | 27.8 dB |
| 20 / 10 / 5 dB SNR | 26.4 / 22.1 / 17.7 dB |
| 20 dB, clock +0.5 % / -0.5 % | 25.1 / 26.7 dB |
| 20 dB, the wire at 0 V (lower half waves cut off) | 26.5 dB |

The slant over a whole picture is below 0.6 points of 128 in all of them. With the clock 0.5 % off, the first pair is up to about one
point of 128 off at its end, because the period is not known yet. Ten minutes of noise, silence, a wandering tone and steady tones start no picture.

Cost: about 6 ns a sample on the PC. The cost on the radio is not measured. 24 000 samples a second leave 5000 cycles a sample at
120 MHz.

## The page

`docs/` is plain HTML, CSS and JavaScript modules, without a build step, for Chrome on Android. After the first visit it opens
without a network. It asks one other site, the visit counter (Umami at stats.ok1cdj.com), and works without it. The interface is Czech
or English, by the browser's language until the button at the top changes it; all texts, the help too, are in `docs/texts.js`.

| File | What |
| --- | --- |
| `protocol.js` | frames, CRC, parser |
| `image.js` | the picture and the rules for START, LINE and END |
| `ble.js` | the link, connecting again when it drops |
| `store.js` | the gallery (IndexedDB) |
| `ui.js`, `texts.js`, `style.css`, `index.html` | the interface |
| `sw.js`, `manifest.webmanifest`, `icon-*.png` | the offline copy and the installed app |

- A point that did not come is dark grey. In formats 1 and 2 a point whose colour did not come is shown in grey tones.
- The bar beside the picture has a mark for every row: blue whole, amber with gaps, dark none.
- 5 s without rows close and save a picture. If its id comes again within 130 s of its start, it goes on, in the same gallery entry.
- The gallery saves and deletes the ticked pictures, or all when none is ticked. Chrome asks for a folder and writes the PNGs there; without
  that (`showDirectoryPicker`) they are ordinary downloads. Deleting asks first and can be undone for 8 s.
- PNGs are 640 points wide, without smoothing: 640 x 495 from format 0, 640 x 496 from formats 1 and 2 (Robot 36: 640 x 480).
- After a change run `python3 tests/setversion.py`. Without it phones keep the old copy; with `--check` it says whether that is needed.
  From 1.2 on the new copy is used at the next load of the page after it was fetched. Before, all tabs had to be closed first.

**On a phone, from the PC,** to try a change. Web Bluetooth needs HTTPS or `localhost`. With USB debugging on:

```
python3 -m http.server 8000 -d docs
adb reverse tcp:8000 tcp:8000          # then open http://localhost:8000 in the phone's Chrome
```

**GitHub Pages** serves `docs/`. All paths are relative, so it works in a subfolder.

## Tests

From the root. `app_host.py`, `sim.py` and `screen.py` need the firmware's sources: a clone of
[Open-UV5R-Mini-SQ3A](https://github.com/kosonowski/Open-UV5R-Mini-SQ3A) next to this repository, or its place in `UV5R_FW`.

```
python3 tests/mkvectors.py | diff - tests/vectors.txt
gcc -std=c11 -Wall -Wextra -Werror -o /tmp/proto_host tests/proto_host.c && /tmp/proto_host tests/vectors.txt
python3 tests/sstv_host.py            # needs numpy, Pillow; --vectors writes tests/pd120_*.frames
python3 tests/freq_methods.py         # needs scipy
python3 tests/app_host.py             # the radio app with a made controller and phone; --save DIR
python3 tests/setversion.py --check
python3 tests/testcard.py             # draws the test card and the icon
python3 tests/screen.py               # the display's picture for the app's card
python3 tests/unit.py                 # the page's modules; needs playwright and Chrome
python3 tests/page_e2e.py             # the page; the same, --shots DIR
```

`python3 tests/sim.py [RECORDING.wav]` runs the radio app on the PC: its display and keys at http://localhost:8080, beside the phone's
page linked to it. The app's code is the real one; the radio, its Bluetooth and the pace of its processor are made up.

The modules' tests also run in any browser: `python3 -m http.server`, then `/tests/unit.html`.

`app_host.py` checks that the phone gets the same LINE and END frames as the decoder alone gives, in both formats, also after 3.5 s
without a connection event at 128 points. It also covers samples lost as with Bluetooth, a phone that joins late, a link too slow for Robot 36 at 320 points, the display, the
answers to a phone's service discovery, 300,000 random packets, the keys, and that leaving puts everything back.

`tests/sstvgen.py OUT.wav` makes a PD120 or Robot 36 recording, with noise, fades, a clock error or a late start.

### Recordings from the air

Six public recordings, resampled to 24 kHz and set to the wire's level, were decoded on the PC on 2026-12-23. All seven pictures were
found by their VIS header, came out whole (248 pairs, END flags 0) and show no slant to the eye. The recordings are not in the
repository.

| Recording | Result |
| --- | --- |
| [ISS 2017-07-23, images 1 and 2](https://github.com/kevinnz/SSTV-MEL/tree/main/samples/PD120) (Space Comms) | clean |
| [PD120 test recording](https://amsat-uk.org/beginners/iss-sstv/) (KG4AKV) | clean |
| [ISS 2020-10-06](https://qsl.net/dc9dd) (DC9DD), a pass with two pictures | noise bands where the signal faded, in place after them |
| [ISS 2025-04-14 and 04-16](https://github.com/che0815/SWL_ISS_SSTV) | clean apart from fades |

## Tried on a radio, and not yet

- The radio app on a radio: building it for pi32v2, its size, the heap, the cost of a sample, the time of a display row, overflows.
- With a PC connected over Bluetooth, 0.1 heard the tone and found no picture (2026-12-23); without a link it received whole pictures. Lost
  samples do the same on the PC, from about 2 %. 0.2 asks for a longer interval: a whole picture came
  over Bluetooth with 1.1 to 1.5 % lost, but its rows waved. 0.3 makes the missing samples up:
  the circles are round again and the rows shake by about a point. Without a link, where 0.3 did not, they waved a little. 0.4 always does:
  whole pictures with and without a link, rows shake by less than a point.
- 320 points over Bluetooth: with 0.4 and its 15 ms interval 4.8 % of the samples were lost. The picture started 30 rows late and was
  wavy and full of coloured dashes; 0.5 asks for 30 ms: 2.1 % lost while waiting and up to
  3.3 % during the picture, which started 4 rows late and had fewer dashes (4.6 % of the points instead of 7.8 %) but was as wavy.
  128 points are the ones to use. 0.5 at 128 points received well by eye
  (2026-12-23, the first half of a picture, not measured); its Bluetooth settings there are 0.4's.
- The picture is 2 to 3 points of 128 too far left on the radio, with and without a link, ST and FL. The cause is not known.
- 0.8 on a radio (2026-12-24): Robot 36 from an IC-705 on 437.550 MHz was received from its header. The page, connected after the
  picture, got it from the radio's memory. Tuned about 10 kHz away the signal was lost for about 5 s; 0.8 ended the picture after 4 s and
  began a new one, which was kept over the first rows. 0.9 waits 12 s for Robot 36: on the PC 5 and 11 s lost leave one picture, with
  its rows in place.
  0.9 on the radio (2026-12-24): a picture went on in its place after about 9 s without a signal, but its first part was slanted. Samples
  lost inside one of the first pulses had moved the period by 1 %. On the PC 8 of 160 starts did that. With 0.9.1 it was
  1 in 160 other starts, and that one began again after four rows.
- 1.0 on the radio (2026-12-24): the test card in Robot 36 from an IC-705 on 437.550 MHz, one whole picture from the header, over Bluetooth to
  Chrome on a PC ([picture](testcard/received.png)).
- 1.1 on the radio (2026-12-25), before pulses needed a size: 20 short Robot 36 starts from an IC-705 on 437.550 MHz, 5 s of a silent carrier
  between them, with a link. All 20 were received from the first row; one had its first rows slanted. In the silences 12 PD120
  pictures of noise began. 1.0 does that too on the PC. With the size, the same series again: 20 of 20 from the
  first row, two with their first rows slanted or shifted, and nothing in the silences.
- 0.9.1 on the radio (2026-12-24), Robot 36 from an IC-705 on 437.550 MHz, 128 points with a link: one picture from the header to the
  end, tuned to +15 and to -15 kHz on the way. Its rows were in place after both losses, of about 6 and 4.5 s, and up to 3 points of 128
  off in the first 5 s. By eye, noise began at 10 kHz off and at 15 kHz nothing was left. The signal was strong; a weak one may bear less.
  How long a step leaves the radio deaf is not measured. A pass of the ISS has not been tried.
- Sharing a picture from the page and installing the page on a phone. Receiving pictures on a phone works (2026-12-24).
- STD or FLAT: one picture each from an IC-705 (2026-12-23) had the same colours and noise. STD stays the default.

- Robot 36 with 0.6 on a radio (2026-12-23): two whole pictures on the display from an IC-705, one with a link and one without. With a link
  14.6 % of the points did not reach the page: at the slow interval about 22 packets a second went, and Robot 36 needs 43. What was
  there was 0.3 points of 128 too far right, with rows off by about a point. 0.7 keeps the picture for this: on
  2026-12-24 all of it was on the page within 9 s after the end. The header was missed that time, so it began 2 to 3 rows late, with as many
  rows of noise at the bottom. A lost link and a page that connects after the picture have not been tried with 0.7 on a radio.
  On the PC, with 0.5 to 2 % of the samples lost, its rows wave less than
  PD120's, because each has a pulse. At 320 points it needed 270 packets a second and the link takes 200, so rows were
  missing; a user reported it on 2026-12-25. 1.2 sends format 2: on the PC all 1200 LINEs of a picture arrive.
- 1.2 on the radio (2026-12-25), Robot 36 at 320 points from an IC-705 with a link at 30 ms: the whole picture reached the page. Its rows waved and it had
  coloured dashes, most of them in upright bands, in Y about 110 of the 320 points apart. 30 ms are 109 points of Y, and five of them are
  just one row of 150 ms, so the link takes samples at the same places of every row. With 45 ms, the same day and one
  picture each: whole again, the bands fell apart into marks in every third row, as 45 ms repeats after three rows, 17 % of the points were
  far off instead of 23 %, and the rows waved a little less. 128 points are still the ones to use. PD120 at 320 and at 128 points and two Robot 36 pictures in a row at 128
  points reached the page without a point missing.

The phone sends nothing to the radio in version 0; RX is there for later.
