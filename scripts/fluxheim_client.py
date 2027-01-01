"""Private, synthetic loopback client for the isolated Fluxheim fixture."""
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

SPOOF = (b'Forwarded: for=192.0.2.77;proto=https\r\nX-Forwarded-For: 192.0.2.77\r\n'
         b'X-Real-IP: 192.0.2.77\r\nX-Forwarded-Host: fake.invalid\r\n'
         b'X-Forwarded-Proto: https\r\nX-Forwarded-Port: 9876\r\n')


def require(condition):
    if not condition:
        raise RuntimeError('Unexpected loopback behavior')


def receive(stream, deadline, headers_only=False):
    data = bytearray()
    while True:
        remaining = deadline - time.monotonic()
        require(remaining > 0)
        stream.settimeout(remaining)
        part = stream.recv(8193 - len(data))
        if not part:
            break
        data.extend(part)
        require(len(data) <= 8192)
        if headers_only and b'\r\n\r\n' in data:
            break
    return bytes(data)


def query(line=b'GET /healthz', port=8080, extra=b'', *, ready=False):
    deadline = time.monotonic() + (10 if ready else 5)
    while True:
        try:
            client = socket.create_connection(('127.0.0.1', port), 1)
            break
        except ConnectionRefusedError:
            if not ready or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)
    with client:
        client.sendall(line + b' HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n' + extra + b'\r\n')
        message = receive(client, min(deadline, time.monotonic() + 5))
    head, split, body = message.partition(b'\r\n\r\n')
    require(split and head.startswith(b'HTTP/1.1 '))
    return int(head[9:12]), head.lower(), body


def health():
    for port in (18080, 8080):
        status, headers, body = query(port=port, ready=True)
        require(status == 200 and body == b'ok\n' and b'cache-control: no-store' in headers)
    for line in (b'POST /healthz', b'GET /', b'GET /admin', b'GET /metrics', b'GET /healthz/x'):
        status, _, body = query(line)
        require(status in (400, 403, 404, 405) and body != b'ok\n')
    require(query(extra=SPOOF)[::2] == (200, b'ok\n'))


@contextmanager
def listener():
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('127.0.0.1', 18080))
        server.listen(1)
        server.settimeout(5)
        yield server


def forwarding():
    # A disposable upstream observes exactly what was forwarded. Never log the wire.
    with listener() as upstream, socket.create_connection(('127.0.0.1', 8080), 2) as client:
        client.sendall(b'GET /healthz HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n' + SPOOF + b'\r\n')
        conn, _ = upstream.accept()
        with conn:
            wire = receive(conn, time.monotonic() + 3, True).lower()
            require(wire.startswith(b'get /healthz http/1.1\r\n'))
            for marker in (b'192.0.2.77', b'fake.invalid', b'https', b'9876'):
                require(marker not in wire)
            require(b'x-forwarded-for: 127.0.0.1\r\n' in wire)
            # Stall a real upstream after receiving the request.
            started = time.monotonic()
            error = receive(client, started + 5)
            require(time.monotonic() - started >= 0.75)
            require(error.startswith((b'HTTP/1.1 502 ', b'HTTP/1.1 504 ')))


def main(case):
    require(os.getuid() == os.geteuid() == 65532 and socket.if_nameindex() == [(1, 'lo')])
    with open('/proc/self/status', encoding='utf-8') as stream:
        status = dict(line.split(':', 1) for line in stream if ':' in line)
    require(status['NoNewPrivs'].strip() == '1' and int(status['CapBnd'], 16) == 0)
    if case == 'native':
        require(query(ready=True)[0] in (502, 503, 504))
        forwarding()
        child = subprocess.Popen(['target/release/runasmidja-server', '18080'],
                                 stdout=subprocess.DEVNULL, env={})
        try:
            health()
            require(child.poll() is None)
        finally:
            child.terminate()
            child.wait(timeout=3)
    elif case == 'container':
        health()
    elif case == 'outage':
        require(query()[0] in (502, 503, 504))
    else:
        raise ValueError('Unknown test')
    print(case + ' PASS')


if __name__ == '__main__':
    main(sys.argv[1])
