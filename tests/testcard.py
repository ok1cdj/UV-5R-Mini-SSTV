"""The test card with the callsign, and the page's icon, which is the same idea without letters. Needs Pillow, numpy, DejaVu Sans Bold.
  python3 tests/testcard.py     writes testcard/*.png and *.wav, docs/icon-*.png"""
import os
import wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import sstvgen as G

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
FONT = '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf'
BARS = [(235, 235, 235), (235, 220, 20), (20, 205, 215), (30, 190, 50), (205, 40, 190), (215, 35, 35), (35, 60, 205)]
S = 4                                                  # drawn larger, then made smaller


def text(d, at, s, size, fill):
    d.text(at, s, font=ImageFont.truetype(FONT, int(size)), fill=fill, anchor='mm')


def card(w, h):
    """w x h points; the drawing is 320 wide"""
    u = w * S / 320
    W, H = w * S, h * S
    im = Image.new('RGB', (W, H), (105, 112, 120))
    d = ImageDraw.Draw(im)
    p = lambda *v: [round(x * u) for x in v]
    hh = H / u
    cx, cy = 160, hh / 2
    for k in range(-8, 9):                             # the grid, squares of 20
        d.rectangle(p(cx + k * 20 - .8, 0, cx + k * 20 + .8, hh), fill=(225, 230, 235))
        d.rectangle(p(0, cy + k * 20 - .8, 320, cy + k * 20 + .8), fill=(225, 230, 235))
    n = 16                                             # the edge, black and white: what is cut off shows
    for k in range(n):
        c = (245, 245, 245) if k & 1 else (10, 10, 10)
        e = (10, 10, 10) if k & 1 else (245, 245, 245)
        d.rectangle(p(k * 320 / n, 0, (k + 1) * 320 / n, 8), fill=c)
        d.rectangle(p(k * 320 / n, hh - 8, (k + 1) * 320 / n, hh), fill=e)
    for k in range(12):
        c = (245, 245, 245) if k & 1 else (10, 10, 10)
        e = (10, 10, 10) if k & 1 else (245, 245, 245)
        d.rectangle(p(0, 8 + k * (hh - 16) / 12, 8, 8 + (k + 1) * (hh - 16) / 12), fill=c)
        d.rectangle(p(312, 8 + k * (hh - 16) / 12, 320, 8 + (k + 1) * (hh - 16) / 12), fill=e)
    for x, y in ((36, 36), (284, 36), (36, hh - 36), (284, hh - 36)):     # small circles in the corners
        d.ellipse(p(x - 20, y - 20, x + 20, y + 20), fill=(20, 24, 30), outline=(245, 245, 245), width=round(2.5 * u))
        d.rectangle(p(x - 20, y - .8, x + 20, y + .8), fill=(245, 245, 245))
        d.rectangle(p(x - .8, y - 20, x + .8, y + 20), fill=(245, 245, 245))
    # the large circle, in bands
    r = 104
    face = Image.new('RGB', (W, H), (12, 14, 18))
    f = ImageDraw.Draw(face)
    top = cy - r
    f.rectangle(p(0, top, 320, top + 34), fill=(240, 240, 240))
    text(f, p(cx, top + 20), 'UV-5R MINI', 15 * u, (12, 14, 18))
    for k, c in enumerate(BARS):
        f.rectangle(p(cx - r + k * 2 * r / 7, top + 34, cx - r + (k + 1) * 2 * r / 7, top + 74), fill=c)
    text(f, p(cx, cy), 'OK1CDJ', 45 * u, (255, 255, 255))
    for k in range(8):
        f.rectangle(p(cx - r + k * r / 4, cy + 30, cx - r + (k + 1) * r / 4, cy + 52), fill=(round(k * 255 / 7),) * 3)
    x, wide = cx - 80, 10                              # upright lines, finer and finer
    f.rectangle(p(0, cy + 52, 320, cy + 72), fill=(245, 245, 245))
    while x < cx + 80:
        f.rectangle(p(x, cy + 52, x + wide / 2, cy + 72), fill=(10, 10, 10))
        x += wide
        wide = max(3, wide * .93)
    f.rectangle(p(0, cy + 72, 320, hh), fill=(200, 30, 35))
    text(f, p(cx, cy + 85), 'SSTV', 17 * u, (255, 255, 255))
    mask = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mask).ellipse(p(cx - r, cy - r, cx + r, cy + r), fill=255)
    im.paste(face, (0, 0), mask)
    d.ellipse(p(cx - r - 1.5, cy - r - 1.5, cx + r + 1.5, cy + r + 1.5), outline=(255, 255, 255), width=round(3 * u))
    return im.resize((w, h), Image.LANCZOS)


def icon(n):
    """a television's test card; what matters is within the middle 80 %, which a round icon keeps"""
    u = n * S / 100
    p = lambda *v: [round(x * u) for x in v]
    im = Image.new('RGB', (n * S, n * S), (14, 31, 51))
    d = ImageDraw.Draw(im)
    for k in range(-5, 6):
        d.rectangle(p(50 + k * 12.5 - .5, 0, 50 + k * 12.5 + .5, 100), fill=(84, 112, 138))
        d.rectangle(p(0, 50 + k * 12.5 - .5, 100, 50 + k * 12.5 + .5), fill=(84, 112, 138))
    face = Image.new('RGB', im.size, (12, 14, 18))
    f = ImageDraw.Draw(face)
    f.rectangle(p(0, 0, 100, 31), fill=(240, 240, 240))
    for k, c in enumerate(BARS):
        f.rectangle(p(14 + k * 72 / 7, 31, 14 + (k + 1) * 72 / 7, 57), fill=c)
    for k in range(6):
        f.rectangle(p(14 + k * 12, 57, 26 + k * 12, 69), fill=(round(k * 51),) * 3)
    f.rectangle(p(0, 69, 100, 100), fill=(200, 30, 35))
    f.rectangle(p(48.8, 0, 51.2, 31), fill=(12, 14, 18))
    mask = Image.new('L', im.size, 0)
    ImageDraw.Draw(mask).ellipse(p(14, 14, 86, 86), fill=255)
    im.paste(face, (0, 0), mask)
    d.ellipse(p(13, 13, 87, 87), outline=(255, 255, 255), width=round(2.6 * u))
    return im.resize((n, n), Image.LANCZOS)


def wav(path, im, mode):
    """12 kHz, one channel, with a second of silence before it"""
    f, t = (G.tones36 if mode == 8 else G.tones)(im)
    e, ph = np.concatenate([[0], np.cumsum(t)]), np.concatenate([[0], np.cumsum(f * t)])
    x = .5 * np.sin(2 * np.pi * np.interp(np.arange(int(e[-1] * 12000)) / 12000, e, ph))
    x = np.concatenate([np.zeros(12000), x, np.zeros(6000)])
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(12000)
        w.writeframes((x * 32767).astype('<i2').tobytes())
    return len(x) / 12000


if __name__ == '__main__':
    out = os.path.join(ROOT, 'testcard')
    os.makedirs(out, exist_ok=True)
    for name, w, h, mode in (('robot36', 320, 240, 8), ('pd120', 640, 496, 95)):
        im = card(w, h)
        im.save(os.path.join(out, name + '.png'), optimize=True)
        print(name, im.size, '%.1f s' % wav(os.path.join(out, name + '.wav'), im, mode))
    for n in (32, 192, 512):
        icon(n).save(os.path.join(ROOT, 'docs', 'icon-%d.png' % n), optimize=True)
