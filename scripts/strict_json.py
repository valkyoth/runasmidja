"""Decode already bounded UTF-8 data with unambiguous fields and finite numbers."""
import json
import math


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError('Non-standard JSON constant')


def finite_float(value):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError('Non-finite JSON number')
    return parsed


def require_unicode_scalars(document):
    # Iterator frames avoid copying wide objects/arrays into a second worklist.
    pending = [iter((document,))]
    while pending:
        try:
            value = next(pending[-1])
        except StopIteration:
            pending.pop()
            continue
        if isinstance(value, str):
            value.encode('utf-8', errors='strict')
        elif isinstance(value, dict):
            pending.append(iter(value.keys()))
            pending.append(iter(value.values()))
        elif isinstance(value, list):
            pending.append(iter(value))
    return document


def parse_json(content):
    # Text input prevents Python's bytes-based UTF-16/32 autodetection. A UTF-8
    # BOM is rejected by the JSON decoder, rather than silently stripped.
    if isinstance(content, bytes):
        content = content.decode('utf-8')
    if not isinstance(content, str):
        raise ValueError('Expected JSON bytes or text')
    document = json.loads(content, object_pairs_hook=unique_object,
                          parse_constant=reject_constant, parse_float=finite_float)
    return require_unicode_scalars(document)
