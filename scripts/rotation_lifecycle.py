"""One serialized rotation. Operator authority stays outside the SDK reader."""
import hmac
import time
from stack_common import STATE, BaoError, bao, read_private, replace_private
from rotation_fixture import (CONTROL, FLOOR, TTL, ABSOLUTE_MAX, active, create_slot,
                              read_slot, reader)
from smoke_probe import require

WINDOW = 10
VERSIONS = {'versions': [1]}


def renewal(auth, token, epoch):
    """Only a bounded extension for the unchanged reader is a renewal."""
    require(isinstance(auth, dict) and isinstance(auth.get('client_token'), str)
            and hmac.compare_digest(auth['client_token'], token)
            and auth.get('renewable') is True and auth.get('policies') == [reader(epoch)]
            and auth.get('token_policies') == [reader(epoch)]
            and auth.get('identity_policies') in (None, [])
            and type(auth.get('lease_duration')) is int
            and TTL < auth['lease_duration'] <= WINDOW, 'Invalid renewal result')
    return auth['lease_duration']


def renew(token, epoch, started):
    now = time.monotonic_ns()
    require(started <= now < started + TTL * 1_000_000_000, 'Late renewal')
    reply = bao('auth/token/renew-self', {'increment': f'{WINDOW}s'}, token)
    seconds = renewal(reply['auth'], token, epoch)
    end = min(started + ABSOLUTE_MAX * 1_000_000_000, now + seconds * 1_000_000_000)
    require(time.monotonic_ns() < end, 'Expired renewal')
    return end


def policy(manager):
    floor = read_private(STATE / FLOOR)
    require(floor in ('1', 'pending-2', '2'), 'Unknown local policy state')
    current = active(manager)
    require((floor, current) in {('1', 1), ('pending-2', 1), ('pending-2', 2), ('2', 2)},
            'Unrecorded promotion or policy rollback')
    return floor, current


def settled(manager):
    floor, current = policy(manager)
    require(floor == str(current), 'Unfinished rotation cannot authorize consumption')
    return current


def update(manager):
    return bao(CONTROL, {'options': {'cas': 1}, 'data': {'epoch': '2'}}, manager)


def missing(epoch, manager):
    try:
        read_slot(epoch, manager)
    except BaoError as error:
        if error.status == 404:
            return True
        raise
    return False


def restore_if_needed(manager):
    """Never infer absence from denial, corruption, destruction or a deleted record."""
    try:
        metadata = bao('runasmidja/metadata/rotation/2', token=manager)['data']
    except BaoError as error:
        if error.status != 404:
            raise
        return create_slot(2, manager)
    require(type(metadata.get('current_version')) is int and metadata['current_version'] == 1
            and set(metadata['versions']) == {'1'}, 'Unexpected candidate history')
    item = metadata['versions']['1']
    require(item['destroyed'] is False and isinstance(item['deletion_time'], str),
            'Destroyed or invalid candidate')
    if item['deletion_time']:
        bao('runasmidja/undelete/rotation/2', VERSIONS, manager)
    return read_slot(2, manager)


def stage(manager):
    """No mutation of the active credential. Retry an interrupted rehearsal."""
    _, current = policy(manager)
    require(current == 1, 'Candidate is already active')
    before = read_slot(1, manager)
    replacement = restore_if_needed(manager)
    require(not hmac.compare_digest(replacement, before), 'Repeated rotation credential')
    bao('runasmidja/delete/rotation/2', VERSIONS, manager)
    require(missing(2, manager), 'Soft deletion did not block reads')
    recovered = restore_if_needed(manager)
    require(hmac.compare_digest(replacement, recovered)
            and hmac.compare_digest(before, read_slot(1, manager)), 'Restore mismatch')
    return recovered


def promote(manager):
    """Finish the only admitted transition. No new role grant until convergence."""
    floor, current = policy(manager)
    if current == 1:
        recovered = stage(manager)
        if floor == '1':
            replace_private(STATE / FLOOR, 'pending-2')
        update(manager)
        require(policy(manager) == ('pending-2', 2), 'Promotion not durable')
    else:
        recovered = read_slot(2, manager)
    require(hmac.compare_digest(read_slot(2, manager), recovered), 'Candidate changed')
    if floor != '2':
        replace_private(STATE / FLOOR, '2')
    require(settled(manager) == 2, 'Local policy not durable')
    return recovered


def retire(manager, witness):
    """Called under the owner lock only after a post-restart SDK delivery."""
    require(settled(manager) == 2 and isinstance(witness, str) and len(witness) == 64
            and hmac.compare_digest(read_slot(2, manager), witness), 'Missing active witness')
    if not missing(1, manager):
        bao('runasmidja/delete/rotation/1', VERSIONS, manager)
    require(missing(1, manager) and settled(manager) == 2, 'Retirement did not converge')
