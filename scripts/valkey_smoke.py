"""Authenticated, bounded cache expiry and key-isolation witnesses."""
import re
import time
import uuid

from smoke_probe import require
from valkey_probe_wire import CacheProbe


def denied(reply, code):
    return isinstance(reply, bytes) and reply.partition(b' ')[0] == code


def positive_pttl(reply):
    if not isinstance(reply, bytes) or not re.fullmatch(rb':[1-9][0-9]{0,3}', reply):
        raise RuntimeError('Expected positive cache lifetime')
    remaining = int(reply[1:])
    require(remaining <= 2000, 'Cache lifetime exceeds requested duration')
    return remaining


def qualify(password):
    key = 'runasmidja:smoke:' + uuid.uuid4().hex
    client = CacheProbe()
    try:
        request = client.request
        require(denied(request('PING'), b'-NOAUTH'), 'Expected unauthenticated cache denial')
        require(request('AUTH', 'runasmidja', password) == b'+OK', 'Cache authentication failed')
        require(request('PING') == b'+PONG', 'Cache ping failed')
        require(denied(request('PTTL', 'foreign:smoke'), b'-NOPERM'), 'Expected foreign TTL denial')
        require(denied(request('SET', 'foreign:smoke', 'bad'), b'-NOPERM'), 'Expected foreign write denial')
        require(request('SET', key, 'marker', 'EX', '10') == b'+OK', 'Cache write failed')
        require(request('GET', key) == b'marker', 'Cache read failed')
        require(request('DEL', key) == b':1' and request('GET', key) is None, 'Cache delete failed')

        client.deadline = time.monotonic() + 5
        require(request('SET', key, 'marker', 'PX', '2000') == b'+OK', 'Expiring cache write failed')
        require(request('GET', key) == b'marker', 'Expiring cache value missing')
        first = positive_pttl(request('PTTL', key))
        time.sleep(0.15)
        second = positive_pttl(request('PTTL', key))
        require(second < first, 'Cache lifetime did not decrease')
        time.sleep(second / 1000 + 0.05)
        require(request('PTTL', key) == b':-2' and request('GET', key) is None,
                'Cache expiration was not observed')
    finally:
        client.close()
