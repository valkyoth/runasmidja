#!/usr/bin/env python3
"""Run the development workbench on a fresh isolated IPv4 loopback origin."""
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from build_web import assets

CSP = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; "
       "style-src 'self'; img-src 'self' blob:; connect-src 'none'; object-src 'none'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; "
       "require-trusted-types-for 'script'; trusted-types runasmidja-static")
HEADERS = {
    'Cross-Origin-Opener-Policy': 'same-origin',
    'Cross-Origin-Embedder-Policy': 'require-corp',
    'Cross-Origin-Resource-Policy': 'same-origin',
    'X-Frame-Options': 'DENY',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
    'Permissions-Policy': ('camera=(), microphone=(), geolocation=(), display-capture=(), '
                           'usb=(), serial=(), hid=(), bluetooth=(), payment=(), '
                           'clipboard-read=(), clipboard-write=(self), web-share=()'),
    'Cache-Control': 'no-store',
}


class Page(BaseHTTPRequestHandler):
    """Fixed in-memory files only. No path, request or exception logging."""
    default_request_version = 'HTTP/1.0'

    def log_message(self, *_):
        pass

    def send_error(self, code, message=None, explain=None):
        self.respond(code, 'text/plain', b'Request refused.\n', worker=True)

    def respond(self, code, kind, body, worker=False):
        self.close_connection = True
        self.request_version = 'HTTP/1.0'
        self.send_response_only(code)
        self.send_header('Connection', 'close')
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Content-Security-Policy',
                         CSP.replace("worker-src 'self'", "worker-src 'none'") if worker else CSP)
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def do_GET(self):
        if (self.request_version not in ('HTTP/1.0', 'HTTP/1.1')
                or self.headers.get_all('Host') != [self.server.host]
                or self.headers.get_all('Sec-Fetch-Site', []) not in ([], ['none'], ['same-origin'])
                or any(name in self.headers for name in ('Content-Length', 'Transfer-Encoding', 'Expect'))
                or self.requestline != f'{self.command} {self.path} {self.request_version}'):
            return self.send_error(400)
        asset = self.server.assets.get(self.path)
        if asset is None:
            return self.send_error(404)
        self.respond(200, *asset, worker=self.path == '/worker.mjs')

    do_HEAD = do_GET


def expire(connection):
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


class LocalServer(ThreadingHTTPServer):
    """Small loopback development server. Never deploy to an untrusted network."""
    allow_reuse_address = False

    def __init__(self, resources):
        self.assets = resources
        self.slots = threading.BoundedSemaphore(12)
        super().__init__(('127.0.0.1', 0), Page)
        self.host = f'127.0.0.1:{self.server_port}'

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        timer = threading.Timer(4, expire, (request,))
        try:
            request.settimeout(3)
            timer.start()
            super().process_request_thread(request, client_address)
        finally:
            timer.cancel()
            self.slots.release()

    def handle_error(self, request, client_address):
        pass


if __name__ == '__main__':
    with LocalServer(assets()) as server:
        print(f'http://{server.host}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
