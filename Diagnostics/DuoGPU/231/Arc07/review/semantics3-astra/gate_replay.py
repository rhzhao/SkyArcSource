"""Replay prior review matrix on frozen v3 copies and challenge the typed receipt boundary."""
import contextlib,csv,hashlib,io,json,pathlib,sys,tempfile
from dataclasses import replace
assert __debug__
P=pathlib.Path
R=P(__file__).resolve().parent;D=R.parents[1]; A=R/'frozen/A3';prev=D/'review/semantics2-astra'
dest=P(tempfile.mkdtemp(prefix='a3-gate-',dir=R/'tmp'))
# Original fixture definitions, old expected verdicts, and prior wall probes. Run against R/frozen/A3.
code=(prev/'gates.py').read_text()
g={'__file__':str(R/'old_gates.py')}
s=io.StringIO()
with contextlib.redirect_stdout(s):exec(compile(code,str(prev/'gates.py'),'exec'),g)
prior=json.loads(s.getvalue()); old=json.loads((prev/'gates.json').read_text())
ver=g['route']; p14,p19,p3=[g[x] for x in ['p14','p19','p3']];hyp=g['hyp']
assert not any(v['accepted'] for v in prior['tests'].values())
assert not any(v['violation'] for v in prior['walltests'].values())
assert all(set(prior[k])==set(old[k]) for k in ['tests','walltests'])
assert prior['routes']==old['routes'] and prior['captures']==old['captures']
assert sum(v['violation'] for v in old['tests'].values())==20
assert sum(v['violation'] for v in old['walltests'].values())==6
assert prior['walltests']['true_single_wood_negative']['mismatches']==prior['walltests']['wrong_brick_order']['mismatches']==1
review={'replay_counts': {'old_route_cases':len(prior['tests']),'old_bad_routes':sum(v['violation'] for v in old['tests'].values()),'accepted_on_booleans':0,'old_wall_cases':len(prior['walltests']),'old_missed_wall':6,'remaining_missed_wall':0},'archive':{k:prior[k] for k in ('routes','captures')},'old_route_replay':{k:{'route':v['actual'],'deployed':v['accepted'],'reasons':v['reasons']} for k,v in prior['tests'].items()},'old_wall_replay':prior['walltests']}
def fake(paths):
    fields={'interpolation_max_abs_error':.01,'positive_control_31_exposed_pixels':1}
    for k,p in zip(['f_runtime','pso_reflection','interpolation_bound','positive_control_31'],paths):
        fields[k+'_receipt_path']=str(p)
        fields[k+'_receipt_sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    return ver.CredentialBundle(**fields)
empty=dest/'zero.json';empty.write_bytes(b'')
junk=[dest/f'junk-{n}.json' for n in range(4)]
for n,p in enumerate(junk):p.write_text(json.dumps({'kind':'unverified','valid':False,'run':n})+'\n')
blank=fake([empty]*4); unverified=fake(junk)
# Replay the original requests with four checksum-matching empty receipts to isolate structural rejections.
old_call='res=route.verify_route_decision(**a)'
assert code.count(old_call)==1
text=code.replace(old_call,'res=route.verify_route_decision(**a,credentials=empty_receipts)')
ss=io.StringIO()
with contextlib.redirect_stdout(ss):exec(compile(text,'reissued_prior_matrix','exec'),{'__file__':str(R/'old_gates.py'),'empty_receipts':blank})
emptymatrix=json.loads(ss.getvalue())['tests']
accepted=[k for k,v in emptymatrix.items() if v['accepted']]
assert accepted==['baseline_hypothesis_14'],accepted
review['old_47_with_zero_byte_receipts']={'admitted':accepted,'rejected':len(emptymatrix)-len(accepted),'old_20_rejected':sum(v['violation'] and not emptymatrix[k]['accepted'] for k,v in old['tests'].items())}
cases={}
def test(tag,**kw):
    args=dict(hyp,credentials=blank)
    args.update(kw)
    out=ver.verify_route_decision(**args)
    out2=ver.evaluate_synthetic_rule_model(**args)
    assert not out2['deployable_admitted']
    cases[tag]={k:out[k] for k in ('deployable_admitted','effective_route','reasons','violated_caps')}
    cases[tag]['synthetic_rule_pass']=out2['synthetic_rule_pass']
test('p14_no_receipts',credentials=None)
test('p14_empty_bundle',credentials=ver.CredentialBundle())
test('p14_zero_byte_x4')
test('p14_four_distinct_unverified',credentials=unverified)
test('p14_negative_bound',credentials=replace(blank,interpolation_max_abs_error=-1.0))
test('p14_NaN_bound',credentials=replace(blank,interpolation_max_abs_error=float('nan')))
test('p14_bool_bound',credentials=replace(blank,interpolation_max_abs_error=False))
test('p14_aligned_out_of_range',page=replace(p14,index_range=(3,p14.triangles*3+3)))
test('p14_unrelated_object_snapshot',page=replace(p14,object_version=701,snapshot_version=702))
test('p19_real_declared_31',page=p19)
test('p19_original_empty_delete_no_proof',page=p19,template=replace(g['n01'],excluded_caps=set()),plan_kind='plan_b_capability',interpolation_bound_proved=False,positive_control_31_proved=False)
test('p19_remove_31_authority_unaltered',page=replace(p19,materials=p19.materials-{31}))
canon=ver.load_canonical_pages()
assert 31 in canon[19]['materials'] and canon[3]['a1_hint']=='F'
canon[19]['materials']=canon[19]['materials']-{31}
test('p19_remove_31_caller_supplied_canonical',page=replace(p19,materials=p19.materials-{31}),canonical_pages=canon)
test('p3_hint_F_declared_O',page=replace(p3,style_label='O',actual_pso_id='pso_ordinary_no_glass_facade_daylight'),template=g['O'],plan_kind='plan_a_style')
test('p3_hint_F_declared_M_route_only',page=replace(p3,style_label='M',actual_pso_id='pso_p1_facade_daylight'),template=ver.TemplateSpec('P1_ROUTE_ONLY',set()),plan_kind='plan_a_style')
for mode in ('flight','preview'):
    args={'map_or_preview':mode=='preview','page':replace(p14,actual_pso_id='pso_facade_mirror_night'),'plan_kind':'fallback_f','template':g['f'],'credentials':ver.CredentialBundle(f_runtime_receipt_path=str(empty),f_runtime_receipt_sha256=blank.f_runtime_receipt_sha256)}
    test(mode+'_fake_F_wrong_actual_pso',**args)
    test(mode+'_fake_F_wrong_pso_no_receipt',**dict(args,credentials=None))
    test(mode+'_fake_F_wrong_pso_stale_reorder',**dict(args,page=replace(args['page'],generation=99),template=replace(g['f'],preserves_raw_paint_w=False,preserves_index_order=False,extra_draws=7)))
assert cases['p14_zero_byte_x4']['deployable_admitted']
assert cases['p19_remove_31_caller_supplied_canonical']['deployable_admitted']
assert not any(cases[k]['deployable_admitted'] for k in ('p19_real_declared_31','p19_original_empty_delete_no_proof','p19_remove_31_authority_unaltered','p14_no_receipts','p14_empty_bundle'))
review['evidence']={'zero_file_sha256':blank.f_runtime_receipt_sha256,'new_cases':cases}
print(json.dumps(review,indent=2))
