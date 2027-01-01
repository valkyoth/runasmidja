"""Independently change the trusted test peer's policy during an SDK read."""
import json
import tempfile
from pathlib import Path
from openbao_image import pins
from qualify_secret_refs import BUILD, verify, frame
from sdk_kv_peer import peer, HEALTH
from sdk_peer import certificate, Peer, CANARY
from smoke_probe import require

POLICY = '/v1/runasmidja/data/rotation/active'
KEY = '/v1/runasmidja/data/rotation/1?version=1'


class VersionPeer(Peer):
    def do_GET(self):
        self.witness()
        if self.path == HEALTH:
            self.respond(200, json.dumps({'version': pins()['version']}).encode())
            return
        if self.path == POLICY:
            epoch, revision = self.server.epochs.pop(0)
            fields = {'epoch': epoch}
        elif self.path == KEY:
            revision, fields = self.server.revision, {'credential': '1' * 64}
        else:
            self.respond(403, b'{}')
            return
        record = {'data': fields, 'metadata': {'version': revision, 'created_time': 'test',
                  'destroyed': False, 'deletion_time': ''}}
        self.respond(200, json.dumps({'data': record}).encode())


def check(folder):
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        context, anchor = certificate(Path(temp))
        health = ('GET', HEALTH, [])
        control = ('GET', POLICY, [CANARY])
        path = [health, control, ('GET', KEY, [CANARY]), control]
        initial = ('1', 1)
        with peer(context, VersionPeer) as server:
            for epochs, version, status in [
                ([initial, initial], 1, 0),
                ([initial, ('2', 2)], 1, 1),
                ([initial, ('1', 2)], 1, 1),
                ([initial, initial], 2, 1),
                ([('2', 2)], 1, 1),
                ([('1', 2)], 1, 1),
                ([('3', 3)], 1, 1),
            ]:
                server.epochs = list(epochs)
                server.revision = version
                body = frame(anchor, CANARY, '1' * 64, 4, request=BUILD)
                verify(body, status, port=server.server_port)
                require(not server.epochs and server.requests == path[:len(epochs) * 2],
                        'Unexpected epoch read sequence')
                server.requests.clear()
