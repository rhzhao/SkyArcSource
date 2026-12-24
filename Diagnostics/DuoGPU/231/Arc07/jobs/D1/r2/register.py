"""Register pre-existing unscaled host coordinates against D1 CPU facades.
Nothing in here changes a capture or launches any renderer."""
from replay import *
def host_verify():
    assert sha(D3/'host_signed.csv')=='2c8c0f77023bd431f84ec23cb9e396c01bee3dd56e9e5abf0afd03fb7ea2c718'
    assert sha(D3/'host_readbacks.csv')=='6160f370c95a737a790395eb0be88462ecf5a58b8a65c7bfa960a5ad5d20b06f'
    ledger=read(D3/'host_readbacks.csv')
    cap=defaultdict(dict)
    checked={}
    for r in ledger:
        if not r['folder'].startswith('r2b-'):continue
        p=D/'maclab'/r['folder']/r['file']
        assert sha(p)==r['sha256']
        checked[p]=r['sha256']
        cap[int(r['serial'])][r['folder']]=np.fromfile(p,'u1').reshape(1081,1536,4)
    mask={}
    allrows=[]
    for sn in FIX:
        d=cap[sn]
        f,t=d['r2b-f'],d['r2b-tile']
        assert np.array_equal(f,d['r2b-f2'])and np.array_equal(f,d['r2b-f3']),'Incomparable F captures'
        diff=t.astype('i2')-f
        peak=np.abs(diff).max(2)
        for y,x in zip(*np.nonzero(peak)):
            allrows.append((sn,x,y,*f[y,x],*t[y,x],*diff[y,x],peak[y,x]))
        mask[sn]=peak
    assert allrows==[tuple(map(int,list(r.values())[1:])) for r in read(D3/'host_signed.csv')]
    return mask,checked
def context():
    assert Path.cwd().parent==K
    pins=verify()
    assert pins==Path('inputs.sha256').read_text()
    _,checked=host_verify()
    Path('host.sha256').open('x').write(''.join(f'{v}  {k}\n'for k,v in sorted(checked.items())))
    args=json.loads(Path('build.json').read_text())
    args[args.index(str(K/'experiment.rs'))]=str(K/'context.rs')
    args[args.index('experiment')]='context'
    dump('build-context.json',args)
    subprocess.run(args,check=True)
    with open('context.csv','x')as f:
        print('serial,centers,equal_depth_writes',file=f,flush=True)
        subprocess.run(['nice','-n','15','./context'],stdout=f,check=True)
    assert verify()==pins
    print('PASS rechecked input hashes, all 20 host files, all D3 deltas, CPU replayed five static anchors')
def context_data(sn):
    fmt=np.dtype([('pg','u1'),('bin','u1'),('tag','i1'),('draw','u1'),('first','<u4'),
                  ('z','<f4'),('runner','<f4'),('edge','<f4'),('snap_first','<u4'),('snap_pg','u1'),
                  ('snap_tag','i1'),('hits','<u2'),('snap_z','<f4')])
    assert fmt.itemsize==32
    a=np.frombuffer(zlib.decompress(Path(f'context-{sn}.z').read_bytes()),fmt).reshape(1081,1536)
    assert np.all(a['runner']<=a['z'])
    if sn in (325,565,610):
        old=owner(sn)
        for k in old.dtype.names:assert np.array_equal(a[k],old[k])
    return a
def quad_same(key):
    ans=np.zeros_like(key,bool)
    a=key[:-1:2,::2]
    same=(a==key[:-1:2,1::2])&(a==key[1::2,::2])&(a==key[1::2,1::2])
    ans[:-1]=np.repeat(np.repeat(same,2,axis=1),2,axis=0)
    return ans
