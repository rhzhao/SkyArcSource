"""Independent F-group (Neon) CPU-only audit of E1 jobs/E1/close companion exercise.

Read-only on all existing directories (jobs/E1/close, v7, v8, v9, E2/final, e1-v9-neon, 228/F406).
Writes only inside D/review/close-neon. No device, GPU, build, or large replay.
"""
from copy import deepcopy
from pathlib import Path
import csv, hashlib, json, os, re, runpy, shutil, subprocess, sys, tempfile, zlib

sys.dont_write_bytecode = True

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
OUT = D / 'review/close-neon'
TMP = OUT / 'tmp'
CLOSE = D / 'jobs/E1/close'
V7 = D / 'jobs/E1/v7'
V8 = D / 'jobs/E1/v8'
V9 = D / 'jobs/E1/v9'
E2 = D / 'jobs/E2/final'
NE = D / 'review/e1-v9-neon'
ARCHIVE = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')

EXPECTED_CLOSE_PIN = '9e922f176806a388f9391efaf290aa975c41c2bef3fc3ce3ea26abbacfac172e'
EXPECTED_PRIOR = {
    'jobs/E1/v7': ('0ff7db081170d2c5fc169447995eb0c20ea05a5cfb5d300c1957b99ff2ae8065', None),
    'jobs/E1/v8': ('b63816be34209b85245ce4a66977aa79e499f832cb4900835804c0ca0545f21b', None),
    'jobs/E1/v9': ('6e05a21b4cf466f17edd8ca2d1966a57b83c4bc7633db11e0f4e889d4442dc3c', 567),
    'jobs/E2/final': ('6ed9622abe7fff15cc029cac13a1e5507283ddef1582467f663eceef26811a5c', 11),
}
NE_PINS = {
    'report.md': 'bd613225b697d62615b09bfceec5c823631adaf42d4776ae3cf03b67f34251c6',
    'verify_v9_results.json': 'b5f884be141f803248534144bf2e09055ba7b48e88e3de19cdbde2e909e3e888',
    'verify_v9_extra_results.json': '89601ede96ee4aecd1846a6c8180707a4323749209292352e301e54daef9253c',
    'verify_v9_neon.py': '671c50b03de7ca47ec319ca08e2073ecf42de055f12fc7278d547bacb534d958',
    'verify_v9_extra.py': '69a4d591d7b039252b260bbe7fa9e98c01819488374f85d574167e2b6ed504d3',
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify_manifest(root: Path, expected_pin: str, skip_dirs=(), expected_count=None, check_unlisted=True):
    mf = root / 'handoff.sha256'
    pin = sha(mf)
    lines = mf.read_text().splitlines()
    listed = {}
    bad = []
    symlinks = []
    hardlinks = []
    for line in lines:
        d, name = line.split('  ', 1)
        if name in listed:
            bad.append(('duplicate', name))
        listed[name] = d
        p = root / name
        if not p.exists():
            bad.append(('missing', name))
        elif p.is_symlink():
            symlinks.append(name)
        elif p.stat().st_nlink != 1:
            hardlinks.append(name)
        elif sha(p) != d:
            bad.append(('mismatch', name))

    actual = set()
    extra_symlinks = []
    if check_unlisted:
        for p in root.rglob('*'):
            rel = p.relative_to(root)
            if rel.parts[0] in skip_dirs or rel.as_posix() == 'handoff.sha256':
                continue
            if p.is_symlink():
                extra_symlinks.append(rel.as_posix())
            elif p.is_file():
                actual.add(rel.as_posix())

    unlisted = sorted(actual - set(listed)) if check_unlisted else []
    missing_from_fs = sorted(set(listed) - actual) if check_unlisted else []
    return {
        'manifest_sha256': pin,
        'pin_match': pin == expected_pin,
        'listed_count': len(listed),
        'actual_count': len(actual) if check_unlisted else len(listed),
        'expected_count_match': (expected_count is None or len(listed) == expected_count),
        'bad': bad,
        'symlinks': symlinks + extra_symlinks,
        'hardlinks': hardlinks,
        'unlisted': unlisted,
        'missing_from_fs': missing_from_fs,
        'ok': (
            pin == expected_pin
            and len(bad) == 0
            and len(symlinks) == 0
            and len(extra_symlinks) == 0
            and len(hardlinks) == 0
            and len(unlisted) == 0
            and len(missing_from_fs) == 0
            and (expected_count is None or len(listed) == expected_count)
        ),
    }


def check_patch_replay():
    patch_dir = TMP / 'patch-replay'
    if patch_dir.exists():
        shutil.rmtree(patch_dir)
    patch_dir.mkdir(parents=True)
    diff_path = CLOSE / 'companion-only.diff'
    diff_sha = sha(diff_path)
    diff_text = diff_path.read_text()
    headers = [line for line in diff_text.splitlines() if line.startswith('--- ') or line.startswith('+++ ')]
    proc = subprocess.run(
        ['/usr/bin/patch', '-p1', '-i', str(diff_path)],
        cwd=patch_dir,
        capture_output=True,
        text=True,
    )
    created = {}
    matches = {}
    for p in sorted(patch_dir.rglob('*')):
        if p.is_file():
            rel = p.relative_to(patch_dir).as_posix()
            h = sha(p)
            created[rel] = h
            matches[rel] = (CLOSE / rel).exists() and sha(CLOSE / rel) == h
    shutil.rmtree(patch_dir)
    return {
        'diff_sha256': diff_sha,
        'all_from_dev_null': all(h == '--- /dev/null' for h in headers if h.startswith('--- ')),
        'returncode': proc.returncode,
        'stderr': proc.stderr,
        'created_count': len(created),
        'created_files': sorted(created),
        'all_match_close': all(matches.values()) and len(matches) == 7,
    }


def load_close_modules():
    M = runpy.run_path(str(V9 / 'compare232.py'))
    C = M['COLLECT']
    K = C['CLOCK']
    TC = runpy.run_path(str(CLOSE / 'timechain.py'))
    S7 = V7 / 'samples/v7'
    BUNDLE = json.loads((S7 / 'SYNTHETIC-ONLY-BUNDLE.json').read_text())

    def opts(ledger):
        return dict(
            bundle=BUNDLE,
            approved_bundle_sha256=C['TEST_BUNDLE_SHA'],
            validator=S7 / 'duo-nora.py',
            validator_sha256=C['VALIDATOR_SHA'],
            expected_pin='0' * 64,
            debits=ledger,
            ledger_sha256=K['seal'](ledger),
        )

    return M, C, K, TC, opts


def check_timechain_cases(M, C, K, TC, opts):
    out = {}
    scope = json.loads((CLOSE / 'fixture-scope.json').read_text())
    scope_pin = K['seal'](scope)
    out['scope_pin'] = scope_pin
    out['scope_file_sha256'] = sha(CLOSE / 'fixture-scope.json')

    # Verify all 15 chain scenarios independently from raw files
    chain_summary = json.loads((CLOSE / 'chain/summary.json').read_text())
    scenarios = {}
    for job in sorted((CLOSE / 'chain').glob('*/scenario.json')):
        tag = job.parent.name
        replayed = TC['replay'](str(job), sha(job))
        stored = json.loads((job.parent / 'observations.json').read_text())
        exact = K['canonical'](replayed) == K['canonical'](stored)
        # Independently check edge arithmetic from raw json files
        edge_ok = True
        for e in replayed['edges']:
            lw = replayed['windows'][e['left'] - 1]
            rw = replayed['windows'][e['right'] - 1]
            if e['debit_idle_us'] != rw['debit_us'] - lw['ended_us']:
                edge_ok = False
            lo, hi = lw['observation'], rw['observation']
            if lo is not None and hi is not None:
                if e['readback_gap_us'] != hi['before_us'] - lo['after_us']:
                    edge_ok = False
            else:
                if e['readback_gap_us'] is not None:
                    edge_ok = False
        scenarios[tag] = {
            'exact_match_stored': exact,
            'edge_arithmetic_ok': edge_ok,
            'selected': replayed['selected'],
            'alerts': [a['code'] for a in replayed['alerts']],
            'unresolved': [u['code'] for u in replayed['unresolved']],
            'spent': replayed['spent'],
        }
    out['scenarios_count'] = len(scenarios)
    out['scenarios'] = scenarios

    # Re-verify B1 numbers explicitly
    b1 = json.loads((CLOSE / 'chain/b1-outside/observations.json').read_text())
    b1_unb = json.loads((CLOSE / 'chain/b1-outside/unbounded.json').read_text())
    b1_eq = json.loads((CLOSE / 'chain/b1-equality/observations.json').read_text())
    out['b1_verification'] = {
        'outside_before_to_spec_us': b1['windows'][0]['observation']['before_to_spec_us'],
        'outside_end_to_after_us': b1['windows'][1]['observation']['end_to_after_us'],
        'outside_alerts': b1['alerts'],
        'unbounded_alerts': b1_unb['alerts'],
        'unbounded_unresolved': b1_unb['unresolved'],
        'equality_alerts': b1_eq['alerts'],
        'equality_freshness_authenticated': b1_eq['freshness_authenticated'],
        'equality_before_to_spec_us': b1_eq['windows'][0]['observation']['before_to_spec_us'],
        'equality_end_to_after_us': b1_eq['windows'][1]['observation']['end_to_after_us'],
    }

    # Re-verify B3 complete middle directly via unmodified v9 compare232
    b3_dir = CLOSE / 'chain/b3-complete-middle'
    b3_led = json.loads((b3_dir / 'ledger.json').read_text())
    b3_fs = [b3_dir / n for n in ('TEST-DUSK-F', 'TEST-DUSK-FN-MID', 'TEST-DUSK-FN')]
    # Check extra() on all 3
    extra_ok = []
    for f in b3_fs:
        r = C['extra'](f, **opts(b3_led))
        extra_ok.append((f.name, r['assessment'], r['grant_timing']))
    cmp_12 = M['compare']([b3_fs[0], b3_fs[1]], **opts(b3_led))
    cmp_13 = M['compare']([b3_fs[0], b3_fs[2]], **opts(b3_led))
    stored_12 = json.loads((b3_dir / 'compare-1-2.json').read_text())
    stored_13 = json.loads((b3_dir / 'compare-1-3.json').read_text())
    changed_12 = [x for x in cmp_12['pairs'][0]['frames'] if x['nonzero_pixels']]
    out['b3_complete_middle'] = {
        'all_three_v9_extra': extra_ok,
        'cmp_12_matches_stored': K['canonical'](cmp_12) == K['canonical'](stored_12),
        'cmp_13_matches_stored': K['canonical'](cmp_13) == K['canonical'](stored_13),
        'cmp_12_outcome': cmp_12['comparison'],
        'cmp_12_changed': changed_12,
        'cmp_13_outcome': cmp_13['comparison'],
    }

    return out


def probe_counterexamples(M, C, K, TC, opts):
    """In-memory / local counterexamples probing edge cases of timechain.py."""
    ce = {}
    scope = json.loads((CLOSE / 'fixture-scope.json').read_text())
    scope_pin = K['seal'](scope)

    # CE-A1: Trailing unselected exported photo run (pick=[1,2] out of [1,2,3], scope=None)
    b3_dir = CLOSE / 'chain/b3-complete-middle'
    b3_led = json.loads((b3_dir / 'ledger.json').read_text())
    b3_fs = [b3_dir / n for n in ('TEST-DUSK-F', 'TEST-DUSK-FN-MID', 'TEST-DUSK-FN')]
    r_trail_unbounded = TC['analyse'](b3_led, K['seal'](b3_led), b3_fs, [1, 2], 'dusk', None, None)
    ce['CE_A1_trailing_unselected_export_no_scope'] = {
        'pick': [1, 2],
        'spent': r_trail_unbounded['spent'],
        'alerts': r_trail_unbounded['alerts'],
        'intervening': r_trail_unbounded['intervening'],
        'unresolved': r_trail_unbounded['unresolved'],
        'ordinal_3_outcome': r_trail_unbounded['windows'][2]['outcome'],
        'ordinal_3_selected': r_trail_unbounded['windows'][2]['selected'],
        'ordinal_3_mode': r_trail_unbounded['windows'][2]['observation']['mode'],
    }

    # CE-A2: Trailing unselected exported photo run WITH matching declared scope names!
    custom_scope_trail = deepcopy(scope)
    custom_scope_trail['groups']['dusk'] = ['TEST-DUSK-F', 'TEST-DUSK-FN-MID']
    r_trail_scoped = TC['analyse'](
        b3_led, K['seal'](b3_led), b3_fs, [1, 2], 'dusk', custom_scope_trail, K['seal'](custom_scope_trail)
    )
    ce['CE_A2_trailing_unselected_export_matching_scope'] = {
        'pick': [1, 2],
        'spent': r_trail_scoped['spent'],
        'alerts': r_trail_scoped['alerts'],
        'intervening': r_trail_scoped['intervening'],
        'unresolved': r_trail_scoped['unresolved'],
    }

    # CE-A3: Leading unselected exported photo run WITH matching declared scope names!
    # Use b2-positive-us ledger [1: TEST-TIMING-OFF, 2: TEST-DUSK-F, 3: TEST-DUSK-FN] or
    # b3-complete-middle pick=[2, 3] (note 2 is FN and 3 is FN so role mismatch on 2, which is also interesting).
    # Better: check b3-complete-middle pick=[2, 3] to see group_role_mismatch vs no skipped_export for ordinal 1.
    r_lead = TC['analyse'](b3_led, K['seal'](b3_led), b3_fs, [2, 3], 'dusk', None, None)
    ce['CE_A3_leading_unselected_export'] = {
        'pick': [2, 3],
        'alerts': r_lead['alerts'],
        'intervening': r_lead['intervening'],
        'ordinal_1_outcome': r_lead['windows'][0]['outcome'],
        'ordinal_1_selected': r_lead['windows'][0]['selected'],
    }

    # CE-B: Selecting a non-exported (failed) ordinal in pick with matching scope name
    b3_fail_dir = CLOSE / 'chain/b3-ledger-failed'
    b3_fail_led = json.loads((b3_fail_dir / 'ledger.json').read_text())
    b3_fail_fs = [b3_fail_dir / 'TEST-DUSK-F', b3_fail_dir / 'TEST-DUSK-FN']
    scope_pick_failed = deepcopy(scope)
    scope_pick_failed['groups']['dusk'] = ['TEST-DUSK-F', b3_fail_led[1]['name']]
    r_pick_failed = TC['analyse'](
        b3_fail_led, K['seal'](b3_fail_led), b3_fail_fs, [1, 2], 'dusk', scope_pick_failed, K['seal'](scope_pick_failed)
    )
    ce['CE_B_pick_failed_ordinal'] = {
        'pick': [1, 2],
        'ordinal_2_outcome': b3_fail_led[1]['outcome'],
        'alerts': r_pick_failed['alerts'],
        'unresolved': r_pick_failed['unresolved'],
    }

    # CE-C: Passing an Excluded232 diagnostic folder (CE-V8-1A-diagnostic, thermal=3) to timechain.analyse
    # Note: timechain.py checks HERE in folder.parents, and retained/CE-V8-1A-diagnostic/TEST-DUSK-F IS under close/chain/retained!
    diag_dir = CLOSE / 'chain/retained/CE-V8-1A-diagnostic'
    diag_led = json.loads((diag_dir / 'ledger.json').read_text())
    diag_f = diag_dir / 'TEST-DUSK-F'
    # Does diag_f have a record.json? Let's check!
    diag_has_rec = (diag_f / 'record.json').exists()
    if diag_has_rec:
        diag_rec = json.loads((diag_f / 'record.json').read_text())
        try:
            r_diag = TC['analyse'](diag_led, K['seal'](diag_led), [diag_f], [1, 2], 'dusk', None, None)
            ce['CE_C_excluded_diagnostic_receipt'] = {
                'accepted': True,
                'diag_record_keys': sorted(diag_rec),
                'diag_exclude': diag_rec.get('exclude'),
                'diag_critical': diag_rec.get('critical'),
                'alerts': r_diag['alerts'],
                'unresolved': r_diag['unresolved'],
            }
        except Exception as exc:
            ce['CE_C_excluded_diagnostic_receipt'] = {
                'accepted': False,
                'error': f'{type(exc).__name__}: {exc}',
            }
    else:
        ce['CE_C_excluded_diagnostic_receipt'] = {'diag_has_record': False}

    # CE-D: Malformed scope missing 'groups' key (valid synthetic=True, opens/closes, valid pin)
    bad_scope = {'synthetic': True, 'opens': scope['opens'], 'closes': scope['closes']}
    ctrl_dir = CLOSE / 'chain/control'
    ctrl_led = json.loads((ctrl_dir / 'ledger.json').read_text())
    ctrl_fs = [ctrl_dir / 'TEST-DUSK-F', ctrl_dir / 'TEST-DUSK-FN']
    try:
        TC['analyse'](ctrl_led, K['seal'](ctrl_led), ctrl_fs, [1, 2], 'dusk', bad_scope, K['seal'](bad_scope))
        ce['CE_D_scope_missing_groups'] = {'accepted': True}
    except Exception as exc:
        ce['CE_D_scope_missing_groups'] = {'accepted': False, 'error': f'{type(exc).__name__}: {exc}'}

    # CE-E: Extra keys in scope or non-boolean synthetic
    bad_scope2 = deepcopy(scope)
    bad_scope2['groups']['dusk'] = 'not-a-list'
    r_bad_grp = TC['analyse'](ctrl_led, K['seal'](ctrl_led), ctrl_fs, [1, 2], 'dusk', bad_scope2, K['seal'](bad_scope2))
    ce['CE_E_scope_groups_nonlist'] = {
        'accepted': True,
        'alerts': r_bad_grp['alerts'],
    }

    # CE-F: Duplicate or unsorted pick / group mismatch on TEST-TIMING-OFF
    b2_pos_dir = CLOSE / 'chain/b2-positive-us'
    b2_pos_led = json.loads((b2_pos_dir / 'ledger.json').read_text())
    b2_pos_fs = [b2_pos_dir / n for n in ('TEST-TIMING-OFF', 'TEST-DUSK-F', 'TEST-DUSK-FN')]
    r_role = TC['analyse'](b2_pos_led, K['seal'](b2_pos_led), b2_pos_fs, [1, 2], 'dusk', None, None)
    ce['CE_F_role_mismatch_timing_in_dusk'] = {
        'pick': [1, 2],
        'alerts': r_role['alerts'],
    }

    # CE-G: Timechain path restriction check (cannot read outside close/)
    v9_dusk_led = json.loads((V9 / 'samples/synthetic-ledger.json').read_text())
    try:
        TC['analyse'](
            v9_dusk_led,
            K['seal'](v9_dusk_led),
            [V9 / 'samples/TEST-DUSK-F', V9 / 'samples/TEST-DUSK-FN'],
            [1, 2],
            'dusk',
            None,
            None,
        )
        ce['CE_G_outside_close_rejected'] = {'accepted': True}
    except Exception as exc:
        ce['CE_G_outside_close_rejected'] = {'accepted': False, 'error': f'{type(exc).__name__}: {exc}'}

    return ce


def check_day_targeted(M, C, K, opts):
    """Targeted CPU readouts on day/ without rerunning the 57s full replay."""
    day_dir = CLOSE / 'day'
    summary = json.loads((day_dir / 'summary.json').read_text())
    exec_rec = json.loads((day_dir / 'execution.json').read_text())

    # 1. Verify file counts & overlap byte identity on all-equal folders
    all_eq_dir = day_dir / 'all-equal'
    day_runs = ['TEST-DAY', 'TEST-DAY-FN', 'TEST-DAY-F2']
    run_checks = {}
    for name in day_runs:
        f = all_eq_dir / name
        data = f / 'data'
        fixed = sorted(p.name for p in data.glob('Nora-*.png'))
        motion = sorted(p.name for p in (data / 'Motion').glob('frame-*.png'))
        ov264 = (data / 'Nora-02.png').read_bytes() == (data / 'Motion/frame-0264.png').read_bytes()
        ov504 = (data / 'Nora-04.png').read_bytes() == (data / 'Motion/frame-0504.png').read_bytes()
        rec = json.loads((f / 'record.json').read_text())
        run_checks[name] = {
            'fixed_pngs': len(fixed),
            'motion_pngs': len(motion),
            'total_pngs': len(fixed) + len(motion),
            'overlap_264_equal': ov264,
            'overlap_504_equal': ov504,
            'record_readbacks': rec['capture232']['readbacks'],
            'record_image_files': rec['capture232']['image_files'],
            'record_rows': rec['rows'],
            'record_uniforms_frames': rec['uniforms_v9']['frames'],
            'record_grant_timing': rec['grant_timing'],
            'record_assessment': rec['assessment'],
        }

    # 2. Independently decode frame-0459.png across all-equal, reference-drift, candidate-difference
    # and Nora-03.png in b3-complete-middle using v9 compare232.py's decoder!
    decode = M['decode']
    delta = M['delta']
    p_base_459 = all_eq_dir / 'TEST-DAY/data/Motion/frame-0459.png'
    p_drift_459 = day_dir / 'reference-drift/TEST-DAY-F2/data/Motion/frame-0459.png'
    p_cand_459 = day_dir / 'candidate-difference/TEST-DAY-FN/data/Motion/frame-0459.png'

    img_base = decode(p_base_459, sha(p_base_459))
    img_drift = decode(p_drift_459, sha(p_drift_459))
    img_cand = decode(p_cand_459, sha(p_cand_459))
    d_drift = delta(img_base, img_drift)
    d_cand = delta(img_base, img_cand)

    # Check how blank/synthetic the image actually is (count unique RGBA values in img_base)
    import numpy as np
    arr = np.frombuffer(img_base, dtype='u1').reshape(2007, 2853, 4)
    flat = arr.reshape(-1, 4)
    uniq_colors, counts = np.unique(flat, axis=0, return_counts=True)
    top_idx = int(np.argmax(counts))

    # Also decode b3-complete-middle Nora-03.png
    b3_dir = CLOSE / 'chain/b3-complete-middle'
    p_b3_f = b3_dir / 'TEST-DUSK-F/data/Nora-03.png'
    p_b3_mid = b3_dir / 'TEST-DUSK-FN-MID/data/Nora-03.png'
    img_b3_f = decode(p_b3_f, sha(p_b3_f))
    img_b3_mid = decode(p_b3_mid, sha(p_b3_mid))
    d_b3 = delta(img_b3_f, img_b3_mid)

    # 3. Verify all 3 stored comparison.json files structure & counts
    cmp_checks = {}
    for case in ('all-equal', 'reference-drift', 'candidate-difference'):
        c = json.loads((day_dir / case / 'comparison.json').read_text())
        cmp_checks[case] = {
            'comparison': c['comparison'],
            'F_pair_compared': c['F_pair_compared'],
            'repeat_F_checked': c['repeat_F_checked'],
            'grant_timing': c['grant_timing'],
            'assessment': c['assessment'],
            'pairs': [
                {
                    'left': p['left'],
                    'right': p['right'],
                    'decoded_equal': p['decoded_equal'],
                    'frame_count': len(p['frames']),
                    'nonzero_frames': [f['index'] for f in p['frames'] if f['nonzero_pixels']],
                }
                for p in c['pairs']
            ],
        }

    # 4. Re-verify the 3 day negative controls directly against unmodified v9 collect232.check
    neg_recheck = {}
    for tag, sub in [
        ('motion-extra', 'TEST-DAY'),
        ('motion-mismatch-264', 'TEST-DAY'),
        ('motion-mismatch-504', 'TEST-DAY'),
    ]:
        led = json.loads((day_dir / tag / 'ledger.json').read_text())
        try:
            C['check'](day_dir / tag / sub, **opts(led))
            neg_recheck[tag] = {'accepted': True}
        except Exception as exc:
            neg_recheck[tag] = {'accepted': False, 'error': f'{type(exc).__name__}: {exc}'}

    # 5. Re-verify historical 229 negative control (5 PNGs, fast!)
    hist = M['replay'](M['HISTORY_ROOT'])
    hist_summary = {
        'nonzero_pixels': [v['nonzero_pixels'] for v in hist],
        'maximum': [v['maximum'] for v in hist],
        'same_sign_ratios': [v['historical_overlap']['same_sign_ratio'] for v in hist],
        'matches_stored': (
            [v['nonzero_pixels'] for v in hist] == summary['historical_229']['nonzero_pixels']
            and [v['maximum'] for v in hist] == summary['historical_229']['maximum']
            and [v['historical_overlap']['same_sign_ratio'] for v in hist] == summary['historical_229']['same_sign_ratios']
        ),
    }

    return {
        'execution_returncode': exec_rec['returncode'],
        'execution_stderr': exec_rec['stderr'],
        'execution_elapsed_s': exec_rec['elapsed_host_seconds'],
        'run_checks': run_checks,
        'frame_459_base_shape': list(arr.shape),
        'frame_459_base_unique_rgba_count': int(len(uniq_colors)),
        'frame_459_base_dominant_rgba': [int(x) for x in uniq_colors[top_idx]],
        'frame_459_base_dominant_share': round(float(counts[top_idx] / flat.shape[0]), 6),
        'frame_459_drift_delta': d_drift,
        'frame_459_cand_delta': d_cand,
        'b3_nora03_delta': d_b3,
        'cmp_checks': cmp_checks,
        'neg_recheck': neg_recheck,
        'historical_229': hist_summary,
    }


def check_345_690_erratum(K):
    """Independently verify the 345/690 and 0/689 erratum on r4-day-F and chain fixtures."""
    def load_clocks(folder: Path):
        with (folder / 'data/flight.csv').open() as fh:
            fl = list(csv.DictReader(fh))
        with (folder / 'data/nora.csv').open() as fh:
            no = list(csv.DictReader(fh))
        return {
            'submit': [K['ticks'](r['submit_s']) for r in no],
            'gpu_start': [K['ticks'](r['gpu_start_s']) for r in fl],
            'gpu_end': [K['ticks'](r['gpu_end_s']) for r in fl],
        }

    def calc(a, b):
        diffs_a = {k: [y - x for x, y in zip(v, v[1:])] for k, v in a.items()}
        diffs_b = {k: [y - x for x, y in zip(v, v[1:])] for k, v in b.items()}
        within_100us = {
            k: [sum(abs(x - y) <= 10000 for x, y in zip(diffs_a[k], diffs_b[k])), len(diffs_a[k])]
            for k in a
        }
        dur_a = [e - s for s, e in zip(a['gpu_start'], a['gpu_end'])]
        dur_b = [e - s for s, e in zip(b['gpu_start'], b['gpu_end'])]
        even_eq = sum(dur_a[i] == dur_b[i] for i in range(0, len(dur_a), 2))
        odd_eq = sum(dur_a[i] == dur_b[i] for i in range(1, len(dur_a), 2))
        odd_deltas = sorted(set(dur_b[i] - dur_a[i] for i in range(1, len(dur_a), 2)))
        even_deltas = sorted(set(dur_b[i] - dur_a[i] for i in range(0, len(dur_a), 2)))
        # Also call unmodified v9 K['similarities']
        def mk(d):
            return {
                'device': {
                    k: {'first_tick': v[0], 'last_tick': v[-1], 'intervals_ticks': [y - x for x, y in zip(v, v[1:])]}
                    for k, v in d.items()
                }
            }
        v9_sim = K['similarities']([mk(a), mk(b)])[0]
        return {
            'rows': len(dur_a),
            'intervals': len(diffs_a['submit']),
            'independent_within_100us': within_100us,
            'independent_gpu_duration_equal': [even_eq + odd_eq, len(dur_a)],
            'even_equal': even_eq,
            'odd_equal': odd_eq,
            'even_delta_ticks': even_deltas,
            'odd_delta_ticks': odd_deltas,
            'v9_similarities': v9_sim,
        }

    r4 = load_clocks(ARCHIVE / 'runs/r4-day-F')
    v7_day = load_clocks(V7 / 'samples/v7/TEST-DAY')
    weights = {'submit': 12000, 'gpu_start': 15000, 'gpu_end': 32000}
    r4_alt = {k: [v + weights[k] * (i % 2) for i, v in enumerate(vals)] for k, vals in r4.items()}

    # Check actual CSVs on disk in chain/e2-uneven, chain/neon-full, chain/neon-sparse
    disk_cases = {}
    for tag in ('e2-uneven', 'neon-full', 'neon-sparse'):
        c0 = load_clocks(CLOSE / 'chain' / tag / 'TEST-DUSK-F')
        c1 = load_clocks(CLOSE / 'chain' / tag / 'TEST-DUSK-FN')
        res = calc(c0, c1)
        stored = json.loads((CLOSE / 'chain' / tag / 'v9-comparison.json').read_text())['v9_pairwise'][0]
        disk_cases[tag] = {
            'independent_within_100us': res['independent_within_100us'],
            'independent_gpu_duration_equal': res['independent_gpu_duration_equal'],
            'even_equal': res['even_equal'],
            'odd_equal': res['odd_equal'],
            'matches_v9_stored': res['v9_similarities'] == stored,
        }

    # Check E2's v9.json and v9.py
    e2_json = json.loads((E2 / 'v9.json').read_text())['light']['screen_copy_uneven_120_150_320us']
    e2_py = (E2 / 'v9.py').read_text()
    e2_drops_duration = "within_100us=K['similarities']([mk(a), mk(b)])[0]['within_100us']" in e2_py

    return {
        'r4_matches_v7_test_day': r4 == v7_day,
        'r4_e2_formula': calc(r4, r4_alt),
        'e2_v9_json_saved': e2_json,
        'e2_v9_py_omitted_gpu_duration_equal': e2_drops_duration,
        'disk_cases': disk_cases,
    }


def scan_all_json_flags():
    """Scan every JSON file in jobs/E1/close (excluding tmp) for any forbidden positive admission flag."""
    forbidden_true = {
        'gate', 'grant_timing', 'install_permitted', 'identity_verified',
        'source_authenticated', 'device_repeat_authenticated',
        'freshness_authenticated', 'repeat_F_checked', 'final_idle_observed',
        'runtime_changes',
    }
    violations = []
    scanned = 0

    def walk(obj, path_str, key_path=''):
        if isinstance(obj, dict):
            for k, v in obj.items():
                kp = f'{key_path}.{k}' if key_path else k
                if k in forbidden_true and v is True:
                    violations.append((path_str, kp, v))
                if k == 'assessment' and v != 'indeterminate':
                    violations.append((path_str, kp, v))
                walk(v, path_str, kp)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, path_str, f'{key_path}[{i}]')

    for p in sorted(CLOSE.rglob('*.json')):
        rel = p.relative_to(CLOSE)
        if rel.parts[0] == 'tmp':
            continue
        scanned += 1
        walk(json.loads(p.read_text()), rel.as_posix())
    return {'json_files_scanned': scanned, 'violations': violations}


