"""An app's files as one text for the App builder ("Open files").
  python3 mkapp.py [OUT]          the app: build/sstv.app.txt
  python3 mkapp.py --cpu [OUT]    the test of its cost (tests/sstvcpu_app.inc): build/sstvcpu.app.txt"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:] if a != '--cpu']
cpu = '--cpu' in sys.argv
name = 'sstvcpu' if cpu else 'sstv'
out = args[0] if args else os.path.join(HERE, 'build', name + '.app.txt')
core = ['sstv_core.c', 'sstv_core.h', 'sstv_link.c', 'sstv_link.h', 'sstv_proto.h']
files = [('sstvcpu.c', 'tests/sstvcpu_app.inc') if cpu else ('sstv.c', 'sstv/sstv.c')] + [(n, 'sstv/' + n) for n in ('sstv_ble.c', 'sstv_ble.h')]
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
with open(out, 'w', encoding='utf-8', newline='\n') as f:
    for n, src in files + [(n, 'sstv/' + n) for n in core]:
        f.write('//@file %s\n%s' % (n, open(os.path.join(HERE, src), encoding='utf-8').read()))
print(os.path.normpath(out))
