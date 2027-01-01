"""Check the optional host graph and render its all-target CycloneDX lock inventory."""
import argparse
import json
import re
import tomllib
from pathlib import Path
from urllib.parse import quote

from cargo_inventory import publish
from cargo_policy import metadata
from inventory_privacy import reject_private_paths
from sbom_privacy import custody_directory, load_canonical_sbom, validate_inventory
from strict_json import parse_json

ROOT = Path(__file__).resolve().parents[1]
NAME = 'hosted.cdx.json'
REGISTRY = 'registry+https://github.com/rust-lang/crates.io-index'
ADAPTER = 'runasmidja-openbao'
SDK_FEATURES = ['kv2', 'rustls-tls', 'token']
PORTS = 'runasmidja-ports'


def toml(path):
    return tomllib.loads(path.read_text())


def require(condition):
    if not condition:
        raise ValueError('Hosted Cargo policy or inventory drift')


def direct(root):
    """No dependency resolution or registry access on the local-only path."""
    local = toml(root / 'Cargo.toml')
    workspace = toml(root / 'hosted/Cargo.toml')
    config = workspace['workspace']
    require(set(workspace) == {'workspace', 'profile'} and config['members'] == [ADAPTER])
    require(config['resolver'] == '3' and config['package'] == local['workspace']['package'])
    require(workspace['profile'] == local['profile'] and config['lints']['rust'] ==
            {'unsafe_code': 'forbid', 'missing_docs': 'deny'})
    project = toml(root / f'hosted/{ADAPTER}/Cargo.toml')
    require(set(project) == {'package', 'lints', 'dependencies'} and project['lints'] == {'workspace': True})
    package = project['package']
    require(package['name'] == ADAPTER and package['publish'] is False
            and all(package[field] == {'workspace': True} for field in config['package']))
    upstream = parse_json((root / 'docs/upstream-lock.json').read_bytes())
    version = upstream['openbao_sdk']
    expected = {
        'openbao-sdk': {'default-features': False, 'version': '=' + version, 'features': SDK_FEATURES},
        'tokio': {'default-features': False, 'version': '=1.55.1', 'features': ['rt', 'net', 'time']},
    }
    ports = {'path': '../../crates/' + PORTS, 'default-features': False,
             'version': '=' + config['package']['version']}
    require(project['dependencies'] == {**expected, PORTS: ports})
    return {name: dep['version'][1:] for name, dep in expected.items()}


def label(package):
    return package['name'] + '@' + package['version']


def index(packages):
    by_key = {label(package): package for package in packages}
    require(len(packages) == len(by_key) and 1 <= len(by_key) <= 256)
    return by_key


def ref(key):
    return 'pkg:cargo/' + quote(key, safe='@.-_')


def graph(root):
    pins = direct(root)
    locked = index(toml(root / 'hosted/Cargo.lock')['package'])
    version = toml(root / 'Cargo.toml')['workspace']['package']['version']
    member = ADAPTER + '@' + version
    require(member in locked and set(locked[member]) == {'name', 'version', 'dependencies'})
    ports = PORTS + '@' + version
    require(ports in locked and set(locked[ports]) == {'name', 'version'})
    require(sorted(locked[member]['dependencies']) == sorted([*pins, PORTS]))
    for name, pin in pins.items():
        require(name + '@' + pin in locked)
    aliases = {}
    for key, package in locked.items():
        if key not in (member, ports):
            require(package['source'] == REGISTRY and re.fullmatch('[a-f0-9]{64}', package['checksum']))
        name = package['name']
        aliases[name] = key if name not in aliases else None
        aliases[name + ' ' + package['version']] = key
    edges = {}
    for key, package in locked.items():
        children = [aliases[dep] for dep in package.get('dependencies', [])]
        require(None not in children and len(children) == len(set(children)))
        edges[key] = sorted(children)
    return locked, edges, member


def properties(features, roles):
    return [{'name': 'runasmidja:cargo:features', 'value': ','.join(sorted(features))},
            {'name': 'runasmidja:cargo:targets', 'value': ','.join(sorted(roles))}]


