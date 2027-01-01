"""Factual compatibility records. No reference descriptions, examples or run methods."""
import json
import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath

from reference_snapshots import SELECTED, TESTS, digest


def compact(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def rows(data):
    return '[\n' + ',\n'.join('  ' + compact(item) for item in data) + '\n]\n'


def identity(path):
    return 'cc.' + PurePosixPath(path).stem


def node_name(path):
    stem = PurePosixPath(path).stem
    return stem if re.match(r'[A-Z0-9]{2}', stem) or stem == 'Return' else stem[0].lower() + stem[1:]


def choice(item):
    if not isinstance(item, dict) or 'value' not in item:
        return item
    # Preserve the label and bind the actual editable preset without republishing data tables.
    return {'name': item['name'], 'preset_sha256': digest(compact(item['value']).encode())}


def argument(number, raw):
    result = {'position': number, **{k: v for k, v in raw.items() if k != 'value'}}
    if 'value' not in raw:
        result['default'] = {'kind': 'absent'}
        return result
    value = raw['value']
    kind = raw['type']
    if isinstance(value, list):
        result['choices'] = [choice(item) for item in value]
        if kind in ('populateOption', 'populateMultiOption'):
            result['default'] = {'kind': 'preset control'}
            return result
        selectable = [x for x in result['choices'] if not (
            kind == 'option' and isinstance(x, str) and x.startswith('[') and x.endswith(']'))]
        index = result.get('defaultIndex', 0)
        if type(index) is not int or not 0 <= index < len(selectable):
            raise ValueError('Missing default choice')
        value = selectable[index]
        if kind == 'argSelector':
            value = value['name']
        result['default'] = {'kind': 'selection', 'index': index, 'item': value}
    elif kind == 'toggleString' and not (isinstance(value, dict) and 'sha256' in value):
        if not isinstance(value, dict):
            value = {'option': result['toggleValues'][0], 'string': value}
        result['default'] = {'kind': 'toggle', 'item': value}
    else:
        result['default'] = {'kind': 'reference' if isinstance(value, dict) else 'literal',
                             'item': value}
    return result


def catalogue(snapshot):
    membership = defaultdict(list)
    for category in snapshot['categories']:
        for name in category['ops']:
            membership[name].append(category['name'])
    source = snapshot['ops']
    names = {op['name']: identity(p) for p, op in source.items()}
    if len(names) != len(source) or set(names) != set(membership):
        raise ValueError('Ambiguous or unmatched categories')
    tests, references = [], defaultdict(set)
    for path, group in sorted(snapshot['tests'].items()):
        examples = []
        for recipe in group:
            ids = [names[name] for name in recipe['steps']]
            examples.append([recipe['position'], ids])
            for op in ids:
                references[op].add(PurePosixPath(path).stem)
        tests.append({'suite': PurePosixPath(path).stem, 'recipes': examples})
    result = []
    for path, op in sorted(source.items()):
        op_id = identity(path)
        fields = {k: v for k, v in op.items() if k not in ('config', 'name')}
        record = {
            'id': op_id, 'name': op['name'], 'path': path,
            'sha256': snapshot['hashes'][path], 'registry': fields,
            'node_alias': node_name(path), 'node_excluded': PurePosixPath(path).stem in snapshot['excluded'],
            'categories': membership[op['name']],
            'arguments': [argument(i, item) for i, item in enumerate(op['config'])],
            'suites': sorted(references[op_id]), 'status': 'not_assessed', 'parity': 'gap',
            'required': ['browser_local', 'native'], 'verified': [],
        }
        result.append(record)
    return result, tests


def manifest(snapshot, ops, suites):
    stats = {k: snapshot[k] for k in ('tag', 'tag_object', 'commit', 'archive', 'license')}
    stats.update(files=len(snapshot['hashes']), operations=len(ops),
                 categories=[x['name'] for x in snapshot['categories']],
                 memberships=sum(len(o['categories']) for o in ops),
                 arguments=sum(len(o['arguments']) for o in ops),
                 argument_types=dict(Counter(a['type'] for o in ops for a in o['arguments'])),
                 node_exclusions=snapshot['excluded'], suites=len(suites),
                 recipes=sum(len(t['recipes']) for t in suites),
                 with_recipe=sum(bool(o['suites']) for o in ops))
    return stats


def group(path):
    if not path.startswith('src/core/operations/'):
        return 'support'
    return 'operations-a-k' if PurePosixPath(path).stem[0].lower() <= 'k' else 'operations-l-z'


def render(base, current):
    files, snapshots = {}, {}
    for snapshot in (base, current):
        tag = snapshot['tag']
        ops, suites = catalogue(snapshot)
        snapshots[tag] = manifest(snapshot, ops, suites)
        for part in ('operations-a-k', 'operations-l-z', 'support'):
            files[f'{tag}-{part}.sha256'] = ''.join(
                h + '  ' + p + '\n' for p, h in sorted(snapshot['hashes'].items()) if group(p) == part)
    before, after = base['ops'], current['ops']
    names = set(before) | set(after)
    if any(before[p] != after[p] for p in set(before) & set(after)):
        raise ValueError('Changed argument or operation metadata needs explicit reconciliation')
    def delta(k, a, b):
        return sorted(p for p in set(a[k]) | set(b[k]) if a[k].get(p) != b[k].get(p))

    files['captures.json'] = json.dumps({
        'schema': 1, 'source': 'https://github.com/gchq/CyberChef', 'selected': SELECTED,
        'snapshots': snapshots, 'changed_files': delta('hashes', base, current),
        'added': sorted(identity(p) for p in names - set(before)),
        'removed': sorted(identity(p) for p in names - set(after)),
        'configuration_changes': [],
    }, ensure_ascii=False, indent=2, sort_keys=True) + '\n'
    for label, half in [('a-k', True), ('l-z', False)]:
        files[f'operations-{label}.json'] = rows(item for item in ops if (item['id'][3].lower() <= 'k') == half)
    files['recipes.json'] = rows(suites)
    # Store only replaced historical records. The remaining records are shared.
    prior, old_suites = catalogue(base)
    unchanged = {compact(o) for o in ops}
    files['prior-operations.json'] = rows(o for o in prior if compact(o) not in unchanged)
    changed_tests = set(delta('tests', base, current))
    files['prior-recipes.json'] = rows(o for o in old_suites if TESTS + o['suite'] + '.mjs' in changed_tests)
    return {key: value.encode('utf-8') for key, value in files.items()}
