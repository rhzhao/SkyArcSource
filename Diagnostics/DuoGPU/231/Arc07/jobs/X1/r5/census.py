"""Real surviving facade stamps. Reuse analysis only for byte-identical arrays."""
from events import *
BITS18=1<<18
def summarize_tags(vals):
    return np.bincount(vals,minlength=128)
class Geom:
    def __init__(self):
        self.pages, self.city,self.terrain=fixed()
        ref=asjson(R/'geometry.json')
        raw=zlib.decompress(read(R/'tags.z'))
        assert sha(raw)==ref['results']['tag_digest']
        assert sha(read(R/'pages.csv'))==ref['artifacts']['pages.csv']['sha256']
        self.tag=np.full(1<<24,255,'u1')
        self.width=np.zeros(32,'u1')
        self.admitted=np.zeros(1<<24,'?')
        self.distribution=summarize_tags(np.frombuffer(raw,'u1'))
        for row in csvrows(R/'pages.csv'):
            p=int(row['page']);n=int(row['triangles']);offset=int(row['tag_byte_offset'])
            assert int(row['same_vertex'])==1
            assert self.pages[p]['vertex_sha']==row['rebuilt_vertex_sha']
            assert self.pages[p]['index_sha']==row['index_sha']
            self.width[p]=int(row['width'])
            a=p<<19
            self.tag[a:a+n]=np.frombuffer(raw,'u1',n,offset)
            if p in ARCH:
                bits=np.frombuffer(read(X/f'metal/page-{p}.bits'),dtype='u1')
                self.admitted[a:a+n]=np.unpackbits(bits,bitorder='little')[:n]
        original=np.frombuffer(read(X/'r3/faces.bin'),'<u4').reshape(-1,8)
        idx=(original[:,0]<<19)+(original[:,1]//3)
        assert np.array_equal(np.flatnonzero(self.admitted),idx)
        assert np.array_equal(self.tag[idx],original[:,7]) and len(idx)==43871
        assert set(self.tag[idx])=={0,33,40,43}
        self.active=set()
    def verify(self,geo,mat):
        return (self.tag[geo]==mat)&(mat<127)
    def spans(self,cmd):
        b=[];e=[]
        for p,i,j,w in cmd:
            assert w==self.width[p] and i%3==j%3==0 and 0<=i<j<=3*self.pages[p]['triangles']
            b.append((p<<SH)+i//3);e.append((p<<SH)+j//3)
        if len(b)>1:assert all(y<=z for y,z in zip(e,b[1:]))
        return np.array(b,'<u4'),np.array(e,'<u4')
    def commands(self,cmd,values):
        b,e=self.spans(cmd)
        ix=np.searchsorted(b,values,side='right')-1
        assert np.all(ix>=0) and np.all(values<e[ix])
        return ix
def repout(s,typ,ipix,key):
    k=int(key)
    p,t=search_key(k)
    return dict(serial=int(s),reason=typ,x=xyz(ipix)[0],y=xyz(ipix)[1],key=hx(k),page=p,tri0=t,first_index=t*3,
                mat=(k>>24)&MAT,glass=k>>31,x1_key=hx(vkey(p,t)))
def collision(s,pix,keys,mask,reason):
    # Duplicate the original byte fields except for the destroyed bit.
    raw,ids=np.unique(keys,return_index=True)
    if not len(raw):return []
    small=raw&U(0xffffffff^mask)
    _,pos,n=np.unique(small,return_index=True,return_counts=True)
    bad=np.flatnonzero(n>1)
    if not len(bad):return []
    col=small[pos[bad[0]]]
    equal=np.flatnonzero(small==col)
    assert len(equal)==2 and raw[equal[0]]^raw[equal[1]]==mask
    return [repout(s,reason,pix[ids[i]],raw[i]) for i in equal]
def drawinfo(cap,geom,s,k):
    geo=k&GEO
    mat=(k>>24)&MAT
    pix=np.flatnonzero(k)
    records=k[pix]
    addr=geo[pix]
    m=mat[pix]
    pg=addr>>SH
    t=addr&MASK
    assert np.all(geom.verify(addr,m))
    assert np.all((pg>0)&(pg<=22))
    # Exact X1 decode and re-encode. The upper 8 bits of this X1 encoding are page, not material.
    x1=(pg<<24)|(t+1)
    assert np.array_equal(((x1>>24)<<SH)|((x1&GEO)-1),addr)
    unique=np.unique(addr)
    geom.commands(cap.cmd[s],unique)
    geom.active.update(map(int,unique))
    eu=geom.admitted[addr]
    box=((pix%W>=704)&(pix%W<832)&(pix//W>=640)&(pix//W<736))
    active=eu&box&(s==325)
    n16=count(geom.width[pg]==2);n32=len(pg)-n16
    assert not count(geom.width[pg[active]]!=4)
    weights=summarize_tags(m)
    per_tri=summarize_tags(geom.tag[unique])
    active_by_tag=summarize_tags(m[active])
    x,y=pix%W,pix//W
    mx=pix^1
    my=(y^1)*W+x
    # The final screen row has no in-bounds vertical mate.
    has_y=my<P
    same_x=(geo[mx]==addr)
    same_y=np.zeros(len(pix),bool)
    same_y[has_y]=geo[my[has_y]]==addr[has_y]
    data=dict(serial=s,draws=len(cap.cmd[s]),submitted=sum((end-first)//3 for _,first,end,_ in cap.cmd[s]),
              surviving=len(addr),no_stamp=P-len(addr),unique_geo=len(unique),pages=len(np.unique(pg)),index16=n16,index32=n32,
              max_tri=int(t.max(initial=0)) if len(t) else '',needs19=count(t>=BITS18),needs5=count(pg>=16),
              needs7=count(m>=64),source_vs_rounded_mismatch=0,x1_address_roundtrip_errors=0,
              no_y_mate=count(~has_y),mixed_interior=count(has_y&(~same_x|~same_y)),
              mat32_37_63=count((m==32)|(m==37)|(m==63)),
              pilot_key_anywhere=count(eu),pilot_window_anywhere=count(box),pilot_at_325=count(active),
              pilot_mixed=count(active&(~same_x|~same_y)),pilot_triangles=len(np.unique(addr[active])),
              pilot_fetch_bytes=count(active)*84, all_survivors_fetch_model=n16*78+n32*84)
    examples=[]
    def first(cause,condition):
        loc=np.flatnonzero(condition)
        if len(loc):
            i=loc[0]
            examples.append(repout(s,cause,pix[i],records[i]))
    for matlabel in (32,37,63,64,65,66,67):first('mat'+str(matlabel),m==matlabel)
    first('max_tri',t==t.max(initial=0))
    first('UInt16',geom.width[pg]==2)
    first('original_X1_scope',active)
    for mask,reason in ((1<<18,'lost_tri_bit18'),(1<<23,'lost_page_bit4'),(1<<30,'lost_mat_bit6')):
        examples.extend(collision(s,pix,records,mask,reason))
    return data,weights,per_tri,active_by_tag,examples
def check_w(cap,geom,g,s,r,cert_keys):
    a=cap.raw(g,s,r,'a')
    key=a[:,0]
    branch=key>=HIGH
    tag=(key>>24)&MAT
    target=(tag==32)|(tag==37)|(tag==63)
    assert np.array_equal(target,branch)
    query=np.flatnonzero(a[:,1])
    noquery=a[:,1]==0
    assert np.all(branch[query]) and not a[noquery,2:].any()
    b,c,d,e=[cap.raw(g,s,r,t) for t in 'bcde']
    assert not b[noquery].any() and not c[noquery].any() and not e[noquery].any()
    assert not d[~branch].any() and not d[noquery,0].any()
    assert np.isfinite(d[:,1].view('<f4')).all()
    A=a[query];B=b[query];C=c[query];D0=d[query];E=e[query,0]
    bound=A[:,1].view('<f4')
    ray=B[:,1:].view('<f4')
    assert np.isfinite(A[:,1:].view('<f4')).all() and np.isfinite(B.view('<f4')).all()
    assert np.max(np.abs((ray*ray).sum(1)-1.),initial=0.)<.001
    assert np.all((bound>=F(.111))&(bound<=1100.001))
    first,ordflags,terrain,fd=C.T
    ordered=ordflags&U(0xbfffffff)
    used=(ordflags&USE)>0
    terrain_used=(terrain&USE)>0
    terrain_id=terrain&SID
    fz=fd.view('<f4')
    oz=D0[:,0].view('<f4')
    tz=E.view('<f4')
    miss=first==HIGH
    city=~miss
    assert np.array_equal(ordered==HIGH,miss) and not used[miss].any()
    assert np.all((first[city]>0)&(first[city]<=geom.city)&(ordered[city]>0)&(ordered[city]<=geom.city))
    assert np.array_equal(miss,fd==0) and np.array_equal(miss,D0[:,0]==0)
    assert np.all(np.isfinite(np.stack((fz,oz,tz))))
    assert np.all((fz[city]>=F(.11))&(fz[city]<=bound[city]))
    assert np.all((oz[city]>=F(.11))&(oz[city]<=fz[city]))
    assert np.all(oz[city]>=np.maximum(F(.11),fz[city]-F(.002)))
    assert np.all(ordered[fz==oz]<=first[fz==oz])
    assert np.all((terrain==0)|(terrain==HIGH)|(terrain_used&(terrain_id>0)&(terrain_id<=geom.terrain)))
    assert np.array_equal(terrain==0,E==0)
    assert np.all((ray[terrain>0,1]<=F(.78)))
    assert np.all(tz[terrain_used]>=F(6.0))
    # For admitted city reflections the subsequent relief test sees city distance
    # as its bound. A miss returns that input, not the query's clamped far plane.
    assert np.array_equal(terrain[used]!=0,(ray[used,1]<=F(.78))&(oz[used]>F(6.)))
    relief_miss=(terrain==HIGH)
    assert np.array_equal(tz[used&relief_miss],oz[used&relief_miss])
    assert np.all(tz[used&terrain_used]<=np.maximum(oz[used&terrain_used],F(6.001)))
    assert np.array_equal(key,cert_keys)
    order_changed=ordered!=first
    summary=dict(serial=s,surviving=count(key),glass=count(branch),glass_without_city_query=count(branch&noquery),
                 city_queries=len(query),first_miss=count(miss),first_hit=count(city),
                 ordered_other_id=count(order_changed),ordered_same_distance_other_id=count((oz==fz)&order_changed),
                 ordered_closer=count(oz<fz),city_not_used=count(city&~used),city_used=count(used),
                 terrain_noquery=count(terrain==0),terrain_miss=count(relief_miss),terrain_hit_used=count(terrain_used),
                 terrain_supersedes_city=count(used&terrain_used),city_stays=count(used&~terrain_used),
                 retained_city_then_terrain_miss=count(used&relief_miss),ordered_other_id_terrain=count(order_changed&terrain_used),
                 max_city_id1=int(first[city].max(initial=0)),max_terrain_id1=int(terrain_id.max(initial=0)))
    focus=[]
    def sample(reason,cond,all_hits=False):
        ids=np.flatnonzero(cond)
        if not all_hits:ids=ids[:1]
        for i in ids:focus.append((reason,int(query[i])))
    sample('order_changed',order_changed,True)
    sample('same_id_closer',(~order_changed)&(oz<fz))
    sample('terrain_supersedes_city',used&terrain_used)
    sample('terrain_after_city_miss',miss&terrain_used)
    sample('city_not_used',city&~used)
    sample('city_stays',used&~terrain_used)
    sample('terrain_miss_retains_bound',used&relief_miss)
    sample('both_miss',miss&relief_miss)
    sample('large_city_index',city&(first>1<<21))
    sample('large_terrain_index',terrain_used&(terrain_id>1<<20))
    noreach=np.flatnonzero(branch&noquery)
    if len(noreach):focus.append(('glass_no_city_query',int(noreach[0])))
    choices=[]
    records=(a,b,c,d,e)
    for why,i in focus:
        words=[int(word) for arr in records for word in arr[i]]
        item=repout(s,why,i,key[i])
        item.update(representative=r)
        item.update({k:hx(w) for k,w in zip(FIELDS[1:],words[1:])})
        choices.append(item)
    return summary,choices
def analyze(name):
    cap=Capture(name)
    grp=cap.groups
    w,=[x for x in grp if x.endswith('-W')]
    prior_c=Capture('formal') if name=='repeat' else cap
    c,=[x for x in prior_c.groups if x.endswith('-C')]
    geom=Geom()
    cases=[];witness=[];material=[];draws=[];events=[]
    hash_zero={tag:sha(bytes(NWORD[tag]*4*P)) for tag in AUX}
    for s in cap.serials:
        Wkey=cap.raw(w,s,0,'a')[:,0].copy()
        Ckey=prior_c.raw(c,s,0,'a')
        assert not Ckey[:,1:].any() and not (Ckey[:,0]>>31).any()
        assert np.array_equal(Wkey&L,Ckey[:,0])
        assert len(set(prior_c.series(c,s,'a')))==1
        assert all(set(prior_c.series(c,s,tag))=={hash_zero[tag]} for tag in 'bcde')
        row,weights,pertri,sel,exam=drawinfo(cap,geom,s,Wkey)
        draws.append(row);witness.extend(exam)
        for tag in np.flatnonzero(geom.distribution):
            material.append(dict(serial=s,tag=tag,triangles=pertri[tag],stamps=weights[tag],pilot_325_stamps=sel[tag],
                                 observed_glass=count(((Wkey>>24)&MAT==tag)&(Wkey>=HIGH)) if tag in (32,37,63) else 0))
        by_rep={}
        for rep in range(cap.reps):
            key=tuple(cap.files[w,s,rep,t] for t in AUX)
            if key not in by_rep:
                result,examples=check_w(cap,geom,w,s,rep,Wkey)
                events.extend(examples)
                by_rep[key]=rep,result
            origin,stats=by_rep[key]
            cases.append(dict(repetition=rep,representative=origin,**stats))
        print(s,row['surviving'],row['needs19'],row['pilot_at_325'],cases[-1]['ordered_other_id'],cases[-1]['terrain_supersedes_city'],flush=True)
    serials=set(cap.serials)
    def total(vals,skip):
        return {k:sum(int(r[k]) for r in vals if r[k]!='') for k in vals[0] if k not in skip}
    bymat=[]
    for tag in np.flatnonzero(geom.distribution):
        a=[r for r in material if r['tag']==tag]
        bymat.append(dict(tag=tag,original_triangles=geom.distribution[tag],**total(a,['serial','tag'])))
    counts=total(draws,['serial','pages','max_tri'])
    counts.update(distinct_geometry_across_serials=len(geom.active),max_tri=max(r['max_tri'] for r in draws if r['max_tri']!=''))
    wall=total(cases,['serial','repetition','representative','max_city_id1','max_terrain_id1'])
    wall.update(max_city_id1=max(r['max_city_id1'] for r in cases),max_terrain_id1=max(r['max_terrain_id1'] for r in cases))
    result=dict(full_stamps_first_repetition=counts,W_all_repetitions=wall,
          reps=cap.reps,serials=len(serials),bit_examples=dict(Counter(r['reason'] for r in witness)))
    print(result,flush=True)
    if '--trial' in sys.argv:return
    for typ,data in [('keys',draws),('bit_cases',witness),('material',material),('material_total',bymat),
                     ('hits',cases),('hit_cases',events)]:
        publish(name+'-'+typ+'.csv',data)
    finish(name+'-census.json',result)
if __name__=='__main__':analyze(batch_arg())
