"""Loopback allowlist, browser policy and test-tool integrity regressions."""
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from build_web import ROOT, STATIC, WEB, assets, read_asset
from check_freshness import browser_driver
from serve_local import CSP, HEADERS, LocalServer


class OriginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test = {url: (kind, read_asset(WEB / name, 65536)) for url, (name, kind) in STATIC.items()}
        test['/worker.mjs'] = ('text/javascript', b'// test only')
        cls.server = LocalServer(test)
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={'poll_interval': .02})
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=3)
        cls.server.server_close()

    def request(self, target='/', *, method='GET', host=None, extra='', accepted=False):
        host = self.server.host if host is None else host
        wire = f'{method} {target} HTTP/1.1\r\nHost: {host}\r\n{extra}\r\n'
        with socket.create_connection(self.server.server_address, timeout=3) as sock:
            sock.sendall(wire.encode('ascii'))
            raw = sock.makefile('rb')
            with raw:
                response = raw.read(100000)
        headers, body = response.split(b'\r\n\r\n', 1)
        first, *rows = headers.decode('ascii').split('\r\n')
        self.assertIn(first.split()[1], ['200'] if accepted else ['400', '404', '501'])
        fields = dict(row.split(': ', 1) for row in rows)
        self.assertEqual(len(fields), len(rows))
        for name, value in HEADERS.items():
            self.assertEqual(fields[name], value)
        expected = CSP if accepted and target != '/worker.mjs' else CSP.replace("worker-src 'self'", "worker-src 'none'")
        self.assertEqual(fields['Content-Security-Policy'], expected)
        self.assertNotIn('Set-Cookie', fields)
        self.assertNotIn('Access-Control-Allow-Origin', fields)
        self.assertNotIn('Location', fields)
        self.assertEqual(fields['Connection'], 'close')
        if accepted:
            kind, data = self.server.assets[target]
            self.assertEqual(fields['Content-Type'], kind + '; charset=utf-8')
            self.assertEqual(int(fields['Content-Length']), len(data))
            self.assertEqual(body, data if method == 'GET' else b'')
        else:
            self.assertEqual(body, b'Request refused.\n')
            self.assertNotIn(b'private-marker', response)

    def test_policies_match_profile_and_all_assets(self):
        spec = (ROOT / 'docs/BROWSER_SECURITY_PROFILES.md').read_text()
        self.assertIn('\n' + CSP + '\n', spec)
        for key, value in HEADERS.items():
            if key != 'Cache-Control':
                self.assertIn(f'| {key} | `{value}` |', spec)
        for target in self.server.assets:
            self.request(target, accepted=True)
            self.request(target, method='HEAD', accepted=True, extra='Sec-Fetch-Site: same-origin\r\n')
        self.request(accepted=True, extra='Sec-Fetch-Site: none\r\n')

    def test_reject_undeclared_paths_uploads_and_origins(self):
        for target in ['//app.mjs', '/?private-marker', '/%2e%2e/README.md', '/../',
                       '/.git/config', '/index.html', '/worker.mjs?x', 'http://example.org/']:
            self.request(target)
        for method in ['POST', 'PUT', 'TRACE', 'OPTIONS', 'DELETE']:
            self.request('/private-marker', method=method)
        for host in ['', 'localhost', 'example.org', '127.0.0.1', self.server.host + '.evil']:
            self.request(host=host)
        for line in ['Transfer-Encoding: chunked', 'Content-Length: 1', 'Host: ' + self.server.host,
                     'Sec-Fetch-Site: cross-site', 'Sec-Fetch-Site: same-site', 'Expect: 100-continue']:
            self.request(extra=line + '\r\n')

    def test_wasm_slot_mapping_must_match_the_compiled_catalogue(self):
        with patch('build_web.generated', return_value={'web/operations.mjs': 'stale'}), \
                patch('build_web.build_worker') as build:
            with self.assertRaisesRegex(ValueError, 'Regenerate operation catalogue'):
                assets()
            build.assert_not_called()

    def test_asset_size_and_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'file'
            link = path.with_name('link')
            link.symlink_to(path)
            for raw in [b'', b'123']:
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    read_asset(path, 2)
            path.write_bytes(b'12')
            self.assertEqual(read_asset(path, 2), b'12')
            with self.assertRaises(ValueError):
                read_asset(link, 2)

    def test_driver_lock_tracks_exact_archive(self):
        lock = json.loads((ROOT / 'tests/browser-driver/package-lock.json').read_text())
        driver = lock['packages']['node_modules/playwright-core']
        release = {'version': driver['version'], 'dist': {'tarball': driver['resolved'],
                                                         'integrity': driver['integrity']}}
        with patch('check_freshness.fetch', return_value=json.dumps(release)):
            self.assertTrue(browser_driver(ROOT))
        for fault in [{'deprecated': 'yes'}, {'version': '2.0.0-rc1'}, {'dependencies': {'new': '1'}},
                      {'dist': {**release['dist'], 'integrity': 'sha512-' + '0'*86+'=='}},
                      {'dist': {**release['dist'], 'tarball': 'https://other.invalid'}}]:
            with patch('check_freshness.fetch', return_value=json.dumps({**release, **fault})):
                self.assertFalse(browser_driver(ROOT))
