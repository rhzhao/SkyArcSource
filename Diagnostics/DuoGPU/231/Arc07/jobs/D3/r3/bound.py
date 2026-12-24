"""Post-hoc arithmetic counterexample at the peak. No touched buffer is written.
The intervals constrain an idealized shader only, not the observed hardware.
Use source sRGB bytes, exact pixel-center addressing, uncompressed linear
bilinear sampling, final round-to-nearest storage, and real arithmetic."""
from common import *
from itertools import product
from math import floor
center=(1121,327)
def linear(code):
    a=min(255.,max(0.,float(code)))/255.
    return a/12.92 if a<=.04045 else ((a+.055)/1.055)**2.4
def Y(bgr):return sum(a*b for a,b in zip(bgr,(.064,.674,.262)))
def required(out,gain,slack):
    # Valid for target interior channels. Inverse grade is monotone in all three.
    assert all(.5+slack<k<254.5-slack for k in out)
    t=[linear(k-.5-slack)/gain for k in out]
    return [(k+.12*Y(t))/1.12 for k in t]
def high(grid,k):
    # Max of a bilinear, mirrored pair on [-1,1]^2 is attained at
    # a corner of the four unit cells (separately for each channel).
    a={p:[linear(k+t) for t in v] for p,v in grid.items()}
    c=a[0,0]
    pmax=[max((a[x,y][i]+a[-x,-y][i])*.5 for x,y in a) for i in range(3)]
    narrow=[.27*v+.73*u for v,u in zip(c,pmax)]
    # The broad branch can be used only if its Y lies in the diagonal+center envelope.
    hi=max(Y(v) for (x,y),v in a.items() if abs(x)==abs(y))
    broad_y=.27*Y(c)+.73*hi
    return narrow,broad_y
def plausible(grid,k,target):
    n,b=high(grid,k)
    return all(x>=y for x,y in zip(n,target)) or b>=Y(target)
def run():
    inputs=[J/'bound.py',J/'common.py',J/'support_inputs.sha256']
    def buf(run,rep,layer=''):
        p=M/run/layer/f'490-{rep:04}.bgra';inputs.append(p)
        b=p.read_bytes()
        assert len(b)==W*H*4
        return b
    f=buf('d3cut01-f1',1)
    assert f==buf('d3cut01-f2',1)==buf('r2b-f2',1)
    stages=['stage1-'+x for x in 'abc']
    main=buf(stages[0],0,'main')
    for s in stages:
        assert main==buf(s,0,'main') and f==buf(s,0)
    c=buf('d3cut01-split',1)
    t=buf('r2b-tile',1)
    x,y=center
    def value(raw,x=x,y=y):
        j=(x+W*y)*4
        return tuple(raw[j:j+3])
    assert value(c)==value(t)==(134,129,117) and value(f)==(106,92,53)
    gain=1.012-.29*(((x+.5)/W-.5)**2+((y+.5)/H-.5)**2)
    grid={(u,v):value(main,x+u,y+v) for u,v in product([-1,0,1],repeat=2)}
    table('peak_grid.csv','x,y,F_proxy_B,F_proxy_G,F_proxy_R',[[x+u,y+v,*q] for (u,v),q in grid.items()])
    data=[]
    for slack in (0,1,2):
        assert plausible(grid,0,required(value(f),gain,slack))
        lo=required(value(c),gain,slack)
        cap=next(k for k in range(256) if plausible(grid,k,lo))
        for k in (0,cap-1,cap):
            n,b=high(grid,k)
            data.append([slack,k,*lo,Y(lo),*n,b,int(plausible(grid,k,lo))])
        print('Output-code slack',slack,'first input budget not excluded by this model',cap)
    table('peak_bounds.csv','extra_output_slack,assumed_input_budget,required_B,required_G,required_R,required_Y,upper_narrow_B,upper_narrow_G,upper_narrow_R,upper_broad_Y,not_excluded',data)
    # Validate the symmetric-pair range on a dense numerical grid for the test input.
    for k in (0,15,17):
        n,b=high(grid,k)
        c0=[linear(v+k) for v in grid[0,0]]
        def mixat(u,v,i):
            return sum(max(0,1-abs(u-x))*max(0,1-abs(v-y))*linear(q[i]+k) for (x,y),q in grid.items())
        for a,j in product(range(-32,33),repeat=2):
            u,v=a/32,j/32
            for i in range(3):
                a0=.27*c0[i]+.365*(mixat(u,v,i)+mixat(-u,-v,i))
                assert a0<=n[i]+1e-12
    listed(inputs,'bound_inputs.sha256')
if __name__=='__main__':run()
