"""After a change to the page: puts the hash of its files into docs/sw.js, so that phones take the new copy.
  python3 tests/setversion.py [--check]     --check: changes nothing, fails when the version or the list of files is not right"""
import hashlib
import os
import re
import sys

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../docs')
SW = os.path.join(WEB, 'sw.js')
files = sorted(f for f in os.listdir(WEB) if f not in ('sw.js', 'CNAME'))
h = hashlib.sha256()
for f in files:
    h.update(f.encode() + open(os.path.join(WEB, f), 'rb').read())
version = h.hexdigest()[:12]
sw = open(SW, encoding='utf-8').read()
listed = sorted(set(re.findall(r"'([^']+)'", re.search(r'FILES = \[([^\]]*)\]', sw)[1])) - {'./'})
if listed != files:
    sys.exit('FILES in docs/sw.js is not what docs/ has: %s' % sorted(set(listed) ^ set(files)))
if '--check' in sys.argv:
    if re.search(r"VERSION = '([^']*)'", sw)[1] != version:
        sys.exit('docs/ changed: run python3 tests/setversion.py')
else:
    open(SW, 'w', encoding='utf-8', newline='\n').write(re.sub(r"VERSION = '[^']*'", "VERSION = '%s'" % version, sw))
print(version)
