#!/usr/bin/env python3
"""Exercise the application contract from outside the product workspace."""
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from cargo_policy import ROOT, compiler_environment
from process_limits import run_bounded
from strict_json import parse_json

EXAMPLES = ROOT / 'docs/api/examples-v1.json'
SEARCH = ROOT / 'docs/api/search-v1.json'
MAX = 2**64 - 1


def decimal(raw):
    if (not isinstance(raw, str) or not re.fullmatch(r'0|[1-9][0-9]{0,19}', raw)
            or int(raw) > MAX):
        raise ValueError('Noncanonical offset')
    return int(raw)


def expected(data):
    if set(data) != {'recipe', 'plan', 'errors', 'artifacts'}:
        raise ValueError('Invalid fixture set')
    recipe, plan = data['recipe'], data['plan']
    if (set(recipe) != {'schema', 'operation', 'revision'} or
            set(plan) != set(recipe) | {'upload', 'persist', 'inputLimit', 'outputLimit', 'deadlineMs'}
            or any(type(recipe[k]) is not int or recipe[k] != 1 for k in ('schema', 'revision'))
            or any(type(plan[k]) is not type(v) or plan[k] != v for k, v in recipe.items())
            or recipe['operation'] != 'hex.decode' or plan['upload'] is not False
            or plan['persist'] is not False or type(plan['deadlineMs']) is not int):
        raise ValueError('Invalid recipe or plan')
    if data['errors'] != [{'code': 'approval_required'}, {'code': 'invalid_digit', 'offset': '2'},
                          {'code': 'missing_digit', 'offset': '8'}]:
        raise ValueError('Unexpected problem')
    rows = [f"{plan['schema']} {plan['operation']} {plan['revision']} false false "
            f"{decimal(plan['inputLimit'])} {decimal(plan['outputLimit'])} {plan['deadlineMs']}"]
    commands, starts = [], set()
    for ref in data['artifacts']:
        if (set(ref) != {'schema', 'artifact', 'generation', 'offset', 'length'}
                or type(ref['schema']) is not int or ref['schema'] != 1
                or type(ref['generation']) is not int or ref['generation'] != 2 or ref['artifact'] != 'sample-a'):
            raise ValueError('Bad reference')
        offset, length = decimal(ref['offset']), decimal(ref['length'])
        if offset + length > MAX or offset in starts:
            raise ValueError('Invalid or duplicate span')
        starts.add(offset)
        commands.append(f'{offset} {length}')
        rows.append(f"sample-a 2 {offset} {length} {offset + length}")
    if starts != {0, 2**32-1, 2**32, 2**53-1, 2**53, 2**53+1, MAX-1, MAX}:
        raise ValueError('Missing boundary')
    return '\n'.join(commands), rows


def search_rows(data):
    """Match the closed public search examples, including exact JSON types."""
    if set(data) != {'first', 'more', 'page', 'profiles', 'local'}:
        raise ValueError('Bad search fixtures')
    first, more, page, local = (data[key] for key in ('first', 'more', 'page', 'local'))
    if (set(first) != {'schema', 'query', 'limit'} or set(more) != set(first) | {'cursor'}
            or set(page) != {'schema', 'hits', 'next'}
            or set(local) != {'operation', 'revision', 'query'}
            or type(local['revision']) is not int or local['revision'] != 1
            or not all(isinstance(s, str) for s in (first['query'], more['query'], more['cursor'],
                                                    page['next'], local['operation'], local['query']))
            or not isinstance(data['profiles'], list) or len(data['profiles']) != 2
            or any(type(r['schema']) is not int or r['schema'] != 1 for r in (first, more, page))
            or any(type(r['limit']) is not int or r['limit'] != 1 for r in (first, more))
            or first['query'] != more['query'] or more['cursor'] != page['next']
            or not re.fullmatch('[a-zA-Z0-9_-]{32}', page['next'])
            or page['hits'] != [{'id': str(2**53 + 1), 'kind': 'recipe',
                                 'revision': str(MAX), 'title': 'Demo title'}]):
        raise ValueError('Unexpected search inventory')
    rows = [f"{local['query']} {local['operation']} {local['revision']} "
            f"{more['query']} {more['limit']} {more['cursor']}"]
    for profile in data['profiles']:
        if (set(profile) != {'ranking', 'freshness', 'syntax', 'typoTolerance'}
                or profile['typoTolerance'] is not False
                or not all(isinstance(profile[k], str) for k in ('ranking', 'freshness', 'syntax'))):
            raise ValueError('Unexpected search capabilities')
        rows.append(f"{profile['ranking']} {profile['freshness']} {profile['syntax']} false")
    return rows


def exercise():
    payload, rows = expected(parse_json(EXAMPLES.read_bytes()))
    rows[1:1] = search_rows(parse_json(SEARCH.read_bytes()))
    env = compiler_environment()
    for name in ('RUSTFLAGS', 'CARGO_ENCODED_RUSTFLAGS', 'RUSTC_WRAPPER', 'RUSTC_WORKSPACE_WRAPPER'):
        env.pop(name, None)
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        for file in ('main.rs', 'lib.rs'):
            shutil.copyfile(ROOT / 'tests/clients' / file, path / file)
        manifest = path / 'Cargo.toml'
        manifest.write_text('[workspace]\n[package]\nname="independent-client"\nversion="0.0.0"\n'
                            'edition="2024"\npublish=false\n[lib]\npath="lib.rs"\n'
                            '[[bin]]\nname="check-client"\npath="main.rs"\n'
                            '[dependencies]\nrunasmidja={default-features=false, path=' +
                            json.dumps(str(ROOT / 'crates/runasmidja')) + '}\n')
        flags = ('--offline', '--manifest-path', manifest, '--target-dir', path / 'target')
        run_bounded('cargo', 'check', *flags, '--lib', '--target', 'thumbv7em-none-eabihf',
                    '--target', 'wasm32-unknown-unknown', env=env)
        run_bounded('cargo', 'clippy', *flags, '--all-targets', '--', '-D', 'warnings', env=env)
        run_bounded('cargo', 'build', *flags, '--locked', env=env)
        output = run_bounded(path / 'target/debug/check-client', data=payload, timeout=5).stdout
        if output.splitlines() != rows:
            raise RuntimeError('Client does not match v1 fixtures')


if __name__ == '__main__':
    os.chdir(ROOT)
    exercise()
    print('Independent Rust client, portable builds and native v1 examples passed')
    print(run_bounded('node', 'tests/clients/check.mjs', timeout=10).stdout.strip())
