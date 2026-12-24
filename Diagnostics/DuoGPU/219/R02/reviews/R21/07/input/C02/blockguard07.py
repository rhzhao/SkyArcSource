"""07 C02 R13 PROPOSAL (default OFF): town_sun street-header addressing guard.
No top-level side effects; pure text transform; reads and writes no file.
NOT executed (static round). See PROPOSAL-blocks768.md for the FP32 argument.

block_guard(lib, enabled=False) -> str
  enabled False: returns `lib` unchanged (the same object). A is untouched.
  enabled True : inside town_sun only, exactly once each
    1. after the cell line: const bool cellOk07 = l07_block_cell_ok(p_24.xz, cell_1);
    2. the street-header read happens only when cellOk07 (no index 768 is ever formed
       into a load);
    3. the height early-out requires cellOk07;
    4. if the C02 domain gate is present, it becomes (cellOk07 && l07_site_open(...)),
       so a position without a legal cell takes the ORIGINAL hardware city_query.
  Inserts the helper l07_block_cell_ok once before town_sun.
  Order (M2): after S5 and the zero-weight gate, before C02 check_site (S5 anchors the
  original height early-out line). Anchor drift or double application raises.
"""

HEAD = 'float town_sun(\n'
CELL = ('    metal::uint2 cell_1 = static_cast<metal::uint2>((p_24.xz + metal::float2(24576.0)) / '
        'metal::float2(64.0));\n')
READ = '    float _e30 = blocks[cell_1.x + (768u * cell_1.y)].z;\n'
EARLY_HEIGHT = '    if (p_24.y >= (static_cast<float>(packed_1) - 8.0)) {\n'
GATE = 'l07_site_open(o07, _e57, g.optics.x, dist_5)'

OK_LINE = '    const bool cellOk07 = l07_block_cell_ok(p_24.xz, cell_1);\n'
GUARDED_READ = ('    float _e30 = 0.0;\n'
                '    if (cellOk07) {\n'
                '        _e30 = blocks[cell_1.x + (768u * cell_1.y)].z;\n'
                '    }\n')
GUARDED_EARLY = '    if (cellOk07 && (p_24.y >= (static_cast<float>(packed_1) - 8.0))) {\n'
GUARDED_GATE = '(cellOk07 && ' + GATE + ')'

HELPER = (
    '// ---- C02 R13 block guard (proposal, default off) ----\n'
    '// A legal street-header cell: both xz components finite on bits (the original\n'
    '// |xz| < 24576 filter does not reject NaN) and both cell indices < 768. At\n'
    '// x or z = 24575.998046875 (largest f32 below 24576) the original expression\n'
    '// (p + 24576) / 64 rounds to exactly 768.0 (ties-to-even), i.e. one past the row.\n'
    'inline bool l07_block_cell_ok(metal::float2 xz, metal::uint2 cell) {\n'
    '    const metal::uint2 e = as_type<metal::uint2>(xz) & metal::uint2(0x7f800000u);\n'
    '    return metal::all(e != metal::uint2(0x7f800000u)) && metal::all(cell < metal::uint2(768u));\n'
    '}\n'
    '// ---- end C02 R13 block guard ----\n')


def _body_span(lib):
    if lib.count(HEAD) != 1:
        raise RuntimeError('C02 block_guard: town_sun not found exactly once')
    start = lib.index(HEAD)
    end = lib.find('\n}\n', start)
    if end < 0:
        raise RuntimeError('C02 block_guard: town_sun has no end')
    return start, end


def block_guard(lib, enabled=False):
    if not enabled:
        return lib
    if not isinstance(lib, str):
        raise TypeError('C02 block_guard: lib must be str')
    if 'l07_block_cell_ok' in lib or 'cellOk07' in lib:
        raise RuntimeError('C02 block_guard: already applied')
    start, end = _body_span(lib)
    body = lib[start:end]
    for anchor in (CELL, READ, EARLY_HEIGHT):
        if body.count(anchor) != 1:
            raise RuntimeError('C02 block_guard: anchor drift: %r' % anchor[:60])
    if not body.index(CELL) < body.index(READ) < body.index(EARLY_HEIGHT):
        raise RuntimeError('C02 block_guard: cell / read / early-out order changed')
    gates = body.count(GATE)
    if gates > 1:
        raise RuntimeError('C02 block_guard: more than one C02 domain gate')
    new = body.replace(CELL, CELL + OK_LINE, 1)
    new = new.replace(READ, GUARDED_READ, 1)
    new = new.replace(EARLY_HEIGHT, GUARDED_EARLY, 1)
    if gates == 1:
        new = new.replace(GATE, GUARDED_GATE, 1)
    # post-conditions inside town_sun: one guarded read, no unguarded header read left,
    # one guarded early-out, the gate (if any) guarded exactly once
    if (new.count(GUARDED_READ) != 1 or READ in new or new.count(GUARDED_EARLY) != 1
            or EARLY_HEIGHT in new or new.count(GUARDED_GATE) != gates):
        raise RuntimeError('C02 block_guard: post-condition failed')
    return lib[:start] + HELPER + new + lib[end:]
