"""PD120 and Robot 36 test signals: a picture into 24 kHz audio, as the receive-audio wire gives it. Needs numpy and Pillow.
  python3 sstvgen.py OUT.wav [--image FILE] [--snr DB] [--clock PPM] [--no-vis] [--cut S] [--fade AT,LEN ...] [--floor] [--robot36]
--snr: signal to white noise in 3 kHz. --clock: how much faster the radio's converter runs than the sender. --cut: the first S seconds
are missing. --floor: the wire rests near 0 V, the lower half waves are cut off."""
import argparse
import wave
import numpy as np
from PIL import Image, ImageDraw

W, H, FS = 640, 496, 24000
SYNC, PORCH, SCAN = 20e-3, 2.08e-3, 121.6e-3
PERIOD = SYNC + PORCH + 4 * SCAN


def test_image():
    """Colour bars, grey steps, a ramp, thin upright lines (slant shows there), circles, a diagonal and smooth colour."""
    im = Image.new('RGB', (W, H), (128, 128, 128))
    d = ImageDraw.Draw(im)
    bars = [(255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 255, 0), (255, 0, 255), (255, 0, 0), (0, 0, 255), (0, 0, 0)]
    for i, c in enumerate(bars):
        d.rectangle([i * 80, 0, i * 80 + 79, 119], fill=c)
    for i in range(16):
        d.rectangle([i * 40, 120, i * 40 + 39, 159], fill=(i * 17,) * 3)
    y, x = np.mgrid[0:200, 0:W]
    a = np.array(im)
    a[160:360] = np.stack([128 + 100 * np.sin(x / 90), 128 + 100 * np.cos(y / 40 + x / 200), 128 + 100 * np.sin(y / 60 - x / 130)], -1)
    im = Image.fromarray(a)
    d = ImageDraw.Draw(im)
    for r, c in ((90, (255, 255, 255)), (60, (200, 30, 30)), (30, (20, 20, 160))):
        d.ellipse([320 - r, 260 - r, 320 + r, 260 + r], fill=c)
    for i in range(0, W, 40):
        d.rectangle([i, 360, i + 9, 495], fill=(255, 255, 255))
        d.rectangle([i + 10, 360, i + 39, 495], fill=(20, 20, 20))
    d.line([0, 495, 639, 360], fill=(255, 120, 0), width=8)
    return im


def planes(im):
    """Y of every row, R-Y and B-Y of every pair, as sent (0-255, not rounded)"""
    a = np.asarray(im.convert('RGB').resize((W, H)), dtype=float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    ry, by = 128 + 0.713 * (r - y), 128 + 0.564 * (b - y)
    return y, (ry[0::2] + ry[1::2]) / 2, (by[0::2] + by[1::2]) / 2


def tones(im, vis=True):
    """(frequency, seconds) pieces"""
    f, t = [], []
    if vis:
        bits = [95 >> k & 1 for k in range(7)]
        bits.append(sum(bits) & 1)
        for a, b in [(1900, .3), (1200, .01), (1900, .3), (1200, .03)] + [(1100 if k else 1300, .03) for k in bits] + [(1200, .03)]:
            f.append([a]); t.append([b])
    y, ry, by = planes(im)
    px = np.full(W, SCAN / W)
    for k in range(H // 2):
        f.append([1200, 1500]); t.append([SYNC, PORCH])
        for row in (y[2 * k], ry[k], by[k], y[2 * k + 1]):
            f.append(1500 + np.clip(row, 0, 255) * 800 / 255); t.append(px)
    return np.concatenate(f), np.concatenate(t)


def planes36(im):
    """the same of Robot 36: Y of every row, the colours of every pair with half the points"""
    a = np.asarray(im.convert('RGB').resize((320, 240), Image.BOX), dtype=float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    half = lambda c: c.reshape(120, 2, 160, 2).mean((1, 3))
    return y, half(128 + 0.713 * (r - y)), half(128 + 0.564 * (b - y))


def tones36(im, vis=True):
    """Robot 36: a row is a 9 ms pulse, 3 ms of 1500 Hz, 88 ms of Y, 4.5 ms that tell the colour, 1.5 ms of 1900 Hz and 44 ms of the colour.
    vis: a number is another mode's code in the header"""
    f, t = [], []
    if vis:
        bits = [(8 if vis is True else vis) >> k & 1 for k in range(7)]
        bits.append(sum(bits) & 1)
        for a, b in [(1900, .3), (1200, .01), (1900, .3), (1200, .03)] + [(1100 if k else 1300, .03) for k in bits] + [(1200, .03)]:
            f.append([a]); t.append([b])
    y, ry, by = planes36(im)
    for k in range(240):
        c = (by if k & 1 else ry)[k // 2]
        f += [[1200, 1500], 1500 + np.clip(y[k], 0, 255) * 800 / 255, [2300 if k & 1 else 1500, 1900], 1500 + np.clip(c, 0, 255) * 800 / 255]
        t += [[9e-3, 3e-3], np.full(320, 88e-3 / 320), [4.5e-3, 1.5e-3], np.full(160, 44e-3 / 160)]
    return np.concatenate(f), np.concatenate(t)


def signal(im, snr=None, clock=0, vis=True, cut=0, fades=(), floor=False, lead=0.7, tail=1.0, level=130, seed=1, mode=95):
    rnd = np.random.default_rng(seed)
    f, t = (tones36 if mode == 8 else tones)(im, vis)
    edge = np.concatenate([[0], np.cumsum(t)])
    phase = np.concatenate([[0], np.cumsum(f * t)])
    fs = FS * (1 + clock * 1e-6)
    at = np.arange(int((edge[-1] - cut) * fs)) / fs + cut
    x = np.sin(2 * np.pi * np.interp(at, edge, phase))
    for a, n in fades:
        x[int(a * fs):int((a + n) * fs)] = 0
    x = np.concatenate([np.zeros(int(lead * FS)), x, np.zeros(int(tail * FS))])
    if snr is not None:
        x += rnd.standard_normal(len(x)) * np.sqrt(.5 / 10 ** (snr / 10) * (FS / 2) / 3000)
    adc = np.clip(np.round((35 if floor else 470) + level * x), 0, 1023)
    return ((adc - 512) * 16).astype('<i2')


def write_wav(path, s):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(FS)
        w.writeframes(s.tobytes())


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('out')
    p.add_argument('--image')
    p.add_argument('--snr', type=float)
    p.add_argument('--clock', type=float, default=0)
    p.add_argument('--no-vis', action='store_true')
    p.add_argument('--cut', type=float, default=0)
    p.add_argument('--fade', action='append', default=[])
    p.add_argument('--floor', action='store_true')
    p.add_argument('--robot36', action='store_true')
    a = p.parse_args()
    im = Image.open(a.image) if a.image else test_image()
    write_wav(a.out, signal(im, a.snr, a.clock, not a.no_vis, a.cut, [tuple(map(float, k.split(','))) for k in a.fade], a.floor, mode=8 if a.robot36 else 95))
