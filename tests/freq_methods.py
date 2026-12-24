"""Two ways to the frequency of a point, with the timing known: mixing with 1900 Hz (what sstv_core.c does) and zero crossings
(interpolated, after a 1000-2800 Hz band-pass, the frequency held between crossings). PSNR of Y at 128 and 320 points."""
import os
from multiprocessing import Pool
import numpy as np
from scipy import signal as S
import sstvgen as G

IM = G.test_image()
Y = G.planes(IM)[0]
FS = G.FS


def rows(freq_int, delay):        # freq_int: running sum of the frequency (weighted by w) at sample times
    f, w = freq_int
    t0 = np.arange(248) * G.PERIOD + G.SYNC + G.PORCH
    out = {}
    for n in (128, 320):
        e = ((t0[:, None] + np.arange(n + 1) * G.SCAN / n) * FS + delay + LEAD)
        at = np.arange(len(f))
        out[n] = (np.diff(np.interp(e, at, f), axis=1), np.diff(np.interp(e, at, w), axis=1) if w is not None else None)
    return out


LEAD = 2400
def one(case):
    floor, snr = case
    x = G.signal(IM, snr=snr, vis=False, lead=LEAD / FS, floor=floor).astype(float)
    x -= x.mean()
    z = x * np.exp(-2j * np.pi * 1900 / FS * np.arange(len(x)))
    z = np.convolve(np.convolve(z, np.ones(12)), np.ones(12))[:len(x)]
    p = np.concatenate([np.zeros(4), z[4:] * np.conj(z[:-4])])       # 4 samples apart, as the 6000 a second of the decoder
    a = rows((np.cumsum(p.real), np.cumsum(p.imag)), 11 + 2 + .5)
    b, c = S.butter(4, [1000, 2800], 'bandpass', fs=FS)
    g, d = 0, 0
    y = S.lfilter(b, c, x)
    gd = S.group_delay((b, c), [1900], fs=FS)[1][0]
    k = np.flatnonzero((y[:-1] < 0) != (y[1:] < 0))
    at = k + y[k] / (y[k] - y[k + 1])
    hz = FS / 2 / np.diff(at)
    inst = hz[np.clip(np.searchsorted(at, np.arange(len(x))) - 1, 0, len(hz) - 1)]
    zc = rows((np.cumsum(np.clip(inst, 1000, 2800)), None), gd)
    res = []
    for n in (128, 320):
        ref = Y[0::2].reshape(248, n, -1).mean(-1)
        m = 1900 + np.angle(a[n][0] + 1j * a[n][1]) * FS / 4 / 2 / np.pi
        q = zc[n][0] / (G.SCAN / n * FS)
        for v in (m, q):
            v = np.clip((v - 1500) * 255 / 800, 0, 255)
            res.append(10 * np.log10(255 ** 2 / np.mean((v - ref) ** 2)))
    return ('%-8s SNR %-5s 128 points: mixing %.1f, crossings %.1f dB; 320: %.1f, %.1f dB' % ('wire 0 V' if floor else 'wire ok', snr, *res))


if __name__ == '__main__':
    with Pool(min(4, os.cpu_count())) as pool:
        for r in pool.imap(one, [(f, s) for f in (False, True) for s in (None, 20, 10, 5, 0)]):
            print(r)
