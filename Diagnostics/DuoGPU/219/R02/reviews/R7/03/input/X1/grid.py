"""R5 J03-R4-01. Direct grid and sparse-lane controls, no framework calls."""
from pathlib import Path
from random import Random
from runpy import run_path

base=run_path(str(Path(__file__).with_name('pull.py')))
run,F,Fault=base['run'],base['Fragment'],base['Fault']

def compare(w,h,draws):
    ref={}
    for f in reversed(draws):
        if not f.discard and (f.p not in ref or ref[f.p].z<f.z):
            ref[f.p]=f
    targets={p for p,f in ref.items() if f.site in (2,3,5,6,7)}
    nx=(w+15)//16
    tiles={p%w//16+nx*(p//w//16) for p in targets}
    N=nx*((h+15)//16)
    A=len(tiles)
    F_t=sum(min(16,w-16*(t%nx))*min(16,h-16*(t//nx)) for t in tiles)
    expected=None
    for mode in 'LGH':
        stats={}
        result=run(w,h,draws,mode=mode,stats=stats)
        if expected is None:
            expected=result
            route=stats['route']
        assert expected==result and result[1:]==(targets,A)
        assert stats['groups']==(A if mode=='L' else N)
        assert stats['reads']==(F_t if mode=='L' else w*h)
        assert stats['payload']==len(targets)
        assert stats['barriers']=={'L':2*A,'G':N+A,'H':0}[mode]
        if mode=='G':
            assert stats['route']==route
        if mode=='H':
            for (t,i),p in stats['route'].items():
                assert i==(p//w%16)*16+p%w%16 and t in tiles
    return len(targets),A,F_t

def cases():
    def rays(ps):
        return [F(p,.2,(1<<32)+p,2,False,p%8) for p in ps]
    assert compare(17,19,[])==(0,0,0)
    assert compare(16,16,rays([255]))==(1,1,256)
    assert compare(17,19,rays([322]))==(1,1,3)
    assert compare(16,16,rays(range(256)))==(256,1,256)
    tied=rays([0,1])+[F(0,.2,2<<32,0),F(1,.4,3<<32,0,True)]
    assert compare(17,19,tied)==(1,1,256)
    wide=rays([y*64+x for y in (0,16) for x in (0,16,32,48)])
    dense=rays(range(8))
    assert compare(64,32,wide)==(8,8,2048)
    assert compare(64,32,dense)==(8,1,256)
    rng=Random(219)
    for _ in range(96):
        w,h=rng.randint(1,49),rng.randint(1,37)
        draws=[F(rng.randrange(w*h),rng.choice([.2,.6,.6,1.]),(1<<32)+i,
                 rng.randrange(12),rng.random()<.2,rng.randrange(8)) for i in range(2*w*h)]
        compare(w,h,draws)
    print('PASS L/G/H: 96 layered sets, empty, lane 255, odd edge, full, equal, same 8 rays spread/clustered')
    count=0
    for mode in 'LGH':
        faults=['dup_tile','lost_tile','bad_args','lost','swap','nonfinite_A','nonfinite_B',
                'stale_emit','stale_pull','stale_shade','stale_publish']
        if mode!='H': faults+=['foreign_flag']
        if mode=='L': faults+=['stale_scan','empty_entry']
        for bad in faults:
            try:
                run(17,19,rays([5,31,322]),mode=mode,fault=bad)
            except Fault as err:
                if bad=='foreign_flag': assert str(err)=='payload'
                if bad=='empty_entry': assert str(err)=='empty active tile'
                count+=1
            else:
                raise AssertionError((mode,bad))
    print('PASS',count,'faults rejected, bitwise owner tokens only, no RT or pixels')

def costs(w,h):
    P=w*h
    nx,ny=(w+15)//16,(h+15)//16
    N=nx*ny
    L=4*N+12
    print('grid',w,h,'P',P,'N',N,'slot reduction B',L,'full flag/control savings B/frame',P+24+16*N)
    # Same R in two distributions. Concentrate into full interior blocks first.
    for name,R,A,Ft in [('empty',0,0,0),('spread',N,N,P),
                        ('cluster',N,(N+255)//256,256*((N+255)//256)),
                        ('quarter',P/4,N,P)]:
        if name=='cluster': assert A<=(w//16)*(h//16)
        assert 0<=R<=Ft<=P and 0<=A<=N and A<=R
        grid=59*P+64*R
        saved=Ft+24+16*A
        listed=grid+saved
        assert 24<=saved<=P+24+16*N
        print(name,'R',R,'A',A,'Ft',Ft,'L/G B/frame',int(listed),int(grid),
              'L-G B/frame',saved,'empty groups G',N-A,'G/H GB/s at 45',round(grid*45/1e9,3))

if __name__=='__main__':
    cases()
    costs(1536,1081)
    costs(2853,2007)
