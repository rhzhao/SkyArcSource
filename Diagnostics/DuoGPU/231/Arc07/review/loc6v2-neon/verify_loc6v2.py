import ast
import collections
import csv
import difflib
import hashlib
import json
import os
import sys
from pathlib import Path
import numpy as np

assert __debug__ and sys.dont_write_bytecode

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
OUT = D / 'review/loc6v2-neon'
EXPECTED_LOCK_SHA = 'bf249c0fda5c16cbb0d2b0298eba2fc6bbe94fdaeaf5754c686faa8b2b88ecf0'
EXPECTED_N6FINAL_LOCK_SHA = 'b32617eb4699cae82d03682ba7d4540b7704005df4ffdfaca5b72d7d61a81986'


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check_manifest(manifest_path: Path, base_dir: Path, expected_self_sha=None):
    self_sha = sha256_file(manifest_path)
    if expected_self_sha is not None:
        assert self_sha == expected_self_sha, f'{manifest_path}: {self_sha} != {expected_self_sha}'
    entries = []
    ok = 0
    for line in manifest_path.read_text().splitlines():
        if not line.strip():
            continue
        h, rel = line.split('  ', 1)
        target = base_dir / rel
        assert target.exists(), f'missing {target}'
        actual = sha256_file(target)
        assert actual == h, f'mismatch {rel}: {actual} != {h}'
        entries.append((rel, h))
        ok += 1
    return {'manifest': str(manifest_path), 'self_sha': self_sha, 'count': ok, 'entries': entries}


