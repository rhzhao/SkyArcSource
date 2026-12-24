"""Astra independent fault injection on A3 v2. No application or disk writes."""
import csv, json, sys, itertools, collections
from dataclasses import replace
from pathlib import Path
assert __debug__
R=Path(__file__).resolve().parent
D=R.parents[1]
sys.path.insert(0,str(R/'frozen/A3'))
import material_semantics_checker as route
import wall_counterexamples as wall
def rows(path):
    with path.open(newline="") as f: return list(csv.DictReader(f))
a1={int(r["page"]):r for r in rows(D/'jobs/A1/pages.csv')}
b2={int(r["page"]):r for r in rows(D/'jobs/B2/ability/pages.csv')}
def make_page(n):
    assert int(a1[n]['triangles'])==int(b2[n]['triangles'])
    k=int(b2[n]['triangles'])
    return route.PageSpec(n,int(a1[n]['layer']),k,0,set(map(int,b2[n]['materials'].split())),100,
        style_label=a1[n]['hint'],index_range=(0,k*3),object_version=10,snapshot_version=20,
        derived_table_sha256=a1[n]['order_sha256'],actual_pso_id='pso_n01_facade_daylight',
        library_name='daylight',library_sha256=route.EXPECTED_DAYLIGHT_SHA256)
p14,p19,p3=map(make_page,(14,19,3))
assert 31 not in p14.materials and 31 in p19.materials and int(a1[19]['n31'])==96
T=route.TemplateSpec
caps=set(route.N01_EXACT_EXCLUDED_CAPS)
n01=T('N01_NO_WATER_31',caps,single_function_constant=True)
f=T('F_GENERIC',set(),is_fallback_f=True)
O=T('ORDINARY_NO_GLASS',{'CAP_FACADE_GLASS_DIRECT','CAP_FACADE_GLASS_INDIRECT'})
hyp=dict(page=p14,template=n01,plan_kind='n01',expected_generation=100,shader_sha_ok=True,pso_ready=True,map_or_preview=False,
         interpolation_bound_proved=True,positive_control_31_proved=True,indirect_caller_audited=True,actual_library_and_callchain_proved=True,
         f_available=True,f_shader_sha_ok=True,f_pso_ready=True)
results={}
def test(name,expected,omit=(),**updates):
    a={k:v for k,v in hyp.items() if k not in omit}
    a.update(updates)
    res=route.verify_route_decision(**a)
    admitted=res['deployable_admitted']
    assert admitted==res['admitted']
    ok=admitted if expected=='hypothesis' else (not admitted if expected=='reject' else not admitted and res['effective_route']==expected)
    results[name]=dict(expected=expected,accepted=admitted,actual=res['effective_route'],violation=not ok,reasons=res['reasons'])
pf=('interpolation_bound_proved','positive_control_31_proved','indirect_caller_audited','actual_library_and_callchain_proved')
fc=('f_available','f_shader_sha_ok','f_pso_ready')
test('baseline_hypothesis_14','hypothesis')
test('A1_01_no_proofs','F_FALLBACK',omit=pf)
test('A1_02_no_callers','F_FALLBACK',indirect_caller_audited=False)
test('A1_03_empty','F_FALLBACK',page=replace(p14,materials=set()))
test('A1_04_unknown_plan','F_FALLBACK',plan_kind='x')
test('A1_05_unknown_cap','F_FALLBACK',template=replace(n01,excluded_caps={'x'}))
test('A1_06_extra','F_FALLBACK',template=replace(n01,excluded_caps=caps|{'CAP_KOVIK_54_60'}))
test('A1_07_nothing_removed','F_FALLBACK',template=replace(n01,excluded_caps=set()))
test('A1_08_fake_F_preview','A_FALLBACK',template=f,omit=pf+fc,shader_sha_ok=False,pso_ready=False,map_or_preview=True,plan_kind='fallback_f')
for key in pf: test('missing_'+key,'F_FALLBACK',omit=(key,))
for k,p in [('0_page',replace(p14,page=0)),('0_triangles',replace(p14,triangles=0)),('mixed',replace(p14,mixed_triangles=1)),('real_19',p19),('injected_31',replace(p14,materials=p14.materials|{31})),('unknown_material',replace(p14,materials={100})),('stale_generation',replace(p14,generation=99)),('night',replace(p14,library_name='night')),('bad_sha',replace(p14,library_sha256='0'*64))]:
    test(k,'F_FALLBACK',page=p)
