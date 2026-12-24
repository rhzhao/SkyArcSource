"""AN4 host-side model. Only the scene_ray hit decision is modeled.
Finite input, closed interval unless an explicit query response is substituted.
No hardware, shader execution or unverified timing claims.
"""
import itertools,json,math,struct
from pathlib import Path
from collections import Counter
A=Path(__file__).parent
def f(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def step(x,i):return struct.unpack('<f',struct.pack('<I',struct.unpack('<I',struct.pack('<f',x))[0]+i))[0]
BIAS=f(.11)
CUTOFF=f(.78)
BASE,L,E,Q=keys=('B','lazy','early','RQR')
def resolve(items,seed=None):
    for t,i in items:
        if seed is None or t<seed[0] or (t==seed[0] and i<seed[1]):seed=t,i
    return seed
def reference(items):
    # Model a valid but arbitrary opaque tie pick, intentionally largest ID.
    return min(items,default=None,key=lambda hit:(hit[0],-hit[1]))
def simulate(mode,candidates,relief=None,reach=500,air=12600,y=-.12,invalid=(),opaque='default',water=False,z=0,py=20,optics=1):
    rays=[]; shade=[]; state=0; read=None; probe=None
    def finish(best):
        return dict(winner=best,queries=rays,shading=shade,state=state,material_read=read)
    y=f(y); reach=f(reach); air=f(air)
    if optics<.5:return finish(('miss',12600))
    best=('air',air) if air<12600 else ('miss',12600)
    limit=min(air,reach); upper=max(limit,f(BIAS+f(.001)))
    c=[(f(t),i) for t,i in candidates if BIAS<=f(t)<=upper]
    def land(bound):
        hi=max(bound,f(6+f(.001)))
        h=relief(hi) if callable(relief) else relief
        h=f(h) if h is not None and 6<=f(h)<=hi else None
        rays.append(('land',6,hi,h))
        return h
    hit=None
    if not water or abs(z)<7750:
        if mode==Q:
            rays.append(('full',BIAS,upper,len(c)))
            hit=resolve(c)
        else:
            seed=reference(c) if opaque=='default' else opaque
            rays.append(('opaque',BIAS,upper,seed))
            if seed is not None:
                first=seed[0]
                if mode==E and not water and y<=CUTOFF and first>f(6.01):
                    state=1; probe=land(first)
                    if probe is not None and probe<f(first-f(.004)):
                        state=2; shade.append('land')
                        return finish(('land',probe))
                lo=max(BIAS,f(first-f(.002))); hi=min(upper,f(first+f(.002)))
                narrow=[p for p in c if lo<=p[0]<=hi]
                rays.append(('narrow',lo,hi,len(narrow)))
                hit=resolve(narrow,seed)
        if hit:
            read=hit[1]
            if read not in invalid and hit[0]<limit:
                best=('city',hit[0],read)
                if mode in (BASE,Q) or water: shade.append('city')
    if y<=CUTOFF and (not water or y>0) and best[1]>6:
        can_reuse=state==1 and best[0]=='city' and best[1]==first
        t=probe if can_reuse else land(best[1])
        if t is not None and (not water or f(f(py)+f(t*y))>f(f(py)+f(.26))):
            best=('land',t); shade.append('land')
    if best[0]=='city' and not shade:shade.append('city')
    return finish(best)
def all_modes(*args,**kwargs): return {k:simulate(k,*args,**kwargs) for k in keys}
def winners(group):return {k:v['winner'] for k,v in group.items()}
def grid():
    totals=Counter()
    for d in [step(.11,-1),BIAS,step(.11,1),step(6,-1),6,step(6,1),f(6.00025),f(6.001),step(6.01,-1),f(6.01),step(6.01,1),7,100,step(500,-1),500,step(500,1),1100]:
        edge=f(d-f(.004))
        for air,y,terrain,bad,reach in itertools.product([6.00025,7,450,12600],[f(-.5),0.,step(.78,-1),CUTOFF,step(.78,1)],[None,6,f(6.00075),step(edge,-1),edge,step(edge,1),d,step(d,1),f(99.99),300],[(),(3,)],(500,1100)):
            c=[(d,9),(step(d,1),1),(d,3),(d,9)]
            res=all_modes(c,terrain,reach=reach,air=air,y=y,invalid=bad)
            assert len(set(winners(res).values()))==1
            assert res[BASE]['queries']==res[L]['queries'] and res[BASE]['material_read']==res[L]['material_read']
            assert res[BASE]['shading'][-1:]==res[L]['shading']==res[E]['shading']
            totals['cases']+=1; totals['early_state_'+str(res[E]['state'])]+=1
            if res[BASE]['shading']==['city','land']:totals['elided_city_shading']+=1
            if len([r for r in res[E]['queries'] if r[0]=='land'])==2:totals['double_land']+=1
    for y,z,occ,water,enabled in itertools.product([-.4,0.,.01,.02,.3,.8],[0,7749.9,7750,7800],[None,10.],(False,True),(0,1)):
        res=all_modes([(20,2)],occ,water=water,z=z,y=y,optics=enabled)
        assert len(set(winners(res).values()))==1
        if water:assert res[BASE]==res[L]==res[E]
        if enabled==0:assert all(not v['queries'] for v in res.values())
        totals['water_or_guard_combinations']+=1
    for order in itertools.permutations([(f(20),99),(f(20),2),(f(20),99),(step(20,1),1),(f(400),0)]):
        for seed in [(20,99),(20,2)]:
            res=all_modes(order,opaque=seed)
            assert set(winners(res).values())=={('city',20,2)}
            totals['permutations_with_seed_including_duplicate_positions']+=1
    # Critical points straddling powers of two. Inside each uniform-ULP
    # bin the two subtractions round by a constant number of steps, so we
    # include an interior control for each bin as well as all crossings.
    gaps=[]; by_bin=Counter()
    for x in [6.01,8,16,32,64,128,256,512,1024]:
        for off in range(1+math.ceil(.005/(step(x,1)-f(x)))):
            d=step(x,off)
            if not f(6.01)<d<=1100: continue
            lower=f(d-f(.002)); t=step(f(d-f(.004)),-1)
            tightened=step(min(f(d-f(.004)),f(lower-f(.002))),-1)
            assert lower>6 and lower>t and lower-tightened>.002
            assert step(lower,1)-t>.002
            if lower-t<=.002: by_bin[str(x)]+=1
            gaps.append((lower-t,d,lower,t))
    totals['margin_probes']=len(gaps)
    return dict(counts=dict(totals),min_sampled_gap_and_d1_d2_t=min(gaps),
                at_most_2mm_by_bin=dict(by_bin),tightened_guard_failures=0)
def special():
    out={}
    def save(name,*args,**kw):
        out[name]=a=all_modes(*args,**kw)
        print(name,winners(a))
        return a
    d1=f(256.002); d2=f(d1-f(.002)); terrain=step(f(d1-f(.004)),-1)
    assert d2==256 and terrain==255.9980010986328125
    assert d1-terrain>.004 and 0<d2-terrain<.002
    a=save('early_rounded_lower_stable',[(d2,2),(d1,8)],terrain,opaque=(d1,8))
    assert a[E]['state']==2 and a[BASE]['winner']==a[E]['winner']
    # This synthetic oracle changes only at a gap below 2 mm. Assumes a
    # lower-inclusive second traversal and a seed farther than its result.
    a=save('early_rounded_lower_one_ulp',[(d2,2),(d1,8)],lambda bound:terrain if bound-terrain>.002 else step(terrain,1),opaque=(d1,8))
    assert a[BASE]['winner']==a[L]['winner']!=a[E]['winner']
    a=save('early_rounded_lower_miss',[(d2,2),(d1,8)],lambda bound:terrain if bound-terrain>.002 else None,opaque=(d1,8))
    assert a[BASE]['winner']==('city',d2,2) and a[E]['winner']==('land',terrain)
    # A valid exact limit can fail the strict city acceptance test.
    a=save('limit_valid_and_constant_land',[(500,8)],100)
    assert a[BASE]['queries'][-1][2]==12600 and a[E]['queries'][-1][2]==500
    b=save('limit_valid_land_depends_on_bound',[(500,8)],lambda bound:100 if bound>500 else step(100,1))
    assert b[BASE]['winner']==b[L]['winner']!=b[E]['winner']
    a=save('invalid_and_longer_land',[(60,9),(60,2)],100,invalid=(2,))
    assert a[E]['state']==1 and a[E]['winner']==('land',100) and a[E]['material_read']==2
    a=save('city_air_same_depth',[(19,4)],None,air=19)
    assert all(v['winner']==('air',19) for v in a.values())
    a=save('land_city_same_depth_closed_endpoint',[(19,4)],19)
    assert all(v['winner']==('land',19) for v in a.values())
    for obj in ['city','air']:
        a=save('inherited_6m_plus_1mm_floor_'+obj,[(6.00025,4)] if obj=='city' else [],6.00075,air=12600 if obj=='city' else 6.00025)
        assert all(v['winner']==('land',f(6.00075)) for v in a.values())
    a=save('RQR_ulp_crosses_strict_6',[(step(6,1),4)],6.00075,opaque=(6.,4))
    assert a[BASE]['winner']==('city',6.,4) and a[Q]['winner']==('land',f(6.00075))
    a=save('RQR_bias_endpoint_omitted_from_query',[(30,8)],None,opaque=(BIAS,7))
    assert a[BASE]['winner']==('city',BIAS,7) and a[Q]['winner']==('city',30,8)
    a=save('RQR_opaque_misses_at_bias',[(BIAS,7)],None,opaque=None)
    assert a[BASE]['winner'][0]=='miss' and a[Q]['winner']==('city',BIAS,7)
    a=save('early_4mm_threshold_equality',[(7,3)],f(7-f(.004)))
    assert a[E]['state']==1
    a=save('early_4mm_one_step_below',[(7,3)],step(f(7-f(.004)),-1))
    assert a[E]['state']==2
    a=save('early_narrow_changes_limit',[(7,8),(6.9985,2)],6.999,opaque=(7.,8))
    assert a[E]['winner']==a[BASE]['winner']==('city',f(6.9985),2) and a[E]['state']==1
    a=save('early_tie_low_index_invalid',[(7,8),(7,2)],6.5,invalid=(2,))
    assert a[BASE]['material_read']==2 and a[E]['material_read'] is None and a[E]['state']==2
    return out
def frozen():
    s=json.loads((A/'samples.json').read_text())
    out=[]; motion=[]
    for sample in s['probes']:
        hits=sample['candidate_hits']
        for fr in sample['static_surface_motion']:
            sorted_keys=sorted(k for t,k in fr['candidates'])
            c=[(t,sorted_keys.index(k)) for t,k in fr['candidates']]
            if not c: continue
            for order in (c,c[::-1],c[::-1]+c[:1]):
                res=all_modes(order,reach=fr['cap'],y=fr['ray_y'])
                assert set(winners(res).values())=={('city',*min(c))}
            motion.append([sample['pair'],sample['receiver'][1],fr['frame_offset'],fr['near_blockers'],fr['narrow'],fr['full'],fr['winner']])
        def key(h):
            i,j,t,k=h['layer_face_tri_material']
            x,y,z=h['xyz'][0]
            return i,math.floor(x/448),math.floor(z/448),j,t
        ranked=sorted(key(h) for h in hits)
        chain=[(h['t'],ranked.index(key(h))) for h in hits]
        # Counterfactual removals, in-memory only. Keep relative ID order.
        for skipped in range(min(len(hits),3)):
            c=chain[skipped:]; expected=min(c)
            orders=[c,c[::-1],c[1:]+c[:1],c[::-1]+c[:1]]
            for order in orders:
                res=all_modes(order,reach=sample['reach'],y=sample['direction'][1])
                assert set(winners(res).values())=={('city',*expected)}
            out.append(dict(pair=sample['pair'],receiver=sample['receiver'],removed=skipped,winner=ranked[expected[1]],t=expected[0],orders=len(orders)))
    t=s['tie']
    both=[(t['reciprocal_multiply'],i) for i in (52803,52770)]
    contrast=all_modes(both,opaque=(t['direct_division'],52803))
    assert contrast[BASE]['winner'][2]==52803 and contrast[Q]['winner'][2]==52770
    return dict(no_air_or_terrain=out,conditional_ulp=contrast,motion=motion)
if __name__=='__main__':
    results={'grid':grid(),'variants':special(),'frozen':frozen()}
    print(results['grid'])
    (A/'cases.json').write_text(json.dumps(results,indent=2,allow_nan=False)+'\n')
