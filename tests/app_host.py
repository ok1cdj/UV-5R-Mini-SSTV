"""The radio app (sstv.c and its files) on the PC with a made controller and phone: builds app_host.c, plays it a PD120 and a Robot 36 signal and compares
what the phone gets and what the display shows with the decoder alone (sstv_host.c). Needs numpy, Pillow, gcc.   python3 tests/app_host.py [--save DIR]"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
import sstvgen as G

HERE = os.path.dirname(os.path.abspath(__file__))
# the firmware's sources, for its headers and font: UV5R_FW, or a clone next to this repository
FW = next((d for d in [os.environ.get('UV5R_FW', '')] + [os.path.join(HERE, '../..', n) for n in ('Open-UV5R-Mini-SQ3A', 'Open-UV5R-Mini')] if d and os.path.isfile(os.path.join(d, 'src/app/userapp.h'))), None)
if not FW:
    sys.exit('clone https://github.com/kosonowski/Open-UV5R-Mini-SQ3A next to this repository, or set UV5R_FW to it')
DIR = tempfile.mkdtemp()
APP, DEC, REC, REC36 = (os.path.join(DIR, n) for n in ('app', 'dec', 'rec.s16', 'rec36.s16'))
SCENES = ['128', '320', '128 alone', '128 late', '320 late', '128 stall', '320 stall', '320 slow', '128 waves', '320 waves', '128 waves alone',
          '128 robot', '320 robot', '128 robot waves', '320 robot waves',
          '128 small', '128 robot small', '128 after', '128 robot after', '128 again', '128 robot again', '128 robot twice', '128 switch', '128 tuned', '128 robot tuned', '128 robot gone']
bad = 0


def check(name, ok, text=''):
    global bad
    bad += not ok
    print('%-4s %-44s %s' % ('ok' if ok else 'FAIL', name, text))


def build():
    p = lambda *n: [os.path.join(HERE, x) for x in n]
    flags = ['-g', '-O2', '-Wall', '-Wextra', '-Werror', '-fsanitize=address,undefined', '-fno-sanitize-recover=undefined']
    core = p('../sstv/sstv_core.c', '../sstv/sstv_link.c')
    a = subprocess.Popen(['gcc', '-std=gnu11', *flags, '-I' + os.path.join(FW, 'src'), '-o', APP, *p('app_host.c'), *core])
    b = subprocess.Popen(['gcc', '-std=c11', '-O2', '-o', DEC, *p('sstv_host.c'), *core])
    assert a.wait() == 0 and b.wait() == 0


def frames(data):
    """the good frames, and how many bad ones"""
    out, wrong = [], 0
    for f in data.split(b'\xC0'):
        if not f:
            continue
        f = f.replace(b'\xDB\xDC', b'\xC0').replace(b'\xDB\xDD', b'\xDB')
        crc = 0xFFFF
        for b in f[:-2]:
            crc ^= b
            for _ in range(8):
                crc = crc >> 1 ^ 0x8408 if crc & 1 else crc >> 1
        if len(f) > 2 and crc ^ 0xFFFF == int.from_bytes(f[-2:], 'little'):
            out.append(f[:-2])
        else:
            wrong += 1
    return out, wrong


def scene(name):
    out = os.path.join(DIR, name.replace(' ', '_'))
    r = subprocess.run([APP, name, REC36 + '2' if 'twice' in name else REC36 if 'robot' in name else REC, out + '.frames', out + '.lcd'], capture_output=True, text=True)
    lcd = np.fromfile(out + '.lcd', '<u2').reshape(99, 128) if r.returncode == 0 else np.zeros((99, 128), '<u2')
    return r.returncode, (r.stdout + r.stderr).strip(), frames(open(out + '.frames', 'rb').read()), lcd


def rgb(v):
    v = v.astype(int)
    return np.stack([(v >> 11) * 255 / 31, (v >> 5 & 63) * 255 / 63, (v & 31) * 255 / 31], -1)


def main():
    build()
    s = G.signal(G.test_image(), snr=20)
    s.tofile(REC)
    s36 = G.signal(G.test_image(), snr=20, mode=8)
    s36.tofile(REC36)
    np.concatenate([s36, s36]).tofile(REC36 + '2')
    for w in ('keys', 'server'):
        r = subprocess.run([APP, w], capture_output=True, text=True)
        check(w, r.returncode == 0, (r.stdout + r.stderr).strip()[:1500])
    with ThreadPoolExecutor() as ex:
        want = dict(zip(('128', '320', '128 robot', '320 robot'), ex.map(lambda f, x: frames(subprocess.run([DEC, f], input=x.tobytes(), capture_output=True, check=True).stdout)[0], '0101', (s, s, s36, s36))))
        got = dict(zip(SCENES, ex.map(scene, SCENES)))
    lines = lambda fs: [f for f in fs if f[0] == 2]
    ends = lambda fs: [f for f in fs if f[0] == 3]
    def display(fs):
        a = np.zeros((99, 128), '<u2')
        for f in lines(fs):
            x, v = f[5] | f[6] << 8, np.frombuffer(f[7:], '<u2')
            a[f[2] | f[3] << 8, x:x + len(v)] = v
        return a
    pd, robot = display(want['128']), display(want['128 robot'])
    for name in SCENES:
        code, text, (fs, wrong), lcd = got[name]
        ref, shown = want[name[:3] + (' robot' if 'robot' in name else '')], robot if 'robot' in name else pd
        kinds = [sum(f[0] == t for f in fs) for t in (1, 2, 3, 4)]
        ok = code == 0 and wrong <= (2 if 'again' in name or 'switch' in name else 0)     # frames cut where the link or the queue ended
        kept = name[:3] == '128' and 'small' not in name       # its colours have half the points
        place = lambda fs: [f[1:7] for f in lines(fs)]
        near = lambda fs: 10 * np.log10(255 ** 2 / max(1e-9, np.mean((rgb(display(fs)) - rgb(shown)) ** 2)))
        if name.endswith('alone'):
            ok &= not fs
        elif 'waves' in name and name[:3] == '128':            # samples are missing, not rows; Robot 36's header may be missed for it
            ok &= place(fs) == place(ref) and (ends(fs) == ends(ref) or 'robot' in name and len(ends(fs)) == 1)
        elif name.endswith('small') and 'robot' in name:       # sent as they come, and faster than they go: rows are missing
            ok &= kinds[1] < len(lines(ref)) and ends(fs) == ends(ref)
        elif name.endswith('again'):                           # each phone gets it from the first row
            ok &= ends(fs) == ends(ref) and place(fs)[-len(lines(ref)):] == place(ref) and near(fs) > 28
        elif name.endswith('twice'):                           # the first one is not all sent when the second begins
            one, two = [[f for f in fs if f[0] in (1, 2, 3) and f[1] == k] for k in (1, 2)]
            ok &= fs.index(one[-1]) < fs.index(two[0]) and one[-1][0] == two[-1][0] == 3 and place(two) == [bytes([2]) + p[1:] for p in place(ref)] and near(two) > 25
            ok &= len(lines(one)) >= .95 * len(lines(ref))
            text += ' the first: %d of %d, the second %d, %.1f dB, END %s' % (len(lines(one)), len(lines(ref)), len(lines(two)), near(two), [e[1:] for e in ends(fs)])
        elif name.endswith('switch'):                          # to 320 points and back: END each time, then late starts
            ok &= len(ends(fs)) == 3 and kinds[0] > 20
        elif name.endswith('gone'):                            # one picture, and right again after the 5 s
            ok &= place(fs) == place(ref) and ends(fs) == ends(ref) and 10 * np.log10(255 ** 2 / np.mean((rgb(lcd[88:95]) - rgb(shown[88:95])) ** 2)) > 20
        elif name.endswith('tuned'):                           # tuned six times, 10 ms gone each time: whole all the same
            ok &= place(fs) == place(ref) and ends(fs) == ends(ref) and near(fs) > 22
        elif kept:
            ok &= place(fs) == place(ref) and ends(fs) == ends(ref) and near(fs) > 28 and kinds[0] > (0 if 'after' in name else 5)
        elif name in ('320', '128 small'):
            ok &= lines(fs) == lines(ref) and ends(fs) == ends(ref) and kinds[0] > 20
        elif name.endswith('late'):          # START comes first, then every row from there on
            first = next(i for i, f in enumerate(fs) if f[0] == 2)
            ok &= any(f[0] == 1 and f[1:] == ref[0][1:] for f in fs[:first]) and lines(fs) == lines(ref)[-kinds[1]:] and ends(fs) == ends(ref) and kinds[1] > 300
        elif name.startswith('320 robot'):   # 270 packets a second, the link takes 170: LINEs are missing
            it = iter(f[2:7] for f in lines(ref))
            ok &= all(f[2:7] in it for f in lines(fs)) and len(ends(fs)) == 1 and kinds[1] > .5 * len(lines(ref))
        elif 'waves' in name:
            ok &= place(fs) == place(ref) and ends(fs) == ends(ref)
        else:                                # rows are missing, in order otherwise; END came
            it = iter(lines(ref))
            ok &= all(f in it for f in lines(fs)) and ends(fs) == ends(ref) and kinds[1] < len(lines(ref))
        if kept and kinds[1] and 'twice' not in name and 'switch' not in name:
            text += ', sent %.1f dB' % near(fs)
        if name.startswith('128') and 'waves' not in name and 'switch' not in name and 'twice' not in name and 'tuned' not in name and 'gone' not in name:
            ok &= np.array_equal(lcd, shown)
            pic = ''
        else:
            up = range(12 if 'robot waves' in name else 1)    # rows it began late
            db = max(10 * np.log10(255 ** 2 / np.mean((rgb(lcd[:84]) - rgb(shown[u:u + 84])) ** 2)) for u in up)
            ok &= (db > (15 if 'waves' in name else 22 if 'tuned' in name else 24 if 'twice' in name else 25) or 'switch' in name or 'gone' in name)
            pic = ', display %.1f dB from the one of 128' % db
        check(name, ok, 'START %d LINE %d of %d END %d STATUS %d, %d bad; ' % (*kinds[:2], len(lines(ref)), *kinds[2:], wrong) + text + pic)
        if '--save' in sys.argv:
            Image.fromarray(np.round(rgb(lcd)).astype(np.uint8)).resize((512, 396), 0).save(os.path.join(sys.argv[sys.argv.index('--save') + 1], 'lcd_%s.png' % name.replace(' ', '_')))
    # Robot 36 with samples lost, begun at 64 other moments of the loss, with its header and joined later: whole, and no row runs away
    def begin(i):
        f = os.path.join(DIR, 'begin%d' % i)
        x = G.signal(G.test_image(), snr=20, mode=8, seed=i, cut=.91 + 3 + i * .0713 if i & 1 else 0)
        np.concatenate([np.full(1 + i * 997, -672, '<i2'), x]).tofile(f)
        subprocess.run([APP, '128 waves', f, f + '.frames', f + '.lcd'], capture_output=True, check=True)
        os.remove(f)
        fs = frames(open(f + '.frames', 'rb').read())[0]
        a = rgb(display([x for x in fs if x[1] == ends(fs)[0][1]]))[2:22]
        return len(ends(fs)), ends(fs)[0][4], max(10 * np.log10(255 ** 2 / np.mean((a - rgb(robot)[u:u + 20]) ** 2)) for u in range(60))
    with ThreadPoolExecutor() as ex:
        r = list(ex.map(begin, range(64)))
    check('128 robot waves, 64 times', all(n == 1 and q > 13 for n, _, q in r) and sum(e == 0 for _, e, _ in r) >= 28,
          '%d from the header, %d later, %d in two parts, the worst %.1f dB' % (sum(e == 0 for _, e, _ in r), sum(e != 0 for _, e, _ in r), sum(n > 1 for n, _, _ in r), min(q for _, _, q in r)))
    print('%d failures' % bad)
    return bool(bad)


sys.exit(main())
