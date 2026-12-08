"""Read-only bounded Kenshi .mod inventory; format from pinned OpenConstructionSet.

No engine/mod loading and no writer. Preserve file offsets and exact raw record hashes
so a later translation can prove that non-display fields and references stay intact.
Source: OcsReader.cs 5fffdc4a..., OcsWriter.cs 5e4bccd6..., Item.cs c74c2e8b...
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct


class FormatError(ValueError):
    pass


class Reader:
    def __init__(self, data: bytes):
        if len(data) > 64 * 1024 * 1024:
            raise FormatError("Input exceeds bounded mod size")
        self.data, self.pos = data, 0

    def take(self, n: int) -> bytes:
        if n < 0 or self.pos + n > len(self.data):
            raise FormatError(f"Truncated/negative value at {self.pos}: {n}")
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def unpack(self, fmt):
        return struct.unpack('<' + fmt, self.take(struct.calcsize('<' + fmt)))[0]

    def i32(self): return self.unpack('i')
    def u32(self): return self.unpack('I')
    def u8(self): return self.unpack('B')

    def count(self, limit=1_000_000):
        n = self.i32()
        if not 0 <= n <= limit:
            raise FormatError(f"Invalid count {n} at {self.pos - 4}")
        return n

    def string(self):
        start = self.pos
        n = self.count(4 * 1024 * 1024)
        try:
            text = self.take(n).decode('utf-8', errors='strict')
        except UnicodeDecodeError as e:
            raise FormatError(f"Invalid UTF-8 at {start}") from e
        return {'text': text, 'start': start, 'end': self.pos}

    def scalar(self, size):
        # Raw bits retain NaN payloads, signed zero, numeric types and vectors exactly.
        return self.take(size).hex()

    def header(self, kind):
        end = self.pos + 4 + self.count(4 * 1024 * 1024) if kind == 17 else None
        if end is not None and end > len(self.data):
            raise FormatError('Header outside input')
        h = {'version': self.i32()}
        for key in ('author', 'description', 'dependencies', 'references'):
            h[key] = self.string()
        if end is not None and self.pos < end:
            h['save_count'], h['last_merge'] = self.u32(), self.u32()
            h['merge_entries'] = [[self.string(), self.u32(), self.u32()]
                                  for _ in range(self.u8())]
        if end is not None and self.pos < end:
            h['delete_requests'] = [[self.string(), self.u32(), self.string()]
                                   for _ in range(self.u8())]
        if end is not None:
            if self.pos > end:
                raise FormatError('Header overrun')
            h['unknown_tail_hex'] = self.take(end - self.pos).hex()
        return h

    def record(self, index, kind):
        start = self.pos
        prefix, item_type, item_id = self.i32(), self.i32(), self.i32()
        name, string_id, save_data = self.string(), self.string(), self.u32()
        values = []
        for value_type, size in [('bool', 1), ('float', 4), ('int', 4),
                                 ('vec3', 12), ('vec4', 16), ('string', None),
                                 ('file', None)]:
            for _ in range(self.count()):
                key = self.string()
                value = self.string() if size is None else self.scalar(size)
                values.append({'type': value_type, 'key': key, 'value': value})
        references = []
        for _ in range(self.count()):
            key = self.string()
            refs = [[self.string(), self.i32(), self.i32(), self.i32()]
                    for _ in range(self.count())]
            references.append({'key': key, 'references': refs})
        instances = []
        for _ in range(self.count()):
            instances.append({'id': self.string(), 'target': self.string(),
                              'position_hex': self.scalar(12),
                              'rotation_wxyz_hex': self.scalar(16),
                              'states': [self.string() for _ in range(self.count())]})
        # Author OcsReader treats this as instance count OR length and ignores it.
        # Observed Workshop mods use zero; retain all bounds and EOF checks.
        if kind in (16, 17) and prefix not in (0, self.pos - start):
            raise FormatError(f"Record {index} length mismatch: {prefix} vs {self.pos-start}")
        return {'index': index, 'start': start, 'end': self.pos,
                'raw_sha256': hashlib.sha256(self.data[start:self.pos]).hexdigest(),
                'length_prefix': prefix, 'type': item_type, 'id': item_id,
                'name': name, 'string_id': string_id, 'save_data': save_data,
                'values': values, 'references': references, 'instances': instances}


def inventory(data: bytes):
    r = Reader(data)
    kind = r.i32()
    if kind not in (15, 16, 17):
        raise FormatError(f"Unsupported file type {kind}")
    header = r.header(kind) if kind in (16, 17) else None
    last_id, count = r.i32(), r.count(100_000)
    records = [r.record(i, kind) for i in range(count)]
    if r.pos != len(data):
        raise FormatError(f"Trailing bytes: {len(data) - r.pos}")
    ids = [(x['type'], x['string_id']['text']) for x in records]
    if len(set(ids)) != len(ids):
        raise FormatError('Duplicate type/stringID records')
    return {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data),
            'file_type': kind, 'header': header, 'last_id': last_id,
            'record_count': count, 'records': records, 'target_code_executed': False}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('input', type=Path)
    p.add_argument('--sha256', required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    b = args.input.read_bytes()
    if hashlib.sha256(b).hexdigest() != args.sha256:
        raise FormatError('Input SHA mismatch')
    result = inventory(b)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({k: result[k] for k in ('sha256', 'bytes', 'record_count')}))


if __name__ == '__main__':
    main()
