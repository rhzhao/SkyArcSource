"""Offline only. Read frozen input and compare local products. --emit writes this job only."""
import argparse
import csv
import difflib
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import re
import struct

import patch


HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
R = D / 'reviews/R2/F1'
P = R / 'input/F1'
V = D / 'reviews/measure'
B = D / 'baseline/A1'
LOCK = 'd5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669'
ASSIST = 'ce985fdb8cd705e00c6f9590fe94fd5436a81be8fd6fd870005acae5bbce0cb1'
PACKAGE = '844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
ARMS = {'off': 'A', 'split': 'FS', 'on': 'F'}
EXITS = ('_e2250', '_e2276', '_e2300', '_e2334', '_e2524',
         '_e2405', '_e2350', '_e2368', '_e2572', 'c_23')
LABELS = ('51', '52', '47|53', '49', '33|34|35', '38..45|rounded64',
          'rounded54..60', 'rounded32|37|63', 'upright rounded1..5 or raw31', 'albedo')
COUNTS = ('metal::dfdy(', 'metal::dfdx(', 'metal::fwidth(', '.sample(',
          '.sample_compare(', '.read(', '.intersect(', 'query.reset(',
          'query.next(', '[[', 'fog(', 'tonemap(', 'ground_radiance(',
          'night_scene(', 'building_eclipse(', 'sun_visibility(', 'facade_glass(')


