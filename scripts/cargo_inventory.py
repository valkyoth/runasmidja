"""Cross-check the Cargo inventory before atomic publication."""
import os
import stat
import tempfile
import tomllib
from pathlib import Path
from custody import sync_parent
from freshness_sources import ci_tools
from inventory_privacy import reject_private_paths
from process_limits import run_bounded
from sbom_privacy import MAX_PUBLIC_SBOM, load_canonical_sbom, custody_directory, validate_inventory
from strict_json import parse_json

ROOT = Path(__file__).resolve().parents[1]
NAME = 'runasmidja.cdx.json'


def verify(report, root=ROOT):
    """Match the reviewed cargo-sbom 1.5 layout including the workspace group."""
    validate_inventory(report)
    packages = tomllib.loads((root / 'Cargo.lock').read_text())['package']
    tools = ci_tools((root / 'scripts/ci-tools.lock').read_text())
    metadata = report['metadata']
    if (report['specVersion'] != '1.5' or
            metadata['tools'] != [{'name': 'cargo-sbom', 'version': tools['cargo-sbom'][0]}]):
        raise ValueError('Unreviewed Rust inventory tool or format')
    workspace = metadata['component']['components']
    def key(item):
        return item['name'], item['version']

    def indexed(items):
        result = {key(item): item for item in items}
        if len(result) != len(items):
            raise ValueError('Ambiguous Rust package inventory')
        return result

    locked, local, deps = indexed(packages), indexed(workspace), indexed(report['components'])
    if (set(local) != {key(p) for p in packages if 'source' not in p}
            or set(local) | set(deps) != set(locked)
            or any(local[k] != deps[k] for k in local.keys() & deps.keys())):
        raise ValueError('Rust package inventory differs from Cargo.lock')
    records = {**local, **deps}
    references = {}
    for package, item in records.items():
        ref = item.get('bom-ref')
        if (not isinstance(ref, str) or not ref.strip() or ref in references
                or (package in local and item.get('licenses') != [{'expression': 'EUPL-1.2'}])):
            raise ValueError('Rust package reference or license mismatch')
        references[ref] = package

    def reference(label):
        # Cargo adds a version to dependency labels when names alone are ambiguous.
        fields = label.split()
        targets = [i['bom-ref'] for (name, version), i in records.items()
                   if fields[0] == name and (len(fields) == 1 or fields[1] == version)]
        if len(targets) != 1:
            raise ValueError('Unresolved Cargo.lock dependency')
        return targets[0]

    expected = {records[key(p)]['bom-ref']: sorted(reference(n) for n in p['dependencies'])
                for p in packages if p.get('dependencies')}
    actual = {row['ref']: sorted(row['dependsOn']) for row in report['dependencies']}
    if actual != expected or len(actual) != len(report['dependencies']):
        raise ValueError('Rust inventory dependency edges differ from Cargo.lock')
    if set(deps) != {references[ref] for group in expected.values() for ref in group}:
        raise ValueError('Conflicting Rust dependency inventory')
    reject_private_paths(report, root)


def check(root=ROOT):
    with custody_directory(root / 'sbom') as directory:
        verify(load_canonical_sbom(NAME, directory), root)


def generate(root=ROOT):
    raw = run_bounded('cargo', 'sbom', '--output-format', 'cyclone_dx_json_1_5',
                      '--project-directory', str(root), binary=True, output_limit=MAX_PUBLIC_SBOM,
                      timeout=180, env={**os.environ, 'CARGO_NET_OFFLINE': 'true'}).stdout
    verify(parse_json(raw), root)
    publish(root / 'sbom' / NAME, raw)


def publish(target, raw):
    """Atomically publish already validated inventory bytes."""
    with custody_directory(target.parent):
        if target.exists() or target.is_symlink():
            info = target.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_uid != os.getuid() or info.st_mode & 0o022):
                raise ValueError('Unsafe Rust inventory destination')
        # The previous review evidence stays intact on failed, interrupted or
        # malformed generation. Never open the public destination for writing.
        with tempfile.TemporaryDirectory(dir=target.parent) as stage:
            path = Path(stage) / NAME
            with path.open('xb') as handle:
                handle.write(raw)
                os.fchmod(handle.fileno(), 0o644)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(path, target)
            sync_parent(target)


if __name__ == '__main__':
    generate()
