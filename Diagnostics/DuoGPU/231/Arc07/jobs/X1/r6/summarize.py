"""Collapse the initial tabulations without treating four repeated frames as independent."""
from solve import *

def stats(v):
    d=list(v)
    return dict(n=len(d),lo=min(d),hi=max(d))
def countmap(v):return dict(sorted(Counter(v).items()))
def uv(k):return tuple(int(t,16) for t in k.split())
def bits_delta(a,b):return tuple(int(x!=y) for x,y in zip(a,b))
def site(x):return tuple(int(x[k]) for k in ('serial','x','y'))
def sumrows(rows0,columns):return {c:sum(int(x[c]) for x in rows0) for c in columns}
def summary():
    mode()
    data,sites,union=load()
    pairs=rows(R/'pairs.csv')
    station=rows(R/'sites.csv')
    whole=rows(R/'census.csv')
    assert len(pairs)==19*16 and len(station)==19*3 and len(whole)==19*8
    assert not any(x['input_or_depth_or_planar_diff'] for x in pairs)
    m=rows(R/'model.csv')
    lookup={(v['group'],site(v),int(v['rep'])):v for v in m}
    changed=rows(R/'exceptions.csv')
    axes=rows(R/'changed_axes.csv')
    old,six=focus()
    assert len({site(v) for v in changed})==sum(len(x) for x in union.values())==len(changed)
    assert not any(x['w_case'] and x['n_pairs']!='0' for x in rows(R/'selected.csv'))
    assert all(int(x['source_tag_diff'])==0 for x in whole)
    cols='stamp branch single single_partial multiple edge'.split()
    coverage=sumrows(whole[::8],cols)
    for j in range(8):assert sumrows(whole[j::8],cols)==coverage
    coverage['sites']=P*len(SER)
    coverage['unique_queried']=sum(len(x) for x in sites.values())
    coverage['zero_serials']=[s for s in SER if not union[s]]
    a=dict(census=coverage,paired={},distinct={},field_totals={})
    for g in [*GROUPS,'cross']:
        pp=[v for v in pairs if v['comparison']==g]
        ss=[v for v in station if v['comparison']==g]
        a['paired'][g]=sumrows(pp,NS)
        a['distinct'][g]=sumrows(ss,NS)
        a['field_totals'][g]=sumrows(ss,['word_'+t for t in NAMES])
    b=defaultdict(list)
    for v in axes:
        s,x,y=site(v)
        b[v['group'],s,v['axis'],min(int(v['peer_x']),x),min(int(v['peer_y']),y)].append(v)
    entries=[]
    for (g,s,ax,x,y),items in sorted(b.items()):
        shared=['relation','odd','visible_matches','visible_delta']
        for k in shared:assert len({v[k] for v in items})==1
        if len(items)==2:assert all(i['key']==j['peer_key'] for i,j in itertools.permutations(items))
        entries.append(dict(group=g,serial=s,axis=ax,left_or_top_x=x,left_or_top_y=y,endpoints_changed=len(items),
                            **{k:items[0][k] for k in shared}))
    save('undirected.csv',entries)
    a['undirected']=countmap(f"{v['relation']}/{v['endpoints_changed']}" for v in entries)
    a['frames']=countmap(f"{v['group']}/{v['odd']}" for v in changed if v['axes']!='0')
    a['quad_counts']={g:len(set((s,x//2,y//2) for v in changed if v['group']==g and v['axes']!='0' for s,x,y in [site(v)])) for g in GROUPS}
    states=[]
    for v in changed:
        if v['axes']=='0':continue
        s,x,y=site(v)
        g=v['group']
        i=0 if g==GROUPS[0] else 4
        r0,r1=int(v['representative']),int(v['odd'])
        c,d=[lookup[g,(s,x,y),r] for r in [r0,r1]]
        l,h=[data[s,i+r][y*W+x] for r in [r0,r1]]
        assert hx(l[:15])==v['usual_words'] and hx(h[:15])==v['odd_words']
        assert c['x_visible']==d['x_visible'] and c['y_visible']==d['y_visible']
        assert c['branch']==d['branch']=='1' and c['quad']==d['quad']=='multiple'
        ray=angle(hexv(c['glass_model_from_read_n']),hexv(d['glass_model_from_read_n']))
        row=dict(group=g,serial=s,x=x,y=y,tag=v['tag'],main=int(v['main']),typical=r0,odd=r1,
                 returned_angle_deg=float(v['normal_deg']),model_glass_deg=ray,fp_change=float(v['fp_delta']))
        for m0 in ['f','h']:
            n1,n2=[hexv(q[m0+'_n_bits']) for q in [c,d]]
            md=angle(n1,n2)
            row[m0+'_normal_bits_changed']=int(c[m0+'_n_bits']!=d[m0+'_n_bits'])
            row[m0+'_footprint_bits_changed']=int(c[m0+'_fp_bits']!=d[m0+'_fp_bits'])
            row[m0+'_footprint_direction_agrees']=int((float(d[m0+'_fp'])-float(c[m0+'_fp']))*float(v['fp_delta'])>0)
            row[m0+'_angle_from_rounded_n']=md
            row[m0+'_angle_abs_error']=abs(md-float(v['normal_deg']))
        states.append(row)
    save('state_delta.csv',states)
    a['variation']={'angle_degrees':stats(d['returned_angle_deg'] for d in states),
                    'footprint_abs':stats(abs(d['fp_change']) for d in states),
                    'glass_model_degrees':stats(d['model_glass_deg'] for d in states if d['model_glass_deg'] is not None),
                    'directions':sumrows(states,[k for k in states[0] if '_changed' in k or '_agrees' in k]),
                    'color_subset':stats(d['returned_angle_deg'] for d in states if d['main'])}
    high={}
    for mode0 in ('f','h'):
        row=max(m,key=lambda x:int(x[mode0+'_n_max_ulp']))
        high[mode0]={k:row[k] for k in ('group','rep','serial','x','y','n_read',mode0+'_n',mode0+'_n_max_ulp',mode0+'_n_max_abs')}
    a['worst_ulp']=high
    a['old_focus']={'old_six_over_W8':len({k for k in six if old[k]['case']=='both'}),
                    'first_process_unchanged':sum(int(v['group']==GROUPS[0]) for v in rows(R/'unchanged558.csv')),
                    'second_process_unchanged':sum(int(v['group']==GROUPS[1]) for v in rows(R/'unchanged558.csv')),
                    'same_558_geometry_membership':all(int(v['focus_count'])==258 and v['focus_unexpected']==v['focus_absent']=='0'
                                                      for v in whole if v['serial']=='558')}
    savej('summary.json',a)
if __name__=='__main__':summary()
