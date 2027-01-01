"""Loopback-only test server with a synthetic trust anchor and synthetic canary."""
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from openbao_image import pins
from process_limits import run_bounded
from smoke_probe import require

CANARY = 'test-fixture-canary'


def certificate(folder):
    key, cert = folder / 'test.key', folder / 'test.crt'
    run_bounded('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1',
                '-sha256', '-nodes', '-days', '1', '-subj', '/CN=localhost',
                '-addext', 'subjectAltName=IP:127.0.0.1', '-addext', 'basicConstraints=critical,CA:FALSE',
                '-addext', 'keyUsage=critical,digitalSignature', '-addext', 'extendedKeyUsage=serverAuth',
                '-keyout', str(key), '-out', str(cert), timeout=10)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.load_cert_chain(cert, key)
    return context, ssl.PEM_cert_to_DER_cert(cert.read_text())


class TestServer(HTTPServer):
    failed = False

    def handle_error(self, request, client_address):
        self.failed = True

    def get_request(self):
        stream, address = super().get_request()
        stream.settimeout(3)
        return self.context.wrap_socket(stream, server_side=True), address


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, status, body):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        if status == 307:
            self.send_header('Location', '/v1/unexpected')
        self.end_headers()
        self.wfile.write(body)

    def witness(self):
        headers = self.headers.get_all('X-Vault-Token', []) + self.headers.get_all('X-Bao-Token', [])
        self.server.requests.append((self.command, self.path, headers))
        require(self.connection.version() == 'TLSv1.3', 'Unexpected TLS version')

    def do_GET(self):
        self.witness()
        self.respond(*self.server.reply)

    def do_POST(self):
        self.witness()
        self.respond(403, json.dumps({'errors': [CANARY]}).encode())


def faults(context, anchor, child, handoff):
    health = ('GET', '/v1/sys/health', [])
    revoke = ('POST', '/v1/auth/token/revoke-self', [CANARY])
    current = json.dumps({'version': pins()['version']}).encode()
    for variable in ('SSLKEYLOGFILE', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY',
                     'http_proxy', 'https_proxy', 'all_proxy'):
        child(handoff(anchor, CANARY), 2, blocked=variable)
    for reply, code, requests in [
        ((200, b'{"version":"2.7.3"}'), 3, [health]),
        ((200, b'{"version":"999.0.0"}'), 3, [health]),
        ((200, b'{"version":null}'), 5, [health]),
        ((307, b'{}'), 5, [health]),
        ((200, current + b' ' * 16384), 5, [health]),
        ((200, current), 4, [health, revoke]),
    ]:
        with TestServer(('127.0.0.1', 0), Peer) as server:
            server.context, server.requests, server.reply = context, [], reply
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            try:
                child(handoff(anchor, CANARY), code, port=server.server_port)
            finally:
                server.shutdown()
                worker.join(timeout=4)
            require(not worker.is_alive() and not server.failed and server.requests == requests,
                    'Unexpected SDK request sequence')
