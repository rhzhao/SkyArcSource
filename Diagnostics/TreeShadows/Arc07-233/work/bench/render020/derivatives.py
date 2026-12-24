"""First draw and steady surface derivatives. Tests only. No use in the runtime."""
from pathlib import Path
import argparse,csv,os,subprocess,hashlib
import numpy as np
from conditions import delta,read
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('output',type=Path)
p.add_argument('msl',type=Path)
p.add_argument('shots',nargs='+',type=int)
p.add_argument("--precision",action="store_true")
args=p.parse_args()
base=args.msl.read_text()
out=args.output
out.mkdir(parents=True,exist_ok=False)
# The three constant replacements are deliberately invalid image probes.
# The arithmetic under diagnosis is retained verbatim in the other variants.
n='metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5, g);'
w='metal::float3 _e54 = metal::fwidth(s_22.local);'
def normal(s):return s.replace(n,'metal::float3 _e22 = metal::float3(0.,1.,0.);')
def width(s):return s.replace(w,'metal::float3 _e54 = metal::float3(1.,0.,0.);')
assert base.count(n)==base.count(w)==1
def debug(expr):return base.replace('bool base_5 = s_22.part < 0.5;',f'return metal::float4({expr},1.0f);\n    bool base_5 = s_22.part < 0.5;')
def invariant(s):
    for entry in ('settlement_vs','facade_vs','land_vs','ridge_vs'):
        mark='struct '+entry+'Output {\n    metal::float4 clip [[position]];'
        assert s.count(mark)==1
        s=s.replace(mark,mark.replace('position]]','position, invariant]]'))
    return s
def probe(name,src,k):
    m=out/(name+'.metal')
    if m.exists():assert m.read_text()==src
    else:m.write_text(src)
    folder=out/(f'{k:02}-'+name)
    env=dict(os.environ,SKYARC_FIRST_PROBE=str(m.resolve()),SKYARC_CASES=str(k),
        SKYARC_CONDITIONS=str(folder.resolve()),SKYARC_CLEAR_ONLY='1',SKYARC_MOBILE_BUDGET='1')
    cmd='cargo test -p sky-arc --release --locked --lib --no-default-features --features apple-native review_conditions -- --ignored --nocapture --test-threads=1'.split()
    with folder.with_suffix('.log').open('x') as f:
        subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
    a,b=sorted(folder.glob('*.bgra'))
    return read(a),read(b)
variants={'D':base,'normal':normal(base),'width':width(base),'both':width(normal(base)),
    'directN':debug('0.5f+0.48f*n_26'),'directW':debug('metal::float3(footprint_1/(1.f+footprint_1))'),
    'world':debug('metal::fract(s_22.local * 0.0625f)'),
    'rel':debug('metal::fract(s_22.p * 0.0625f)'),
    'vertex':invariant(base), 'repeat':base}
if args.precision:
    from footprint import derivative_checks
    variants=derivative_checks(base,debug)
with (out/'results.csv').open('x') as f:
    for k in args.shots:
        for name,src in variants.items():
            a,b=probe(name,src,k)
            if name=='D': baseline=b
            r=dict(id=f'{k:02}',probe=name,**delta(a,b,'cold_'),**delta(b,baseline,'vs_D_'),sha256=hashlib.sha256(src.encode()).hexdigest())
            if not f.tell():writer=csv.DictWriter(f,fieldnames=list(r));writer.writeheader()
            writer.writerow(r);f.flush()
