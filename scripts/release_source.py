"""Canonical SHA-256 over committed leaf modes, raw paths and raw contents."""
import hashlib
import time

from process_limits import run_bounded

MAX_FILES = 20_000
MAX_LISTING = 4 * 1024 * 1024
MAX_BLOB = 16 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024


def source_tree_sha256(root, commit):
    deadline = time.monotonic() + 120

    def read(limit, *args):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError('Source inventory deadline exceeded')
        return run_bounded('git', '--no-replace-objects', '-C', str(root), *args,
                           binary=True, timeout=min(remaining, 30), output_limit=limit).stdout

    listing = read(MAX_LISTING, 'ls-tree', '-rlz', '--full-tree', commit)
    if listing.count(b'\0') > MAX_FILES or (listing and not listing.endswith(b'\0')):
        raise ValueError('Invalid or oversized source inventory')
    entries = {}
    total = 0
    for record in listing.split(b'\0')[:-1]:
        meta, path = record.split(b'\t', 1)
        mode, kind, oid, size_field = meta.split()
        if kind != b'blob' or mode not in (b'100644', b'100755', b'120000') or path in entries:
            raise ValueError('Unsupported or duplicate tracked entry')
        size = int(size_field)
        total += size
        if not 0 <= size <= MAX_BLOB or total > MAX_TOTAL:
            raise ValueError('Source content exceeds budget')
        entries[path] = mode, oid, size

    digest = hashlib.sha256(b'runasmidja-source-tree-v1\0')
    for path in sorted(entries):
        mode, oid, size = entries[path]
        data = read(size, 'cat-file', 'blob', oid.decode('ascii'))
        if len(data) != size:
            raise ValueError('Incomplete source blob')
        for field in (mode, path, data):
            digest.update(len(field).to_bytes(8, 'big'))
            digest.update(field)
    return digest.hexdigest()
