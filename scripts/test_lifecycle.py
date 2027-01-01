"""L11 and H11, timing and isolation failures independent of the real smoke."""
import copy
import json
from types import SimpleNamespace
import tomllib
import unittest
from unittest.mock import patch

import fluxheim_client as client
import qualify_fluxheim as edge
import stack_common as common
import stack_qualification as lifecycle


class Lifecycle(unittest.TestCase):
    def test_deadline_for_late_success_and_sleep(self):
        for observed in (90, 91):
            with patch.object(common.time, 'monotonic', side_effect=[0, 0, observed]), \
                    self.assertRaisesRegex(RuntimeError, 'timed out'):
                common.wait_for(lambda: True)
        with patch.object(common.time, 'monotonic', side_effect=[0, 0, 89.875, 90]), \
                patch.object(common.time, 'sleep') as pause, self.assertRaises(RuntimeError):
            common.wait_for(lambda: False)
        pause.assert_called_once_with(0.125)

    def test_transient_retry_and_permanent_failure(self):
        with patch.object(common.time, 'sleep') as pause:
            def attempt():
                if not pause.called:
                    raise ConnectionRefusedError()
                return 'ready'
            self.assertEqual(common.wait_for(attempt), 'ready')
            with self.assertRaises(ValueError):
                common.wait_for(lambda: int('bad configuration'))

    def test_repeat_start_rejects_replaced_restarted_or_rerolled_fixture(self):
        for ids, credentials in [([1, 2], ['a', 'a']), ([1, 1], ['a', 'b'])]:
            with patch.object(lifecycle, 'running_ids', side_effect=ids), \
                    patch.object(lifecycle, 'provisioning_values', side_effect=credentials), \
                    patch.object(lifecycle.stack, 'up') as start, self.assertRaises(RuntimeError):
                lifecycle.repeat_start()
            start.assert_called_once_with()

    def test_service_identity_includes_start_instant(self):
        info = {'Id': 'a', 'State': {'Running': True, 'Pid': 12, 'StartedAt': 'one'}}
        with patch.object(lifecycle, 'owned', return_value=info):
            before = lifecycle.running_ids()
            info['State']['StartedAt'] = 'two'
            self.assertNotEqual(before, lifecycle.running_ids())
            for key, value in (('Pid', True), ('Pid', 0), ('Running', False)):
                info['State'][key] = value
                with self.assertRaises(RuntimeError):
                    lifecycle.running_ids()
                info['State']['Pid'] = 12


class Fluxheim(unittest.TestCase):
    def test_private_explicit_health_route(self):
        data = tomllib.loads((edge.CONFIG / 'health.toml').read_text())
        self.assertEqual(data['server']['listen'], ['127.0.0.1:8080'])
        self.assertEqual(data['server']['trusted_proxies'], [])
        self.assertFalse(data['cache']['enabled'] or data['tls']['enabled'])
        self.assertFalse(data['logging']['access']['enabled'])
        [vhost] = data['vhosts']
        self.assertEqual(set(vhost), {'name', 'hosts', 'routes'})
        [route] = vhost['routes']
        self.assertEqual((route['methods'], route['path_exact']), (['GET'], '/healthz'))
        self.assertEqual(route['proxy']['upstreams'], ['127.0.0.1:18080'])
        self.assertEqual(route['proxy']['read_timeout_secs'], 1)
        self.assertTrue(data['headers']['request']['strip_inbound_client_ip_headers'])
        args = edge.options('none', '256m', '64')
        self.assertNotIn('-p', args)
        self.assertIn('--pull=never', args)

    def test_publisher_and_digest_substitution(self):
        lock = json.loads((edge.CONFIG / 'image.lock.json').read_text())
        labels = {'org.opencontainers.image.' + key: value for key, value in
                  [('source', 'https://github.com/valkyoth/fluxheim'), ('version', lock['version']),
                   ('revision', lock['revision']), ('base.name', lock['base'])]}
        labels['io.fluxheim.runtime-refresh'] = lock['refresh']
        info = dict(Id=lock['config'], RepoDigests=[lock['image']], Os='linux',
                    Architecture='amd64', Labels=labels)
        for key in (None, 'Id', 'RepoDigests', 'Os', 'Architecture', *labels):
            row = copy.deepcopy(info)
            if key:
                (row if key in info else row['Labels'])[key] = [] if key == 'RepoDigests' else 'changed'
            with patch.object(edge, 'podman', return_value=SimpleNamespace(
                    returncode=0, stdout=json.dumps([row]))):
                if key:
                    with self.assertRaises(RuntimeError):
                        edge.image(lock)
                else:
                    self.assertEqual(edge.image(lock), 'sha256:' + lock['config'])
        with patch.object(edge, 'podman') as command, self.assertRaises(RuntimeError):
            edge.image({**lock, 'image': 'other.invalid/fluxheim:latest'})
        command.assert_not_called()

    def test_incomplete_oversize_or_late_replies(self):
        with patch.object(client.time, 'monotonic', return_value=1):
            stream = unittest.mock.Mock()
            stream.recv.side_effect = [b'x' * 8192, b'x']
            with self.assertRaises(RuntimeError):
                client.receive(stream, 2)
            with self.assertRaises(RuntimeError):
                client.receive(stream, 1)
            for bad in (b'', b'HTTP/1.1 200 OK', b'HTTP/1.0 200 OK\r\n\r\nok\n'):
                with patch.object(client.socket, 'create_connection'), \
                        patch.object(client, 'receive', return_value=bad), self.assertRaises(RuntimeError):
                    client.query()

    def test_inspection_requires_private_constrained_process(self):
        host = dict(ReadonlyRootfs=True, Privileged=False, PortBindings={},
                    SecurityOpt=['no-new-privileges'], NetworkMode='none', Memory=256 << 20,
                    MemorySwap=256 << 20, PidsLimit=64, CpuPeriod=100000, CpuQuota=100000)
        info = dict(State={'Running': True}, Config={'User': '65532:65532'}, HostConfig=host)
        self.assertEqual(edge.live(lambda: info), info)
        for key, value in (('ReadonlyRootfs', False), ('Privileged', True), ('PortBindings', {'x': 1}),
                           ('Memory', -1), ('MemorySwap', -1), ('PidsLimit', -1), ('SecurityOpt', []),
                           ('CpuQuota', -1), ('CpuPeriod', 0)):
            with self.subTest(key=key), patch.dict(host, {key: value}), self.assertRaises(RuntimeError):
                edge.live(lambda: info)