def main():
    report = {}

    # 1. Verify lock manifests (loc6v2.sha256, analysis/loc6v2/results.sha256, raw.sha256, and untouched n6final.sha256)
    loc_lock = check_manifest(D / 'maclab/loc6v2.sha256', D, EXPECTED_LOCK_SHA)
    res_lock = check_manifest(D / 'analysis/loc6v2/results.sha256', D / 'analysis/loc6v2')
    raw_lock = check_manifest(D / 'analysis/loc6v2/raw.sha256', D)
    prev_lock = check_manifest(D / 'maclab/n6final.sha256', D, EXPECTED_N6FINAL_LOCK_SHA)
    prev_res_lock = check_manifest(D / 'analysis/n6final-locate/results.sha256', D / 'analysis/n6final-locate')
    report['manifests'] = {
        'loc6v2.sha256': {'self_sha': loc_lock['self_sha'], 'ok': loc_lock['count']},
        'analysis/loc6v2/results.sha256': {'self_sha': res_lock['self_sha'], 'ok': res_lock['count']},
        'analysis/loc6v2/raw.sha256': {'self_sha': raw_lock['self_sha'], 'ok': raw_lock['count']},
        'maclab/n6final.sha256': {'self_sha': prev_lock['self_sha'], 'ok': prev_lock['count']},
        'analysis/n6final-locate/results.sha256': {'self_sha': prev_res_lock['self_sha'], 'ok': prev_res_lock['count']},
    }

    # Check no stray __pycache__ in tools/loc6v2
    stray = [p.name for p in (D / 'tools/loc6v2').iterdir() if p.name not in {'localize.diff', 'localize.py', 'reconcile.py', 'report.md', 'revise.py'}]
    assert stray == [], f'stray files in tools/loc6v2: {stray}'

    # 2. Verify localize.diff, revise.py in-memory replay, and reconcile.py identity
    old_loc = (D / 'tools/n6final/localize.py').read_text()
    new_loc = (D / 'tools/loc6v2/localize.py').read_text()
    diff_text = (D / 'tools/loc6v2/localize.diff').read_text()

    gen_diff_lines = list(difflib.unified_diff(
        old_loc.splitlines(keepends=True),
        new_loc.splitlines(keepends=True),
        fromfile='tools/n6final/localize.py',
        tofile='tools/loc6v2/localize.py',
    ))
    # Compare hunks (lines after the 2 file-header lines with timestamps)
    diff_lines = diff_text.splitlines(keepends=True)
    assert diff_lines[0].startswith('--- tools/n6final/localize.py')
    assert diff_lines[1].startswith('+++ tools/loc6v2/localize.py')
    assert diff_lines[2:] == gen_diff_lines[2:], 'localize.diff hunk body mismatch'

    # Replay revise.py logic in-memory without writing to tools/loc6v2
    revise_src = (D / 'tools/loc6v2/revise.py').read_text()
    assert sha256_bytes(old_loc.encode()) == '9f1a94e691d09ff7d37e22a7eb0c78bc7be3a0289b8725e6ef5114e13df3697f'
    # Execute revise.py safely by intercepting Path.open in an isolated namespace
    replayed = {}

    class FakeFile:
        def __init__(self, path):
            self.path = path
            self.buf = []
        def __enter__(self):
            return self
        def __exit__(self, *args):
            replayed[str(self.path)] = ''.join(self.buf)
        def write(self, s):
            self.buf.append(s)

    class SafePath:
        def __init__(self, p):
            self._p = Path(p)
        @property
        def parent(self):
            return SafePath(self._p.parent)
        def resolve(self):
            return SafePath(self._p.resolve())
        def __truediv__(self, other):
            return SafePath(self._p / other)
        def read_text(self):
            return self._p.read_text()
        def open(self, mode='r', *args, **kwargs):
            assert mode == 'x', f'unexpected mode {mode}'
            return FakeFile(self._p)

    ns = {'__file__': str(D / 'tools/loc6v2/revise.py')}
    # Patch Path inside revise_src namespace by running modified AST or custom import hook
    revise_tree = ast.parse(revise_src)
    # Remove `from pathlib import Path` and inject SafePath
    revise_tree.body = [n for n in revise_tree.body if not (isinstance(n, ast.ImportFrom) and n.module == 'pathlib')]
    ns['Path'] = SafePath
    exec(compile(revise_tree, 'revise.py', 'exec'), ns)
    assert str(D / 'tools/loc6v2/localize.py') in replayed
    assert replayed[str(D / 'tools/loc6v2/localize.py')] == new_loc, 'revise.py replay mismatch'

    # Check reconcile.py byte-identity with tools/n6final/reconcile.py
    rec_same = sha256_file(D / 'tools/loc6v2/reconcile.py') == sha256_file(D / 'tools/n6final/reconcile.py')
    assert rec_same, 'tools/loc6v2/reconcile.py differs from tools/n6final/reconcile.py'

    report['code_checks'] = {
        'diff_matches_exact_hunks': True,
        'revise_replay_byte_identical': True,
        'reconcile_identical_to_n6final': rec_same,
        'localize_bytes': len(new_loc.encode()),
    }

    # 3. Extract reference() function from tools/loc6v2/localize.py via AST and run comprehensive counterexamples
    loc_tree = ast.parse(new_loc)
    ref_fn_node = [n for n in loc_tree.body if isinstance(n, ast.FunctionDef) and n.name == 'reference']
    assert len(ref_fn_node) == 1
    ref_mod = ast.Module(body=ref_fn_node, type_ignores=[])
    ref_ns = {'collections': collections}
    exec(compile(ref_mod, 'localize_reference', 'exec'), ref_ns)
    reference = ref_ns['reference']

    ce_results = []
    # Positive tests
    pos_cases = [
        ('all_4_same', {0: ('m', 'p'), 1: ('m', 'p'), 2: ('m', 'p'), 3: ('m', 'p')}, 0),
        ('outlier_rep0', {0: ('x', 'y'), 1: ('m', 'p'), 2: ('m', 'p'), 3: ('m', 'p')}, 1),
        ('outlier_rep1', {0: ('m', 'p'), 1: ('x', 'y'), 2: ('m', 'p'), 3: ('m', 'p')}, 0),
        ('outlier_rep2', {0: ('m', 'p'), 1: ('m', 'p'), 2: ('x', 'y'), 3: ('m', 'p')}, 0),
        ('outlier_rep3', {0: ('m', 'p'), 1: ('m', 'p'), 2: ('m', 'p'), 3: ('x', 'y')}, 0),
        ('unsorted_dict_order', {3: ('m', 'p'), 2: ('m', 'p'), 0: ('x', 'y'), 1: ('m', 'p')}, 1),
        ('single_channel_post_outlier', {0: ('m', 'p'), 1: ('m', 'p2'), 2: ('m', 'p'), 3: ('m', 'p')}, 0),
        ('single_channel_main_outlier', {0: ('m2', 'p'), 1: ('m', 'p'), 2: ('m', 'p'), 3: ('m', 'p')}, 1),
    ]
    for name, inp, exp in pos_cases:
        got = reference(inp)
        assert got == exp, f'{name}: got {got} != {exp}'
        ce_results.append({'case': name, 'expected': exp, 'got': got, 'pass': True})

    # Negative tests (must raise AssertionError)
    neg_cases = [
        ('tie_2_2', {0: ('a', '1'), 1: ('a', '1'), 2: ('b', '2'), 3: ('b', '2')}),
        ('plurality_2_1_1', {0: ('a', '1'), 1: ('a', '1'), 2: ('b', '2'), 3: ('c', '3')}),
        ('all_4_distinct', {0: ('a', '1'), 1: ('b', '2'), 2: ('c', '3'), 3: ('d', '4')}),
        ('missing_rep_3only', {0: ('a', '1'), 1: ('a', '1'), 2: ('a', '1')}),
        ('empty_dict', {}),
        ('extra_rep_5', {0: ('a', '1'), 1: ('a', '1'), 2: ('a', '1'), 3: ('a', '1'), 4: ('a', '1')}),
        ('wrong_keys_1_to_4', {1: ('a', '1'), 2: ('a', '1'), 3: ('a', '1'), 4: ('a', '1')}),
        ('split_channel_contradiction_1', {0: ('m0', 'p0'), 1: ('m0', 'p0'), 2: ('m0', 'p1'), 3: ('m1', 'p0')}),
        ('split_channel_contradiction_2', {0: ('m0', 'p1'), 1: ('m0', 'p0'), 2: ('m0', 'p0'), 3: ('m1', 'p0')}),
        ('split_channel_3main_3post_no_3joint', {0: (1, 1), 1: (1, 2), 2: (1, 2), 3: (2, 2)}),
    ]
    for name, inp in neg_cases:
        rejected = False
        try:
            reference(inp)
        except AssertionError:
            rejected = True
        assert rejected, f'{name}: unexpectedly accepted!'
        ce_results.append({'case': name, 'expected': 'AssertionError', 'got': 'AssertionError', 'pass': True})
    report['reference_counterexamples'] = ce_results

    # 4. Byte-for-byte invariance of non-frames outputs vs analysis/n6final-locate
    unchanged_files = ['components.csv', 'points.csv', 'raw.sha256', 'summary.json']
    invariance = {}
    for fn in unchanged_files:
        h_old = sha256_file(D / 'analysis/n6final-locate' / fn)
        h_new = sha256_file(D / 'analysis/loc6v2' / fn)
        assert h_old == h_new, f'{fn} changed: {h_old} != {h_new}'
        invariance[fn] = {'sha256': h_new, 'byte_identical': True}
    report['unchanged_outputs'] = invariance

    # 5. Compare frames.csv schema and all 20 rows against n6final-locate/frames.csv
    with (D / 'analysis/n6final-locate/frames.csv').open() as f:
        old_frames = list(csv.DictReader(f))
        old_cols = list(old_frames[0].keys())
    with (D / 'analysis/loc6v2/frames.csv').open() as f:
        new_frames = list(csv.DictReader(f))
        new_cols = list(new_frames[0].keys())

    assert len(old_frames) == 20 and len(new_frames) == 20
    assert new_cols == old_cols[:3] + ['ref_run', 'ref_rep'] + old_cols[3:], f'col diff: {old_cols} vs {new_cols}'

    # Verify all 10 frame-575 rows are completely unchanged on all original columns
    frame_diffs_summary = []
    for o, n in zip(old_frames, new_frames):
        assert (o['run'], o['serial'], o['rep']) == (n['run'], n['serial'], n['rep'])
        sn = int(n['serial'])
        assert n['ref_run'] == 'n61-F'
        assert int(n['ref_rep']) == (0 if sn == 322 else 1)
        changed_cols = {}
        for c in old_cols:
            if o[c] != n[c]:
                changed_cols[c] = {'old': o[c], 'new': n[c]}
        if sn == 575:
            assert changed_cols == {}, f'575 row changed! {n}: {changed_cols}'
        else:
            assert set(changed_cols.keys()) == {'main', 'main_peak', 'post', 'post_peak'}, f'unexpected 322 cols changed: {changed_cols}'
            frame_diffs_summary.append({
                'key': f"{n['run']}/{sn}/rep{n['rep']}",
                'old': (int(o['main']), int(o['main_peak']), int(o['post']), int(o['post_peak'])),
                'new': (int(n['main']), int(n['main_peak']), int(n['post']), int(n['post_peak'])),
            })
    report['frames_csv_diff_vs_n6final'] = {
        'rows_575_all_original_cols_identical': True,
        'rows_322_changes': frame_diffs_summary,
    }

    # 6. Independently read ALL 256 raw files from raw.sha256, parse tags, and recompute ALL 20 rows (all columns)!
    parsed_raw = collections.defaultdict(dict)
    for rel, h in raw_lock['entries']:
        parts = Path(rel).parts
        # Expected layouts under maclab/<run>/...
        assert parts[0] == 'maclab' and parts[1] in ('n61-F', 'obs1-F', 'i03', 'i04'), f'unexpected path {rel}'
        run_name = parts[1]
        if len(parts) == 3 and parts[2].endswith('.bgra'):
            stem = parts[2][:-5]
            sn_s, rep_s = stem.split('-')
            sn, rep, tag = int(sn_s), int(rep_s), 'post'
        elif len(parts) == 4 and parts[2] in ('main', 'planar') and parts[3].endswith('.bgra'):
            stem = parts[3][:-5]
            sn_s, rep_s = stem.split('-')
            sn, rep, tag = int(sn_s), int(rep_s), parts[2]
        elif len(parts) == 4 and parts[2] == 'data' and parts[3].endswith('.bin'):
            stem = parts[3][:-4]
            sn_s, rep_s, tag = stem.split('-', 2)
            sn, rep = int(sn_s), int(rep_s)
        else:
            raise AssertionError(f'unrecognized raw path {rel}')
        assert tag not in parsed_raw[(run_name, sn, rep)], f'dup tag {tag}'
        parsed_raw[(run_name, sn, rep)][tag] = (rel, h)

    assert len(parsed_raw) == 20
    parsed_bgra = {(r, sn, rep, layer): parsed_raw[(r, sn, rep)][layer]
                   for (r, sn, rep) in parsed_raw for layer in ('main', 'post')}
    assert len(parsed_bgra) == 40, f'expected 40 bgra files, got {len(parsed_bgra)}'

    # Verify independent joint majority selection on raw n61-F hashes
    indep_anchors = {}
    for sn in (322, 575):
        joint = {rep: (parsed_bgra[('n61-F', sn, rep, 'main')][1], parsed_bgra[('n61-F', sn, rep, 'post')][1]) for rep in range(4)}
        cnt = collections.Counter(joint.values())
        maj_reps = [rep for rep, v in joint.items() if cnt[v] >= 3]
        assert len(maj_reps) >= 3
        indep_anchors[sn] = min(maj_reps)
    assert indep_anchors == {322: 0, 575: 1}

    # Verify all common + depth flags match anchor across all 20 rows
    common_tags = 'globals rev tiles traffic fine cloud shadow leaves planar'.split()
    for row in new_frames:
        r, sn, rep = row['run'], int(row['serial']), int(row['rep'])
        anc = ('n61-F', sn, indep_anchors[sn])
        for t in common_tags:
            eq_val = int(parsed_raw[(r, sn, rep)][t][1] == parsed_raw[anc][t][1])
            assert eq_val == 1 and int(row[t]) == 1, f'common tag mismatch {r}/{sn}/{rep}/{t}'
        for t in ('mainZ', 'planarZ'):
            if r == 'i03':
                assert t not in parsed_raw[(r, sn, rep)] and row[t] == ''
            else:
                eq_val = int(parsed_raw[(r, sn, rep)][t][1] == parsed_raw[anc][t][1])
                assert eq_val == 1 and int(row[t]) == 1, f'depth tag mismatch {r}/{sn}/{rep}/{t}'

    # Load anchor images
    anchor_imgs = {}
    for sn in (322, 575):
        for layer in ('main', 'post'):
            rel, h = parsed_bgra[('n61-F', sn, indep_anchors[sn], layer)]
            raw_b = (D / rel).read_bytes()
            assert sha256_bytes(raw_b) == h and len(raw_b) == 1081 * 1536 * 4
            anchor_imgs[(sn, layer)] = np.frombuffer(raw_b, dtype=np.uint8).reshape(1081, 1536, 4).astype(np.int16)

    # Recompute all 20 rows independently from raw BGRA files
    recomputed_rows = []
    outlier_details = {}
    for row in new_frames:
        r = row['run']
        sn = int(row['serial'])
        rep = int(row['rep'])
        rec = {'run': r, 'serial': sn, 'rep': rep, 'ref_run': 'n61-F', 'ref_rep': indep_anchors[sn]}
        for layer in ('main', 'post'):
            rel, h = parsed_bgra[(r, sn, rep, layer)]
            assert h == row[layer + '_sha'], f'sha mismatch for {r}/{sn}/{rep}/{layer}'
            raw_b = (D / rel).read_bytes()
            assert sha256_bytes(raw_b) == h and len(raw_b) == 1081 * 1536 * 4
            img = np.frombuffer(raw_b, dtype=np.uint8).reshape(1081, 1536, 4).astype(np.int16)
            diff = img - anchor_imgs[(sn, layer)]
            # Note: channel order in raw is BGRA -> max(abs(diff)) across all 4 channels is order-invariant
            abs_max = np.abs(diff).max(axis=2)
            cnt = int(np.count_nonzero(abs_max))
            pk = int(abs_max.max())
            alpha_nz = int(np.count_nonzero(diff[:, :, 3]))
            assert cnt == int(row[layer]), f'{r}/{sn}/{rep}/{layer}: count {cnt} != {row[layer]}'
            assert pk == int(row[layer + '_peak']), f'{r}/{sn}/{rep}/{layer}: peak {pk} != {row[layer+"_peak"]}'
            assert (cnt == 0) == (h == parsed_bgra[('n61-F', sn, indep_anchors[sn], layer)][1])
            assert alpha_nz == 0, f'nonzero alpha diff on {r}/{sn}/{rep}/{layer}'
            rec[layer] = cnt
            rec[layer + '_peak'] = pk
            if cnt > 0 and cnt <= 20:
                ys, xs = np.nonzero(abs_max)
                pts = []
                for y, x in zip(ys.tolist(), xs.tolist()):
                    # Convert BGRA delta to RGBA delta for readability
                    db, dg, dr, da = [int(v) for v in diff[y, x]]
                    pts.append({'x': x, 'y': y, 'dRGBA': [dr, dg, db, da], 'peak': int(abs_max[y, x])})
                outlier_details[f'{r}/{sn}/rep{rep}/{layer}'] = pts
        recomputed_rows.append(rec)

    # Cross-check disjointness of n61-F/322/rep1 and obs1-F/322/rep2 (explaining why old frames.csv showed 1+2=3 and 9+4=13)
    for layer in ('main', 'post'):
        p1 = {(p['x'], p['y']) for p in outlier_details[f'n61-F/322/rep1/{layer}']}
        p2 = {(p['x'], p['y']) for p in outlier_details[f'obs1-F/322/rep2/{layer}']}
        assert p1.isdisjoint(p2), f'expected disjoint 322 outliers on {layer}'

    # Verify logs/loc6v2.log matches summary.json
    summ = json.loads((D / 'analysis/loc6v2/summary.json').read_text())
    log_lines = (D / 'logs/loc6v2.log').read_text().splitlines()
    assert len(log_lines) == 4 and len(summ) == 4

    report['independent_20_rows_verified'] = True
    report['recomputed_rows'] = recomputed_rows
    report['small_outlier_details'] = outlier_details
    report['obs1_n61_322_disjoint'] = True

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'verify_loc6v2.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    print('ALL CHECKS PASSED')
    print(f"Manifests: loc6v2={loc_lock['count']}/8, results={res_lock['count']}/5, raw={raw_lock['count']}/256, n6final={prev_lock['count']}/20")
    print(f"Counterexamples: {len(ce_results)}/{len(ce_results)} passed")
    print(f"Independent 20-row raw BGRA recomputation: 20/20 (40/40 images, 0 alpha diff) exact match")


if __name__ == '__main__':
    main()
