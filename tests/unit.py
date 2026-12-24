"""Runs unit.html, the tests of the page's modules, in Chrome without a window (CHANNEL=chromium: playwright's own).
Needs playwright.   python3 tests/unit.py"""
import functools
import http.server
import os
import sys
import threading
from playwright.sync_api import sync_playwright


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=root))
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel=os.environ.get('CHANNEL', 'chrome'))
    page = b.new_page()
    page.goto('http://localhost:%d/tests/unit.html' % srv.server_port)
    page.wait_for_function('window.results')
    results = page.evaluate('window.results')
    b.close()
for r in results:
    print('ok  ' if not r['error'] else 'FAIL', r['name'], r['error'] or '')
n = sum(bool(r['error']) for r in results)
print('%d tests, %d failures' % (len(results), n))
sys.exit(bool(n))