def must(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def read(path):
    return path.read_bytes().decode()


def manifest(path, expected):
    text = read(path)
    must(digest(text) == expected, str(path))
    return {name: sha for sha, name in (line.split('  ', 1) for line in text.splitlines())}


def csv_text(rows):
    result = io.StringIO()
    writer = csv.writer(result, lineterminator='\n')
    writer.writerows(rows)
    return result.getvalue()


def refuse(callback, reason):
    try:
        callback()
    except ValueError:
        return reason
    raise ValueError('accepted negative control ' + reason)


def block(src, signature):
    token = '\n' + signature + '(\n'
    must(src.count(token) == 1, signature)
    start = src.index(token) + 1
    stop = src.index('\n}', start) + 2
    return src[start:stop]


def line(src, token):
    must(src.count(token) == 1, 'unique line ' + token)
    return 1 + src.count('\n', 0, src.index(token))


def audit(parent, new):
    """Canonicalize the actual scalar fields independently of patch._edits."""
    mapper = block(parent, 'metal::float4 tonemap')
    must(mapper == block(new, 'metal::float4 tonemap') and
         mapper.count('return ') == 1 and
         re.search(r'return metal::float4\(metal::clamp\(.+\), 1\.0\);\n\}$', mapper),
         'tonemap alpha')
    must('((2.51 * x_1) + metal::float3(0.03))' in mapper, 'contraction witness')
    land = block(new, 'inline metal::float4 f1_landscape')
    prologue = ['district_normal(', 'metal::fwidth(', 'at_night(', 'night_scene(',
                'flight_sun(', 'crown_sun(', 'district_shadow(', 'town_sun(',
                'building_eclipse(', 'sun_visibility(', 'f1_forward(']
    offsets = [land.index(t) for t in prologue]
    must(offsets == sorted(offsets), 'derivative and shadow order')
    normal = block(new, 'metal::float3 district_normal')
    must(normal.index('metal::dfdy(') < normal.index('metal::dfdx(') <
         normal.index('metal::cross('), 'normal orientation')
    for sig in ('fragment facade_fsOutput facade_fs', 'metal::float4 landscape',
                'fragment facade_clip_fsOutput facade_clip_fs', 'fragment land_fsOutput land_fs',
                'fragment mirror_land_fsOutput mirror_land_fs'):
        must(block(new, sig) == block(parent, sig), sig)
    must(new.count('= f1_landscape(') == 1 and new.count('= landscape(') == 4, 'entry scope')
    must(new.count('F1Surface') == 13 and new.count('valueF1') == 8, 'result escaping')
    must('struct F1Surface {\n    float red;\n    float green;\n    float blue;\n    bool complete;\n};' in new,
         'field order')
    must('if (valueF1.complete) { return metal::float4(valueF1.red, valueF1.green, valueF1.blue, 1.0); }' in land
         and 'c_23 = metal::float3(valueF1.red, valueF1.green, valueF1.blue);' in land, 'consumer')
    normalized = new.replace('// duo219 G3Scalar on\n', '// duo219 F1 on\n')
    normalized = normalized.replace('    float red;\n    float green;\n    float blue;\n    bool complete;',
                                    '    metal::float4 color;\n    bool complete;')
    normalized = normalized.replace('return metal::float4(valueF1.red, valueF1.green, valueF1.blue, 1.0);',
                                    'return valueF1.color;')
    normalized = normalized.replace('c_23 = metal::float3(valueF1.red, valueF1.green, valueF1.blue);',
                                    'c_23 = valueF1.color.xyz;')
    body = block(new, 'inline F1Surface f1_forward')
    records = re.findall(r'return F1Surface \{ (.+) \};', body)
    must(len(records) == body.count('return ') == 10, 'exit count')
    locations = []
    for i, (var, payload) in enumerate(zip(EXITS, records)):
        expected = [var + '.' + c for c in 'xyz'] + ['true' if i < 9 else 'false']
        must(payload.split(', ') == expected, 'producer ' + var)
        if i < 9:
            must(re.search(r'metal::float4 ' + var + r' = tonemap\(_e\d+\);\n +return F1Surface \{ ' +
                           re.escape(payload) + r' \};', body), 'producer alpha ' + var)
            old = var + ', true'
        else:
            old = 'metal::float4(c_23, 0.0), false'
        here = 'return F1Surface { ' + payload + ' };'
        there = 'return F1Surface { ' + old + ' };'
        locations.append([var, LABELS[i], line(parent, there), line(new, here), expected[-1]])
        normalized = normalized.replace(here, there)
    must(normalized == parent, 'non-boundary source changed')
    count = [new.count(t) for t in COUNTS]
    must(count == [parent.count(t) for t in COUNTS], 'source token inventory')
    return locations, count


def contraction():
    """Exact rational model for positive normal FP32. Each cast verifies its rounding interval."""
    def bits(value):
        return struct.unpack('>I', struct.pack('>f', float(value)))[0]

    def exact(word):
        return Fraction.from_float(struct.unpack('>f', struct.pack('>I', word))[0])

    def rnd(value):
        n = bits(value)
        v = exact(n)
        # All our numbers are strictly inside the rounding cell or a tie to even.
        for other in [exact(n - 1), exact(n + 1)]:
            gap = abs(v - value) - abs(other - value)
            must(gap < 0 or (gap == 0 and n % 2 == 0), 'nearest-even rounding')
        return v

    a, b, c, d, e, scale = [rnd(Fraction(x)) for x in ('2.51', '0.03', '2.43', '0.59', '0.14', '1.02')]
    color = Fraction(9, 1024)
    x = rnd(color * scale)
    separate = rnd(rnd(a*x) + b)
    fused = rnd(a*x + b)
    denom = rnd(rnd(x * rnd(rnd(c*x) + d)) + e)
    lhs, rhs = [rnd(rnd(x * y) / denom) for y in (separate, fused)]
    must(0 < rhs < lhs < 1 and bits(lhs) == bits(rhs) + 1, 'FMA negative control')
    return {name: '%08x' % bits(value) for name, value in (
        ('input', color), ('x', x), ('separate', separate), ('fused', fused),
        ('denominator', denom), ('tonemap_separate', lhs), ('tonemap_fused', rhs))}


def payload_cases():
    # Opaque words only. Do not turn NaN, signed zero or denormals into Python floats.
    words = (0, 0x80000000, 1, 0x807fffff, 0x00800000, 0x3f800000, 0xbf800000,
             0x7f7fffff, 0x7f800000, 0xff800000, 0x7fc12345)
    n = 0
    for r in words:
        for g in words:
            for b in words:
                for done in (False, True):
                    rgba = (r, g, b, 0x3f800000 if done else 0)
                    p = (rgba[0], rgba[1], rgba[2], done)
                    old = ('return', rgba) if done else ('tail', rgba[:3])
                    new = ('return', (*p[:3], 0x3f800000)) if p[3] else ('tail', p[:3])
                    must(old == new, 'payload')
                    n += 1
    return n


def negatives(a, fs, f, on):
    tests = {
        'mode': lambda: patch.transform(a, 'G'),
        'dirty_A': lambda: patch.transform(a + ' '),
        'stack_A': lambda: patch.transform(on),
        'A_as_F': lambda: patch.rewrite_f(a, enabled=True),
        'FS_as_F': lambda: patch.rewrite_f(fs, enabled=True),
        'stack_F': lambda: patch.rewrite_f(on, enabled=True),
        'dirty_F': lambda: patch.rewrite_f(f + ' ', enabled=True),
        'string_switch': lambda: patch.rewrite_f(f, enabled='off'),
        'dirty_inverse': lambda: patch.restore_f(on + ' '),
        'inverse_F': lambda: patch.restore_f(f),
    }
    rejected = [refuse(fn, name) for name, fn in tests.items()]
    for name, before, after in (
        ('rgb_swap', '_e2250.x, _e2250.y', '_e2250.y, _e2250.x'),
        ('alpha_changed', 'valueF1.blue, 1.0', 'valueF1.blue, 0.5'),
        ('albedo_tag', 'c_23.z, false', 'c_23.z, true'),
        ('tag_ignored', 'if (valueF1.complete)', 'if (valueF1.red > 0.0)'),
        ('tail_tint', 'c_23 = metal::float3(valueF1.red', 'c_23 = metal::float3(valueF1.green'),
        ('dfdy', 'metal::dfdy(p_36)', 'metal::dfdx(p_36)'),
        ('footprint', 'metal::fwidth(s_22.local)', 'metal::fwidth(s_22.p)'),
        ('sampling', '.sample(', '.read('),
        ('sun', 'sun_visibility(p_72,', 'sun_visibility(n_27,'),
        ('tonemap_fma', '((2.51 * x_1) + metal::float3(0.03))', 'metal::fma(2.51, x_1, metal::float3(0.03))'),
        ('rt', 'query.next()', 'query.reset()'),
    ):
        mutated = on.replace(before, after, 1)
        must(mutated != on, 'mutant not constructed ' + name)
        rejected.append(refuse(lambda: audit(f, mutated), name))
    drift = f.replace('metal::float3(1.0)), 1.0);', 'metal::float3(1.0)), 0.5);', 1)
    rejected.append(refuse(lambda: patch._check_exits(drift), 'parent_variable_alpha'))
    return rejected


def flat_patch(lib, f, on):
    # No parent path in the patch. Only apply to a privately staged flat copy.
    return ''.join(difflib.unified_diff(f.splitlines(True), on.splitlines(True),
                                        'a/' + lib, 'b/' + lib, n=1))


def build():
    inputs = manifest(R/'input.sha256', LOCK)
    intake = json.loads(read(R/'intake.json'))
    must(intake['manifest'] == LOCK and intake['revision'] == 'R2' and
         intake['source'] == '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6' and
         intake['A1'] == '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513', 'intake')
    must(digest(read(D/'baseline/218.sha256')) == intake['source'], '218 manifest')
    a1 = manifest(D/'baseline/A1.sha256', intake['A1'])
    must(set(a1) == {l + '.metal' for l in LIBS + ('apple', 'post')}, 'seven libraries')
    for name, sha in a1.items():
        must(digest(read(B/name)) == sha, name)
    for name in ['patch.py', 'impact.csv', 'lighting.csv', 'evidence/face_inventory.csv']:
        must(digest(read(P/name)) == inputs['F1/'+name], name)
    prefix = read(HERE/'patch.py').split('# G3Scalar support begins here.')[0].split('\n', 1)[1]
    must(prefix == read(P/'patch.py').replace('def transform(src:', 'def _f1(src:') + '\n\n', 'embedded builder')
    csv_src = read(V/'assist-221.csv')
    must(digest(csv_src) == ASSIST, 'assist-221')
    rows = list(csv.DictReader(io.StringIO(csv_src)))
    sources = {(r['mode'], r['library']): r for r in rows}
    must(len(rows) == len(sources) == 15, 'assist coverage')
    result = {}
    origins = [['artifact', 'sha256', 'role']]
    for name in ('selection-221.md', 'entry-221.md', 'deeper-design.md', 'stages-221.md', 'assist-221.csv'):
        origins.append(['reviews/measure/' + name, digest(read(V/name)), 'sealed reference'])
    origins += [['reviews/R2/F1/input.sha256', LOCK, 'R2 intake'],
                ['baseline/218.sha256', intake['source'], 'source manifest only'],
                ['baseline/A1.sha256', intake['A1'], 'seven checked libraries'],
                ['dev221c', PACKAGE, 'from assist only, no package access']]
    for name in ['patch.py', 'impact.csv', 'lighting.csv', 'evidence/face_inventory.csv']:
        origins.append(['reviews/R2/F1/input/F1/'+name, inputs['F1/'+name], 'parent'])
    traces = [['library', 'result', 'raw_or_rounded_guard', 'F_line', 'G3Scalar_line', 'complete']]
    counts = [['library', *COUNTS]]
    controls = [['library', 'negative_control', 'result']]
    changes = []
    variants = []
    for lib in LIBS:
        name = lib+'.metal'
        a = read(B/name)
        arm = {}
        for mode, label in ARMS.items():
            row = sources[mode, lib]
            path = P/mode/name
            text = read(path)
            sha = digest(text)
            must([row[k] for k in ('arm', 'source', 'version', 'build', 'owner', 'edition', 'package')] ==
                 [label, str(path), '0.10.32', '221', 'F1', 'R2', PACKAGE], 'source tuple')
            must(sha == row['sha256'] == inputs['F1/'+mode+'/'+name], 'locked '+name)
            own = 'parent' if mode == 'on' else mode
            must(patch.transform(a, own) == text, 'rebuild '+label)
            arm[own] = text
            origins.append([str(path.relative_to(D)), sha, label])
        f = arm['parent']
        on = arm['on'] = patch.transform(a)
        must(a == arm['off'] and patch.rewrite_f(f) == f and
             patch.rewrite_f(f, enabled=True) == on and patch.restore_f(on) == f, 'two routes')
        locations, tokens = audit(f, on)
        traces.extend([[lib, *v] for v in locations])
        counts.append([lib, *tokens])
        controls.extend([[lib, label, 'rejected'] for label in negatives(a, arm['split'], f, on)])
        changes.append(flat_patch(name, f, on))
        for variant, source in arm.items():
            rel = variant+'/'+name
            variants.append(digest(source)+'  '+rel+'\n')
            result[rel] = source
    result['variants.sha256'] = ''.join(variants)
    result['F-to-G3Scalar.patch'] = ''.join(changes)
    result['evidence/sources.csv'] = csv_text(origins)
    result['evidence/exits.csv'] = csv_text(traces)
    result['evidence/tokens.csv'] = csv_text(counts)
    result['evidence/rejected.csv'] = csv_text(controls)
    evidence = dict(frozen_assist_rows=len(rows), baseline_libraries=len(a1),
                    rebuilt_variants=len(variants), exact_inverse=len(LIBS),
                    source_exits=len(traces)-1, negative_controls=len(controls)-1,
                    symbolic_word_examples=payload_cases(), contraction=contraction(),
                    scope='offline MSL source and CPU models only')
    result['evidence/check.json'] = json.dumps(evidence, indent=2, sort_keys=True)+'\n'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emit', action='store_true', help='create missing local products, never overwrite')
    args = parser.parse_args()
    if args.emit:
        must(HERE == D/'jobs/02/SupportF/G3', 'write location')
    products = build()
    for rel, data in products.items():
        path = HERE/rel
        must(path.resolve() == path, 'no symlinks')
        if args.emit and not path.exists():
            path.parent.mkdir(exist_ok=True)
            with path.open('xb') as output:
                output.write(data.encode())
        must(read(path) == data, 'mismatch '+rel)
    print(products['evidence/check.json'], end='')


if __name__ == '__main__':
    main()
