"""Crosscheck the exact frozen v4 output bytes against old oversight records and the current test log."""
from util import *
from collections import Counter
import csv
r2=D/'review/semantics2-astra';r3=D/'review/semantics3-astra'
def load(p):
    if p in pins:assert sha(p)==pins[p]
    return json.loads(p.read_text())
x=load(J/'A3/v4/checker_selftest.json')
g=x['gate_and_synthetic_verification']; ordinary=g['production_gate_results']; syn=g['synthetic_rule_model_isolated_tests']['results']
old=load(r2/'gates.json')['tests']
assert len(ordinary)==len(syn)==58 and set(ordinary)==set(syn)
assert set(old).issubset(ordinary)
assert all(d['deployable_admitted'] is False and d['effective_route']=='A_FALLBACK' for d in ordinary.values())
assert all(d['deployable_admitted'] is False for d in syn.values())
audit=x['d1_and_a1_b2_first_draft_analysis']
actual=list(csv.DictReader((J/'A3/v4/page_capabilities.csv').open()))
assert len(actual)==22 and all(r['a1_deployable_admitted']==r['b2_n01_deployable_admitted']=='0' and r['a1_l0_routes_observed']==r['b2_l0_routes_observed']=='F' for r in actual)
assert [int(r['page']) for r in actual if int(r['tris_31'])]==[19]
assert int(actual[18]['tris_31'])==96
w=load(J/'A3/v4/wall27_summary.json')['e2_6_supplementary_probes_verified']
cpu=load(r3/'wall-results.json')['supplement']
assert len(cpu)==len(w)==6
rgbs={}
for name,r in cpu.items():
    items=[(k,t['result_hex']) for k,t in w.items() if k.startswith(name+'_')]
    assert len(items)==1
    k,rgb=items[0]
    assert len(rgb.split(','))==3 and all(len(c)==8 for c in rgb.split(','))
    assert rgb==r['cpu_F']==r['v3']!=r['cpu_mutant']
    rgbs[k]=rgb
old_anchors=set()
for p in (r2/'input-lock.sha256',r3/'input-lock.sha256'):
    for line in p.read_text().splitlines():old_anchors.add(Path(line.split('  ',1)[1]))
def originals(j):
    return {p for p in (J/j).rglob('*') if p.is_file() and not p.is_relative_to(J/j/'v4')}
anchor={}
for j in ('A3','C1'):
    src=originals(j)
    extra=sorted([str(p.relative_to(J/j)) for p in src-old_anchors])
    anchor[j]=dict(all_files=len(src),in_earlier_locks=len(src&old_anchors),unlisted_prior_locks=extra)
paths=load(R/'paths.json')
for job in ['A3','C1']:
    assert all(t['rc']==2 for flag,d in paths['negatives'].items() if flag.startswith(job+'/') for t in d.values())
case=load(R/'gate.json')
print(json.dumps(dict(frozen_v4=dict(paired_cases=len(ordinary),old_cases=len(old),archived_admitted=0,synthetic_only=[k for k,t in syn.items() if t['synthetic_rule_pass']],deployable_a1_b2_each=0,l0_pages_per_plan=22,mat31_triangles=96),supplementary_RGB_equal_to_prior_CPU=rgbs,old_input_coverage=anchor,challenged_cases=case['v3_cases']+case['extra_cases'],normal_path_rejections=paths['counts']),indent=2))
