"""07 C02 R13/R22 PROPOSAL (default OFF): town_sun street-header addressing guard.
The ONE isolated candidate (N07-R13-09); never a baseline protection. No top-level side
effects; pure text transform; reads and writes no file. NOT executed (static rounds).
See PROPOSAL-blocks768.md for the FP32 argument.

R22 (J07-R13): the legality test now runs on the float quotient BEFORE any float->uint
conversion, so NaN / Inf / negative / >= 768.0 never reach static_cast (that cast is
undefined for them). One integer compare on bits: all(as_type<uint2>(q07) < 768.0f bits).

block_guard(lib, enabled=False) -> str
  enabled False: returns `lib` unchanged (the same object). A is untouched.
  enabled True : inside town_sun only, exactly once each
    1. the cell line becomes: q07 = (p_24.xz + 24576) / 64 (same expression),
       cellOk07 = all(bits(q07) < 0x44400000u), cell_1 = cellOk07 ? uint2(q07) : 0;
    2. the street-header read happens only when cellOk07;
    3. the height early-out requires cellOk07;
    4. if the C02 domain gate is present, it becomes (cellOk07 && l07_site_open(...)),
       so a position without a legal cell takes the ORIGINAL hardware city_query.
  For a legal cell every value is bit-identical to A (same quotient, same cast).
  Order (M2): after S5 and the zero-weight gate, before C02 check_site (S5 anchors the
  original height early-out line). Anchor drift or double application raises.
"""

HEAD = 'float town_sun(\n'
CELL = ('    metal::uint2 cell_1 = static_cast<metal::uint2>((p_24.xz + metal::float2(24576.0)) / '
        'metal::float2(64.0));\n')
READ = '    float _e30 = blocks[cell_1.x + (768u * cell_1.y)].z;\n'
EARLY_HEIGHT = '    if (p_24.y >= (static_cast<float>(packed_1) - 8.0)) {\n'
GATE = 'l07_site_open(o07, _e57, g.optics.x, dist_5)'

# 768.0f = 1.5 * 2^9 -> exponent 136 (0x88), mantissa 0x400000 -> bits 0x44400000.
GUARDED_CELL = (
    '    // C02 R22 block guard (proposal, default off): legal cell decided on the float\n'
    '    // quotient before any conversion; NaN / Inf / negative / >= 768 never cast.\n'
    '    const metal::float2 q07 = (p_24.xz + metal::float2(24576.0)) / metal::float2(64.0);\n'
    '    const bool cellOk07 = metal::all(as_type<metal::uint2>(q07) < metal::uint2(0x44400000u));\n'
    '    metal::uint2 cell_1 = cellOk07 ? static_cast<metal::uint2>(q07) : metal::uint2(0u);\n')
GUARDED_READ = ('    float _e30 = 0.0;\n'
                '    if (cellOk07) {\n'
                '        _e30 = blocks[cell_1.x + (768u * cell_1.y)].z;\n'
                '    }\n')
GUARDED_EARLY = '    if (cellOk07 && (p_24.y >= (static_cast<float>(packed_1) - 8.0))) {\n'
GUARDED_GATE = '(cellOk07 && ' + GATE + ')'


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
    if 'cellOk07' in lib or 'q07' in lib or 'l07_block_cell_ok' in lib:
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
    new = body.replace(CELL, GUARDED_CELL, 1)
    new = new.replace(READ, GUARDED_READ, 1)
    new = new.replace(EARLY_HEIGHT, GUARDED_EARLY, 1)
    if gates == 1:
        new = new.replace(GATE, GUARDED_GATE, 1)
    # post-conditions inside town_sun: the unguarded cast, read and early-out are gone
    if (new.count(GUARDED_CELL) != 1 or CELL in new or new.count(GUARDED_READ) != 1 or READ in new
            or new.count(GUARDED_EARLY) != 1 or EARLY_HEIGHT in new or new.count(GUARDED_GATE) != gates):
        raise RuntimeError('C02 block_guard: post-condition failed')
    return lib[:start] + new + lib[end:]
