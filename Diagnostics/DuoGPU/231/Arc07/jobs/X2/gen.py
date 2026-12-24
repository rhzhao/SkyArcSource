"""Make tmp/f_cpu.inc (F closure for the CPU harness) and out/x2_<lib>.metal (F + X2 entry points)."""
import re, sys, hashlib
from pathlib import Path
import source as S
H = Path(__file__).resolve().parent

def cpp(t):
    t = re.sub(r'(?<![\w.])((?:\d+\.\d*(?:[eE][+-]?\d+)?)|(?:\d+[eE][+-]?\d+))(?![\w.])', r'\1f', t)
    t = re.sub(r'device type_15 const&', 'const metal::float4*', t)
    t = re.sub(r'static_cast<(metal::(?:float|int|uint)\d)>\(', r'metal::cv<\1>(', t)
    t = re.sub(r'metal::((?:float|int|uint)\d(?:x\d)?)\(', r'metal::mk\1(', t)
    t = t.replace('constant ', 'const ')
    # Two spellings C++ lacks: as_type on int2, and indexing a braced temporary.
    t = re.sub(r'as_type<metal::uint2>\(', 'metal::cv<metal::uint2>(', t)
    t = re.sub(r'\.inner\[metal::min\(n_25, 9u\)\]', '.inner[n_25 < 9u ? n_25 : 9u]', t)
    return t

def entries(src):
    """The real MSL entry text, with stage keywords and [[attributes]] dropped."""
    io = src[src.index('struct facade_fsInput'):src.index('fragment facade_fsOutput facade_fs(')]
    t = io + (H/'x2_entries.metal').read_text()
    t = re.sub(r'\s*\[\[[^\]]*\]\]', '', t)
    return re.sub(r'^(fragment|vertex) ', 'inline ', t, flags=re.M)

def make_cpu():
    src, h = S.load()
    fns = S.functions(src)
    names = S.closure(fns, ['f1_landscape', 'unpack_survey', 'place'])
    head = src[src.index('struct _mslBufferSizes'):src.index('\nmetal::float3 packet(')]
    f1 = 'struct F1Surface {\n    metal::float4 color;\n    bool complete;\n};\n'
    macro = '#define LOOP_IS_BOUNDED {}\n'
    body = '\n'.join(fns[n][1] for n in names)
    body = re.sub(r'#define LOOP_IS_BOUNDED.*\n', '', body)
    (H/'tmp/f_cpu.inc').write_text(cpp(head + macro + f1 + body + '\n' + S.resolve_function(fns) + entries(src)))
    return h, len(names)

OPAQUE = ['air_fs','skin_fs','deck_fs','terrain_fs','land_fs','ridge_fs','sea_fs','tree_fs','traffic_fs','facade_fs']
def others(src):
    # F's own opaque fragments, body unchanged, writing zeros to the G-buffer attachments.
    # x2_facade_fs60/24 is the control arm: F shading while the attachments are bound.
    out = []
    for n in OPAQUE:
        i = src.index(f'fragment {n}Output {n}('); body = src[i:src.index('\n}', i)+3]
        k = len(re.findall(r'\breturn\b', body))
        for b in ('60', '24'):
            t = S.once(body, f'fragment {n}Output {n}(', f'fragment X2Out{b} x2_{n}{b}(')
            t, m = re.subn(rf'return {n}Output \{{ (.*) \}};', rf'return x2_other{b}(\1);', t)
            if m != k: raise SystemExit(f'{n}: {m} of {k} returns')
            out.append(t)
    return '\n// F opaque fragments with every attachment written\n' + '\n'.join(out)

def make_msl(name):
    src, h = S.load(name)
    text = src + '\n// ---- X2 begin (F above is untouched) ----\n' + S.resolve_function(S.functions(src)) + (H/'x2_entries.metal').read_text() + others(src)
    p = H/f'out/x2_{name}.metal'
    p.write_text(text)
    return h, hashlib.sha256(text.encode()).hexdigest()

if __name__ == '__main__':
    print('cpu', *make_cpu())
    if (H/'x2_entries.metal').exists():
        for n in ('daylight', 'clear_dusk'): print(n, *make_msl(n))