def main():
    TMP.mkdir(parents=True, exist_ok=True)
    results = {}

    # 1. Manifests & integrity
    results['close_manifest'] = verify_manifest(CLOSE, EXPECTED_CLOSE_PIN, skip_dirs=('tmp',), expected_count=1991)
    prior = {}
    for rel, (pin, cnt) in EXPECTED_PRIOR.items():
        skip = ('tmp',)
        chk_unlisted = rel in ('jobs/E1/v9', 'jobs/E2/final')
        prior[rel] = verify_manifest(D / rel, pin, skip_dirs=skip, expected_count=cnt, check_unlisted=chk_unlisted)
    results['prior_manifests'] = prior
    results['neon_v9_files_unchanged'] = {k: sha(NE / k) == d for k, d in NE_PINS.items()}

    # Count what's in close/tmp (unlisted scratch)
    tmp_files = [p.relative_to(CLOSE).as_posix() for p in sorted((CLOSE / 'tmp').rglob('*')) if p.is_file()]
    results['close_tmp_unlisted_count'] = len(tmp_files)

    # 2. Patch replay
    results['patch_replay'] = check_patch_replay()

    # Load frozen v9 and close timechain
    M, C, K, TC, opts = load_close_modules()

    # 3. Timechain cases (B1, B2, B3)
    results['timechain'] = check_timechain_cases(M, C, K, TC, opts)

    # 4. Independent counterexample probes
    results['counterexamples'] = probe_counterexamples(M, C, K, TC, opts)

    # 5. Targeted daytime decode & negative control verification
    results['day_targeted'] = check_day_targeted(M, C, K, opts)

    # 6. 345/690 and 0/689 erratum verification
    results['erratum_345_690'] = check_345_690_erratum(K)

    # 7. Global admission flag scan
    results['flag_scan'] = scan_all_json_flags()

    out_path = OUT / 'verify_close_results.json'
    out_path.write_text(json.dumps(results, indent=2, sort_keys=True, ensure_ascii=False) + '\n')
    print(json.dumps({
        'close_manifest_ok': results['close_manifest']['ok'],
        'close_files': results['close_manifest']['listed_count'],
        'v9_ok': results['prior_manifests']['jobs/E1/v9']['ok'],
        'v9_files': results['prior_manifests']['jobs/E1/v9']['listed_count'],
        'patch_ok': results['patch_replay']['all_match_close'],
        'scenarios_ok': all(v['exact_match_stored'] and v['edge_arithmetic_ok'] for v in results['timechain']['scenarios'].values()),
        'flag_violations': len(results['flag_scan']['violations']),
        'out': str(out_path),
    }, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
