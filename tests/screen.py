"""What the radio's display shows after the test card in Robot 36: the app's own code on the PC (sim.c), not a photo of a radio.
  python3 tests/screen.py     writes sstv/sstv.png, the picture on the app's card"""
import os
import subprocess
import sys
import tempfile
import numpy as np
from PIL import Image
sys.argv = sys.argv[:1]
import sim

with tempfile.TemporaryDirectory() as d:
    rec, exe = os.path.join(d, 'rec.s16'), os.path.join(d, 'sim')
    x = sim.samples(os.path.join(sim.HERE, '../testcard/robot36.wav'))
    x.tofile(rec)
    sim.build(exe)
    p = subprocess.Popen([exe, rec, '20'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    lcd, n = None, 0
    while n < (len(x) / 24000 + 2) * 1000 / 10 / 120:   # a display every 120 ticks of 10 ms: just after the picture's end
        h = p.stdout.read(5)
        b = p.stdout.read(int.from_bytes(h[1:], 'little'))
        if h[:1] == b'L':
            lcd, n = b, n + 1
    p.kill()
v = np.frombuffer(lcd, '<u2').reshape(128, 128).astype(int)
a = np.stack([(v >> 11) * 255 / 31, (v >> 5 & 63) * 255 / 63, (v & 31) * 255 / 31], -1)
Image.fromarray(np.round(a).astype(np.uint8)).resize((512, 512), 0).save(os.path.join(sim.HERE, '../sstv/sstv.png'), optimize=True)
