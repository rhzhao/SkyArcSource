"""Recover the office/deco roof frames from the compiled city. Run after eras.rebuild."""
from pathlib import Path
from math import hypot, atan2
from struct import unpack_from, iter_unpack, pack
from zlib import decompress
import json

root = Path(__file__).resolve().parents[1] / 'assets'
stream = decompress((root / 'district-era.bin').read_bytes())
magic, _, _, batches, paved, edges = unpack_from('<6I', stream)
assert magic == 0x43545931
offset = 24 + 28 * paved + 4 * edges
records = []
# The retrofit includes its own roof. The earlier catalogue adds metal
# frames only to the unconverted offices and hotels with a compatible slab.
replaced = {tuple(q) for q in json.loads((root/'eras.json').read_text())['centres']}
for batch in range(batches):
    verts, indices, count = unpack_from('<3I', stream, offset)
    offset += 12 + 12 * verts + 4 * indices
    end = offset + 52 * count
    if verts == 8 and indices == 36:
        for pose in iter_unpack('<12f4B', memoryview(stream)[offset:end]):
            # Commercial box template: 5.7 m shopfront podium above the
            # 22.84 m street slab, plus a 90 cm cornice on the roof.
            x, y, z = pose[9:12]
            width, height, depth = (hypot(*pose[i:i+3]) for i in (0, 3, 6))
            if ((round(x,2),round(z,2)) not in replaced and pose[-1] in (1, 4) and abs(y - height * .5 - 28.54) < .01
                    and height > 55 and width > 21 and depth > 18):
                yaw = atan2(-pose[2], pose[0])
                records.append(pack('<7f', x, y + height * .5 + .9, z, yaw,
                                    width, depth, float(pose[-1])))
    offset = end
assert offset == len(stream) and 0 < len(records) <= 75
(root / 'civic_towers.bin').write_bytes(b''.join(records))
print(f'{len(records)} office and art deco roof frames')
