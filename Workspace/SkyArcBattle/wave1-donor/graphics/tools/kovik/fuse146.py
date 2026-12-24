"""Keep only the buildings that survive the union of all seven Build 145 edits."""
from pathlib import Path
import struct
import zlib


def fuse(directory):
    packets = zlib.decompress((directory / 'base.z').read_bytes())
    def read(offset):
        return struct.unpack_from('<I', packets, offset)[0]
    cursor = 4
    surviving = None
    for _ in range(read(0)):
        mask = read(cursor)
        cursor += 4
        start = cursor
        for stride in (44, 4, 48, 48, 16, 44, 16):
            cursor += 4 + stride * read(cursor)
        if not mask:
            assert surviving is None
            surviving = packets[start:cursor]
    assert cursor == len(packets) and surviving
    (directory / 'fused.z').write_bytes(zlib.compress(surviving, 4))


if __name__ == '__main__':
    fuse(Path(__file__).resolve().parents[2] / 'assets/atlas145')
