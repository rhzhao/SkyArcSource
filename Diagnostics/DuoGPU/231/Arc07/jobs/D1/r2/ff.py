"""Read-only registration of previously noticed same-F inconsistencies.
Only 524 and 558. Includes all 21 existing F captures per position in the cited sets."""
from register import *
N=[524,558]
M=D/'maclab'
PROFILES=['r2c-f','r2c-f2','ff123-a','ff123-b','ff123-c','ff8-a','ff8-b']
def render():
    assert Path.cwd().parent==K
    assert Path('inputs.sha256').read_text()==verify()
    src=(K/'context.rs').read_text().replace('../project.rs','../../project.rs')
    needle='[211, 325, 490, 565, 610].map(Context::new)'
    assert src.count(needle)==1
    Path('ff_context.rs').open('x').write(src.replace(needle,'[524, 558].map(Context::new)'))
    args=json.loads(Path('build-context.json').read_text())
    args[args.index(str(K/'context.rs'))]='ff_context.rs'
    args[args.index('context')]='ff_context'
    subprocess.run(args,check=True)
    with open('ff-context.csv','x')as f:
        print('serial,centers,equal_depth_writes',file=f,flush=True)
        subprocess.run(['nice','-n','15','./ff_context'],stdout=f,check=True)
    assert Path('inputs.sha256').read_text()==verify()
def locate():
    assert Path.cwd().parent==K
    checks={}
    streams={n:[nums(r,'page first_index end_index index_bytes')for r in read(D3/'expected_f.csv')if int(r['serial'])==n]for n in N}
    views={int(r['serial']):r for r in read(D2/'views.csv')}
    keys='px py pz eye_x eye_y eye_z'.split()
    outputs=defaultdict(dict)
    for label in PROFILES:
        folder=M/label
        for name in ('draws.csv','routes.csv','observed.csv','platform.txt'):
            checks[folder/name]=sha(folder/name)
        draw=read(folder/'draws.csv')
        obs=read(folder/'observed.csv')
        routes=read(folder/'routes.csv')
        reps=8 if label.startswith('ff8')else 1
        for sn in N:
            for rep in range(reps):
                def matches(r):return nums(r,'serial rep')==(sn,rep)
                rows=[nums(r,'page first_index end_index index_bytes alternate')for r in draw if matches(r)]
                assert rows==[(*q,0)for q in streams[sn]]
                o,=[r for r in obs if matches(r)]
                r,=[r for r in routes if matches(r)]
                assert (r['mode'],o['library'],o['origin'],o['rt'],o['planar'],o['role'])==('F','2','F','true','true','read')
                assert o['sha']==r['shader']=='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
                assert all(np.float32(o[k])==np.float32(views[sn][k]) for k in keys)
                path=folder/f'{sn}-{rep:04}.bgra'
                checks[path]=sha(path)
                outputs[sn][label,rep]=np.fromfile(path,'u1').reshape(1081,1536,4)
    prior={int(r['serial']):r for r in read(Path('center.csv'))if r['arm']=='F'}
    rows=[];nearby=[];repeats=[]
    for t in read(Path('ff-context.csv')):
        sn=int(t['serial']);assert sn in N
        assert all(t[k]==prior[sn][k]for k in ('centers','equal_depth_writes'))
        a=context_data(sn)
        f=outputs[sn]['r2c-f',0]
        for (profile,rep),b in outputs[sn].items():
            delta=b.astype('i2')-f
            peak=np.abs(delta).max(2)
            yx=np.argwhere(peak)
            repeats.append((sn,profile,rep,len(yx),peak.max(),checks[M/profile/f'{sn}-{rep:04}.bgra']))
            for y,x in yx:
                v=a[y,x];pg=int(v['pg']);first=int(v['first']);d=int(v['draw'])-1
                if pg:
                    p,lo,hi,width=streams[sn][d]
                    assert p==pg and lo<=first<hi
                    u=int(v['z'].view('u4'))-int(v['runner'].view('u4'))
                else:lo=hi=u=''
                rows.append((sn,profile,rep,x,y,*delta[y,x],peak[y,x],pg,first,d,lo,hi,int(v['tag'])if pg else '',v['hits'],
                             v['z'],v['runner'],u,v['edge'],v['snap_pg'],v['snap_first'],int(v['snap_tag'])if v['snap_pg']else ''))
                for yy in range(max(y-1,0),min(y+2,1081)):
                    for xx in range(max(x-1,0),min(x+2,1536)):
                        n=a[yy,xx]
                        nearby.append((sn,profile,rep,x,y,xx,yy,n['pg'],n['first'],int(n['draw'])-1,n['tag']if n['pg']else'',n['z']))
    assert len(repeats)==42
    assert sum(1 for r in rows if r[1]=='r2c-f2')==11
    table('ff-points.csv','serial,compared_to_r2c_f,rep,x,y,db,dg,dr,da,max_channel,page,first,draw0,lo,hi,tag,hits,z,runner,ulp_gap,edge_px,snap_page,snap_first,snap_tag',rows)
    table('ff-neighbors.csv','serial,compared_to_r2c_f,rep,x,y,near_x,near_y,page,first,draw0,tag,z',nearby)
    table('ff-deltas.csv','serial,compared_to_r2c_f,rep,pixels_changed,max_channel,sha256',repeats)
    Path('ff.sha256').open('x').write(''.join(f'{v}  {k}\n'for k,v in sorted(checks.items())))
    print('PASS F-only registration. r2c-f versus 21 archived reads for each of 524,558 including itself.',len(rows),'pixel events')
if __name__=='__main__':render();locate()
