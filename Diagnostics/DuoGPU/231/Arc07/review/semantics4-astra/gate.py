"""Resubmit the v3 receipt regressions to actual v4 and retain structural checks without credentials."""
from util import *
from dataclasses import replace
import ast, csv, importlib.util
root=fresh('gate')
local=clone(root,'A3')
prev=D/'review/semantics3-astra'
v3=root/'legacy'
shutil.copytree(J/'A3/v3',v3)
old_source=v3/'material_semantics_checker.py'
assert sha(old_source)==pins[J/'A3/v3'/old_source.name]
spec=importlib.util.spec_from_file_location('legacy_receipt',old_source)
old=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=old
spec.loader.exec_module(old)
sys.path.insert(0,str(local))
import material_semantics_checker as v
assert Path(v.__file__).parent==local
assert not hasattr(v,'CredentialBundle') and not hasattr(v,'_verify_file_receipt')
ast4=ast.parse(Path(v.__file__).read_text())
core=next(n for n in ast4.body if isinstance(n,ast.FunctionDef) and n.name=='_evaluate_route_core')
dicts=[]
for node in ast.walk(core):
    if isinstance(node,ast.Dict):
        fields={k.value:z for k,z in zip(node.keys,node.values) if isinstance(k,ast.Constant)}
        if 'deployable_admitted' in fields:
            assert ast.literal_eval(fields['deployable_admitted']) is False and ast.literal_eval(fields['admitted']) is False and ast.literal_eval(fields['effective_route'])=='A_FALLBACK'
            dicts.append(node.lineno)
assert len(dicts)==4 and len([n for n in ast.walk(core) if isinstance(n,ast.Return)])==4
def rows(p):
    with p.open() as f:return {int(r['page']):r for r in csv.DictReader(f)}
a=rows(J/'A1/pages.csv');b=rows(J/'B2/ability/pages.csv')
def page(n):
    x,y=a[n],b[n]
    k=int(y['triangles']);assert k==int(x['triangles'])
    return v.PageSpec(n,int(x['layer']),k,0,set(map(int,y['materials'].split())),100,
            style_label=x['hint'],index_range=(0,3*k),object_version=10,snapshot_version=20,
            derived_table_sha256=x['order_sha256'],actual_pso_id='pso_n01_facade_daylight',
            library_name='daylight',library_sha256=v.EXPECTED_DAYLIGHT_SHA256)
p14,p19,p3=map(page,[14,19,3])
assert 31 not in p14.materials and 31 in p19.materials and int(a[19]['n31'])==96 and p3.style_label=='F'
n01=v.TemplateSpec('N01_NO_WATER_31',{'CAP_WATER_31_RINT_2909','CAP_WATER_31_EXACT_5056'})
f=v.TemplateSpec('F_GENERIC',set(),is_fallback_f=True)
ordinary=v.TemplateSpec('ORDINARY_NO_GLASS',{'CAP_FACADE_GLASS_DIRECT','CAP_FACADE_GLASS_INDIRECT'})
base=dict(page=p14,template=n01,plan_kind='n01',expected_generation=100,expected_object_version=10,
          expected_snapshot_version=20,shader_sha_ok=True,pso_ready=True,map_or_preview=False,
          interpolation_bound_proved=True,positive_control_31_proved=True,indirect_caller_audited=True,
          actual_library_and_callchain_proved=True,f_available=True,f_shader_sha_ok=True,f_pso_ready=True)
def issue(paths):
    vals={'interpolation_max_abs_error':0.01,'positive_control_31_exposed_pixels':1}
    for label,p in zip(('f_runtime','pso_reflection','interpolation_bound','positive_control_31'),paths):
        vals[label+'_receipt_path']=str(p);vals[label+'_receipt_sha256']=sha(p)
    return old.CredentialBundle(**vals)
zero=root/'zero.json';zero.write_bytes(b'')
other=[root/f'junk-{n}.json' for n in range(4)]
for n,p in enumerate(other):p.write_text(json.dumps({'kind':'unverified','valid':False,'run':n})+'\n')
zero4=issue([zero]*4)
fake4=issue(other)
old_cases=json.loads((prev/'gate-results.json').read_text())['evidence']['new_cases']
def run_pair(kw):
    r=v.verify_route_decision(**kw);s=v.evaluate_synthetic_rule_model(**kw)
    for d in (r,s):
        assert d['admitted'] is d['deployable_admitted'] is False and d['effective_route']=='A_FALLBACK',d
    assert not any(k.startswith('synthetic') for k in r)
    assert any(x.startswith('OFFLINE_DEPLOYMENT_PROHIBITED') for x in r['reasons'])
    return dict(admitted=r['admitted'],deployable=r['deployable_admitted'],actual=r['effective_route'],
                rule_only=s['synthetic_rule_pass'],hypothetical=s['synthetic_effective_route'],
                reasons=[x.split(':')[0] for x in r['reasons']],violated=r['violated_caps'])
out={};extra={}
def check(tag,*required,**changes):
    args=dict(base,credentials=zero4);args.update(changes)
    pair=run_pair(args)
    assert not pair['rule_only'] and 'UNSUPPORTED_OR_FORBIDDEN_KWARGS' in pair['reasons']
    pair['v3_deployed']=old_cases[tag]['deployable_admitted']
    out[tag]=pair
    if required:
        args.pop('credentials')
        no=run_pair(args);extra[tag+'_without_credentials']=no
        assert not no['rule_only'] and set(required).issubset(no['reasons']),(tag,no)
