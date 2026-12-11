#!/usr/bin/env python3
"""Build 33 Russian catalogue corrections from the exact author release.

Creates a new staging directory only. Does not run an executable, install a
plugin, change game settings, access saves or communicate over the network.
"""
import argparse
import ast
import gettext
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import zipfile

ARCHIVE_SHA = '02245ec39c3a33872579e5d48067619223dfaa63d12b5329aa92d97532a46d6b'
PO_SHA = '5d104495b23d610faab98e8c7b4f0cd361c3eeda168910dd3468c2cd57621066'
POT_SHA = 'b2d5c7e6e41c5abc25aeb1ad1209c1ca3d76b2e92f87c8ba6084189285cb6801'
RECIPE_SHA = '3170790ed92e04bbedcc1660740abd3917644fc1c0f51984f42b66c61ff66296'
PO_PATH = 'install/RE_Kenshi/locale/ru_RU/LC_MESSAGES/re_kenshi.po'
POT_PATH = 'install/RE_Kenshi/locale/en_GB/LC_MESSAGES/re_kenshi.pot'
MO_PATH = 'install/RE_Kenshi/locale/ru_RU/LC_MESSAGES/re_kenshi.mo'


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def clean_path(path):
    path = Path(os.path.abspath(path))
    for item in (path, *path.parents):
        if os.path.lexists(item):
            mode = item.lstat().st_mode
            need(not stat.S_ISLNK(mode), 'Symlink refused')
            need(not getattr(item, 'is_junction', lambda: False)(), 'Junction refused')
    return path


def read_stable(path, maximum):
    path = clean_path(path)
    before = path.stat()
    need(stat.S_ISREG(before.st_mode) and before.st_size <= maximum, 'Input type or size refused')
    data = path.read_bytes()
    after = path.stat()
    need((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
         == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), 'Input changed while reading')
    need(len(data) == before.st_size, 'Incomplete read')
    return data


def parse_po(raw, template=False):
    """Strict singular-only parser for these two pinned catalogues."""
    lines = raw.decode('utf-8-sig').splitlines(keepends=True)
    messages, spans = {}, {}
    current = {'msgid': '', 'msgstr': ''}
    field, active, begin, end, fuzzy = None, False, None, None, False

    def flush():
        if active:
            need(not fuzzy or (template and current['msgid'] == ''), 'Fuzzy translated message refused')
            need(current['msgid'] not in messages and begin is not None, 'Duplicate/incomplete entry')
            messages[current['msgid']] = current['msgstr']
            spans[current['msgid']] = (begin, end)

    for index, raw_line in enumerate([*lines, '\n']):
        line = raw_line.rstrip('\r\n')
        if line.startswith('#'):
            if line.startswith('#,') and 'fuzzy' in [flag.strip() for flag in line[2:].split(',')]:
                fuzzy = True
            continue
        if not line.strip():
            flush()
            current = {'msgid': '', 'msgstr': ''}
            field, active, begin, end, fuzzy = None, False, None, None, False
            continue
        if line.startswith('msgid '):
            need(not active, 'Missing entry separator')
            field, active = 'msgid', True
            value = ast.literal_eval(line[6:])
        elif line.startswith('msgstr '):
            need(active and begin is None, 'Unexpected msgstr')
            field, begin, end = 'msgstr', index, index + 1
            value = ast.literal_eval(line[7:])
        elif line.startswith('"'):
            need(active and field is not None, 'Detached continuation')
            value = ast.literal_eval(line)
            if field == 'msgstr':
                end = index + 1
        else:
            raise ValueError('Unreviewed PO syntax')
        need(type(value) is str, 'Non-string PO token')
        current[field] += value
    return messages, spans, lines


def compile_mo(messages):
    pairs = sorted((key.encode('utf-8'), value.encode('utf-8')) for key, value in messages.items())
    count = len(pairs)
    original_offset = 28 + count * 16
    original_blob = b''.join(key + b'\0' for key, value in pairs)
    translated_offset = original_offset + len(original_blob)
    originals, translated, translated_blob = [], [], []
    for key, value in pairs:
        originals.append((len(key), original_offset))
        translated.append((len(value), translated_offset))
        original_offset += len(key) + 1
        translated_offset += len(value) + 1
        translated_blob.append(value + b'\0')
    header = struct.pack('<7I', 0x950412de, 0, count, 28, 28 + count * 8, 0, 0)
    return (header + b''.join(struct.pack('<2I', *row) for row in originals + translated)
            + original_blob + b''.join(translated_blob))


