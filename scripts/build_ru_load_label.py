#!/usr/bin/env python3
"""Build a private load-dialog Russian patch from the pinned Kenshi R9 UI97 payload."""

import argparse
import gettext
import hashlib
from io import BytesIO
import json
from pathlib import Path
import struct
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

PO = 'game/locale/ru_RU/LC_MESSAGES/main.po'
MO = 'game/locale/ru_RU/LC_MESSAGES/main.mo'
PROFILE = 'profile.json'
BASE = {
    PO: (429913, '9dfdcfd162ef247ef46a5e70808cddaeb2f8fd9499c9f316b38b71d06c529a88'),
    MO: (263425, '94ad5b04e932e825a00d4c7952f0d1bb11d6c33d2a4b0740d61942b666960bff'),
    PROFILE: (3089792, '9bdaca08170d46bc8ece163a81a3c7158b892917755a25e715bf3a078d45dcfd'),
}
LABEL = 'Reset squad positions'
WARNING = (
    'One of your squads has somehow loaded off the map, reload your game with '
    '[reset positions] selected to recover your missing squads'
)
OLD_LABEL = 'Сброс позиции отряда'
NEW_LABEL = 'Сброс позиций'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_source(archive):
    with ZipFile(archive) as transfer:
        if transfer.getinfo('payload.zip').file_size != 1018658:
            raise ValueError('Unexpected UI97 payload size')
        data = transfer.read('payload.zip')
    with ZipFile(BytesIO(data)) as payload:
        if payload.namelist() != list(BASE):
            raise ValueError('Unexpected UI97 payload members')
        for name, (size, _) in BASE.items():
            if payload.getinfo(name).file_size != size:
                raise ValueError(f'Unexpected UI97 source size for {name}')
        return {name: payload.read(name) for name in BASE}


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected exactly one occurrence of {old!r}')
    return text.replace(old, new)


def update_mo(source, replacements):
    magic, revision, count, originals, translations = struct.unpack_from('<5I', source)
    if (magic, revision) != (gettext.GNUTranslations.LE_MAGIC, 0):
        raise ValueError('Unexpected compiled gettext format')

    result = bytearray(source)
    pending = {key.encode('utf-8'): value.encode('utf-8') for key, value in replacements.items()}
    for index in range(count):
        size, offset = struct.unpack_from('<2I', source, originals + 8 * index)
        key = source[offset:offset + size]
        if key not in pending:
            continue
        entry = translations + 8 * index
        size, offset = struct.unpack_from('<2I', source, entry)
        replacement = pending.pop(key)
        if len(replacement) > size:
            raise ValueError('Replacement cannot fit without moving another compiled entry')
        # Keep all other string offsets and the original MO tables.
        result[offset:offset + size] = replacement.ljust(size, b'\0')
        struct.pack_into('<I', result, entry, len(replacement))
    if pending:
        raise ValueError('Expected translations are missing from the compiled catalog')
    return bytes(result)


def build(source):
    if set(source) != set(BASE):
        raise ValueError('Unexpected UI97 input files')
    for name, (size, expected_hash) in BASE.items():
        data = source[name]
        if len(data) != size or sha256(data) != expected_hash:
            raise ValueError(f'Unexpected UI97 source bytes for {name}')

    original_catalog = gettext.GNUTranslations(BytesIO(source[MO]))
    if original_catalog.gettext(LABEL) != OLD_LABEL:
        raise ValueError('Unexpected original load-dialog label')
    old_reference = f'[{OLD_LABEL.lower()}]'
    new_reference = f'[{NEW_LABEL}]'
    warning = replace_once(original_catalog.gettext(WARNING), old_reference, new_reference)
    po = replace_once(source[PO].decode('utf-8'), f'msgstr "{OLD_LABEL}"', f'msgstr "{NEW_LABEL}"')
    candidate = {
        PO: replace_once(po, old_reference, new_reference).encode('utf-8'),
        MO: update_mo(source[MO], {LABEL: NEW_LABEL, WARNING: warning}),
    }

    profile = json.loads(source[PROFILE])
    changed_pins = set()
    for item in profile['critical_files']:
        name = item['path']
        if name in candidate:
            if item['sha256'] != BASE[name][1] or name in changed_pins:
                raise ValueError(f'Unexpected profile pin for {name}')
            item['sha256'] = sha256(candidate[name])
            changed_pins.add(name)
    if changed_pins != candidate.keys():
        raise ValueError('Missing locale pin in the profile manifest')
    candidate[PROFILE] = (json.dumps(profile, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    return candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Pinned kenshi-ui97-r1-transfer.zip')
    parser.add_argument('output', type=Path, help='New private candidate ZIP')
    args = parser.parse_args()
    candidate = build(read_source(args.source))
    data = BytesIO()
    with ZipFile(data, 'w') as archive:
        for name, content in candidate.items():
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    output = data.getvalue()
    with args.output.open('xb') as stream:
        stream.write(output)
    print(json.dumps({'status': 'PRIVATE_LOAD_LABEL_CANDIDATE', 'bytes': len(output), 'sha256': sha256(output)}))


if __name__ == '__main__':
    main()
