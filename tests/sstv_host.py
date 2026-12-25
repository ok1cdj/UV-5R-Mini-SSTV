"""The decoder (sstv_core.c, sstv_link.c) on made PD120 and Robot 36 signals: builds sstv_host.c, compares the pictures with the source, looks
for slant, false starts and wrong frames. Needs numpy, Pillow and gcc.
  python3 tests/sstv_host.py [--save DIR]     --save: the decoded pictures as PNG
  python3 tests/sstv_host.py --vectors        writes tests/pd120_rgb.frames and tests/pd120_pack.frames for the page's tests
                                              (pd120_yuv.frames is format 1, as app 1.1 sent it)"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
import sstvgen as G

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(tempfile.mkdtemp(), 'sstv_host')
IM = G.test_image()
Y, RY, BY = G.planes(IM)
bad = 0


def build():
    src = [os.path.join(HERE, p) for p in ('sstv_host.c', '../sstv/sstv_core.c', '../sstv/sstv_link.c')]
    subprocess.run(['gcc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-fsanitize=address,undefined',
                    '-fno-sanitize-recover=all', '-o', EXE] + src, check=True)


def decode(fmt, s):
    r = subprocess.run([EXE, str(fmt)], input=s.tobytes(), capture_output=True)
    assert r.returncode == 0, r.stderr.decode()
    out = []
    for f in r.stdout.split(b'\xC0'):
        if f:
            f = f.replace(b'\xDB\xDC', b'\xC0').replace(b'\xDB\xDD', b'\xDB')
            crc = 0xFFFF
            for b in f[:-2]:
                crc ^= b
                for _ in range(8):
                    crc = crc >> 1 ^ 0x8408 if crc & 1 else crc >> 1
            assert crc ^ 0xFFFF == int.from_bytes(f[-2:], 'little'), 'a frame with a bad CRC'
            out.append(f[:-2])
    return out, r.stdout


def unpack(b):
    """the points of a LINE of format 2, as sstv_proto.h describes it"""
    v, out = b[0], []
    for c in (n for x in b[1:] for n in (x & 15, x >> 4)):
        step = (0, 4, 10, 19, 32, 50, 78, 120)[c & 7]
        v = min(255, max(0, v - step if c & 8 else v + step))
        out.append(v)
    return out


def pictures(frames):
    """(START's fields, points by plane and row (-1: not sent), END's rows and flags) of each picture"""
    out = []
    for f in frames:
        if f[0] == 1:
            if out and out[-1][0][0] == f[1]:
                continue                                   # START repeated
            h = (f[1], f[2], f[3] | f[4] << 8, f[5] | f[6] << 8, f[7])
            out.append([h, np.full((4, h[3] // 2, 320), -1.) if h[4] else np.full((h[3], 256), -1.), None])
        elif f[0] == 2:
            h, a, _ = out[-1]
            assert f[1] == h[0]
            r, p, x, d = f[2] | f[3] << 8, f[4], f[5] | f[6] << 8, np.frombuffer(f[7:], np.uint8)
            if h[4]:
                assert h[4] == 2
                d = unpack(f[7:])
                if p in (1, 2):                            # a colour has half the points
                    x, d = 2 * x, np.repeat(d, 2)
                assert x + len(d) <= 320
                a[p, r, x:x + len(d)] = d
            else:
                a[r, 2 * x:2 * x + len(d)] = d
        elif f[0] == 3:
            assert f[1] == out[-1][0][0]
            out[-1][2] = (f[2] | f[3] << 8, f[4])
    return out


def psnr(a, b):
    return 10 * np.log10(255 ** 2 / np.mean((np.asarray(a, float) - b) ** 2))


def rgb(a):
    v = a[:, 0::2].astype(int) | a[:, 1::2].astype(int) << 8
    return np.stack([(v >> 11) * 255 / 31, (v >> 5 & 63) * 255 / 63, (v & 31) * 255 / 31], -1)


def small():
    """what format 0 should show: the mean over 5 x 5 points"""
    y, r, b = [p[:495].reshape(99, 5, 128, 5).mean((1, 3)) for p in (Y, RY.repeat(2, 0), BY.repeat(2, 0))]
    c = [y + 1.402 * (r - 128), y - .344 * (b - 128) - .714 * (r - 128), y + 1.772 * (b - 128)]
    return np.clip(np.stack(c, -1), 0, 255)


def shifts(a, ref):
    """each row's sideways error in points of 640"""
    c = np.cumsum(np.concatenate([np.zeros((len(ref), 1)), ref], 1), 1)
    ks = np.arange(-8, 8.01, .25)
    out = []
    for r in range(len(a)):
        err = []
        for k in ks:
            e = np.clip(np.arange(321) * 2 + k * 2 / 2, 0, 640)
            v = np.diff(np.interp(e, np.arange(641), c[r])) / 2
            err.append(np.mean((a[r, 8:-8] - v[8:-8]) ** 2))
        out.append(ks[int(np.argmin(err))])
    return np.array(out)


