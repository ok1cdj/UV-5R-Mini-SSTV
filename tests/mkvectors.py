"""Makes vectors.txt, which the C side (proto_host.c) and the page's side (protocol_test.js) are both checked against. Written
apart from both: the CRC goes most significant bit first over reversed bytes, frames are found by splitting at FEND.
  frame NAME TYPE DATA WIRE          hex; DATA encoded gives WIRE
  stream NAME BYTES GOOD BAD         bytes as they arrive; the names of the frames that survive ("-": none), frames dropped
Run: python3 mkvectors.py > vectors.txt"""
import random

rev = lambda v, n: int(format(v, '0%db' % n)[::-1], 2)


def crc(b):
    r = 0xFFFF
    for x in b:
        r ^= rev(x, 8) << 8
        for _ in range(8):
            r = (r << 1 ^ 0x1021 if r & 0x8000 else r << 1) & 0xFFFF
    return rev(r, 16) ^ 0xFFFF


def wire(t, d):
    b = bytes([t]) + d
    b += crc(b).to_bytes(2, 'little')
    return b'\xC0' + b.replace(b'\xDB', b'\xDB\xDD').replace(b'\xC0', b'\xDB\xDC') + b'\xC0'


def survivors(s):
    good, bad = [], 0
    for seg in s.split(b'\xC0')[1:-1]:      # before the first FEND and after the last: not whole
        if not seg:
            continue
        b = seg.replace(b'\xDB\xDC', b'\xC0').replace(b'\xDB\xDD', b'\xDB')
        if len(b) > 3 and crc(b[:-2]) == int.from_bytes(b[-2:], 'little'):
            good.append(BY[b[:-2]])
        else:
            bad += 1
    return good, bad


u16 = lambda v: v.to_bytes(2, 'little')
line = lambda i, row, plane, x, p: bytes([i]) + u16(row) + bytes([plane]) + u16(x) + p
rnd = random.Random(120)
F = [
    ('start_rgb', 1, bytes([1, 1]) + u16(128) + u16(99) + b'\0'),
    ('start_pd', 1, bytes([192, 1]) + u16(320) + u16(496) + b'\1'),
    ('rgb_first', 2, line(1, 0, 0, 0, b''.join(u16((k & 31) << 11 | (2 * k & 63) << 5 | (31 - k)) for k in range(29)))),
    ('rgb_last', 2, line(1, 98, 0, 116, b''.join(u16(rnd.randrange(65536)) for _ in range(12)))),
    ('pd_y1', 2, line(192, 0, 0, 0, bytes(range(16, 74)))),
    ('pd_ry', 2, line(192, 247, 1, 58, bytes(rnd.randrange(256) for _ in range(58)))),
    ('pd_by', 2, line(192, 219, 2, 192, bytes(rnd.randrange(256) for _ in range(58)))),
    ('pd_y2', 2, line(192, 247, 3, 290, bytes(rnd.randrange(256) for _ in range(30)))),
    ('all_fend', 2, line(192, 0xC0C0, 0, 0xC0C0, b'\xC0' * 58)),
    ('all_fesc', 2, line(219, 0xDBDB, 0, 0xDBDB, b'\xDB' * 58)),
    ('escape_words', 2, line(1, 5, 0, 0, b'\xDB\xDC\xDB\xDD\xC0\xDC\xDD\xDB\xDB\xC0')),
    ('end_ok', 3, bytes([1]) + u16(99) + b'\0'),
    ('end_lost', 3, bytes([192]) + u16(300) + b'\3'),
    ('status_wait', 4, bytes([0, 256 - 120, 0])),
    ('status_image', 4, bytes([2, 256 - 64, 23])),
]
# frames whose CRC itself holds a FEND and a FESC
for want, name in ((0xC0, 'crc_fend'), (0xDB, 'crc_fesc')):
    k = next(k for k in range(65536) if want in crc(bytes([3, 7]) + u16(k) + b'\0').to_bytes(2, 'little'))
    F.append((name, 3, bytes([7]) + u16(k) + b'\0'))
BY = {bytes([t]) + d: n for n, t, d in F}
W = {n: wire(t, d) for n, t, d in F}
ALL = b''.join(W.values())
chunks = [ALL[i:i + 20] for i in range(0, len(ALL), 20)]
S = [('whole', ALL), ('one_fend_between', ALL.replace(b'\xC0\xC0', b'\xC0')), ('joined_late', ALL[31:]), ('cut_short', ALL[:-9])]
S += [('lost_%d' % k, b''.join(chunks[:k] + chunks[k + 1:])) for k in range(len(chunks))]
for k in range(12):
    at = rnd.randrange(len(ALL))
    S.append(('bit_%d' % at, ALL[:at] + bytes([ALL[at] ^ 1 << rnd.randrange(8)]) + ALL[at + 1:]))
S.append(('too_long', b'\xC0' + b'\x02' * 200 + b'\xC0' + W['end_ok']))
S.append(('too_short', b'\xC0\x03\xC0' + W['end_ok']))

print('# made by mkvectors.py, do not edit')
for n, t, d in F:
    print('frame', n, '%02x' % t, d.hex(), W[n].hex())
for n, s in S:
    g, b = survivors(s)
    print('stream', n, s.hex(), ','.join(g) or '-', b)