def nums(r,keys):return tuple(int(r[k])for k in keys.split())
def summarize():
    assert Path.cwd().parent==K
    masks,check=host_verify()
    assert Path('host.sha256').read_text()==''.join(f'{v}  {k}\n'for k,v in sorted(check.items()))
    profile=[];points=[];strata=[];periods=[];focus=[]
    summary={int(r['serial']):r for r in read(J/'data/summary.csv')}
    frames={int(r['serial']):r for r in read(Path('context.csv'))}
    st=defaultdict(list);base=defaultdict(list);skip=defaultdict(set)
    for r in read(Path('stream.csv')):
        if int(r['arm']) not in [0,3]:continue
        sn,p,l,h,j=nums(r,'serial page first_index end_index f_draw0')
        (base if r['arm']=='0'else st)[sn].append((p,l,h,j))
    for r in read(D2/'skip_mask.csv'):
        sn,p,l,h=nums(r,'serial page first end')
        skip[sn].add((p,l,h))
    for sn in FIX:
        a=context_data(sn);peak=masks[sn]
        for k in ('centers','equal_depth_writes'):assert summary[sn][k]==frames[sn][k]
        assert a['hits'].sum()==int(frames[sn]['centers'])
        c=peak>0;live=a['pg']>0
        assert np.count_nonzero(live)==int(summary[sn]['facade_only_pixels'])
        key=(a['pg'].astype('i8')<<24)+a['first']
        f=np.array(base[sn]);t=np.array(st[sn])
        p,l,h,j=t.T
        labels=(p<<24)+l
        assert np.all(np.diff(labels)>0)
        loc=np.searchsorted(labels,key,side='right')-1
        assert np.all(p[loc][live]==a['pg'][live])
        assert np.all(a['first'][live]<h[loc][live])
        assert np.all(a['draw'][live]==j[loc][live]+1)
        begins=f[j,1];ends=f[j,2]
        altered=(begins!=l)|(ends!=h)
        forbidden=np.array([(p1,l1,h1)in skip[sn]for p1,l1,h1,_ in f])
        assert not np.any(forbidden[j[loc]][live])
        far=np.full(key.shape,2**30,'i8')
        start=np.where((begins!=l)[loc],(a['first']-l[loc])//3,far)
        end=np.where((ends!=h)[loc],(h[loc]-3-a['first'])//3,far)
        dist=np.minimum(start,end)
        grid=(a['first']!=a['snap_first'])|(a['pg']!=a['snap_pg'])
        eq=(a['z']==a['runner'])&live
        near=(a['z'].view('u4')-a['runner'].view('u4')<=1)&(a['runner']>0)
        edge=(a['edge']>=0)&(a['edge']<=1/256)
        clipped=(a['edge']<0)&live
        mono=quad_same(key)&live
        same_tag=quad_same(np.where(live,a['tag'],-1))&live
        def group(name,mask):
            matches=mask&c
            n=int(mask.sum());k=int(matches.sum())
            strata.append((sn,name,n,k,format(k*100/n,'.8f')if n else '',int(peak[mask].max(initial=0)),int(((peak>8)&mask).sum())))
            return k
        group('all',np.ones_like(c));covered=group('cpu_facade',live)
        changed=group('cpu_parent_split',live&altered[loc])
        rebase=group('cpu_local_id_rebased',live&(l!=begins)[loc])
        group('cpu_parent_unsplit',live&~altered[loc])
        group('cpu_background',~live)
        group('all_full_2x2',np.indices(c.shape)[0]<1080)
        group('cpu_same_face_quad',mono);group('cpu_same_tag_quad',same_tag)
        group('cpu_near_depth_1ulp',near)
        group('cpu_depth_tie',eq)
        group('cpu_near_edge',edge)
        group('cpu_clipped_edge_na',clipped)
        group('cpu_1_256_changed',grid)
        group('cpu_interior_stable',live&~near&~edge&~clipped&~grid)
        group('cpu_glass',live&np.isin(a['tag'],[32,37,63]))
        group('cpu_area_lt1',live&np.isin(a['bin'],[2,3,6,7]))
        for limit in (0,1,32,128,1024):group(f'cpu_cut_within_{limit}_tri',live&(dist<=limit))
        for mat in np.unique(a['tag'][live]):
            group('cpu_tag_'+str(mat),live&(a['tag']==mat))
        for pg in np.unique(a['pg'][live]):group('cpu_page_'+str(pg),a['pg']==pg)
        def n(mask):return int((mask&c).sum())
        profile.append((sn,int(c.sum()),int(peak.max()),covered,changed,rebase,n(live&(dist<=32)),n(eq),
                        n(near),n(edge),n(clipped),n(grid),n(live&~near&~edge&~clipped&~grid),
                        n(mono),n(same_tag),n(live&np.isin(a['tag'],[32,37,63])),
                        n(live&np.isin(a['bin'],[2,3,6,7])),int(c[640:736,704:832].sum())))
        for y,x in zip(*np.nonzero(c)):
            v=a[y,x];i=loc[y,x];d=dist[y,x]
            row=(sn,x,y,peak[y,x],v['pg'],v['first'],int(v['draw'])-1,int(i),l[i],h[i],d if d<2**30 else -1,
                 v['tag'],v['bin'],v['hits'],v['z'],v['runner'],v['edge'],int(grid[y,x]),v['snap_pg'],v['snap_first'],v['snap_tag'],int(mono[y,x]),int(same_tag[y,x]))
            points.append(row if live[y,x]else(sn,x,y,peak[y,x],0,'',-1,-1,'','','','','',0,0,0,-1,int(grid[y,x]),v['snap_pg'],v['snap_first'],v['snap_tag'],'',''))
        hist=np.bincount(loc[live],minlength=len(t))
        sample=np.bincount(loc[live&c],minlength=len(t))
        for i in np.argsort(-sample):
            if sample[i]==0:break
            idx=(loc==i)&live&c
            val=np.where(idx,peak,0)
            y,x=np.unravel_index(val.argmax(),val.shape)
            focus.append((sn,p[i],j[i],i,begins[i],ends[i],l[i],h[i],int(l[i]!=begins[i]),
                          hist[i],sample[i],peak[y,x],x,y,a['first'][y,x],a['tag'][y,x]))
    table('host-context.csv','serial,host_changed,max_channel,covered,changed_parent,local_id_reset,within_32_of_cut,tied,within_1ulp,near_edge,clipped,grid_owner_changed,stable_interior,one_face_quad,one_tag_quad,glass,subpixel_area,X1_crop_location',profile)
    table('host-strata.csv','serial,cpu_facet,total_centers,changed,percent,max_channel,over8',strata)
    table('host-points.csv','serial,x,y,max_channel,page,first,f_draw0,st_draw0,st_lo,st_hi,nearest_cut_tri,tag,bin,hits,z,second,edge_px,snap_changed,snap_page,snap_first,snap_tag,one_face_quad,one_tag_quad',points)
    table('host-ranges.csv','serial,page,f_draw0,st_draw0,f_lo,f_hi,st_lo,st_hi,rebased,covered,changed,max_channel,x,y,first,tag',focus)
    print('PASS D3 host deltas registered with CPU geometry. Index/raster diagnostics only.')
if __name__=='__main__':
    context()
    summarize()
