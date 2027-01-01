#!/usr/bin/env python3
"""Install reviewed image tooling locally; no system package changes."""
import hashlib
import json
import os
import stat
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from process_limits import run_bounded
from openbao_lock import artifact_lock
from custody import sync_parent

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / '.local/tools'


def download(url, digest):
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read(150 * 1024 * 1024 + 1)
    if len(data) > 150 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError('Image tool artifact digest/size rejected')
    return data


def install():
    TOOLS.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = TOOLS.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise RuntimeError('Tool directory custody rejected')
    with artifact_lock(TOOLS / '.install', exclusive=True), tempfile.TemporaryDirectory(dir=TOOLS) as directory:
        pins = json.loads((ROOT / 'scripts/image-tools.lock.json').read_text())
        stage(Path(directory), pins)
        # Neither an interrupted download nor a rejected signature replaces a tool.
        # Each rename replaces the directory entry without following a target link.
        for name in ('cosign', 'trivy'):
            os.replace(Path(directory) / name, TOOLS / name)
        sync_parent(TOOLS / 'trivy')
    print('Pinned Cosign/Trivy and scanner publisher signature verified.')


def stage(directory, pins):
    cosign = directory / 'cosign'
    cosign.write_bytes(download(pins['cosign']['url'], pins['cosign']['binary_sha256']))
    cosign.chmod(0o700)
    archive = directory / 'trivy.tar.gz'
    archive.write_bytes(download(pins['trivy']['url'], pins['trivy']['archive_sha256']))
    bundle = directory / 'trivy.sigstore.json'
    bundle.write_bytes(download(pins['trivy']['signature_url'], pins['trivy']['signature_sha256']))
    run_bounded(str(cosign), 'verify-blob', '--bundle', str(bundle),
                '--certificate-identity-regexp', pins['trivy']['identity_regex'],
                '--certificate-oidc-issuer', 'https://token.actions.githubusercontent.com', str(archive))
    with tarfile.open(archive, mode='r:gz') as source:
        member = source.getmember('trivy')
        if not member.isfile() or member.size > 256 * 1024 * 1024:
            raise RuntimeError('Scanner archive member rejected')
        binary = source.extractfile(member).read(256 * 1024 * 1024 + 1)
    if hashlib.sha256(binary).hexdigest() != pins['trivy']['binary_sha256']:
        raise RuntimeError('Scanner extracted binary digest rejected')
    trivy = directory / 'trivy'
    trivy.write_bytes(binary)
    trivy.chmod(0o700)


if __name__ == '__main__':
    install()
