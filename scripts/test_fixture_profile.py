"""Drift decisions operate on effective configuration as well as creation intent."""
from copy import deepcopy
import unittest
from fixture_profile import container_profile, infrastructure_profile, launch, service_args
from stack_common import NETWORK, NAMES, STATE

IMAGE = 'sha256:' + 'a' * 64


def postgres():
    return {
        'Image': IMAGE,
        'Config': {'CreateCommand': ['podman', *launch('postgres', IMAGE, [], service_args('postgres'))]},
        'NetworkSettings': {'Networks': {NETWORK: {}}},
        'HostConfig': {'Memory': 512 * 1024**2, 'CpuQuota': 100000, 'CpuPeriod': 100000,
                       'PidsLimit': 128, 'Privileged': False, 'ReadonlyRootfs': True,
                       'SecurityOpt': ['no-new-privileges'],
                       'PortBindings': {'5432/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '15432'}]}},
        'Mounts': [{'Destination': '/var/lib/postgresql', 'Type': 'volume',
                    'Name': NAMES['postgres'], 'RW': True},
                   {'Destination': '/run/secrets', 'Type': 'bind',
                    'Source': str(STATE / 'pg-delivery'), 'RW': False}],
    }


class FixtureProfileTests(unittest.TestCase):
    def test_vault_writes_only_to_explicit_runtime_mounts(self):
        args = service_args('openbao')
        self.assertIn('--read-only', args)
        info = postgres()
        info['Config']['CreateCommand'] = ['podman', *launch('openbao', IMAGE, [], args)]
        info['HostConfig']['PortBindings'] = {'8200/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '18200'}]}
        info['Mounts'] = [{'Destination': '/data', 'Type': 'bind', 'Source': str(STATE / 'bao-data'), 'RW': True},
                          {'Destination': '/config', 'Type': 'bind', 'Source': str(STATE / 'bao-config'), 'RW': False}]
        container_profile('openbao', IMAGE, IMAGE, info, [])
        for field in ('EffectiveCaps', 'BoundingCaps'):
            with self.assertRaises(RuntimeError):
                container_profile('openbao', IMAGE, IMAGE, {**info, field: ['CAP_CHOWN']}, [])
        info['HostConfig']['ReadonlyRootfs'] = False
        with self.assertRaises(RuntimeError):
            container_profile('openbao', IMAGE, IMAGE, info, [])

    def validate(self, info):
        container_profile('postgres', IMAGE, IMAGE, info, [])

    def test_retained_and_changed_effective_fields(self):
        original = postgres()
        self.validate(original)
        for group, key, value in [
            ('HostConfig', 'CpuQuota', 200000), ('HostConfig', 'Memory', 0),
            ('HostConfig', 'PidsLimit', -1), ('HostConfig', 'ReadonlyRootfs', False),
            ('HostConfig', 'PortBindings', {}), ('HostConfig', 'Privileged', True),
            ('HostConfig', 'SecurityOpt', []), ('NetworkSettings', 'Networks', {NETWORK: {}, 'other': {}}),
            ('Config', 'CreateCommand', ['podman', 'unexpected-private-input']),
        ]:
            info = deepcopy(original)
            info[group][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError, '^Refusing fixture configuration drift$'):
                self.validate(info)

    def test_mount_or_image_replacement(self):
        for field, value in [('RW', True), ('Source', 'different')]:
            info = postgres()
            info['Mounts'][1][field] = value
            with self.assertRaises(RuntimeError): self.validate(info)
        info = postgres()
        info['Image'] = 'another'
        with self.assertRaises(RuntimeError): self.validate(info)
        info = postgres()
        info['Mounts'].append(info['Mounts'][0])
        with self.assertRaises(RuntimeError): self.validate(info)

    def test_labeled_infrastructure_requires_expected_configuration(self):
        net = {'driver': 'bridge', 'internal': True, 'dns_enabled': True}
        vol = {'Driver': 'local', 'Options': {}, 'Scope': 'local'}
        infrastructure_profile('network', net)
        infrastructure_profile('volume', vol)
        for kind, profile in [('network', {**net, 'internal': False}),
                              ('network', {**net, 'driver': 'other'}),
                              ('volume', {**vol, 'Options': {'device': 'other'}})]:
            with self.assertRaises(RuntimeError): infrastructure_profile(kind, profile)

    def test_infrastructure_receipt_rejects_replacement_and_disappearance(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch
        import stack_resources as resources
        info = {'Driver': 'local', 'Options': {}, 'Scope': 'local', 'Name': 'volume',
                'CreatedAt': 'first', 'Mountpoint': '/data', 'Labels': {'owner': 'test'}}
        exists = True

        def inspect(kind, action, name, **kwargs):
            return SimpleNamespace(returncode=0 if exists else 1, stdout=json.dumps([info]))

        with TemporaryDirectory() as folder, patch.object(resources, 'STATE', Path(folder)), \
                patch.object(resources, 'podman', side_effect=inspect), \
                patch.object(resources, 'labels', return_value=info['Labels']):
            resources.owned('volume', 'volume', 'postgres', created=True)
            resources.owned('volume', 'volume', 'postgres')
            info['CreatedAt'] = 'replacement'
            with self.assertRaisesRegex(RuntimeError, 'replaced'):
                resources.owned('volume', 'volume', 'postgres')
            exists = False
            with self.assertRaisesRegex(RuntimeError, 'missing'):
                resources.owned('volume', 'volume', 'postgres')

    def test_bounds_upgrade_refuses_a_replacement_after_stop(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import stack_resources as resources
        original = {'Id': 'original', 'Image': IMAGE, 'State': {'Running': False}, 'Mounts': []}
        with patch.dict(resources.NAMES, {'valkey': 'cache'}, clear=True), \
                patch.object(resources, 'preflight'), patch.object(resources, 'stop'), \
                patch.object(resources, 'owned', side_effect=[original, {**original, 'Id': 'replacement'}]), \
                patch.object(resources, 'podman', return_value=SimpleNamespace(stdout=IMAGE)) as command:
            with self.assertRaisesRegex(RuntimeError, 'lost captured'):
                resources.upgrade_bounds({'valkey': IMAGE})
            self.assertTrue(all(call.args[0] == 'image' for call in command.call_args_list))