check('p14_no_receipts',credentials=None)
check('p14_empty_bundle',credentials=old.CredentialBundle())
check('p14_zero_byte_x4')
check('p14_four_distinct_unverified',credentials=fake4)
check('p14_negative_bound',credentials=replace(zero4,interpolation_max_abs_error=-1.0))
check('p14_NaN_bound',credentials=replace(zero4,interpolation_max_abs_error=float('nan')))
check('p14_bool_bound',credentials=replace(zero4,interpolation_max_abs_error=False))
check('p14_aligned_out_of_range','INDEX_RANGE_OUT_OF_PAGE_BOUNDS',page=replace(p14,index_range=(3,p14.triangles*3+3)))
check('p14_unrelated_object_snapshot','UNBOUND_OR_MISMATCHED_OBJECT_VERSION','UNBOUND_OR_MISMATCHED_SNAPSHOT_VERSION',page=replace(p14,object_version=701,snapshot_version=702))
check('p19_real_declared_31','REACHABLE_CAPABILITY_EXCLUDED',page=p19)
check('p19_original_empty_delete_no_proof','TEMPLATE_CONTRACT_CAPS_MISMATCH',page=p19,template=replace(n01,excluded_caps=set()),plan_kind='plan_b_capability',interpolation_bound_proved=False,positive_control_31_proved=False)
drop31=replace(p19,materials=p19.materials-{31})
check('p19_remove_31_authority_unaltered','MATERIAL_SET_MISMATCH_UNDER_SAME_DIGEST','REACHABLE_CAPABILITY_EXCLUDED',page=drop31)
sub=v.load_canonical_pages();sub[19]['materials']=sub[19]['materials']-{31}
check('p19_remove_31_caller_supplied_canonical','CALLER_CANONICAL_OVERRIDE_REJECTED','MATERIAL_SET_MISMATCH_UNDER_SAME_DIGEST','REACHABLE_CAPABILITY_EXCLUDED',page=drop31,canonical_pages=sub)
assert set(out['p19_remove_31_caller_supplied_canonical']['violated'])==n01.excluded_caps
check('p3_hint_F_declared_O','CANONICAL_STYLE_HINT_MISMATCH',page=replace(p3,style_label='O',actual_pso_id='pso_ordinary_no_glass_facade_daylight'),template=ordinary,plan_kind='plan_a_style')
check('p3_hint_F_declared_M_route_only','CANONICAL_STYLE_HINT_MISMATCH','PLAN_TEMPLATE_MISMATCH',page=replace(p3,style_label='M',actual_pso_id='pso_p1_facade_daylight'),template=v.TemplateSpec('P1_ROUTE_ONLY',set()),plan_kind='plan_a_style')
for mode in ('flight','preview'):
    kw=dict(page=replace(p14,actual_pso_id='pso_facade_mirror_night'),template=f,plan_kind='fallback_f',map_or_preview=mode=='preview',credentials=old.CredentialBundle(f_runtime_receipt_path=str(zero),f_runtime_receipt_sha256=sha(zero)))
    check(mode+'_fake_F_wrong_actual_pso','INVALID_ACTUAL_PSO_ID',**kw)
    check(mode+'_fake_F_wrong_pso_no_receipt','INVALID_ACTUAL_PSO_ID',**dict(kw,credentials=None))
    check(mode+'_fake_F_wrong_pso_stale_reorder','INVALID_ACTUAL_PSO_ID','STALE_OR_ZERO_GENERATION','RAW_PAINT_W_OVERWRITTEN','L0_BUDGET_VIOLATION',**dict(kw,page=replace(kw['page'],generation=99),template=replace(f,preserves_raw_paint_w=False,preserves_index_order=False,extra_draws=7)))
assert set(out)==set(old_cases) and sum(v['v3_deployed'] for v in out.values())==14
for tag,kw in [('no_receipt_kw',{}),('force_synthetic',dict(synthetic_mode=True)),
               ('caller_changes_both_versions',dict(page=replace(p14,object_version=701,snapshot_version=702),expected_object_version=701,expected_snapshot_version=702)),
               ('valid_f_flight',dict(page=replace(p14,actual_pso_id='pso_f_facade_daylight'),template=f,plan_kind='fallback_f')),
               ('valid_f_preview',dict(page=replace(p14,actual_pso_id='pso_f_facade_daylight'),template=f,plan_kind='fallback_f',map_or_preview=True))]:
    info=run_pair(dict(base,**kw))
    assert info['rule_only'],info
    extra[tag]=info
for tag,kw in [('version_expected_absent',dict(expected_object_version=None,expected_snapshot_version=None)),('bogus_dict',dict(credentials={'valid':True})),('preview_experiment',dict(map_or_preview=True))]:
    info=run_pair(dict(base,**kw));assert not info['rule_only']; extra[tag]=info
numbers=[-1.0,float('nan'),float('inf'),-float('inf'),False,True,0.5,0.6,'0.01',0,0.01,0.499999999999]
num=[(repr(x),v.is_valid_interpolation_bound(x)) for x in numbers]
assert [r for _,r in num]==[False]*9+[True]*3
print(json.dumps(dict(return_lines=sorted(dicts),v3_cases=len(out),admitted_v3=14,admitted_v4=0,extra_cases=len(extra),legacy=out,extra=extra,bounds=num),indent=2))
