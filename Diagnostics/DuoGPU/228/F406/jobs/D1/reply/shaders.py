from candidate import F, transform
from pathlib import Path
from hashlib import sha256
import json, difflib, subprocess
base=Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
check=Path("/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck")
def req(ok,what):
    if not ok: raise ValueError(what)
def body(src,anchor):
    req(src.count(anchor)==1,anchor)
    s=src[src.index(anchor):]
    return s[:s.index("\n}\n")+3]
pins=json.loads((base/'pins.json').read_text())
rows={}
for lib,h in F.items():
    src=(base/(lib+'.metal')).read_text()
    req(pins['arm']=='F' and pins['libs'][lib]['F']==h,lib)
    out=transform(src,lib)
    req(out.startswith(src) and out.count("fragment facade_fsOutput ")==src.count("fragment facade_fsOutput ")+2,"append-only")
    f=body(src,"inline F1Surface f1_forward(")
    alt=body(out,"inline F1Surface d1_forward(")
    land=body(src,"inline metal::float4 f1_landscape(")
    req(body(out,"inline metal::float4 d1_landscape(").replace("d1_landscape(","f1_landscape(").replace("d1_forward<D1>(","f1_forward(")==land,"landscape")
    entry=body(src,"fragment facade_fsOutput facade_fs(")
    for key,num in [('six',6),('nine',9)]:
        sig="fragment facade_fsOutput d1_"+key+"_fs("
        v=body(out,sig).replace(sig,"fragment facade_fsOutput facade_fs(").replace("d1_landscape<"+str(num)+">(","f1_landscape(")
        req(v==entry,key)
    lines=f.splitlines()
    # Verify exact source-line identity independently of the generator's anchors.
    # Inputs are pinned to the complete R2 source, not just a function name.
    req(len(lines)==156, "F length "+str(len(lines)))
    expect=['    if ((D1 == 6) && (s_22.paint.w == 33.0)) {','        metal::float3 finish = {};']
    expect+=lines[4972-4908:4991-4908]+lines[4992-4908:5000-4908]+lines[5010-4908:5014-4908]
    expect+=['    }','    if ((D1 == 9) && (s_22.paint.w == 0.0)) {']
    expect+=lines[5046-4908:5050-4908]+lines[5062-4908:5063-4908]
    call=next(l.strip().split('= ',1)[1] for l in land.splitlines() if "valueF1 = f1_forward" in l)
    expect+=['    }','    return '+call,'}']
    got=alt.split(") {\n",1)[1].splitlines()
    req(got==expect,'\n'.join(difflib.unified_diff(expect,got)))
    for bad in (src+' ',out,'',src.replace('center_perspective','flat'),src.replace('== 33.0','== 34.0')):
        try:transform(bad,lib)
        except ValueError:pass
        else:raise ValueError("accepted changed F")
    req(transform("unmodified","hardware")=="unmodified","other library")
    Path(lib+'.metal').write_text(out)
    Path(lib+'.diff').write_text(''.join(difflib.unified_diff(src.splitlines(True),out.splitlines(True),'F/'+lib+'.metal','D1/'+lib+'.metal')))
    rows[lib]=dict(frozen=h,candidate=sha256(out.encode()).hexdigest(),before_bytes=len(src.encode()),after_bytes=len(out.encode()),new_entrypoints=2,negative_controls=5)
    print(lib,rows[lib],flush=True)
    for p,expected in [(base/(lib+'.metal'),53),(Path(lib+'.metal'),55)]:
        check_run=subprocess.run([str(check),str(p)],check=True,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        print(check_run.stdout.strip(),flush=True)
        req('compile ok '+str(expected)+' entry points' in check_run.stdout,'wrong Metal function count')
Path('shader-pins.json').write_text(json.dumps(rows,indent=2)+'\n')
