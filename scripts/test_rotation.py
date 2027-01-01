"""Policy, role isolation, renewal limits, recoverable failures and retry semantics."""
import copy
import unittest
from unittest.mock import patch
from contextlib import ExitStack
from stack_common import BaoError

import rotation_fixture as fixture
import rotation_lifecycle as life


class RotationTests(unittest.TestCase):
    def test_dedicated_instances_and_management_authority(self):
        self.assertTrue(fixture.rotation_fixture('v019-rotation-000000000001'))
        for value in (None, '', 'v019-rotation-', 'v019-rotation-00000000001', 'v017-sdk',
                      'v019-rotation-aaaaaaaaaaaa\n', 'v019-rotation-aaa/bbbbbbbb'):
            self.assertFalse(fixture.rotation_fixture(value))
            with patch.object(fixture, 'INSTANCE', value), patch.object(fixture, 'bao') as api:
                with self.assertRaises(RuntimeError):
                    fixture.configure('fixture')
                api.assert_not_called()
        rules = fixture.manager_policy()
        for forbidden in ('*', 'sudo', 'destroy', 'runtime', 'provisioning', 'seal',
                          'undelete/rotation/1', 'sys/policies', 'auth/token/create'):
            self.assertNotIn(forbidden, rules)
        with patch.object(fixture, 'INSTANCE', 'v019-rotation-000000000001'), \
             patch.object(fixture, 'bao', return_value={}) as api, \
             patch.object(fixture, 'approle'), patch.object(fixture, 'create_slot'), \
             patch.object(fixture, 'active', return_value=1), \
             patch.object(fixture, 'read_private', return_value='1'), patch.object(fixture, 'private'):
            fixture.configure('fixture')
        for epoch, index in [(1, 0), (2, 2)]:
            config = api.call_args_list[index+1].args[1]
            self.assertEqual(config['token_policies'], [fixture.reader(epoch)])
            self.assertTrue(config['token_no_default_policy'])
            self.assertEqual(config['secret_id_num_uses'], 1)
            self.assertEqual((config['token_ttl'], config['token_explicit_max_ttl']), (4, 15))
            policy = api.call_args_list[index].args[1]['policy']
            self.assertIn('data/rotation/' + str(epoch), policy)
            self.assertNotIn('data/rotation/' + str(3 - epoch), policy)

    def test_epoch_record_and_durable_floor(self):
        for epoch in [1, 2]:
            record = {'data': {'metadata':{'version': epoch, 'deletion_time':'', 'destroyed':False},
                               'data':{'epoch': str(epoch)}}}
            self.assertEqual(fixture.checked_epoch(record), epoch)
            for key, value in [('version', True), ('version', 0), ('version', 3), ('version', '2'),
                               ('destroyed', True), ('destroyed', 0), ('deletion_time', 'deleted')]:
                bad = copy.deepcopy(record)
                bad['data']['metadata'][key] = value
                with self.assertRaises((ValueError, RuntimeError)):
                    fixture.checked_epoch(bad)
            for data in ({'epoch': str(3 - epoch)}, {'epoch': epoch}, {'epoch': str(epoch), 'extra': 1}):
                bad = copy.deepcopy(record)
                bad['data']['data'] = data
                with self.assertRaises(RuntimeError):
                    fixture.checked_epoch(bad)
            for floor in ('1', '2', 'pending-2', '', '01', '1\n', '3'):
                with patch.object(life, 'active', return_value=epoch), \
                     patch.object(life, 'read_private', return_value=floor):
                    if floor == str(epoch):
                        self.assertEqual(life.settled('fixture'), epoch)
                    else:
                        with self.assertRaises(RuntimeError):
                            life.settled('fixture')
        with patch.object(life, 'read_private', side_effect=FileNotFoundError), \
             patch.object(life, 'update') as write, self.assertRaises(FileNotFoundError):
            life.promote('fixture')
        write.assert_not_called()

    def test_renewal_is_not_a_new_grant_or_policy(self):
        auth = {'client_token': 'fixture', 'policies': [fixture.reader(1)],
                'token_policies': [fixture.reader(1)], 'renewable': True, 'lease_duration': 9}
        self.assertEqual(life.renewal(auth, 'fixture', 1), 9)
        for key, value in [('client_token', 'other'), ('identity_policies', ['other']),
                           ('renewable', 1), ('token_policies', []), ('policies', ['other']),
                           ('lease_duration', 4), ('lease_duration', 11), ('lease_duration', True)]:
            with self.assertRaises(RuntimeError):
                life.renewal({**auth, key:value}, 'fixture', 1)
        for times in ([4_000_000_000], [0, 9_000_000_000], [-1]):
            with patch.object(life.time, 'monotonic_ns', side_effect=times), \
                 patch.object(life, 'bao', return_value={'auth': auth}), self.assertRaises(RuntimeError):
                life.renew('fixture', 1, 0)

    def test_unavailable_or_deleted_candidate_cannot_be_overwritten(self):
        item = {'destroyed': False, 'deletion_time': 'deleted'}
        state = {'current_version': 1, 'versions': {'1': item}}
        with patch.object(life, 'bao', side_effect=[{'data':state},{}]) as api, \
             patch.object(life, 'read_slot', return_value='v2'):
            self.assertEqual(life.restore_if_needed('fixture'), 'v2')
            self.assertEqual(api.call_args.args[0], 'runasmidja/undelete/rotation/2')
        for response in [BaoError(403), BaoError(503), {'data':{**state, 'current_version': True}},
                         {'data':{**state, 'versions':{'1': {**item, 'destroyed': True}}}}]:
            with patch.object(life, 'bao', side_effect=[response]), \
                 patch.object(life, 'create_slot') as issue, self.assertRaises(RuntimeError):
                life.restore_if_needed('fixture')
            issue.assert_not_called()

    def test_restore_failure_blocks_advance_and_retirement(self):
        for changed in (True, False):
            with patch.object(life, 'policy', return_value=('1', 1)), \
                 patch.object(life, 'read_slot', return_value='old'), \
                 patch.object(life, 'restore_if_needed', side_effect=['new', 'drift' if changed else 'new']), \
                 patch.object(life, 'bao'), patch.object(life, 'missing', return_value=changed), \
                 patch.object(life, 'replace_private') as mark, patch.object(life, 'update') as update:
                with self.assertRaises(RuntimeError):
                    life.promote('fixture')
                mark.assert_not_called()
                update.assert_not_called()
        with patch.object(life, 'settled', return_value=2), \
             patch.object(life, 'read_slot', return_value='1' * 64), patch.object(life, 'bao') as api:
            with self.assertRaises(RuntimeError):
                life.retire('fixture', '2' * 64)
            api.assert_not_called()

    def test_recover_before_and_after_each_durable_transition(self):
        for failed in ('stage', 'pending', 'cas', 'after-cas', 'final', 'after-final', 'none'):
            state = {'floor':'1', 'epoch':1, 'attempts':0, 'changes':0}
            def fail(point):
                if failed == point and not state['attempts']:
                    state['attempts'] += 1
                    raise OSError('injected')
            def mark(_file, value):
                fail('pending' if value == 'pending-2' else 'final')
                state['floor'] = value
                if value == '2':
                    fail('after-final')
            def promote(_token):
                self.assertEqual((state['floor'], state['epoch']), ('pending-2', 1))
                fail('cas')
                state['epoch'] = 2
                state['changes'] += 1
                fail('after-cas')
            def stage(_token):
                fail('stage')
                return 'next'
            with self.subTest(failed=failed), ExitStack() as context:
                for name, effect in [
                    ('active', lambda _:state['epoch']), ('read_private', lambda _:state['floor']),
                    ('stage', stage), ('replace_private', mark), ('update', promote),
                    ('read_slot', lambda epoch, _: 'next' if epoch == 2 else 'old'),
                ]:
                    context.enter_context(patch.object(life, name, side_effect=effect))
                if failed != 'none':
                    with self.assertRaises(OSError):
                        life.promote('fixture')
                for _ in range(2):
                    self.assertEqual(life.promote('fixture'), 'next')
                self.assertEqual((state['floor'], state['epoch'], state['changes']), ('2', 2, 1))
