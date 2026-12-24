"""Exercise the isolated text edits, static contracts and independent geometry witnesses."""
import difflib, json, math, random
import patch as P
from pathlib import Path
HERE=Path(__file__).resolve().parent
LAB=HERE/'base'
def demand_rejected(fn):
    try: fn()
    except ValueError: return
    raise AssertionError('invalid input accepted')

def check_patch():
    inputs={f:(LAB/f).read_text() for f in P.EXPECTED}
    for f,h in P.EXPECTED.items(): assert P.sha(inputs[f])==h,(f,h)
    out=HERE/'copy'
    for f,s in inputs.items():
        t=out/f
        t.parent.mkdir(parents=True,exist_ok=True)
        assert not t.is_symlink() and (not t.exists() or t.stat().st_nlink==1)
        t.write_text(s)
    meta=P.apply(out)
    assert set(meta)=={P.SC,P.RE,P.NO}
    demand_rejected(lambda:P.apply(out))
    demand_rejected(lambda:P.once('AA','A','B'))
    demand_rejected(lambda:P.once('AA','Z','B'))
    delta=''
    for f,s in inputs.items():
        text=(out/f).read_text()
        if f not in meta: assert text==s
        else:
            assert (P.sha(s),P.sha(text))==meta[f]
            delta+=''.join(difflib.unified_diff(s.splitlines(True),text.splitlines(True),fromfile='a/'+f,tofile='b/'+f))
            if f==P.SC:
                for prefix,end in (('        self.sea_hidden = self.sea_proof','        if self.nora_dark'),('                for group in self.rects.chunks(200)','            for (tiles, flags)'),('        let e = pass("Survey and flight"','// SEA-sea_proof-v1')):
                    orig=s[s.index(prefix):s.index(end,s.index(prefix))]
                    assert orig.rstrip() in text
                assert text[text.index('// SEA-sea_proof-v1'):]==s[s.index('// SEA-sea_proof-v1'):]
                assert 'std::ptr::eq(tiles, &self.land.tiles)' in text
                assert '_rows217.project(Mat4::from_cols_array(&rev.vp), s.p)' in text
                assert 'mask.occludes(t)' in text
            else:
                fmt=[line.split('"')[1] for line in text.splitlines() if 'writeln!(raw,' in line or 'writeln!(rows,' in line]
                assert len(fmt)==2 and len(fmt[0].split(','))==len(fmt[1].split(','))
                assert fmt[0].endswith('full217,relief217,culled217,tri217')
                assert fmt[1].endswith('{},{},{},{}')
                print(f,len(fmt[0].split(',')),'columns')
    (HERE/'candidate.diff').write_text(delta)
    (HERE/'hashes.json').write_text(json.dumps(meta,indent=2)+'\n')
    print('verified',len(inputs),'source signatures, 3 edits, duplicate and nonunique anchors refused')
    print('no edits to shaders, SEA, city encoding or main pass')

def project(center,r,rows,flip=True):
    # Infinite reverse Z, no roll. World-relative p projected with reflected y.
    # Generalized screen aspect from 2853x2007. Top-down mirror rows.
    fy=1/math.tan(math.radians(43/2)); fx=fy*2007/2853
    x,y,z=center
    w=-z
    r+=.25
    if w-r<=1.55 or not (r>.25): return False
    span=[]
    for a,num,pix,cells in [(fx,x,1427,64),(fy,y if flip else -y,1004,48)]:
        q=a*num/w
        k=r*r/((w-r)*(w+r))
        shift=q*k
        half=math.sqrt(shift*shift+(a*a+q*q)*k)+4/pix
        lo=q+shift-half; hi=q+shift+half
        if lo<=-1 or hi>=1: return False
        span.append((int((lo+1)*cells/2),int((hi+1)*cells/2)))
    (l,h),(t,b)=span
    mask=((1<<(h+1))-1)^((1<<l)-1)
    return all((rows[i]&mask)==0 for i in range(t,b+1))
def check_geometry():
    # One angular window. Removing any drawn depth rect must invalidate the
    # projection. Screen y+ points down after the reflected VP and raster flip.
    full=(1<<64)-1
    rows=[full]*48
    for j in range(28,43):rows[j]&=~(((1<<18)-1)<<23)
    c=(0,3650,-16000)
    assert project(c,820,rows)
    assert not project(c,820,[full]*48)
    assert not project((0,-3650,-16000),820,rows)
    assert project((0,-3650,-16000),820,rows,False)
    hole=rows.copy(); hole[38]|=1<<32
    assert not project(c,820,hole)
    assert not project((0,0,-821),820,[0]*48)
    assert not project((8600,0,-16000),820,[0]*48)
    rng=random.Random(217)
    n=0
    for _ in range(420):
        center=(rng.uniform(-2400,2400),rng.uniform(1000,5000),rng.uniform(-24000,-8800))
        r=rng.uniform(790.,1300.)
        if not project(center,r,rows):continue
        n+=1
        # Independent projected cube corners are not bounded by the sphere.
        # Instead sample its surface using unit directions and actual raster.
        for _ in range(42):
            v=[rng.gauss(0,1) for _ in range(3)]
            norm=math.hypot(*v)
            x,y,z=(c+a*r/norm for c,a in zip(center,v))
            fx=1/math.tan(math.radians(21.5))
            i=int((1+fx*x/(-z)*2007/2853)*32)
            j=int((1+fx*y/(-z))*24)
            assert 0<=i<64 and 0<=j<48 and not (rows[j]>>i & 1)
    assert n>0
    print('analytic synthetic mask: positive, full, wrong-y, single exposed cell, near and edge guards OK')
    print(n,'of 420 synthetic spheres elided,',n*42,'independently sampled points inside blocked cells; not runtime coverage')
if __name__=='__main__': check_patch(); check_geometry()