def prepare(archive, recipe_raw):
    need(len(archive) == 21811276 and sha(archive) == ARCHIVE_SHA, 'Exact author archive required')
    need(sha(recipe_raw) == RECIPE_SHA, 'Recipe differs from reviewed 33-entry patch')
    recipe = json.loads(recipe_raw)
    changes = recipe['translations']
    need(recipe['schema'] == 1 and len(changes) == 33, 'Patch scope differs')
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        need(len(bundle.namelist()) == 75 and len(set(bundle.namelist())) == 75, 'Archive entries differ')
        source, template, old_mo = (bundle.read(p) for p in (PO_PATH, POT_PATH, MO_PATH))
    need(sha(source) == PO_SHA and sha(template) == POT_SHA, 'Source catalogue differs')
    before, spans, lines = parse_po(source)
    expected_keys, _, _ = parse_po(template, template=True)
    need(len(before) == 79 and before.keys() == expected_keys.keys(), 'Expected 78 keyed messages and header')
    need(set(changes) <= before.keys() and '' not in changes, 'Unknown patch key')
    after = dict(before)
    replacements = []
    for key, value in changes.items():
        need(type(value) is str and value.strip() and value != before[key], 'Empty/unchanged correction')
        need(re.search('[А-Яа-яЁё]', value) and '\0' not in value, 'Invalid Russian value')
        need(key.count('\n') == value.count('\n'), 'Newline count differs')
        need(key.startswith('\n') == value.startswith('\n'), 'Leading newline differs')
        need(key.endswith(' ') == value.endswith(' '), 'Trailing delimiter differs')
        need(key.count('(') == value.count('(') and key.count('[') == value.count('['), 'Fragment punctuation differs')
        need(re.findall(r'%[a-zA-Z]|\{[^{}]+\}', key) == re.findall(r'%[a-zA-Z]|\{[^{}]+\}', value), 'Substitution token differs')
        start, end = spans[key]
        newline = '\r\n' if lines[start].endswith('\r\n') else '\n'
        replacements.append((start, end, 'msgstr ' + json.dumps(value, ensure_ascii=False) + newline))
        after[key] = value
    patched = lines[:]
    for start, end, replacement in sorted(replacements, reverse=True):
        patched[start:end] = [replacement]
    output_po = ''.join(patched).encode('utf-8')
    parsed, _, _ = parse_po(output_po)
    need(parsed == after, 'Patched PO round-trip differs')
    mo = compile_mo(after)
    loaded = gettext.GNUTranslations(io.BytesIO(mo))
    need(all(loaded.gettext(key) == value for key, value in after.items() if key), 'GNU MO parser round-trip differs')
    previous = gettext.GNUTranslations(io.BytesIO(old_mo))
    old_mo_mismatches = [key for key, value in before.items() if key and previous.gettext(key) != value]
    report = {'schema': 1, 'version': 'RE_Kenshi 0.3.5', 'upstream_archive_sha256': ARCHIVE_SHA,
              'source_po_sha256': PO_SHA, 'source_template_sha256': POT_SHA, 'recipe_sha256': RECIPE_SHA,
              'template_keys': 78, 'translated_keys': 78, 'corrected_keys': 33, 'unchanged_keys': 45,
              'original_mo_mismatches_against_po': old_mo_mismatches,
              'po_sha256': sha(output_po), 'mo_sha256': sha(mo), 'po_bytes': len(output_po), 'mo_bytes': len(mo),
              'gnu_translation_roundtrip': True, 'installed': False, 'native_verified': False,
              'full_game_translation_claimed': False, 'executable_or_settings_changed': False}
    return output_po, mo, report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = clean_path(args.output)
    need(output.parent.is_dir() and not os.path.lexists(output), 'New staging directory required')
    for parent in (output, *output.parents):
        need(not any((parent / name).exists() for name in ('kenshi_x64.exe', 'kenshi_GOG_x64.exe', 'Plugins_x64.cfg')),
             'Preparation inside a game installation refused')
    archive = read_stable(args.archive, 21811276)
    recipe_path = Path(__file__).resolve().parent / 'ru-fixes.json'
    recipe = read_stable(recipe_path, 16384)
    po, mo, report = prepare(archive, recipe)
    need(read_stable(args.archive, 21811276) == archive and read_stable(recipe_path, 16384) == recipe,
         'Input changed during build')
    output.mkdir()
    for name, raw in [('re_kenshi.po', po), ('re_kenshi.mo', mo),
                      ('CANDIDATE.json', (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))]:
        with (output / name).open('xb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        need((output / name).read_bytes() == raw, 'Output readback differs')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
