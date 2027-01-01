"""Private test-stack helpers. Child failures never echo secret input/output."""
import json
import os
import ssl
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from strict_json import parse_json
from process_limits import run_bounded
from custody import private, read_private, replace_private, durable_unlink, read_owned_regular_bounded

ROOT = Path(__file__).resolve().parent.parent
INSTANCE = os.environ.get('RUNASMIDJA_STACK_ID', 'v0101-services')
if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,31}', INSTANCE):
    raise RuntimeError('Invalid test stack identifier')
RUNTIME = Path('/run/user') / str(os.getuid())
STATE = RUNTIME / ('runasmidja-' + INSTANCE)
NETWORK = f'runasmidja-{INSTANCE}'
NAMES = {service: NETWORK + '-' + service for service in ('postgres', 'openbao', 'valkey')}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def run(*args, **kwargs):
    return run_bounded(*args, **kwargs)

def require_rootless():
    from podman_guard import require_rootless as guard
    guard(run)

def podman(*args, **kwargs):
    from podman_guard import podman as guarded
    return guarded(run, *args, **kwargs)

def wait_for(check):
    """Only results observed strictly before the readiness deadline qualify."""
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            value = check()
        except (RuntimeError, OSError):
            value = None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if value:
            return value
        time.sleep(min(0.3, remaining))
    raise RuntimeError('service readiness timed out')


class BaoError(RuntimeError):
    """HTTP status without a secret-bearing response body."""
    def __init__(self, status):
        self.status = status
        super().__init__(f'OpenBao request rejected ({status}); response withheld')

def checked_json(raw):
    """Reject ambiguous credential and authorization fields without echoing them."""
    try:
        return parse_json(raw)
    except (ValueError, RecursionError):
        raise RuntimeError('Invalid credential document; details withheld') from None


def vault_tls():
    # Some OpenSSL builds open this sink even for a bare SSLContext, while
    # Python's keylog_filename still reads None. Reject before construction.
    if 'SSLKEYLOGFILE' in os.environ:
        raise ValueError('Disable TLS key logging before accessing the vault')
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.verify_flags |= ssl.VERIFY_X509_STRICT
    context.hostname_checks_common_name = False
    context.load_verify_locations(cadata=read_private(STATE / 'bao.crt'))
    return context


def bao(path, payload=None, token=None, method=None):
    context = vault_tls()
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['X-Vault-Token'] = token
    request = urllib.request.Request('https://localhost:18200/v1/' + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers=headers, method=method)
    # Test endpoints bypass environment proxies to keep credentials on loopback.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context), NoRedirect())
    try:
        with opener.open(request, timeout=10) as response:
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise RuntimeError('OpenBao response exceeds test budget')
            return checked_json(raw) if raw else {}
    except urllib.error.HTTPError as error:
        error.close()
        raise BaoError(error.code) from None

def valkey(*command, authenticated=True):
    from valkey_probe_wire import CacheProbe
    if authenticated:
        from stack_vault import runtime_values
        password = runtime_values()['valkey_password']
    client = CacheProbe(budget=5)
    try:
        if authenticated:
            if client.request('AUTH', 'runasmidja', password) != b'+OK':
                raise RuntimeError('Valkey authentication failed')
        return client.request(*command)
    finally:
        client.close()
