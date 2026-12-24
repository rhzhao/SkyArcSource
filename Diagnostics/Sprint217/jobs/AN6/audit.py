"""AN6 read-only checks of the given author inputs and existing generated proof.
No patch module is imported or run. Only literal edits are reconstructed in memory.
Run with python3 -B audit.py. Does not write any file.
"""
from pathlib import Path
from hashlib import sha256
from math import radians, cos, sin, tan, sqrt
from struct import pack,unpack
import re,ast
D = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
K = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
P = D / 'stock/proof'
B = P / 'M03stable'
def digest(x): return sha256(x.read_bytes()).hexdigest()
def text_tree(p):
    return {f.relative_to(p).as_posix():digest(f) for f in sorted(p.rglob('*'))
            if f.suffix in ('.rs','.metal','.wgsl')}
def constants(s):
    vals={}
    def resolve(node):
        if isinstance(node,ast.Name): return vals[node.id]
        if isinstance(node,ast.BinOp) and isinstance(node.op, ast.Add):
            return resolve(node.left)+resolve(node.right)
        if isinstance(node,ast.List): return [resolve(x) for x in node.elts]
        if isinstance(node,ast.Tuple): return tuple(resolve(x) for x in node.elts)
        if isinstance(node,ast.Dict): return {resolve(k):resolve(v) for k,v in zip(node.keys,node.values)}
        return ast.literal_eval(node)
    for t in ast.parse((K / s / 'patch.py').read_text()).body:
        if isinstance(t,ast.Assign): vals[t.targets[0].id]=resolve(t.value)
    return vals
def substitutions(s,v):
    if s=='S11': return v['EDITS']
    if s=='S13':
        return {'graphics/shaders/vapour.wgsl':[(v['OLD_'+x],v['NEW_'+x]) for x in ('GATE','CONE','WAKE')]}
    r= ('graphics/' if s=='S10' else '')+v['REL']
    if s=='S09': return {r:v['EDITS']}
    new=v['HEAD']+v['BODY']['pair'] if s=='S12' else v['NEW']
    return {r:[(v['OLD'],new)]}
def msl_check(p):
    libs=('apple','daylight','clear_dusk','hardware','night','nocturnal','post')
    sums=(p/'SHA256SUMS').read_text().splitlines()
    log=(p/'generate.log').read_text()
    assert 'test apple::review::generate_211 ... ok' in log
    assert 'test result: ok. 1 passed; 0 failed' in log
    assert all('Dev validated %d entry points'%k in log for k in (44,3,2))
    assert len(sums)==len(libs)
    texts={}
    for lib in libs:
        f=p/(lib+'.metal')
        assert digest(f)+'  '+f.name in sums
        texts[lib]=f.read_text()
    day=texts['daylight']
    tokens=['g.sun.w','g.climate.x','g.atmosphere.x']
    assert [day.count(tok) for tok in tokens]==[35,40,7]
    for tok,replacement in zip(tokens,['0.24f','0.0f','0.0f']): day=day.replace(tok,replacement)
    assert day==texts['clear_dusk']
    return texts
patterns={
'S07':r'if \(glint_\d+ != 0\.0\)',
'S08':r'if \(!\(\(dist_\d+ >= 675\.0\)\)\)',
'S09':r'if \(\(d_\d+ < 620\.0\) && \(_e\d+ != 0\.0\)\)',
'S10':r'uint group_\d+ = [^\n]+\n    metal::float4 _e\d+ = vehicleBox\(2u \* group_\d+.*?\n    if \(_e\d+.w < 0.5\) \{\n        return best(?:_\d+)?;\n    \}\n    float center_',
'S11':r'FogShare _e\d+ = fog_share\(s_\d+\.p',
'S12':r'if \(.*o12_.* < -0\.1745\)',
'S13':r'if \(wakeLive \|\| coneLive\)',
}
base=text_tree(B/'src')
base_libs=msl_check(B)
print('Baseline M03stable',len(base),'text sources. MSL manifest 7/7. generate_211 log OK.')
print('Each Mix compared with M03stable. Verified patch.py SHA, literal edits at unique anchors, author and src text snapshots, MSL manifest, generation log.')
print('Each clear_dusk equals daylight with exactly 35/40/7 substitutions of g.sun.w, g.climate.x, g.atmosphere.x. Marker lines shown in dusk/day order.')
for s,pat in patterns.items():
    root=P/('Mix'+s)
    ah=digest(K/s/'patch.py')
    assert (root/'authors.txt').read_text().split()==[ah,s]
    print(s,'author',ah,'report',digest(D/'jobs'/s/'report.md'))
    expected=base.copy()
    for rel,edits in substitutions(s,constants(s)).items():
        body=(B/'src'/rel).read_text()
        for old,new in edits:
            assert body.count(old)==1
            body=body.replace(old,new,1)
        expected[rel]=sha256(body.encode()).hexdigest()
        print(' ',rel,base[rel][:12],'->',expected[rel][:12])
    assert expected==text_tree(root/s)==text_tree(root/'src')
    libs=msl_check(root)
    lines={}
    for k,body in libs.items():
        if k=='post':
            assert base_libs[k]==body
            continue
        assert base_libs[k]!=body
        m=re.search(pat,body)
        assert m and not re.search(pat,base_libs[k]),(s,k)
        if s=='S09': assert re.search(r'if \(key_\d+ != 0.0\)',body)
        lines[k]=body.count('\n',0,m.start())+1
    print('  MSL 7/7, marker 6/6, post unchanged. dusk/day',lines['clear_dusk'],lines['daylight'])
