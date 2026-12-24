"""GB219 R3: reference and diagnostic readbacks from one retained Trace."""
from collections import Counter
import struct

ROW = struct.Struct('<12I')
MISS = 0xffffffff


def audit(raw, reference, n, *, trace_gen, frame, count, require_table=False):
    if not (0 < n <= 1 << 24 and 0 < trace_gen <= MISS and 0 < frame <= MISS
            and 0 < count <= MISS and len(raw) == count * ROW.size == len(reference)):
        raise ValueError('invalid generation, primitive count or unpaired/truncated rows')
    def f32(x):
        return struct.unpack('<f',struct.pack('<f',x))[0]
    counts = Counter(no_table_hits=0)
    for i, (row, ref) in enumerate(zip(ROW.iter_unpack(raw), ROW.iter_unpack(reference))):
        first, t0, other, flags, winner, t, material, lane = row[:8]
        if row[8:] != (trace_gen, trace_gen, frame, n):
            raise ValueError(f'row {i}: mismatched Trace, recording generation, frame or AS count')
        if lane != i or ref[:4] != (0, 0, 0, 0) or row[4:] != ref[4:]:
            raise ValueError(f'row {i}: reference winner, distance, material, stamp or sequence mismatch')
        if any(k != MISS and k >= n for k in (first, other, winner)) or flags & ~31:
            raise ValueError(f'row {i}: invalid primitive id, table, generation or flags')
        counts['rays'] += 1
        if first == MISS:
            if row[:5] != (MISS, 0, MISS, 0, MISS) or material != 0 or not 0<t<0x7f800000:
                raise ValueError(f'row {i}: inconsistent miss')
            counts['miss'] += 1
            continue
        if winner == MISS or (flags & 3) == 3 or other == first or not (
                0 < t <= t0 < 0x7f800000):
            raise ValueError(f'row {i}: inconsistent hit')
        # Distances must fit the same lower bound as the glass query. Round
        # both the 2 mm operand and subtraction to the original float width.
        first_t, final_t=struct.unpack('<ff',struct.pack('<II',t0,t))
        if final_t < max(f32(0.11), f32(first_t-f32(0.002))):
            raise ValueError(f'row {i}: winner outside recheck interval')
        if not flags & 4:
            if require_table or flags & 3:
                raise ValueError(f'row {i}: required proof missing')
            counts['no_table_hits'] += 1
        if bool(flags & 8) != (first != winner) or bool(flags & 16) != (t0 != t):
            raise ValueError(f'row {i}: inconsistent change flags')
        if winner != first and (other == MISS or other > winner or (t == t0 and winner > first)):
            raise ValueError(f'row {i}: inconsistent winner ordering')
        counts['hits'] += 1
        counts['id_changes'] += int(first != winner)
        counts['distance_changes'] += int(t0 != t)
        if flags & 3:
            counts['whole' if flags & 1 else 'inset'] += 1
            if other != MISS or first != winner or t0 != t:
                raise ValueError(f'row {i}: false exclusion or same-ID distance changed')
    if counts['no_table_hits'] not in (0, counts['hits']):
        raise ValueError('mixed proof presence within one Trace')
    return dict(counts)
