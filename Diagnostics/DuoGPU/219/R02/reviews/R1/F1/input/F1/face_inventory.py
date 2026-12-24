"""Read-only atlas face inventory, keyed by the frozen packet and face ordinal.

Each source face deterministically maps to the row (packet, material). This
checks data selection, not screen coverage, live object IDs or frame state.
"""
import csv
from pathlib import Path
import re
import struct
import sys
import zlib
from verify import A1, sha

SRC = A1.parent / 'src218'
UNPACK = struct.Struct('<6B3f').unpack_from


def family(k):
    if k in (0, 61):
        return 'bond'
    if 38 <= k <= 45 or k == 64:
        return 'brick' if k == 40 else 'wall'
    if k in (46, 48, 65, 66, 67):
        return 'paving'
    if k in (6, 7, 11, 12, 19):
        return 'roof'
    if 54 <= k <= 58 or k == 60:
        return 'kovik'
    if k in (47, 53):
        return 'lamp'
    return 'original'


def scan(blob):
    # Match world/kovik.rs append_city. Header + 3/4 vertices + optional
    # road payload. At each ID retain one source witness, never rewrite it.
    decoder = zlib.decompressobj()
    buf = decoder.decompress(blob, 1 << 20)
    magic, faces, vertices, indices = struct.unpack_from('<8s3I', buf)
    assert magic == b'KOVIK005'
    nv = ni = 0
    table = {}
    pos = 20
    for i in range(faces):
        if len(buf) - pos < 66:
            buf = buf[pos:] + decoder.decompress(decoder.unconsumed_tail, 1 << 20)
            pos = 0
        n, lod, k, r, g, b, x, y, z = UNPACK(buf, pos)
        assert n in (3, 4) and lod <= 3 and k <= 127
        nv += n
        ni += (n - 2) * 3
        pos += 6 + 12 * n + (12 if 24 <= k <= 27 else 0)
        if k not in table:
            table[k] = [0, 0, 0, i, lod, x, y, z, '']
        row = table[k]
        row[0] += 1
        row[1] += n - 2
        if 1434. <= x <= 1534. and -3025. <= z <= -2925.:
            row[2] += 1
            if row[8] == '':
                row[8] = i
    assert vertices == nv and indices == ni
    return table


def main():
    index = A1.parent / '218.sha256'
    assert sha(index.read_bytes()) == '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'
    hashes = {path: digest for digest, path in
              (line.split(None, 1) for line in index.read_text().splitlines())}

    def frozen(rel):
        data = (SRC / rel).read_bytes()
        assert sha(data) == hashes[rel]
        return data

    src = frozen('graphics/src/world/kovik.rs').decode()
    layers = re.findall(r'district!\("(atlas\d+)", "(\d+)"\)', src)
    assert [int(key) for _, key in layers] == list(range(1, 9))
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['packet', 'packet_sha256', 'material', 'nominal_path', 'faces', 'triangles',
                  'first_vertex_in_dome_box', 'example_face_index_0', 'detail', 'x', 'y', 'z',
                  'dome_example_face_index_0'])
    for layer, packet in layers:
        key = f'graphics/assets/{layer}/{packet}'
        frozen(key + '.lights')
        data = frozen(key + '.z')
        for k, counts in sorted(scan(data).items()):
            out.writerow([key + '.z', hashes[key + '.z'], k, family(k), *counts])


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use python3 -B face_inventory.py with assertions enabled')
    main()