print('Image-like files in inputs:',[f.name for p in [B]+[P/('Mix'+s) for s in patterns] for f in p.rglob('*') if f.is_file() and f.suffix not in ('.rs','.metal','.wgsl','.log','.diff','.txt') and f.name not in ('SHA256SUMS','grove.rgba8')])
print('S13 guard would reject baseline at literal stock path:', 'Diagnostics/Sprint217/proof' in str((B/'src/graphics/shaders/vapour.wgsl').resolve()) or '/frozen/' in str((B/'src/graphics/shaders/vapour.wgsl').resolve()))
print('Camera bounds, not pixel coverage. route.rs legs at vertical FOV 43, aspect 1536/1081, eye radius 36.')
print('dusk/day  photo_s   pitch   eye_y    top_deg  lower-bound cloud entry   max altitude by 5180m')
for n,t,h,pitch in [(27,2.5,580,22),(20,2,195,19),(21,3.6,263,15),(22,2.2,212,27),(24,2,816,12),(28,7.85,690,16)]:
    ey=h+36*sin(radians(pitch))
    top=21.5-pitch
    dy=max(0,sin(radians(top)))
    entry=(1660-ey)/dy if dy else float('inf')
    print('%02d/%02d   %5.2f     %2d    %7.2f   %5.1f       %9.2f                  %7.2f'%(n,n-14,t,pitch,ey,top,entry,ey+5180*dy))
    if n==22:
        y=tan(radians(21.5)); x=y*1536/1081
        drop=(sin(radians(pitch))-y*cos(radians(pitch)))/sqrt(1+y*y+x*x)
        print('  sea dist maximum 22/08, WAVE=3.5:',round((ey+3.5)/drop,2))
    if n==24:
        yaw=radians(84); a=radians(pitch)
        eyex=-8110+165*t-36*sin(yaw)*cos(a)
        dx=sin(yaw)*(cos(a)-sin(a)*tan(radians(21.5)))-cos(yaw)*tan(radians(21.5))*1536/1081
        print('  24/10 eye x at 2s, min unnormalized ray x, pier max x:',round(eyex,3),round(dx,4),-7936+18)
    if n==28:
        mach1=sqrt(1.4*287.05*(288.15-.0065*690))
        print('  28/14 flight speed at Mach 1, time, 30 Hz index:',round(mach1,4),round(1+(mach1-200)/20,5),round(30*(1+(mach1-200)/20),4))
        print('  index / time / tick / speed / Mach')
        for i in [234,235.5,236,237,242.5,252,273]:
            t=i/30
            print(' ',i,round(t,6),242+4*i,round(200+20*(t-1),4),round((200+20*(t-1))/mach1,6))
def fp(x):return unpack('f',pack('f',x))[0]
for d in (8399.0,8399.5,8399.99,8400.0):
    u=fp(fp(fp(d)-2100)/6300)
    print('FP32 scalar model only, sea distance',d,'glint',fp(1-fp(fp(u*u)*fp(3-fp(2*u)))))
print('S09 key at incidence=-.125:',(.155/1.28)**2*.52)
print('S12 erosion upper increase:',.085+.051+.027+.021*.5)
print('S13 cone multiplier lower bound:',.48-.555*.93)
# Domain checks. Synthetic examples do not establish execution on a live frame.
def smooth(left,right,t):
    u=max(0.,min(1.,(t-left)/(right-left)))
    return u*u*(3.-2.*u)
print('S07 original lookup wrap',.998+.0018+.0017*.5)
print('S10 function input o=(0,0,20), r=(0,0,-1), best=5.02, span:',min(20+15,5.02)-max(0,20-15))
# All S13 wake terms present, wing=0, pulse=(0,1,0,*), plume=1, r=5.44, v=-.05.
# Confirm that *only* changing the old smoothstep threshold would escape guard checks.
v=constants('S13')
original=(B/'src/graphics/shaders/vapour.wgsl').read_text()
drift=original.replace('smoothstep(-.035,.29,vapor)','smoothstep(-.10,.29,vapor)')
assert drift!=original and all(drift.count(v['OLD_'+term])==1 for term in ('CONE','WAKE','GATE'))
print('S13 hypothetical drift only, -0.035 to -0.10: original anchors still match. At vapor=-.05, minimum wake density vs gated zero',.35*(1-smooth(.14,1.93,.64))*smooth(-.10,.29,-.05))
print('S13 finite bound countercheck: cone from cut <=',-.27,'<',-.26,'rim argument >=',9.02-.64,'>',8.36,'wake shell >=',2.6-.64,'>',1.93)
# Split the nominal 28/14 replay into actual reference sampling sets.
print('S13 route i=234..273, 30-wide windows',len(range(234,273-30+2)),'motion mode first-last indices',235.5-8,235.5+7)