def check(name, ok, text):
    global bad
    bad += not ok
    print('%-4s %-34s %s' % ('ok' if ok else 'FAIL', name, text))


CASES = [   # name, signal, what the RGB picture has to reach, the largest slant (points of 128 over the picture)
    ('clean', {}, 27),
    ('noise, 20 dB', dict(snr=20), 26),
    ('noise, 10 dB', dict(snr=10), 20),
    ('noise, 5 dB', dict(snr=5), 15),
    ('clock +0.5 %', dict(snr=20, clock=5000), 25),
    ('clock -0.5 %', dict(snr=20, clock=-5000), 25),
    ('wire at 0 V, 20 dB', dict(snr=20, floor=True), 24),
]


def small36():
    """the same of Robot 36: two and a half points each way"""
    y, r, b = G.planes36(IM)
    r, b = [c.repeat(2, 0).repeat(2, 1) for c in (r, b)]
    y, r, b = [p.repeat(2, 0).repeat(2, 1).reshape(96, 5, 128, 5).mean((1, 3)) for p in (y, r, b)]
    c = [y + 1.402 * (r - 128), y - .344 * (b - 128) - .714 * (r - 128), y + 1.772 * (b - 128)]
    return np.clip(np.stack(c, -1), 0, 255)


CASES36 = [
    ('clean', {}, 24),
    ('noise, 20 dB', dict(snr=20), 23),
    ('noise, 10 dB', dict(snr=10), 17),
    ('noise, 5 dB', dict(snr=5), 12),
    ('clock +0.5 %', dict(snr=20, clock=5000), 22),
    ('clock -0.5 %', dict(snr=20, clock=-5000), 22),
    ('wire at 0 V, 20 dB', dict(snr=20, floor=True), 22),
]


