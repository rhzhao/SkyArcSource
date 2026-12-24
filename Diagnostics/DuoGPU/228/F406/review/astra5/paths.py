"""Offline predicate, query scheduling and coverage models. No GPU invocation."""
from pathlib import Path
import json, runpy, re, itertools, sys
sys.dont_write_bytecode=True
T=Path(__file__).resolve().parent
O=T.parents[3]/'227/OldTown'
num=runpy.run_path(str(T/'edges.py'))
f,bits,unbits,ss=(num[x] for x in ('f','bits','unbits','ss'))
ev={}
audit=runpy.run_path(str(O/'inspect_branch.py'))['audit']
for p in sorted(T.glob('*.metal')):
    a,b=audit(p.read_text())
    ev[p.name]={'O_inspect_branch_helpers':len(a),'samplers':b}
def ray(arm,water,z,ry,jet,ct,valid,rt,reach,disable):
    py=f(10); ry=f(ry); events=[]
    d=12600; winner='none'; pending=False
    if disable:return events,d,winner
    if jet is not None:
        events.append(('flying',12600))
        d=jet; winner='plane'
    if not water or abs(z)<7750:
        cap=min(d,reach)
        events.append(('reflectedHit',cap))
        if ct is not None and valid and ct<cap:
            d=ct
            if arm=='F':winner='city'
            else:pending=True
    if ry<=f(.78) and (not water or ry>0) and d>6:
        bound=max(d,f(6+f(.001)))
        events.append(('reliefHit',bound))
        if rt is not None and rt<=bound and (not water or f(py+f(ry*rt))>f(py+f(.26))):
            d=rt; winner='relief'; pending=False
    if pending:winner='city'
    if winner=='city' and f(1-ss(f(f(.8)*reach),reach,d))==0:winner='weight_zero'
    return events,d,winner
n=0; events={}; examples={}
for a in itertools.product([False,True],[0,7749,7750],[-.01,0,.026,.1,.78,.78001],[None,6,240,1100],[None,6,f(6.0005),230,240,500,unbits(bits(1100)-1),1100],[True,False],[None,6,f(6.0008),180,240,500],[500,1100],[False,True]):
    x=ray('F',*a);y=ray('A3',*a)
    assert x==y,(a,x,y)
    events[x[2]]=events.get(x[2],0)+1
    if x[2]=='relief' and x[1]>6 and a[4] and a[4]==f(6.0005) and a[5] and x[1]>a[4] and x[0][-1][1]==f(6+f(.001)) and any(k=='reflectedHit' for k,b in x[0]):
        examples['6.001_clamp']={'inputs':a,'output':x}
    n+=1
ev['A3_events']={'cases':n,'logical_winner_counts':events,'example':examples,'mismatch':0,'scope':'externally supplied hits, distance cap, logical final selection; zero-weight RGB is not compared here'}
def cond(s,k):
    m=re.findall(r'^\s*(?:\} else )?if \((.*)\) \{\s*$',s,re.M)
    return [x for x in m if k in x]
def expr(c):
    c=c.replace('s_22.paint.w','w').replace('material_1','m').replace('_b3_w0','w').replace('_b3_m0','m').replace('&&',' and ').replace('||',' or ')
    assert not re.search(r'[^mw0-9()>.= <andor]',c),c
    return compile(c,'<frozen-route>','eval')
def hit(c,w):return eval(c,{'__builtins__':{}},{'w':w,'m':round(w)})
def isolate(src,lo,hi):
    return src[src.index(lo):src.index(hi,src.index(lo))]
for lib in ['daylight','clear_dusk']:
    F=isolate((O/'R2'/(lib+'.metal')).read_text(),'inline F1Surface f1_forward(', 'inline metal::float4 f1_landscape(')
    B=isolate((T/('B3-'+lib+'.metal')).read_text(),'if (metal::simd_all(_b3_wbits == _b3_w0bits)) {','if ((s_22.paint.w >= 47.0)')
    M=expr(next(x for x in cond(F,'33.0') if '35.0' in x))
    W=expr(next(x for x in cond(F,'38.0') if '64.0' in x))
    K=expr(next(x for x in cond(F,'54.0') if '60.0' in x))
    R=expr(next(x for x in cond(F,'24.0') if '46.0' in x))
    candidates=[next(x for x in cond(B,v) if '_b3_w0' in x or '_b3_m0' in x) for v in ['38.0','54.0','60.0','33.0','24.0',' 6.0']]
    routes=list(zip(['wall','masonry','tile','metal','road','roof6'],map(expr,candidates)))
    values={0.,-0.1,23.6,53.5,59.5,63.5}
    for j in range(1,299):
        for k in (-1,0,1):values.add(unbits(bits(j/4.)+k))
    hist={}
    for w in values:
        x=next((tag for tag,predicate in routes if hit(predicate,w)),None)
        if x is None: continue
        expected=('metal' if hit(M,w) else 'wall' if hit(W,w) else ('tile' if round(w)==60 else 'glass' if round(w)==59 else 'masonry') if hit(K,w) else 'road' if hit(R,w) and 24<=round(w)<=28 else 'roof6' if round(w)==6 else 'other')
        assert x==expected,(x,w,expected)
        hist[x]=hist.get(x,0)+1
    assert len(hist)==6
    ev['B3_routes_'+lib]={'input_count':len(values),'taken':hist,'fast_route_mismatches':0,'scope':'predicates of generated MSL for homogeneous finite paint.w; not a SIMD or color emulator'}
(T/'paths.json').write_text(json.dumps(ev,indent=2)+'\n')
print(json.dumps({k:v for k,v in ev.items() if not k.endswith('.metal')},indent=2))
