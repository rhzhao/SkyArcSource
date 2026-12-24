"""A1 offline ordered assignment. Propose from frozen architectural labels only.
B2's independent results are loaded after the A1 assignment. Both proposals are
tested against the same material/precision/PSO gate; HINT is not permission.
"""
import csv,sys,itertools,hashlib
from collections import defaultdict,Counter
from pathlib import Path
from functools import lru_cache
from packets import rows,emit,check_pins,sha
from policy import candidate,vet,D1
ROOT=Path.cwd()
B2=ROOT.parent/'B2/ability'
A3=ROOT.parent/'A3'
sys.path.insert(0,str(A3))
from material_semantics_checker import (PageSpec,TemplateSpec,KNOWN_MATERIAL_IDS,
                                       verify_route_decision)
EX={'CAP_WATER_31_RINT_2909','CAP_WATER_31_EXACT_5056'}
assert Path(sys.modules['material_semantics_checker'].__file__).resolve()==A3/'material_semantics_checker.py'
levels=('L0','L1-0','L1-10')
names=('static','all690','route','old','east','low','away','shot325','shot565')
def ratio(n,d): return round(100*n/d,5) if d else ''
def changes(labels): return sum(a!=b for a,b in zip(labels,labels[1:]))
def windows(s,t,shot):
    if not s: return {'static'}
    out={'all690'}
    if shot: return out|{f'shot{s}'}
    if t>=0: out.add('route')
    for name,lo,hi in [('old',7.37,9.6),('east',16.3,17.3),('low',18.5,19.5),('away',19.6,20.6)]:
        if lo<=t<hi: out.add(name)
    return out
def load():
    poses={0:(-3.,0)}
    for s,t,shot,*_ in csv.reader((D1/'poses.csv').open()): poses[int(s)]=(float(t),int(shot))
    assert sorted(poses)==list(range(691))
    pages={int(r['page']):r for r in rows('pages.csv')}
    tiles=defaultdict(list)
    for r in rows('tiles.csv'):
        p=int(r['page'])
        tiles[p].append(r)
    for p,ts in tiles.items():
        assert [int(r['tile']) for r in ts]==list(range(len(ts)))
        assert pages[p]['hint']==candidate(r['hint'] for r in ts)
    parents={s:[] for s in poses}
    for r in rows(D1/'parent.csv'):
        s,p,a,b=map(int,[r[k] for k in ['serial','page','first_index','end_index']])
        assert a<b and a%3==b%3==0 and float(r['t'])==poses[s][0]
        if parents[s]:
            p0,_,b0=parents[s][-1]
            assert p0<p or (p0==p and b0<a)
        parents[s].append((p,a,b))
    for r in rows(D1/'whole.csv'):
        s=int(r['serial'])
        assert len(parents[s])==int(r['draws'])
        assert sum(b-a for _,a,b in parents[s])==3*int(r['triangles'])
        assert poses[s]==(float(r['t']),int(r['shot']))
    assert parents[0]==[(p,0,3*int(r['triangles'])) for p,r in pages.items()]
    return poses,pages,tiles,parents
poses,pages,tiles,parents=load()
window={n:{s for s,(t,shot) in poses.items() if n in windows(s,t,shot)} for n in names}
@lru_cache(None)
def span(p,a,b):
    ts=[r for r in tiles[p] if int(r['first_index'])>=a and int(r['end_index'])<=b]
    assert ts and int(ts[0]['first_index'])==a and int(ts[-1]['end_index'])==b
    assert sum(int(r['triangles']) for r in ts)*3==b-a
    return ts
def select(arm,ts):
    if arm=='A1': return candidate(t['hint'] for t in ts)
    assert arm=='B2'
    return 'F' if any(int(t['n31']) for t in ts) else 'N01'