def robot36(save):
    want = small36()
    y, ry, by = G.planes36(IM)
    sig = lambda **kw: G.signal(IM, mode=8, **kw)
    for name, kw, least in CASES36:
        s = sig(**kw)
        ps, pp = pictures(decode(0, s)[0]), pictures(decode(1, s)[0])
        whole = [(p[0], p[2]) for p in ps + pp] == [((1, 3, 128, 96, 0), (96, 0)), ((1, 3, 320, 240, 2), (120, 0))]
        if not whole:
            check('Robot 36, ' + name, False, 'pictures: %s' % [(p[0], p[2]) for p in ps + pp])
            continue
        got = rgb(ps[0][1])
        if save:
            Image.fromarray(np.round(got).astype(np.uint8)).save(os.path.join(save, 'r36_' + name.replace(' ', '_').replace('%', 'pc').replace(',', '') + '.png'))
        a = psnr(got[1:], want[1:])
        p = pp[0][1]
        d = shifts(p[0], y[0::2].repeat(2, 1))
        c = [psnr(p[k][1:, ::2], w[1:]) for k, w in ((1, ry), (2, by))]
        check('Robot 36, ' + name, a >= least and p.min() >= 0 and np.percentile(abs(d), 95) < 5 and min(c) > least - 4,
              'RGB %.1f dB (at least %d), R-Y %.1f, B-Y %.1f, rows off by %.2f at most in 95 %% (points of 128)' % (a, least, *c, np.percentile(abs(d), 95) / 5))
    for name, kw in (('no VIS', dict(vis=False, snr=20)), ('no VIS, 10 dB', dict(vis=False, snr=10)), ('late, on a first row', dict(cut=.91 + 10.05, snr=20)), ('late, on a second row', dict(cut=.91 + 10.2, snr=20, clock=5000))):
        ps = pictures(decode(1, sig(**kw))[0])
        if len(ps) != 1:
            check('Robot 36, ' + name, False, str([p[2] for p in ps]))
            continue
        n = ps[0][2][0]
        ref = [y[0::2].reshape(120, 160, 2).mean(-1), ry, by, y[1::2].reshape(120, 160, 2).mean(-1)]
        got = ps[0][1].reshape(4, 120, 160, 2).mean(-1)
        fit = lambda o: [psnr(got[k][1:118 - o], ref[k][o + 1:118]) for k in range(4)]
        o = max(range(60), key=lambda o: sum(fit(o)))        # the pair it starts with; after the last one it goes on for 12 s
        a, heard = fit(o), 2 * o * .15 - (kw.get('cut', .91) - .91)
        check('Robot 36, ' + name, ps[0][2][1] & 2 and min(a) > 15 and heard < 2, 'from pair %d on, %.1f s after it was heard, END %s, Y1 %.1f R-Y %.1f B-Y %.1f Y2 %.1f dB' % (o, heard, ps[0][2], *a))
    a, b = sig(snr=20), G.signal(IM, snr=20)
    ps = pictures(decode(0, np.concatenate([a, b, a]))[0])
    check('Robot 36, PD120, Robot 36', [(p[0][1], p[2]) for p in ps] == [(3, (96, 0)), (1, (99, 0)), (3, (96, 0))], str([p[2] for p in ps]))
    ps = pictures(decode(1, sig(snr=20, clock=3000, fades=[(10, 1), (20, 2.5)]))[0])
    keep = np.r_[2:28, 36:62, 74:119]
    got, ref = ps[0][1][0][keep], y[0::2][keep]
    f = lambda n: pictures(decode(1, sig(snr=20, clock=3000, fades=[(20, n)]))[0])
    for n in (5, 11):                                      # tuned away, or a deep fade: it goes on in its place
        qs = f(n)
        back = np.r_[2:60, int((20 + n) / .3) + 4:119]
        a, d = qs[0][1][0], shifts(qs[0][1][0][back[58:]], y[0::2][back[58:]].repeat(2, 1))
        check('Robot 36, %d s lost' % n, len(qs) == 1 and qs[0][2] == (120, 0) and psnr(a[back], y[0::2][back]) > 17 and abs(np.median(d)) < 5,
              'Y %.1f dB outside it, then off by %.2f points of 128' % (psnr(a[back], y[0::2][back]), np.median(d) / 5))
    qs = f(14)
    check('Robot 36, 14 s lost end the picture', qs[0][2][1] == 1 and len(qs) == 2 and qs[1][2][1] & 2, str([p[2] for p in qs]))
    ps2 = pictures(decode(0, np.concatenate([sig(snr=20, tail=0)[:24000 * 20], sig(snr=20, lead=5)]))[0])
    check('Robot 36, a header while it is lost', [p[2] for p in ps2][1:] == [(96, 0)] and ps2[0][2][1] == 1, str([p[2] for p in ps2]))
    check('Robot 36, fades of 1 and 2.5 s', len(ps) == 1 and ps[0][2] == (120, 0) and psnr(got, ref) > 17, 'Y %.1f dB outside them' % psnr(got, ref))


def lossy(s, rate, seed):
    """samples lost as with Bluetooth, in the wire's blocks of 32; every 10 ms sstv.c makes up the missing ones with the last it has"""
    rnd = np.random.default_rng(seed)
    out = []
    for k in range(int(rnd.integers(1, 240)), len(s) - 240, 240):
        got = s[k:k + 240]
        got = got[(rnd.random(8) >= rate).repeat(32)[:240]]
        out += [got, np.full(240 - len(got), got[-1] if len(got) else 0, '<i2')]
    return np.concatenate(out)


def headers():
    """the header with samples lost: found, and other modes' headers are not taken for it"""
    def share(code, rate, n):
        s = G.signal(IM, snr=20, mode=8, vis=code)[:int(24000 * 2.6)]
        with ThreadPoolExecutor() as ex:
            ps = list(ex.map(lambda i: pictures(decode(0, lossy(s, rate, i))[0]), range(n)))
        return sum(bool(p) and p[0][0][1] in (1, 3) and not p[0][2][1] & 2 for p in ps)
    for rate, least in ((.015, 196), (.05, 180)):
        n = share(8, rate, 200)
        check('the header, %.1f %% lost' % (rate * 100), n >= least, '%d of 200 found (at least %d)' % (n, least))
    n = [share(c, .015, 60) for c in (12, 4, 44, 40, 56)]
    check("other modes' headers", sum(n) <= 1, '%d of 300 taken for Robot 36 or PD120' % sum(n))


