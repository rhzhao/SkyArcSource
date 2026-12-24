"""Replay actual pilot and formal serial order in the CPU streaming model.
Keep historical storage and diagnostic repeats in separate evidence columns.
"""
from focus5 import *
def recheck(src1,src2,label):
    assert all(n.isalnum()for n in (src1,src2,label))
    stage=A/src1;detail=A/src2;path=A/label;path.mkdir();os.chdir(path)
    watch();freeze(M/'observe-lock.sha256',D,FORM);freeze(M/'observe-repeat-lock.sha256',D,REPEAT)
    batches,captures,canon=group_tables(stage)
    seq={};query=[]
    for arm in dict.fromkeys(r[0]for r in batches):
        key=tuple(nums(r,'serial rep uploads charged')for (run,s,t),r in batches.items()if arm==run)
        label0=seq.setdefault(key,len(seq)+1);query.append((arm,label0))
    assert len(seq)==2
    table('groups.csv','run sequence',query)
    table('sequences.csv','series serial rep uploads charged',[(i,*v)for a,i in seq.items()for v in a])
    for name in ('pixels.csv','avenue.csv'):
        digest(detail/name)
        with open(name,'xb')as f:f.write((detail/name).read_bytes())
    cpu('stream',T/'proof/grove_cpu.rs')
    stream=keyed('stream.csv','series serial rep')
    tiles=defaultdict(list);drawn=defaultdict(list);active=defaultdict(list);ref=defaultdict(dict)
    for r in read('tiles.csv'):
        k=nums(r,'series serial rep')
        tiles[k].append(int(r['tile']))
        if r['visible']==r['in_detail']=='1':drawn[k].append(int(r['tile']))
    for r in read(stage/'active.csv'):active[int(r['serial'])].append(int(r['tile']))
    groups=dict(query);totals=[];audit=[]
    views=keyed(stage/'view_check.csv','serial')
    for (run,s,t),r in batches.items():
        k=groups[run],s,t;log=stream[k]
        assert nums(log,'uploads charged')==nums(r,'uploads charged')
        z,h=raw(data(run,s,t,'tiles'),r['tiles']);ids=[int(l.split('=',1)[0])for l in z.decode().splitlines()]
        assert ids==tiles[k] and len(ids)==int(r['residents'])==int(log['active'])
        v,h=raw(data(run,s,t,'fine'),r['fine']);assert json.loads(v)==drawn[k]==active[s]
        z,h=raw(data(run,s,t,'globals'),r['globals']);a=np.frombuffer(z,'<f4').reshape(48,4)
        view=views[s,]
        assert np.array_equal(a[20,:3],np.array([view[j]for j in 'eye_x eye_y eye_z'.split()],'<f4'))
        assert np.array_equal(a[21,:3],np.array([view[j]for j in 'px py pz'.split()],'<f4'))
        assert (a[28,:2]==[W,H]).all()
        totals.append((run,s,t,*nums(log,'steps active bytes uploads charged'),len(drawn[k]),r['draws']))
        ref[groups[run],s,t][run]=r
    table('actual.csv','run serial rep steps residents active_bytes uploads charged drawn_fine drawn_facade',totals)
    for (g0,s,t),refs in sorted(ref.items()):
        vals=[len({r[tag]for r in refs.values()})for tag in INPUTS+OUT+['planar']]
        audit.append((g0,s,t,len(refs),*vals))
    table('variants.csv','group serial rep runs '+' '.join(INPUTS+OUT+['planar']),audit)
    old=lookup(stage/'points.csv');centers=lookup(detail/'surface.csv')
    links=[]
    for run in ('i02','i03','i04'):
        evidence=defaultdict(dict)
        for r in read(M/run/'inputs.csv'):
            k=nums(r,'serial rep')
            evidence[k][r['tag']]=r
        for (s,t),rr in evidence.items():
            c=[q for q,v in old.items()if q[0]==s and v['family']==('repeat'if run=='i02'else'stored')]
            if not c:continue
            assert bool(int(rr['globals']['stored']))==(run!='i03')
            if run=='i03':
                assert 'mainZ' not in rr
                depth=None
            else:
                v,sha=raw(data(run,s,t,'mainZ'),rr['mainZ']['sha'])
                depth=np.frombuffer(v,'<u4').reshape(H,W)
            for q in c:
                s,x,y=q;r=centers[q];k=int(r['depth_bits'])
                obs=int(depth[y,x])if depth is not None else None
                links.append((run,*q,t,int(obs is not None),r['first'],k,''if obs is None else obs,''if obs is None else obs-k))
    assert len(links)==50
    table('historical_depth.csv','run serial x y rep stored model model_bits observed_bits observed_minus_model_ulp',links)
    print('actual stream',len(totals),'unique orders',len(seq),'stream rows',len(stream),'drawn tiles',sum(r[-2]for r in totals),'draws',sum(int(r[-1])for r in totals),'old depth cases',len(links))
    store('stream.sha256')
if __name__=='__main__':recheck(*sys.argv[1:])