def report(root, data):
    locked, edges, member = graph(root)
    packages = index(data['packages'])
    require(set(packages) == set(locked))
    ids = {p['id']: label(p) for p in packages.values()}
    require(len(ids) == len(packages) and data['workspace_members'] == [packages[member]['id']])
    nodes = data['resolve']['nodes']
    require(len(nodes) == len(ids) and {n['id'] for n in nodes} == set(ids))
    components = []
    for node in sorted(nodes, key=lambda n: ids[n['id']]):
        key = ids[node['id']]
        package = packages[key]
        require(package['source'] == locked[key].get('source') and package['license'])
        require(sorted(ids[child] for child in node['dependencies']) == edges[key])
        targets = {kind for target in package['targets'] for kind in target['kind']
                   if kind in {'proc-macro', 'custom-build', 'lib', 'bin'}}
        if key == member:
            require(targets == {'lib', 'bin'} and package['publish'] == [] and not node['features']
                    and Path(package['manifest_path']).resolve() == root / f'hosted/{ADAPTER}/Cargo.toml')
        if package['name'] == PORTS:
            require(targets == {'lib'} and package['publish'] == [] and not node['features']
                    and Path(package['manifest_path']).resolve() == root / f'crates/{PORTS}/Cargo.toml')
        if package['name'] == 'openbao-sdk':
            require(sorted(node['features']) == SDK_FEATURES)
        if package['name'] == 'reqwest':
            require(set(node['features']) == {'__rustls', '__rustls-aws-lc-rs', '__tls', 'json', 'rustls'})
        component = {'name': package['name'], 'version': package['version'], 'bom-ref': ref(key),
                     'type': 'application' if key == member else 'library',
                     'licenses': [{'expression': package['license']}],
                     'properties': properties(node['features'], targets)}
        if 'source' in locked[key]:
            component['purl'] = ref(key)
            component['hashes'] = [{'alg': 'SHA-256', 'content': locked[key]['checksum']}]
        components.append(component)
    return inventory(components, edges, member)


def inventory(components, edges, member):
    # Include build dependencies, proc macros, inactive targets and leaves.
    return {'bomFormat': 'CycloneDX', 'specVersion': '1.5', 'version': 1,
            'metadata': {'component': {'type': 'application', 'name': 'runasmidja-hosted',
                                       'version': member.split('@')[1]}},
            'components': components, 'dependencies': [
                {'ref': ref(key), 'dependsOn': [ref(child) for child in edges[key]]}
                for key in sorted(edges)]}


def verify(document, root=ROOT):
    validate_inventory(document)
    reject_private_paths(document, root)
    locked, edges, member = graph(root)
    components = index(document['components'])
    require(list(components) == sorted(locked))
    for key, row in components.items():
        require(row['bom-ref'] == ref(key))
        if 'source' not in locked[key]:
            require('hashes' not in row and 'purl' not in row)
            require(row['licenses'] == [{'expression': 'EUPL-1.2'}])
        else:
            require(row['purl'] == ref(key) and row['hashes'] ==
                    [{'alg': 'SHA-256', 'content': locked[key]['checksum']}])
        if row['name'] == 'openbao-sdk':
            require(row['properties'][0] == properties(SDK_FEATURES, [])[0])
    require(document == inventory(document['components'], edges, member))


def check(root=ROOT):
    with custody_directory(root / 'sbom') as folder:
        document = load_canonical_sbom(NAME, folder)
    verify(document, root)
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='stage inventory changes for manual review')
    options = parser.parse_args()
    generated = report(ROOT, metadata(ROOT / 'hosted', '--all-features'))
    verify(generated)
    if options.write:
        publish(ROOT / 'sbom' / NAME, (json.dumps(generated, indent=2) + '\n').encode())
    require(check() == generated)
    print(f"Hosted Cargo metadata, feature review and {len(generated['components'])} components agree")


if __name__ == '__main__':
    main()
