"""E2 probe of the A3 route gate (frozen first draft) and A1 vet: which missing evidence is not refused?"""
import sys, json
from pathlib import Path
E=Path(__file__).resolve().parent; sys.path[:0]=[str(E/'frozen/A3'),str(E/'frozen/A1')]; sys.dont_write_bytecode=True
from material_semantics_checker import PageSpec, TemplateSpec, verify_route_decision
import inspect; print(inspect.signature(PageSpec)); print(inspect.signature(TemplateSpec)); print(inspect.signature(verify_route_decision))
ex={'CAP_WATER_31_RINT_2909','CAP_WATER_31_EXACT_5056'}
def go(page=None,tpl=None,**k):
    a=dict(page=page or PageSpec(14,1,100,0,{0,32,33},1,None),template=tpl or TemplateSpec('N01',set(ex)),expected_generation=1,shader_sha_ok=True,pso_ready=True,map_or_preview=False,plan_kind='plan_b_capability'); a.update(k)
    r=verify_route_decision(**a); return r['admitted'],r['effective_route'],r['reasons']
P=PageSpec; T=TemplateSpec
tests=dict(omitted_interpolation_and_caller_args=go(), empty_material_set=go(P(14,1,100,0,set(),1,None)), zero_triangles=go(P(14,1,0,0,{0},1,None)),
 page_0=go(P(0,1,100,0,{0},1,None)), unknown_page_99=go(P(99,1,100,0,{0},1,None)), generation_0=go(P(14,1,100,0,{0},0,None),expected_generation=0),
 unknown_plan_kind=go(plan_kind='typo'), unknown_excluded_cap=go(tpl=T('X',{'CAP_TYPO'})), nothing_deleted=go(tpl=T('X',set())), plan_a_label_mismatch=go(P(14,1,100,0,{0},1,'M'),T('O',set(ex)),plan_kind='plan_a_style'), plan_a_mixed_label=go(P(14,1,100,0,{0},1,'garbage'),T('O',set(ex)),plan_kind='plan_a_style'),
 F_with_wrong_shader_and_no_pso=go(tpl=T('F',set(),is_fallback_f=True),shader_sha_ok=False,pso_ready=False), F_flag_but_deletes=go(P(19,7,100,0,{31},1,None),T('F',set(ex),is_fallback_f=True)), F_flag_partial=go(tpl=T('F',{'CAP_WATER_31_RINT_2909'},is_fallback_f=True)))
for k,v in tests.items(): print(k,v)
import policy
ok=dict(same_stamp=True,ready=True,f_available=True,well_formed=True,known=True,rounded31_impossible=True,raw31_impossible=True,semantic_map_ok=True,positive_control=True)
v={k:policy.vet('O',**{**ok,k:False}) for k in ok}; print('vet all true',policy.vet('O',**ok),'S',policy.vet('S',**ok)); print('vet one false',v); print('vet F, F missing',policy.vet('F',**{**ok,'f_available':False}))
(E/'gate.json').write_text(json.dumps(dict(a3={k:[x[0],x[1],x[2]] for k,x in tests.items()},vet=v),indent=1))
