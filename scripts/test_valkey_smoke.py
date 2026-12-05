"""The fixture must observe positive countdown and actual absence on the same key."""
from unittest import TestCase
from unittest.mock import patch

import valkey_smoke as smoke


class CacheExpiryTests(TestCase):
    replies = (b'-NOAUTH required', b'+OK', b'+PONG', b'-NOPERM denied',
               b'-NOPERM denied', b'+OK', b'marker', b':1', None, b'+OK',
               b'marker', b':2000', b':1830', b':-2', None)

    def verify(self, replies, success=False):
        with patch.object(smoke, 'CacheProbe') as factory, patch.object(smoke.time, 'sleep'):
            client = factory.return_value
            client.request.side_effect = replies
            if success:
                smoke.qualify('fixture')
                calls = [call.args for call in client.request.call_args_list]
                key = calls[5][1]
                self.assertTrue(key.startswith('runasmidja:smoke:'))
                self.assertTrue(all(call[1] == key for call in calls[5:]))
                self.assertEqual(calls[9:], [('SET', key, 'marker', 'PX', '2000'),
                    ('GET', key), ('PTTL', key), ('PTTL', key), ('PTTL', key), ('GET', key)])
            else:
                with self.assertRaises(RuntimeError):
                    smoke.qualify('fixture')
            client.close.assert_called_once()

    def test_expiry_witnesses(self):
        self.verify(self.replies, True)

    def test_every_witness_is_required(self):
        for index in range(len(self.replies)):
            replies = list(self.replies)
            replies[index] = b'-ERR unrelated'
            with self.subTest(index=index):
                self.verify(replies)

    def test_stalled_increasing_out_of_range_or_missing_lifetime(self):
        for first, second in [(b':10', b':10'), (b':1', b':5'), (b':2001', b':1500'),
                              (b':-1', b':1'), (b':100', b':0'), (b':100', b':-2')]:
            replies = list(self.replies)
            replies[11:13] = first, second
            with self.subTest(first=first, second=second):
                self.verify(replies)
