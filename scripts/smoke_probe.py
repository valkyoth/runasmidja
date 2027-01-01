#!/usr/bin/env python3
"""Exercise the actual native process and scratch/non-root container probe."""
import argparse
import os
import re
import selectors
import shutil
import socket
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from process_limits import run_bounded
from podman_guard import podman, require_rootless

ROOT = Path(__file__).resolve().parent.parent
HEALTH = b'GET /healthz HTTP/1.1\r\nHost: localhost\r\n\r\n'
REJECTED = (
    b'POST /healthz HTTP/1.1\r\nHost: localhost\r\n\r\n',
    b'GET /api/v1/operations HTTP/1.1\r\nHost: localhost\r\n\r\n',
    b'GET / HTTP/1.1\r\nHost: localhost\r\n\r\n',
    b'GET /healthz HTTP/1.1\r\n\r\n',
    HEALTH[:-2] + b'Host: duplicate\r\n\r\n',
    HEALTH[:-2] + b'X: \x00\r\n\r\n',
    HEALTH[:-2] + b'Content-Length: 1\r\n\r\n',
    HEALTH[:-2] + b'Transfer-Encoding: chunked\r\n\r\n',
)
SUCCESS = (b'HTTP/1.1 200 OK\r\nContent-Length: 3\r\nContent-Type: text/plain\r\n'
           b'X-Content-Type-Options: nosniff\r\nCache-Control: no-store\r\nConnection: close\r\n\r\nok\n')
FAILURE = b'HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def request(port, content):
    deadline = time.monotonic() + 5
    with socket.create_connection(('127.0.0.1', port), timeout=5) as stream:
        stream.sendall(content)
        reply = bytearray()
        while True:
            remaining = deadline - time.monotonic()
            require(remaining > 0, 'probe response deadline exceeded')
            stream.settimeout(remaining)
            part = stream.recv(4097 - len(reply))
            if not part:
                return bytes(reply)
            reply.extend(part)
            require(len(reply) <= 4096, 'probe response exceeds test budget')

def verify(port):
    deadline = time.monotonic() + 20
    while True:
        try:
            reply = request(port, HEALTH)
            break
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.1)
    require(reply == SUCCESS, 'health probe returned an invalid response')
    for content in REJECTED:
        require(request(port, content) == FAILURE, 'health probe accepted a forbidden route or invalid header')

def scratch_image():
    from probe_image import BINARY, MAX_BINARY
    from postgres_image import bounded_hash
    require_rootless(run_bounded)
    subprocess.run(['cargo', 'build', '--locked', '-p', 'runasmidja-server', '--release',
                    '--target', 'x86_64-unknown-linux-musl', '--target-dir', str(ROOT / 'target')],
                   cwd=ROOT, timeout=180, check=True)
    digest = bounded_hash(BINARY, MAX_BINARY)
    with tempfile.TemporaryDirectory() as folder:
        state = Path(folder)
        context = state / 'context'
        binary = context / BINARY.relative_to(ROOT)
        binary.parent.mkdir(parents=True)
        shutil.copy(BINARY, binary)
        shutil.copyfile(ROOT / 'Containerfile', context / 'Containerfile')
        require(bounded_hash(binary, MAX_BINARY) == digest, 'Scratch executable changed during staging')
        podman(run_bounded, 'build', '--network', 'none', '--pull=never', '--http-proxy=false',
               '--iidfile', str(state / 'image.id'), str(context))
        image = (state / 'image.id').read_text().strip()
        require(re.fullmatch(r'sha256:[0-9a-f]{64}', image), 'Invalid scratch image identity')
        return image, digest


def scratch_smoke():
    from probe_runtime import qualify
    image, digest = scratch_image()
    with tempfile.TemporaryDirectory() as folder:
        qualify(image, digest, Path(folder), str(uuid.uuid4()), scratch=True)

def ready_port(process, timeout=5):
    deadline = time.monotonic() + timeout
    line = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while b'\n' not in line:
            remaining = deadline - time.monotonic()
            require(remaining > 0, 'probe readiness timed out')
            require(selector.select(remaining), 'probe readiness timed out')
            part = os.read(process.stdout.fileno(), 257 - len(line))
            require(part, 'probe exited before becoming ready')
            line.extend(part)
            require(len(line) <= 256, 'probe readiness exceeds test budget')
    match = re.fullmatch(rb'Runasmidja development probe on 127\.0\.0\.1:([0-9]+)\n', line)
    require(match is not None, 'probe reported an invalid listening address')
    port = int(match[1])
    require(0 < port <= 65535, 'probe reported an invalid listening port')
    require(process.poll() is None, 'probe exited before verification')
    return port

def stop_process(process):
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    if process.stdout is not None:
        process.stdout.close()

def native_smoke(binary):
    process = subprocess.Popen([str(binary), '0'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        port = ready_port(process)
        require(process.poll() is None, 'probe exited before verification')
        verify(port)
        require(process.poll() is None, 'probe exited during verification')
    finally:
        stop_process(process)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--container', action='store_true')
    args = parser.parse_args()
    if args.container:
        scratch_smoke()
        print('Scratch/non-root/read-only container health and rejected routes: PASS')
    else:
        subprocess.run(['cargo', 'build', '--locked', '-p', 'runasmidja-server', '--target-dir', str(ROOT / 'target')],
                       cwd=ROOT, timeout=180, check=True)
        native_smoke(ROOT / 'target/debug/runasmidja-server')
        print('Native loopback health and rejected routes: PASS')

if __name__ == '__main__':
    main()