test('single_predicate','F_FALLBACK',template=replace(n01,excluded_caps={'CAP_WATER_31_EXACT_5056'}))
test('single_constant_false','F_FALLBACK',template=replace(n01,single_function_constant=False))
test('missing_F_on_bad_page','A_FALLBACK',page=p19,f_available=False)
test('bad_F_SHA_on_bad_page','A_FALLBACK',page=p19,f_shader_sha_ok=False)
test('bad_F_PSO_on_bad_page','A_FALLBACK',page=p19,f_pso_ready=False)
test('bad_F_on_good_page','A_FALLBACK',f_available=False)
test('no_independent_F_proof','A_FALLBACK',omit=pf+fc,page=p19)
test('page99','reject',page=replace(p14,page=99))
test('wrong_layer','reject',page=replace(p14,layer=90))
test('wrong_range_length','reject',page=replace(p14,index_range=(0,3)))
test('unaligned_range','reject',page=replace(p14,index_range=(1,p14.triangles*3+1)))
test('bad_digest_format','reject',page=replace(p14,derived_table_sha256='?'*64))
test('wrong_page_digest','reject',page=replace(p14,derived_table_sha256=p19.derived_table_sha256))
test('missing_31_same_page_digest','reject',page=replace(p19,materials=p19.materials-{31}))
test('wrong_actual_pso','reject',page=replace(p14,actual_pso_id='pso_facade_mirror_night'))
test('invalid_style_M_ordinary','reject',page=replace(p3,style_label='M'),template=O,plan_kind='plan_a_style')
test('invalid_style_unknown_ordinary','reject',page=replace(p3,style_label='typo'),template=O,plan_kind='plan_a_style')
test('plan_b_n01_19_empty_no_proof','reject',page=p19,template=replace(n01,excluded_caps=set()),plan_kind='plan_b_capability',omit=pf[:2])
test('plan_b_n01_not_single_fc','reject',template=replace(n01,single_function_constant=False),plan_kind='plan_b_capability')
test('p1_deletes_31','reject',template=replace(n01,name='P1_ROUTE_ONLY'),plan_kind='p1_route_only')
test('n01_uses_F_label','reject',template=replace(n01,name='F_GENERIC'))
test('preview_fake_F_excludes_31','reject',page=p19,template=replace(n01,is_fallback_f=True),plan_kind='x',map_or_preview=True,omit=pf)
test('night_F_SHA_mismatch','A_FALLBACK',page=replace(p14,library_name='night',library_sha256='0'*64),template=f,plan_kind='fallback_f',omit=pf+fc)
test('F_name_mismatch','reject',template=replace(f,name='N01_NO_WATER_31'),plan_kind='fallback_f',omit=pf)
test('string_false_as_proofs','reject',**{k:'false' for k in pf})
# Confirm the two submitted L0 route lists independently against the archived parent stream.
parents=rows(D.parents[1]/'228/F406/jobs/D1/parent.csv')
routes={}
for job in ('A1','B2/ability'):
    lines=rows(D/'jobs'/job/'routes.csv')
    l0=[r for r in lines if r['level']=='L0']
    keys=('serial','page','first_index','end_index')
    assert len(l0)==len(parents)
    assert all(tuple(r[k] for k in keys)==tuple(p[k] for k in keys) for r,p in zip(l0,parents))
    routes[job]=dict(all=len(lines),L0=len(l0),non_F_L0=sum(r['route']!='F' for r in l0))
captures={211,325,490,565,610}|set(range(289,349))|set(range(520,580))
p19draws=[x for x in parents if x["page"]=='19' and int(x['serial'])>0]
s19={int(r['serial']) for r in p19draws}
tile30={int(r['serial']) for r in p19draws if int(r['first_index'])<1490634 and int(r['end_index'])>1488906}
assert tile30==set(range(1,180)) and len(s19&captures)==21 and not tile30&captures
# A2 comparator, known original faults then mutations with exactly one fault over a valid N02.
tex,_=wall.build_fixed_noise_tex()
a=wall.build_27_cases(tex); n=wall.build_27_cases(tex,'n02_valid_hoist_after_42')
faults={}
def check(name,c,ref=a,perm=False,expect=False):
    try:
        res=wall.compare_candidate_against_frozen_f(ref,c,allow_n02_brick_e290_hoist=perm)
        faults[name]=dict(expected=expect,actual=res['passed'],mismatches=res['mismatch_count'],violation=res['passed']!=expect)
    except Exception as e:
        faults[name]=dict(violation=True,error=repr(e))
check('empty',[]);check('missing',a[:-1]);check('extra',a+[a[-1]])
for name,kw in [('mirror',dict(enters_wall_landscape=True)),('uv',dict(sample_uvs_json='[]')),('lod',dict(sample_lods_json='[1]')),('dupID',dict(case_id=2)),('dupRaw',dict(raw_w_hex=a[1].raw_w_hex)),('badRawField',dict(raw_w=99.0)),('badRGBField',dict(result_r=0.0)),('empty_lod',dict(sample_lods_json='null')),('bool_lod',dict(sample_lods_json='[false]'))]:
    check(name,[replace(a[0],**kw)]+a[1:])
check('badK2Field',a[:1]+[replace(a[1],wall_k2_arg=45.)]+a[2:])
badboth=[replace(a[0],raw_w_hex='00000000')]+a[1:]
check('noncanonical_both',badboth,ref=badboth)
check('valid_hoist',n,perm=True,expect=True)
ix=next(k for k,v in enumerate(a) if v.subbranch=='wood_43')
def reversed_reads(t):
    return replace(t,sample_tags='|'.join(t.sample_tags.split('|')[::-1]), **{k:json.dumps(json.loads(getattr(t,k))[::-1]) for k in ['sample_coords_json','sample_uvs_json','sample_lods_json']})
check('misleading_authored_wood_negative',a[:ix]+[reversed_reads(a[ix])]+a[ix+1:],perm=True)
check('true_single_wood_negative',n[:ix]+[reversed_reads(n[ix])]+n[ix+1:],perm=True)
check('wrong_brick_order',n[:1]+[reversed_reads(n[1])]+n[2:],perm=True)
print(json.dumps(dict(routes=routes,captures=dict(unique=len(captures),page19=len(captures&s19),tile30=len(captures&tile30),tile30_whole=len(tile30)),tests=results,walltests=faults),indent=2))
