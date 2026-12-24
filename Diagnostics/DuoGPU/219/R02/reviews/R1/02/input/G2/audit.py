"""Read one G-B replay result set. Without a paired reference, no acceptance."""
from collections import Counter
import struct

ROW = struct.Struct('<8I')
MISS = 0xffffffff


def audit(raw, reference, n):
    if not (0 < n <= 1 << 24) or not raw or len(raw) % ROW.size or len(raw) != len(reference):
        raise ValueError('invalid primitive count or unpaired/truncated rows')
    counts = Counter()
    for i, (row, ref) in enumerate(zip(ROW.iter_unpack(raw), ROW.iter_unpack(reference))):
        first, t0, other, flags, winner, t, material, lane = row
        if lane != i or ref[:4] != (0, 0, 0, 0) or row[4:] != ref[4:]:
            raise ValueError(f'row {i}: reference winner, distance, material or sequence mismatch')
        if any(k != MISS and k >= n for k in (first, other, winner)) or flags & ~31:
            raise ValueError(f'row {i}: invalid primitive id or flags')
        counts['rays'] += 1
        if first == MISS:
            if row[:5] != (MISS, 0, MISS, 0, MISS) or material != 0:
                raise ValueError(f'row {i}: inconsistent miss')
            counts['miss'] += 1
            continue
        if winner == MISS or not flags & 4 or (flags & 3) == 3 or other == first:
            raise ValueError(f'row {i}: missing table or inconsistent hit')
        if bool(flags & 8) != (first != winner) or bool(flags & 16) != (t0 != t):
            raise ValueError(f'row {i}: inconsistent change flags')
        if winner != first and other == MISS:
            raise ValueError(f'row {i}: changed ID with no foreign candidate')
        counts['hits'] += 1
        counts['id_changes'] += int(first != winner)
        counts['distance_changes'] += int(t0 != t)
        if flags & 3:
            counts['whole' if flags & 1 else 'inset'] += 1
            if other != MISS or first != winner or t0 != t:
                raise ValueError(f'row {i}: false exclusion or same-ID distance changed')
    return dict(counts)
