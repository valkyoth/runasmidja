"""Private service-specific tmpfs delivery during a locked fixture startup."""
from contextlib import contextmanager
import os
import re

from custody import private
from stack_common import STATE


def cache_config(password):
    if not re.fullmatch('[0-9a-f]{64}', password):
        raise ValueError('Invalid cache credential')
    return ('bind 0.0.0.0\nprotected-mode yes\nport 6379\nsave ""\nappendonly no\n'
            'maxmemory 64mb\nmaxmemory-policy allkeys-lru\nuser default off\n'
            f'user runasmidja on >{password} ~runasmidja:* +get +set +del +ping +pttl\n')


@contextmanager
def delivery(service, password):
    if not re.fullmatch('[0-9a-f]{64}', password):
        raise ValueError('Invalid delivery credential')
    if service == 'postgres':
        path, content = STATE / 'pg-delivery/postgres.password', password
    elif service == 'valkey':
        path, content = STATE / 'cache-delivery/valkey.conf', cache_config(password)
    else:
        raise ValueError('Unknown delivery consumer')
    from stack_files import directory
    directory(path.parent)
    if path.parent.stat().st_dev != STATE.stat().st_dev or any(path.parent.iterdir()):
        raise RuntimeError('Unexpected delivery mount or existing file')
    # The lock holder creates both directories on the verified session tmpfs.
    # A detached reader inherits the fixture lock and unlinks on parent death.
    read_end, lifetime = os.pipe()
    ready, signal = os.pipe()
    try:
        child = os.fork()
    except BaseException:
        for fd in (read_end, lifetime, ready, signal):
            os.close(fd)
        raise
    if child == 0:
        try:
            os.close(lifetime)
            os.close(ready)
            os.setsid()
            os.write(signal, b'1')
            os.close(signal)
            os.read(read_end, 1)
            path.unlink(missing_ok=True)
        except BaseException:
            os._exit(1)
        os._exit(0)
    os.close(read_end)
    os.close(signal)
    try:
        if os.read(ready, 1) != b'1':
            raise RuntimeError('Delivery cleanup unavailable')
        private(path, content)
        yield
    finally:
        os.close(ready)
        os.close(lifetime)
        _, status = os.waitpid(child, 0)
        if status != 0:
            path.unlink(missing_ok=True)
            raise RuntimeError('Service delivery cleanup failed')
