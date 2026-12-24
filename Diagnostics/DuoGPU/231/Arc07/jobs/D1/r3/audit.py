"""Closed checks for this finite offline sample. Fail on a changed observation or orphan candidate."""
from registration import *
def indices(rows):return {xy(r):r for r in rows}
def sanity():
    a=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.));b=tuple(reversed(a))
    assert plane(a)==plane(b)
    x=((0.,0.,0.),(0.,1.,0.),(0.,0.,1.))
    assert distances(a,x)==(False,90.,1.,2)
    c=tuple((u,v,w+2.**-16)for u,v,w in a)
    iseq,angle,err,shared=distances(a,c)
    assert not iseq and angle==0. and err==2.**-16 and shared==0
    assert plane(((0.,0.,0.),)*3)is None
    assert asu(1.)==asu(1.+2.**-26)
    assert (asu(1.)-asu(1.-2.**-24))==1
    assert in_window(325,704,640)and in_window(325,831,735)
    assert not any(in_window(*p)for p in [(211,704,640),(325,704,736),(325,832,640)])
def audit():
    guard();sanity()
    points=indices(read('points.csv'));cs=indices(read('candidates.csv'))
    assert set(points)==set(cs)==set(indices(read('ray_check.csv')))==set(indices(read('world.csv')))
    assert Counter(r['class']for r in points.values())==dict(main=4,fc=8,pool_post=14,triple_post=5)
    centers=sorted(q for q,r in points.items()if r['class']=='main')
    fc=sorted(q for q,r in points.items()if r['class']=='fc')
    old=set(cs)-set(fc)
    assert centers==[(314,626,278),(322,924,283),(333,573,267),(523,936,207)]
    assert not any(in_window(*q)for q in cs)
    assert {q for q in old if q[0]in FIX}=={(325,893,340)}
    assert len({q[1:]for q in cs})==31
    assert len(read('controls.csv'))==155
    assert all(r['roi325']=='0' for r in read('controls.csv'))
    assert len(read('positive_raw.csv'))==138 and len(read('reads.csv'))==1516
    assert len(read('observations.csv'))==651
    assert sum(int(r['series'])for r in read('series.csv'))==1626
    assert len(read('stream.csv'))==221
    assert all(int(r['front_gap_ulp'])>0 for r in cs.values())
    assert all(not int(cs[q][k])for k in ('exact_plane_pairs','near_plane_pairs','equal_depth_neighbors','snap_changes_f','sea_can_precede')for q in centers+fc)
    assert not any(int(r['f_front_exact_planes'])for r in cs.values())
    assert [int(cs[q]['front_tag'])for q in centers]==[32,32,32,-1]
    assert [int(cs[q]['f_lt1'])for q in centers]==[1,2,3,0]
    assert all(cs[q]['front'].startswith('facade/')and float(cs[q]['front_px2'])>14.4 and int(cs[q]['f_lt4'])==0 for q in fc)
    assert len(read('fc_support_geometry.csv'))==52
    assert not any(int(r['f_glass'])for r in read('fc_support_geometry.csv'))
    assert Counter(r['branch']for r in read('fc_proxy.csv'))==dict(off=6,broad=2)
    assert sum(int(r['same_delta'])for r in read('post_local.csv')if r['measured']=='1')==12
    assert len(read('layers.csv'))==376 and len(read('solve.csv'))==301
    assert all(int(r['inside'])and float(r['residual_m'])<1e-10 for r in read('solve.csv'))
    assert all(r['changed']=='0'for r in read('ray_check.csv'))
    assert [xy(r) for r in read('ray_check.csv')if r['kept4_1over256']!='4']==[(296,537,328)]
    by_radius={(xy(r),int(r['radius'])):r for r in read('neighborhood.csv')}
    assert sum(int(by_radius[q,4]['count'])for q in fc)==594
    assert all(int(by_radius[q,4]['any_glass'])==0 for q in fc)
    assert int(by_radius[(523,936,207),3]['terrain_first'])==49
    assert int(by_radius[(523,936,207),4]['facades'])==0
    assert sum(int(r['pixels'])for r in read('prior_check.csv'))==21290
    assert sum(int(r['drawn'])for r in read('count.csv'))==47275671
    assert all(r['mismatches']=='0' for r in read('prior_check.csv'))
    table('groups.csv','group positions front_glass any_f_lt1 front_lt025 front_lt1 front_lt4 any_f_exact any_f_equal_depth f_front_samesquare f_front_exact',[
        (label,len(g),sum(int(cs[q]['f_glass'])for q in g),sum(int(cs[q]['f_lt1'])>0 for q in g),
         *(sum(float(cs[q]['front_px2'])<t for q in g)for t in (.25,1,4)),
         sum(int(cs[q]['f_exact_plane_pairs'])>0 for q in g),sum(int(cs[q]['f_ties'])>0 for q in g),
         sum(cs[q]['quad_front_mask']=='15'for q in g),sum(int(cs[q]['f_front_exact_planes'])>0 for q in g)) for label,g in [('main',centers),('fc',fc),('old_F',old),('old_F_post_only',old-set(centers))]])
    # Distinct original pair keys, not new runs or independent observations.
    ob={};counts=Counter()
    for r in read('observations.csv'):
        if r['source']not in ('stage1','lab2a'):continue
        key=tuple(r[k]for k in 'layer serial left left_rep right right_rep x y'.split())
        value=tuple(r[k]for k in 'dR dG dB dA lR lG lB lA rR rG rB rA'.split())
        assert ob.setdefault(key,value)==value
        counts[key]+=1
    assert len(ob)==207
    table('old_events.csv','layer serial left left_rep right right_rep x y dR dG dB dA lR lG lB lA rR rG rB rA transcript_copies',[(*k,*v,counts[k])for k,v in sorted(ob.items())])
    cases=read('roi325.csv');assert len(cases)==12288
    n={r['measurement']:int(r['count'])for r in read('roi_summary.csv')}
    assert (n['f_cover'],n['f_sub_cover'],n['ref_events'])==(71799,50246,50257)
    assert n['f_missing_front']==n['centers']-n['f_sub_centers']+n['f_missing_front_with_substitute']==3391
    assert n['f_front_tie']==n['f_front_exact_plane']==0
    assert n['air_static']==n['air_before_f']==165
    assert n['air_and_ref']==102
    assert n['f_sub_centers']==n['ref_centers']==9781
    assert n['snap_vs_x1_common']==50253 and n['s_sub_vs_ref_any_front']==7
    for a in read('air325.csv'):assert float(a['z'])>float(a['f_z'])
    exposures=read('air325.csv')
    assert (min(int(r['x'])for r in exposures),max(int(r['x'])for r in exposures),min(int(r['y'])for r in exposures),max(int(r['y'])for r in exposures))==(806,831,640,648)
    assert all(r['terrain'].startswith('fine/')for r in cases)
    tests=[
      ('rear_plane_and_tie',lambda r:int(r['exact_pairs'])>0 and int(r['equal_adjacent_depth'])>0),
      ('equal_depth_without_exact_plane',lambda r:int(r['exact_pairs'])==0 and int(r['equal_adjacent_depth'])>0),
      ('exact_plane_without_equal_depth',lambda r:int(r['exact_pairs'])>0 and int(r['equal_adjacent_depth'])==0),
      ('omitted_glass_with_next',lambda r:r['f_glass']=='1' and r['f_sub_front']),
      ('omitted_to_empty',lambda r:not r['f_sub_front']),
      ('air_before_in_sample',lambda r:int(r['aircraft_layers'])and r['x1_top_tid']),
      ('f_changes_on_quantization',lambda r:r['f_front']!=r['snap_head']),
      ('front_lt025',lambda r:float(r['px2'])<.25)]
    witness=[]
    for label,pred in tests:
        sel=[r for r in cases if pred(r)]
        assert sel,label
        witness.append((label,len(sel),*sel[0].values()))
    table('roi_witness.csv','test count '+' '.join(cases[0]),witness)
    print('PASS registered inputs, 4 measured main positions, 8 repeated FC and 23 total F-F')
    print('PASS 155 coordinate controls, 301 ray solves, plane/edge tests and 8 crop counterexamples')
    print('PASS no device actions. No actual hit, attribution, equivalence or performance inference.')
if __name__=='__main__':audit()
