#!/usr/bin/env python3
"""Offline verification of the factual baseline and its separate coverage gaps."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath
import re

from reference_catalogue import identity, node_name, group
from reference_snapshots import BASE, SELECTED, TAGS, OPERATIONS, TESTS, OUT, ROOT, digest, selected
from strict_json import parse_json

# Only a reviewed recapture may change the baseline. Later execution evidence is separate.
FROZEN = '062c3bb94403ea676e2286cd45d3a0e2c06044546bead983820e63eba4077a58'
PARTS = ('operations-a-k', 'operations-l-z', 'support')
JSON_FILES = ('captures', 'operations-a-k', 'operations-l-z', 'prior-operations',
              'prior-recipes', 'recipes', 'workbench')


def require(ok, label):
    if not ok:
        raise ValueError('Reference mismatch: ' + label)


def load(directory):
    parsed, fingerprint = {}, ''
    for pattern in ('*.json', '*.sha256'):
        for path in sorted(directory.glob(pattern)):
            require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 2**21,
                    'regular bounded files')
            raw = path.read_bytes()
            fingerprint += digest(raw) + '  ' + path.name + '\n'
            if pattern == '*.json':
                parsed[path.stem] = parse_json(raw)
            else:
                parsed[path.stem] = raw.decode('utf-8').splitlines()
    require(set(parsed) == set(JSON_FILES) | {t + '-' + p for t in TAGS for p in PARTS}, 'capture set')
    return parsed, digest(fingerprint.encode())


def inventory(data, tag):
    info = data['captures']['snapshots'][tag]
    require((info['tag_object'], info['commit'], info['archive']) == TAGS[tag], 'immutable pins')
    require(info['tag'] == tag and info['license'] == 'Apache-2.0', 'version and license')
    hashes = {}
    for part in PARTS:
        for line in data[tag + '-' + part]:
            sha, path = line.split('  ', 1)
            require(re.fullmatch('[0-9a-f]{64}', sha) and selected(path) and group(path) == part and
                    path not in hashes and str(PurePosixPath(path)) == path and '..' not in path.split('/'),
                    'source path')
            hashes[path] = sha
    require(len(hashes) == info['files'] and 'LICENSE' in hashes, 'source count')
    return hashes


def check_rows(info, hashes, operations, recipes):
    ids, names, aliases, arguments, membership = set(), set(), set(), Counter(), Counter()
    paths = {p for p in hashes if p.startswith(OPERATIONS) and p.endswith('.mjs')}
    require(len(operations) == len(paths) == info['operations'], 'operation count')
    for item in operations:
        path, op = item['path'], item['id']
        require(path in paths and identity(path) == op and item['sha256'] == hashes[path], 'operation identity')
        require(op not in ids and item['name'] not in names and item['node_alias'] not in aliases, 'unique aliases')
        require(item['node_alias'] == node_name(path) and item['node_excluded'] is
                (PurePosixPath(path).stem in info['node_exclusions']), 'Node availability')
        ids.add(op)
        names.add(item['name'])
        aliases.add(item['node_alias'])
        require(item['status'] == 'not_assessed' and item['parity'] == 'gap' and
                item['verified'] == [] and item['required'] == ['browser_local', 'native'], 'unsupported credit')
        require(item['categories'] and set(item['categories']) <= set(info['categories']), 'unmatched category')
        membership.update(item['categories'])
        require(all(item['registry'].get(k) for k in ('module', 'inputType', 'outputType')), 'registry fields')
        for n, arg in enumerate(item['arguments']):
            require(arg['position'] == n and isinstance(arg['name'], str) and
                    arg.get('default', {}).get('kind') in
                    ('absent', 'literal', 'selection', 'toggle', 'reference', 'preset control'), 'argument metadata')
            arguments[arg['type']] += 1
    require(membership.total() == info['memberships'], 'category memberships')
    require(arguments.total() == info['arguments'] and dict(arguments) == info['argument_types'], 'argument counts')
    expected = {PurePosixPath(p).stem for p in hashes if p.startswith(TESTS) and p.endswith('.mjs')}
    require(len(recipes) == len(expected) == info['suites'] and
            {r['suite'] for r in recipes} == expected, 'test file coverage')
    links, count = defaultdict(set), 0
    for suite in recipes:
        previous = -1
        for position, steps in suite['recipes']:
            require(type(position) is int and position > previous and set(steps) <= ids, 'recipe steps')
            previous = position
            count += 1
            for op in steps:
                links[op].add(suite['suite'])
    require(count == info['recipes'] and len(links) == info['with_recipe'], 'recipe counts')
    require(all(sorted(links[o['id']]) == o['suites'] for o in operations), 'suite links')


def validate(data):
    reference = data['captures']
    require(reference['schema'] == 1 and reference['selected'] == SELECTED, 'selection')
    base, current = inventory(data, BASE), inventory(data, SELECTED)
    changed = sorted(p for p in base.keys() | current.keys() if base.get(p) != current.get(p))
    require(changed == reference['changed_files'] and reference['configuration_changes'] == [] and
            reference['added'] == ['cc.ParseX509CertificateBundles'] and not reference['removed'], 'deltas')
    rows = data['operations-a-k'] + data['operations-l-z']
    check_rows(reference['snapshots'][SELECTED], current, rows, data['recipes'])
    prior = {item['id']: item for item in rows if item['id'] not in reference['added']}
    prior.update({item['id']: item for item in data['prior-operations']})
    suites = {r['suite']: r for r in data['recipes'] if TESTS + r['suite'] + '.mjs' in base}
    suites.update({r['suite']: r for r in data['prior-recipes']})
    check_rows(reference['snapshots'][BASE], base, list(prior.values()), list(suites.values()))
    owners = {r['version'] for file in (ROOT / 'docs/roadmap').glob('phase-*.json')
              for r in parse_json(file.read_bytes())}
    features = data['workbench']
    require(len(features) == len({row['id'] for row in features}) == 27 and all(
        row['source'] in current and row['parity'] == 'gap' and row['owner'] in owners
        for row in features), 'workbench ownership')
    return rows


def check(directory=OUT):
    data, fingerprint = load(directory)
    rows = validate(data)
    require(fingerprint == FROZEN, 'reviewed content')
    license_file = directory / 'LICENSE-APACHE-2.0'
    require(not license_file.is_symlink() and license_file.stat().st_size == 11357 and
            digest(license_file.read_bytes()) == inventory(data, SELECTED)['LICENSE'], 'license')
    return data, rows


if __name__ == '__main__':
    data, items = check()
    info = data['captures']['snapshots'][SELECTED]
    for key, total in (('operations', len(items)), ('arguments', info['arguments']),
                       ('recipe declarations', info['recipes']), ('workbench features', len(data['workbench'])),
                       ('target pairs', sum(len(item['required']) for item in items))):
        print(f'{key}: {total} tracked, 0 verified by this baseline')
