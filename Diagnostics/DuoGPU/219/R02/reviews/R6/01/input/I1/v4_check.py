"""CPU-only controls and exact preservation checks for the optional v4 observations."""
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

import patch
import slope

HERE = Path(__file__).resolve().parent
ARCHIVE = patch.D / 'frames/b219/meter'
INPUTS = sorted(ARCHIVE.glob('*/data'))


def record(work=(.1, .10, .15, .15), a=.1, b=.15, gap=.25, inner=6.0, **opts):
    series = (a,)*3 + work + (b,)*3
    group = []
    for i, value in enumerate(series):
        role = 'before' if i < 3 else 'after' if i >= len(series)-3 else 'sample'
        group.append(dict(role=role, valid=role=='sample', _id=100+i,
                          ordinal=i if i<3 else i-3 if role=='sample' else i-len(series)+3,
                          gpu_ms=value, _gap=inner if i==len(series)//2 else .1))
    block = dict(thermal=False, run_thermal_drift=False, writes_drift=True,
                 pstate_unsettled=False, settle_count=0, incomplete=False,
                 before_ms=a, after_ms=b, pre_warmup_gap_ms=gap, bracket_max_gap_ms=inner)
    block.update(opts)
    return block,group


def diagnose(prior=False, anchor=.1, **values):
    return slope.signature_v4(*record(**values), anchor, prior)


def run_cli(paths, enabled):
    cmd=[sys.executable, '-B', HERE/'slope.py']
    if enabled:
        cmd+=['--drift-v4']
    return subprocess.run(cmd+paths,capture_output=True)


class NegativeControls(unittest.TestCase):
    def test_anchor_quantile_is_interpolated_and_no_zero_filter(self):
        self.assertAlmostEqual(slope.q20([.5,.1,.2]),.14)
        self.assertEqual(slope.q20([1]),1)
        for x in (0,None,math.inf,-1,float('nan'),True):
            self.assertIsNone(slope.q20([.1,x,.1]))
        self.assertIsNone(slope.q20([]))

    def test_inheritance_requires_prior_or_long_gap_and_no_probe(self):
        def inherited(**opts):
            return 'carryover_recovery' in diagnose(a=.2,b=.12,**opts)['drift_signature_v4']
        self.assertTrue(inherited(prior=True))
        self.assertTrue(inherited(gap=5.001))
        self.assertFalse(inherited(gap=5))
        self.assertFalse(inherited(prior=True,settle_count=2))
        self.assertFalse(inherited(gap=7,settle_count=2))
        self.assertNotIn('carryover_recovery',
                         diagnose(a=.473,b=.247,gap=60,anchor=.0714)['drift_signature_v4'])

    def test_split_has_one_best_change_and_gap_at_exact_command(self):
        step=diagnose()['step']
        self.assertEqual((step['command'],step['ordinal'],step['role']),(105,2,'sample'))
        self.assertIsNone(diagnose(inner=5)['step'])
        self.assertIsNone(diagnose(a=.1,b=.124,work=(.1,.1,.124,.124))['step'])
        block,group=record()
        group[4]['_gap'],group[5]['_gap']=9.,.1
        self.assertIsNone(slope.signature_v4(block,group,.1,False)['step'])
        self.assertIsNone(diagnose(a=.1,b=.1,work=(8.,)*4)['step'])

    def test_tied_ranks_and_sign(self):
        self.assertIsNone(slope.kendall_ordinal([.1,.1,.1]))
        self.assertAlmostEqual(slope.kendall_ordinal([1,1,2,2]),4/math.sqrt(24))
        noisy=(1.,2.,4.,3.,5.,6.,7.,8.)
        self.assertIn('subtier_trend_kendall',diagnose(work=noisy)['drift_signature_v4'])
        self.assertNotIn('subtier_trend_kendall',diagnose(work=noisy[::-1])['drift_signature_v4'])

    def test_coherence_does_not_overwrite_or_classify_as_frequency(self):
        self.assertEqual(diagnose()['regime_coherence'],'global_power_or_clock_signature')
        for work in ((.15,.15,.1,.1),(.1,)*4,(.1,.1,.8,.8)):
            self.assertEqual(diagnose(work=work)['regime_coherence'],'workload_divergent_shift')

    def test_missing_control_hot_or_no_warning_stays_unlabelled(self):
        for field,value in [('thermal',True),('run_thermal_drift',True),('writes_drift',False),
                            ('pstate_unsettled',True),('incomplete',True),
                            ('bracket_max_gap_ms',None),('anchor',None)]:
            d=diagnose(**{field:value})
            self.assertEqual(d['drift_signature_v4'],[])
            self.assertIsNone(d['regime_coherence'])
            self.assertTrue(d['reason'])

    def test_discontinuous_missing_bad_zero_or_check_only(self):
        for field,value in [('_id',999),('_gap',None),('gpu_ms',0),('gpu_ms',math.inf),
                            ('gpu_ms',None),('valid',False),('role','check')]:
            b,g=record()
            g[4][field]=value
            d=slope.signature_v4(b,g,.1,False)
            self.assertIsNone(d['step_command'])
            self.assertIsNone(d['regime_coherence'])

    def test_inconsistent_legacy_count_cannot_invent_commands(self):
        out=dict(drift_version='legacy',mode='quick',status='passed',submitted=100,blocks=[])
        slope.diagnose_v4(out,[])
        self.assertEqual(out['drift_diag']['reason'],'unverified_order')
        self.assertIsNone(out['drift_diag']['command_source'])

    def test_source_preservation_and_no_selection(self):
        ordinary=run_cli(INPUTS,False)
        trial=run_cli(INPUTS,True)
        self.assertEqual((ordinary.returncode,trial.returncode),(0,0))
        self.assertEqual(ordinary.stdout,(HERE/'b219-offline.json').read_bytes())
        self.assertEqual(trial.stdout,(HERE/'b219-v4.json').read_bytes())
        replay=json.loads(trial.stdout)
        v4=deepcopy(replay)
        self.assertEqual(len(replay['runs']),7)
        stats=Counter()
        for run in replay['runs']:
            info=run.pop('drift_diag')
            self.assertEqual(info['frequency'],'unknown')
            self.assertFalse(info['fps_adjusted'] or info['sample_selection'])
            if run['status']!='passed':
                self.assertEqual(info['reason'],'outcome_only')
                self.assertTrue(all('drift_diag' not in b for b in run['blocks']))
                continue
            self.assertEqual(info['controls'],6*len(run['blocks']))
            self.assertEqual(info['command_source'],'inferred_after_blas')
            for b in run['blocks']:
                d=b.pop('drift_diag')
                if b['drift_class']=='unclassified':
                    stats.update(d['drift_signature_v4'])
                    stats.update([d['regime_coherence'],'labelled' if d['drift_signature_v4'] else 'unresolved'])
        self.assertEqual(replay,json.loads(ordinary.stdout))
        backwards=json.loads(run_cli(INPUTS[::-1],True).stdout)
        self.assertEqual(backwards['runs'][::-1],v4['runs'])
        print('Archive: 7/7 retained, reversed run order invariant, all original fields identical',dict(stats))

    def test_bad_input_or_duplicate_run_never_upgraded(self):
        for paths in (INPUTS[:1]*2,[HERE/'intake/N01']):
            ordinary,trial=(run_cli(paths,enabled) for enabled in (False,True))
            self.assertEqual(ordinary.returncode,trial.returncode)
            self.assertNotEqual(ordinary.returncode,0)
            self.assertFalse(ordinary.stdout or trial.stdout)


if __name__=='__main__':
    unittest.main(verbosity=2)