def units(arm,level,ps):
    # (parent,page,start,end,label,permitted_to_switch,would_split_parent)
    out=[]
    for i,(p,a,b) in enumerate(ps):
        if level=='L0':
            allow=i==0 or ps[i-1][0]!=p
            out.append((i,p,a,b,select(arm,tiles[p]),allow,False))
        elif level=='L1-0': out.append((i,p,a,b,select(arm,span(p,a,b)),True,False))
        else:
            assert level=='L1-10'
            for j,t in enumerate(span(p,a,b)):
                lo,hi=int(t['first_index']),int(t['end_index'])
                out.append((i,p,lo,hi,select(arm,[t]),j==0 or t['split_ok']=='1',j>0))
    return out
def optimize(seq,cap,limit=2):
    # State = last label, used adjacent changes, used new cuts.
    # All transitions preserve order. No cost on the first binding. Retain
    # the highest eligible-triangle weight per state. Ties follow input order.
    dp={(None,0,0):(0,None)}
    for unit in seq:
        i,p,a,b,hint,allow,internal=unit
        best={}
        for (last,c,d),(tri,path) in dp.items():
            for q in (hint,'F') if hint!='F' else ('F',):
                switch=last!=None and last!=q
                if switch and not allow: continue
                nc=c+int(switch)
                nd=d+int(switch and internal)
                if nc>limit or nd>cap: continue
                key=q,nc,nd
                score=tri+((b-a)//3 if q!='F' else 0)
                if key not in best or score>best[key][0]: best[key]=score,(path,q)
        dp=best
    state,(score,tail)=min(dp.items(),key=lambda x:(-x[1][0],x[0][1],x[0][2],x[0][0] or ''))
    labels=[]
    while tail is not None:
        tail,q=tail
        labels.append(q)
    labels.reverse()
    assert len(labels)==len(seq)
    out=[]
    for (i,p,a,b,*_),q in zip(seq,labels):
        if out and out[-1][0]==i and out[-1][-1]==q:
            assert out[-1][3]==a
            out[-1][3]=b
        else: out.append([i,p,a,b,q])
    return score,state[1],state[2],out
def validate(arm,level,ps,out):
    count=0; num=0; tags=[]; page_tags={}; at={}; cuts=0
    for i,p,a,b,q in out:
        assert i==num and ps[i][0]==p and a<b and b<=ps[i][2]
        assert at.get(i,ps[i][1])==a
        if i in at:
            cuts+=1
            assert level=='L1-10' and int(pages[p]['width'])*a%4==0 and tags[-1]!=q
        if level=='L0':
            assert page_tags.setdefault(p,q)==q
        at[i]=b
        num+=int(b==ps[i][2])
        sel=select(arm,tiles[p] if level=='L0' else span(p,a,b))
        assert q in ('F',sel)
        count+=(b-a)//3*(q!='F')
        tags.append(q)
    assert num==len(ps) and cuts==len(out)-len(ps)
    assert cuts<=(len(ps)//10 if level=='L1-10' else 0)
    assert len(set(tags)-{'F'})<=2 and changes(tags)<=2
    return count,changes(tags),cuts
def proposal(arm,level,s):
    ps=parents[s]
    seq=units(arm,level,ps)
    optimum=optimize(seq,len(ps)//10 if level=='L1-10' else 0)
    assert optimum[:3]==validate(arm,level,ps,optimum[3])
    return optimum,sum((x[3]-x[2])//3 for x in seq if x[4]!='F'),changes([x[4] for x in seq])
def material_set(ts):
    return {int(x.split(':')[0]) for t in ts for x in t['materials'].split('|')}
@lru_cache(None)
def audit(arm,level,p,a,b,hint):
    ts=tiles[p] if level=='L0' else span(p,a,b)
    tag=(select(arm,ts) if arm=='A1' else None)
    ids=material_set(ts)
    assert ids
    shape=PageSpec(p,int(pages[p]['layer']),sum(int(t['triangles']) for t in ts),0,ids,1,
                   tag if tag in ('O','M') else None)
    template=TemplateSpec(hint,EX.copy() if hint!='F' else set(),is_fallback_f=hint=='F')
    # Offline snapshot version 1 is only a local replay stamp. Explicitly
    # reject missing interpolation proof and missing PSO. F is frozen baseline.
    gate=verify_route_decision(page=shape,template=template,expected_generation=1,shader_sha_ok=True,
              pso_ready=False,map_or_preview=False,plan_kind='plan_a_style' if arm=='A1' else 'plan_b_capability',
              interpolation_bound_proved=False,indirect_caller_audited=False)
    ok=vet(hint,same_stamp=True,ready=False,f_available=True,well_formed=True,
           known=ids<=KNOWN_MATERIAL_IDS,rounded31_impossible=False,raw31_impossible=False,
           semantic_map_ok=gate['admitted'],positive_control=False)
    assert ok=='F' and (gate['admitted']==(hint=='F'))
    rec=dict(arm=arm,level=level,page=p,first_index=a,end_index=b,scope='page' if level=='L0' else 'range',
             hint=hint,route=ok,static31=int(31 in ids),known=int(ids<=KNOWN_MATERIAL_IDS),
             ids='|'.join(map(str,sorted(ids))),caps='|'.join(gate['required_caps']),
             excluded='|'.join(gate['excluded_caps']),violations='|'.join(gate['violated_caps']),
             a3_reasons='|'.join(m.split(':')[0] for m in gate['reasons']),
             additional_gate='no_hardware_positive_control' if hint!='F' else '')
    checked.append(rec)
    return ok
checked=[]
def main():
    check_pins()
    expected={}
    # Finish A1 proposals before reading any B2 result or auditing the keys.
    for sid in poses:
        for level in levels: expected[sid,level]=proposal('A1',level,sid)
    print('A1 proposals complete',len(expected),flush=True)
    b2table=defaultdict(list)
    for r in rows(B2/'routes.csv'):
        s=int(r['serial']);level=r['level']
        assert r['route']=='F'
        b2table[s,level].append([int(r[k]) for k in ['parent','page','first_index','end_index']]+[r['hint']])
    b2frames={(int(r['serial']),r['level']):r for r in rows(B2/'frames.csv')}
    b2summary={(r['level'],r['window']):r for r in rows(B2/'summary.csv')}
    assert set(b2frames)==set(expected)
    b2tiles=rows(B2/'tiles.csv')
    assert len(b2tiles)==sum(len(v) for v in tiles.values())==455
    for m,t in zip(b2tiles,itertools.chain.from_iterable(tiles.values())):
        assert all(m[k]==t[k] for k in ('page','tile','first_index','end_index','n31'))
        assert set(map(int,m['materials'].split()))==material_set([t])
    print('455 B2 tile sets match A1',flush=True)
    routes=[];frames=[];comp=[];diff=[];pairs=defaultdict(dict)
    for (s,level),(opt,raw,rawch) in expected.items():
        t,shot=poses[s];ps=parents[s];total=sum(b-a for p,a,b in ps)//3
        brec=b2frames[s,level]; bplan=b2table[s,level]
        bopt,braw,brch=proposal('B2',level,s)
        vals=validate('B2',level,ps,bplan)
        assert bopt[:3]==vals==tuple(int(brec[k]) for k in ['hint_triangles','hint_changes','extra_draws'])
        assert total==int(brec['triangles']) and len(ps)==int(brec['parents'])
        if bopt[3]!=bplan: diff.append((s,level))
        for arm,plan,unlimited,rawchanges in [('A1',opt,raw,rawch),('B2',(*bopt[:3],bplan),braw,brch)]:
            score,ch,cut,out=plan
            assignments=Counter();tags=[];triangle_class=Counter();proved=0
            for i,p,a,b,h in out:
                result=audit(arm,level,p,a,b,h)
                n=(b-a)//3
                tags.append(h);assignments[h]+=1;triangle_class[h]+=n
                proved+=int(result!='F')
                if arm=='A1':
                    routes.append(dict(level=level,serial=s,parent=i,page=p,first_index=a,end_index=b,hint=h,route=result,triangles=n))
            assert score==total-triangle_class['F'] and not proved
            row=dict(level=level,serial=s,t=t,shot=shot,parents=len(ps),extra_draws=cut,triangles=total,
                     hint_triangles=score,hint_pct=ratio(score,total),route_triangles=0,hint_changes=ch,route_changes=0,
                     hint_draws=len(out)-assignments['F'],planned_draws=len(out),proved_draws=proved,effective_draws=len(ps),
                     raw_eligible_triangles=unlimited,raw_changes=rawchanges,budget_loss=unlimited-score,
                     first_binding=tags[0] if tags else '',last_binding=tags[-1] if tags else '',
                     extra_limit=len(ps)//10 if level=='L1-10' else 0,
                     O=triangle_class['O'],M=triangle_class['M'],N01=triangle_class['N01'],F=triangle_class['F'])
            pairs[s,level][arm]=row
            if arm=='A1': frames.append(row)
        assert pairs[s,level]['A1']['hint_triangles']<=pairs[s,level]['B2']['hint_triangles']
    assert not diff, diff[:8]
    print('B2 checked 2073 objectives, tie-path differences',len(diff),flush=True)
    emit('routes.csv',routes);emit('frames.csv',frames);emit('audit.csv',checked)
    summaries=[]
    for level in levels:
        for name in names:
            for arm in ('A1','B2'):
                rr=[pairs[s,level][arm] for s in sorted(window[name])]
                def add(k): return sum(x[k] for x in rr)
                def peak(k): return max(x[k] for x in rr)
                summary=dict(level=level,window=name,frames=len(rr),empty_frames=sum(not r['parents'] for r in rr),
                        parents=add('parents'),extra_draws=add('extra_draws'),triangles=add('triangles'),
                        hint_triangles=add('hint_triangles'),hint_pct=ratio(add('hint_triangles'),add('triangles')),
                        proved_route_triangles=0,hint_changes_max=peak('hint_changes'),
                        frames_with_change=sum(x['hint_changes']>0 for x in rr),route_changes=0,visible_samples='',
                        pso_switches='',compile_change='',warm_resident_cost='',
                        hint_draws=add('hint_draws'),planned_draws=add('planned_draws'),proved_draws=add('proved_draws'),
                        effective_draws=add('effective_draws'),extra_draws_max=peak('extra_draws'),
                        extra_limit_sum=add('extra_limit'),hint_changes_total=add('hint_changes'),
                        first_specialized=sum(x['first_binding'] not in ('','F') for x in rr),
                        raw_eligible_triangles=add('raw_eligible_triangles'),raw_changes_max=peak('raw_changes'),
                        lost_to_budgets=add('budget_loss'),O=add('O'),M=add('M'),N01=add('N01'),F=add('F'),
                        cold_ms='',first_use_ms='',resident_bytes='',new_package='')
                if arm=='A1': summaries.append(summary)
                else:
                    for k,v in b2summary[level,name].items():
                        assert str(summary[k])==v or (v and float(summary[k])==float(v)),(k,v,summary[k])
                comp.append(dict(arm=arm,**summary))
    emit('summary.csv',summaries);emit('compare.csv',comp)
    print('all 54 summary rows ready. distinct evidence scopes',len(checked))
    print('Distinct proposed N01 spans with authored 31',sum(x['static31'] for x in checked if x['hint']!='F'))
    print('Checker',sha((A3/'material_semantics_checker.py').read_bytes()))
    for r in summaries:
        if r['window'] in ('static','old','east','low','route'):
            print(r['level'],r['window'],r['hint_draws'],r['planned_draws'],r['hint_pct'],r['extra_draws'],r['hint_changes_total'])
if __name__=='__main__': main()
