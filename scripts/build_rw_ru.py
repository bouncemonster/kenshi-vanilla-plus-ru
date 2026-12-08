#!/usr/bin/env python3
"""Reproduce the installed RU3509 from the exact author Reactive World package.

Only a NEW output directory is written. The default verification mode builds
the translated MOD in memory and checks its installed SHA without writing it.
The game, Workshop cache and saved campaigns are never modified.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
PARSER_SHA = '553a6d2549d98a50217dcbf1968a8b630d6f0698ad63273d172cbf997c9c2914'


def need(value, message):
    if not value:
        raise RuntimeError(message)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def relative(value):
    p = PurePosixPath(value)
    need(str(p) == value and not p.is_absolute() and '..' not in p.parts
         and '\\' not in value and ':' not in value, 'Invalid source filename')
    return Path(*p.parts)


def regular(path):
    s = path.lstat()
    need(stat.S_ISREG(s.st_mode) and not path.is_symlink() and path.resolve() == path,
         'Not a canonical regular source: ' + str(path))
    return s


def checked(path, row, bound=16 * 1024**2):
    s = regular(path)
    need(s.st_size == row['bytes'] and s.st_size <= bound, 'Source size changed: ' + path.name)
    data = path.read_bytes()
    need(digest(data) == row['sha256'], 'Source SHA changed: ' + path.name)
    return data


def reader():
    path = ROOT / 'scripts/kenshi_inventory.py'
    need(digest(path.read_bytes()) == PARSER_SHA and path.resolve() == path, 'Parser changed')
    spec = importlib.util.spec_from_file_location('vanillaplus_kenshi_reader', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module; spec.loader.exec_module(module)
    return module


def reproduce(original, delta, parser):
    need(len(original) == delta['author_bytes'] and digest(original) == delta['author_sha256'],
         'Different author Reactive World revision')
    parsed = parser.inventory(original)
    need(parsed['file_type'] in (16, 17), 'Unreviewed MOD format')
    records = {(r['type'], r['string_id']['text']): r for r in parsed['records']}
    need(len(delta['entries']) == delta['changed_text_fields'] == 3509, 'RU3509 entry count changed')
    updates = []; lengths = {}; seen = set()
    for item in delta['entries']:
        key = (item['record_type'], item['string_id'])
        need(key in records, 'Translated record missing')
        record = records[key]
        need(record['id'] == item['record_id'], 'Record numeric identity changed')
        identity = key + (item['field'], item.get('key', ''))
        need(identity not in seen, 'Duplicate translated field'); seen.add(identity)
        if item['field'] == 'name':
            value = record['name']
        else:
            need(item['field'] == 'string', 'Non-display patch rejected')
            values = [x for x in record['values'] if x['type'] == 'string' and x['key']['text'] == item['key']]
            need(len(values) == 1, 'String field missing or ambiguous')
            value = values[0]['value']
        need(value['text'] == item['before'] and isinstance(item['after'], str), 'Original text differs')
        payload = item['after'].encode('utf-8')
        replacement = struct.pack('<i', len(payload)) + payload
        updates.append((value['start'], value['end'], replacement))
        lengths[key] = lengths.get(key, 0) + len(replacement) - (value['end'] - value['start'])
    for key, difference in lengths.items():
        r = records[key]
        if r['length_prefix'] != 0:
            need(r['length_prefix'] == r['end'] - r['start'], 'Unexpected record prefix')
            updates.append((r['start'], r['start'] + 4,
                            struct.pack('<i', r['length_prefix'] + difference)))
    output = []; cursor = 0
    for start, end, replacement in sorted(updates):
        need(cursor <= start < end <= len(original), 'Overlapping text replacements')
        output += [original[cursor:start], replacement]; cursor = end
    output.append(original[cursor:]); result = b''.join(output)
    need(len(result) == delta['translated_bytes'] and digest(result) == delta['translated_sha256'],
         'Rebuilt RU MOD differs from the actually installed revision')
    return result


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--author-package', required=True,
                     help='Workshop content/233860/1358096888 directory')
    group = arg.add_mutually_exclusive_group(required=True)
    group.add_argument('--verify-only', action='store_true')
    group.add_argument('--output', help='NEW complete Reactive World package directory')
    args = arg.parse_args()
    package = Path(args.author_package).expanduser().resolve(strict=True)
    need(package.is_dir(), 'Author package missing')
    manifest = json.loads((ROOT / 'manifest/reactive-world-author.json').read_text(encoding='utf-8'))
    delta_path = ROOT / 'translations/reactive-world-ru3509.json'
    checked(delta_path, manifest['translation'], 4 * 1024**2)
    delta = json.loads(delta_path.read_text(encoding='utf-8'))
    files = {}
    for current, dirs, names in os.walk(package, followlinks=False):
        current = Path(current)
        for name in dirs:
            need(not (current / name).is_symlink(), 'Author directory alias')
        for name in names:
            p = current / name; regular(p)
            files[p.relative_to(package).as_posix()] = p
    expected = {x['path']: x for x in manifest['files']}
    need(set(files) == set(expected), 'Author package file set changed')
    for name, row in expected.items():
        relative(name); checked(files[name], row)
    original = checked(files['Reactive World.mod'], expected['Reactive World.mod'])
    translated = reproduce(original, delta, reader())
    result = {'status': 'EXACT_RU3509_REPRODUCED_IN_MEMORY', 'changed_text_fields': 3509,
              'author_sha256': digest(original), 'translated_sha256': digest(translated),
              'translated_bytes': len(translated), 'game_or_saves_modified': False}
    if args.output:
        output = Path(args.output).expanduser().absolute()
        need(output.parent.resolve(strict=True) == output.parent and not os.path.lexists(output),
             'Output must be a new directory under a canonical existing parent')
        need(not output.is_relative_to(package) and not output.is_relative_to(ROOT),
             'Output must be outside source package and repository')
        output.mkdir()
        for name, row in expected.items():
            data = translated if name == 'Reactive World.mod' else checked(files[name], row)
            target = output / relative(name); target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as stream:
                stream.write(data)
            need(digest(target.read_bytes()) == digest(data), 'Output readback differs')
        result['status'] = 'NEW_RU3509_PACKAGE_CREATED_EXACT_READBACK'
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print('STOP: ' + str(error), file=sys.stderr)
        sys.exit(1)
