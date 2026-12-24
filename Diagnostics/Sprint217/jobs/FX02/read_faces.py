"""Small subset of frozen D04 faces, streamed in the original packet order."""
from pathlib import Path
import csv
import hashlib
import struct
import zlib

HERE = Path(__file__).resolve().parent
D = HERE.parents[1]
A = D / "stock/frozen"
D04 = A / "graphics/assets/atlas152/04.z"
D04_HASH = "e646221ff2cb3c0fc541119a8e9abba20f51ab53e25bc3f6cb925fa5ba84ff9a"
INDEX = D / "jobs/NORAroofs/east.csv"


def sampled_roofs():
    with INDEX.open() as stream:
        wanted = {int(r["peak_face"]): r for r in csv.DictReader(stream)}
    assert len(wanted) == 24
    digest = hashlib.sha256()
    inflater = zlib.decompressobj()
    tail = b""
    i = -1
    roofs = {}
    with D04.open("rb") as stream:
        while chunk := stream.read(65536):
            digest.update(chunk)
            if len(roofs) == len(wanted):
                continue
            data = tail + inflater.decompress(chunk)
            start = 0
            if i < 0:
                magic, n, _, _ = struct.unpack_from("<8sIII", data)
                assert magic == b"KOVIK005" and n > max(wanted)
                start, i = 20, 0
            end = len(data) - 66  # 6-byte header, up to 4 vectors, optional ribbon vector.
            while start <= end and i <= max(wanted):
                nv, k = data[start], data[start + 2]
                if i in wanted:
                    row = wanted[i]
                    detail = data[start + 1]
                    assert nv in (3, 4) and detail <= 3
                    vertices = tuple(struct.unpack_from("<3f", data, start + 6 + j * 12)
                                     for j in range(nv))
                    peak = vertices[int(row["vertex"])]
                    assert all(abs(x - float(row[field])) < 1.e-5
                               for x, field in zip(peak, ("peak_x", "top_y", "peak_z")))
                    roofs[row["id"]] = (i, detail, k, vertices, float(row["proxy_y"]))
                start += 6 + 12 * nv + 12 * int(24 <= k <= 27)
                i += 1
            tail = data[start:]
    assert digest.hexdigest() == D04_HASH and len(roofs) == len(wanted)
    return roofs


if __name__ == "__main__":
    for key, row in sampled_roofs().items():
        print(key, *row)
