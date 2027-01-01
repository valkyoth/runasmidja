"""Check the exact versioned path and ensure denials cannot contact a trusted test peer."""
import json
import threading
from contextlib import contextmanager
from openbao_image import pins
from sdk_peer import TestServer, Peer, CANARY
from smoke_probe import require

HEALTH = '/v1/sys/health'
READ = '/v1/runasmidja/data/runtime?version=1'


class KvPeer(Peer):
    def do_GET(self):
        self.witness()
        if self.path == HEALTH:
            self.respond(200, json.dumps({'version': pins()['version']}).encode())
        else:
            self.respond(*self.server.reply)


@contextmanager
def peer(context, handler=KvPeer):
    with TestServer(('127.0.0.1', 0), handler) as server:
        server.context, server.requests, server.reply = context, [], (404, b'{}')
        worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join(timeout=4)
        require(not worker.is_alive() and not server.failed, 'Synthetic peer failure')


def cases(context, anchor, verify, frame):
    expected = '1' * 64
    record = {'data': {'database_password': expected, 'valkey_password': '2' * 64},
              'metadata': {'version': 1, 'created_time': 'fixture', 'deletion_time': '', 'destroyed': False}}
    encoded = json.dumps({'data': record}).encode()
    admitted = [('GET', HEALTH, []), ('GET', READ, [CANARY])]
    with peer(context) as test:
        for code, overrides in [
            (1, {'workspace': 2}), (1, {'request': 2}), (1, {'request': 3}),
            (1, {'version': 2}), (2, {'workspace': 0}), (2, {'request': 255}),
            (2, {'version': 0}), (2, {'window': 0}), (2, {'window': 10001}),
        ]:
            body = frame(anchor, CANARY, expected, 1, **overrides)
            verify(body, code, port=test.server_port)
        verify(b'bad', 2, port=test.server_port)
        require(not test.requests, 'Rejected reference caused network traffic')
        # The exact same trusted listener, grant, and anchor must work for the positive case.
        for reply, status in [
            ((200, encoded), 0),
            ((200, encoded.replace(b'"version": 1', b'"version": 2')), 1),
            ((200, encoded.replace(b'"destroyed": false', b'"destroyed": true')), 1),
            ((200, encoded.replace(b'"version": 1', b'"version": 1, "version": 1')), 1),
            ((200, encoded.replace(b'"database_password"', b'"missing"')), 1),
            ((200, b'{}'), 1),
            ((404, b'{}'), 1),
            ((403, b'{"errors":["test-fixture-canary"]}'), 1),
            ((503, b'{}'), 1),
        ]:
            test.reply = reply
            verify(frame(anchor, CANARY, expected, 1), status, port=test.server_port)
            require(test.requests == admitted, 'Unexpected SDK request or retry')
            test.requests.clear()
        test.reply = (200, encoded)
        verify(frame(anchor, CANARY, expected, 1), 0, port=test.server_port)
    require(test.requests == admitted, 'Positive control missing')