def main():
    save = sys.argv[sys.argv.index('--save') + 1] if '--save' in sys.argv else None
    build()
    want = small()
    if '--vectors' in sys.argv:
        s = G.signal(IM, snr=20)
        open(os.path.join(HERE, 'pd120_rgb.frames'), 'wb').write(decode(0, s)[1])
        open(os.path.join(HERE, 'pd120_pack.frames'), 'wb').write(decode(1, s[:24000 * 22])[1])
        return 0
    for name, kw, least in CASES:
        s = G.signal(IM, **kw)
        ps = pictures(decode(0, s)[0])
        if len(ps) != 1 or ps[0][2] != (99, 0):
            check(name, False, 'pictures: %s' % [(p[0], p[2]) for p in ps])
            continue
        got = rgb(ps[0][1])
        a = psnr(got[1:], want[1:])
        if save:
            Image.fromarray(np.round(got).astype(np.uint8)).save(os.path.join(save, name.replace(' ', '_').replace('%', 'pc').replace(',', '') + '.png'))
        pp = pictures(decode(1, s)[0])
        ok = len(pp) == 1 and pp[0][0] == (1, 1, 320, 496, 2) and pp[0][2] == (248, 0) and pp[0][1].min() >= 0
        d = shifts(pp[0][1][0][2:], Y[4::2])
        slant = np.polyfit(np.arange(len(d)), d, 1)[0] * len(d) / 5
        check(name, ok and a >= least and abs(slant) < 1 and np.percentile(abs(d), 95) < 5,
              'RGB %.1f dB (at least %d), slant %+.2f, rows off by %.2f at most in 95 %% (points of 128)' % (a, least, slant, np.percentile(abs(d), 95) / 5))

    robot36(save)
    headers()

    # joined late: the picture starts at the second pulse heard
    for name, kw, first in (('no VIS', dict(vis=False, snr=20), 1), ('from the middle, clock +0.5 %', dict(cut=30, snr=20, clock=5000), 58)):
        ps = pictures(decode(1, G.signal(IM, **kw))[0])
        n = 248 - first
        best = max(range(first - 2, first + 4), key=lambda o: psnr(ps[0][1][0, 2:100], Y[0::2].reshape(248, 320, 2).mean(-1)[o + 2:o + 100]))
        a = psnr(ps[0][1][0, 2:n - 4], Y[0::2].reshape(248, 320, 2).mean(-1)[best + 2:best + n - 4])
        check(name, len(ps) == 1 and ps[0][2][1] & 2 and a > 20, 'Y %.1f dB from pair %d on, END %s' % (a, best, ps[0][2]))

    s = G.signal(IM, snr=20, clock=3000, fades=[(20, 1.5), (60, 3)])
    ps = pictures(decode(1, s)[0])
    a = ps[0][1][0]
    ref = Y[0::2].reshape(248, 320, 2).mean(-1)
    keep = np.r_[4:36, 44:115, 126:248]
    check('fades of 1.5 and 3 s', len(ps) == 1 and ps[0][2] == (248, 0) and psnr(a[keep], ref[keep]) > 20, 'Y %.1f dB outside them' % psnr(a[keep], ref[keep]))
    ps = pictures(decode(0, G.signal(IM, snr=20, fades=[(40, 8)]))[0])
    check('a fade of 8 s ends the picture', len(ps) == 2 and ps[0][2][1] == 1 and ps[1][2][1] & 2, str([p[2] for p in ps]))
    a = G.signal(IM, snr=20)
    ps = pictures(decode(0, np.concatenate([a, a]))[0])
    check('two pictures in a row', [p[2] for p in ps] == [(99, 0)] * 2 and [p[0][0] for p in ps] == [1, 2], str([p[2] for p in ps]))
    ps = pictures(decode(0, np.concatenate([a[:24000 * 40], a]))[0])
    check('a new header during a picture', len(ps) == 2 and ps[0][2][1] == 1 and ps[1][2] == (99, 0), str([p[2] for p in ps]))
    rnd = np.random.default_rng(3)
    quiet = (np.clip(np.round(470 + 70 * rnd.standard_normal(24000 * 600)), 0, 1023) - 512) * 16
    check('10 min of noise start nothing', not decode(0, quiet.astype('<i2'))[0], '')
    for lsb in (.3, .6):                                   # a carrier without sound: the converter's last bit now and then
        still = ((np.round(470.3 + lsb * rnd.standard_normal(24000 * 300)) - 512) * 16).astype('<i2')
        check('5 min of silence, %.1f steps' % lsb, not decode(0, still)[0], 'start nothing')
    t = np.arange(24000 * 60) / 24000
    voice = (np.sin(2 * np.pi * np.cumsum(1000 + 900 * np.sin(2 * np.pi * 2.3 * t) * np.sin(2 * np.pi * .37 * t)) / 24000) * 2000).astype('<i2')
    check('a wandering tone starts nothing', not decode(0, voice)[0], '')
    for f in (1200, 1900):
        check('a steady %d Hz starts nothing' % f, not decode(0, (2000 * np.sin(2 * np.pi * f * t)).astype('<i2'))[0], '')
    print('%d failures' % bad)
    return bool(bad)


sys.exit(main())
