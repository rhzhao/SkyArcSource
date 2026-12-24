"""Isolated Mac-only observer. Reads the old F from the immutable diagnostic parent."""
import hashlib,sys,subprocess
from pathlib import Path
P=Path(__file__).resolve().parent;Q=P.parent/'watch2';D=P.parents[1]
if not __debug__ or not sys.dont_write_bytecode:raise RuntimeError()
def frozen(name,expected):
 p=Q/name
 assert p==p.resolve() and hashlib.sha256(p.read_bytes()).hexdigest()==expected
 return p.read_text()
s=frozen('shader.py','be2b490bd0a02df45c1bff3d21c5e500c021b66b33163acf88624579d12d3618')
s=s[:s.index('chain=[')]
s=s[:s.index('// Test-only.')]+'''// Test-only. Five auxiliary unblended integer attachments plus original main colour.
// High bit now denotes derivative normal, NOT the prior probe's glass flag.
struct Log231W {
    uint key;
    metal::uint3 local_p, ddx, ddy, result;
    uint footprint, paint_w;
};
'''+s[s.index('struct Out231W'):]
s+=r"""
normal=fn(src,'metal::float3 district_normal(')
normal=one(normal,'district_normal(\n','n6_normal(\n    thread Log231W& n6,\n')
normal=one(normal,'    metal::float3 f_6 = metal::cross(_e3, _e4);','''    n6.local_p=as_type<metal::uint3>(p_36);
    n6.ddx=as_type<metal::uint3>(_e4);
    n6.ddy=as_type<metal::uint3>(_e3);
    metal::float3 f_6 = metal::cross(_e3, _e4);''')
normal=one(normal,'        metal::float3 normal_2 =','        n6.key |= 0x80000000u;\n        metal::float3 normal_2 =')
extra+=normal
land=fn(src,'inline metal::float4 f1_landscape(')
land=one(land,'f1_landscape(\n','n6_landscape(\n    thread Log231W& n6,\n')
land=one(land,'= district_normal(s_22.n,','= n6_normal(n6, s_22.n,')
land=one(land,'    n_27 = _e22;','    n6.result=as_type<metal::uint3>(_e22);\n    n_27 = _e22;')
tag='    float footprint_1 = metal::max(0.01, metal::length(_e54));'
land=one(land,tag,tag+'\n    n6.footprint=as_type<uint>(footprint_1);\n    n6.paint_w=as_type<uint>(s_22.paint.w);')
extra+=land
entry=fn(src,'fragment facade_fsOutput facade_fs(')
for variant in ('C','N'):
 t=one(entry,'fragment facade_fsOutput facade_fs(','fragment Out231W w_facade_'+variant+'(')
 t=one(t,', metal::float4 clip_26 [[position]]',r''', metal::float4 clip_26 [[position]]
, uint w_prim [[primitive_id]]
, constant metal::uint2& w_base [[buffer(13)]]''')
 t=one(t,'    Surface _e4 = f_2;',r'''    Surface _e4 = f_2;
    Log231W n6={};
    const float stamp=metal::rint(_e4.paint.w);
    const uint mat=(stamp>=0.0f && stamp<127.0f)?uint(stamp):127u;
    n6.key=(w_base.x << 19u) | (w_base.y+w_prim) | (mat<<24u);''')
 if variant=='N':t=one(t,'= f1_landscape(_e4,','= n6_landscape(n6, _e4,')
 t=one(t,'    return facade_fsOutput { _e5 };',r'''    return Out231W{_e5,metal::uint4(n6.key,n6.local_p),metal::uint4(n6.ddx,n6.ddy.x),
            metal::uint4(n6.ddy.yz,n6.result.xy),metal::uint2(n6.result.z,n6.footprint),n6.paint_w};''')
 extra+=t
final=src+'\n'+extra
assert final.count('primitive_id]]')==2 and 'w_reflectedHit' not in extra
(P/'witness.metal').write_text(final)
print('source',hashlib.sha256(final.encode()).hexdigest())
"""
(P/'shader.py').write_text(s)
subprocess.run([sys.executable,'-B',str(P/'shader.py')],check=True)
h=hashlib.sha256((P/'witness.metal').read_bytes()).hexdigest()
for f,pre in [('main.rs','8123315792bea3ad5ebfbb78280852235b4d2c52aa5445095a186a0a3e8e2247'),('prepare.py','af8c47330d974621656a4b2180564b68ef6c132343be422b34025268d9700e71'),('run.sh','1be0a723b62fe73a8329aa03b6c02cc2a2746b7c99dfc1be2a406c78ad88a728'),('series.sh','1f5d8dddb3dbe9e0b3a6e0b301b6197627e9d0f5579a9561f4f7574369395e91')]:
 t=frozen(f,pre).replace('labw2','labw3').replace('tools/watch2/','tools/norm6/').replace('watch2-lock','normal6-lock')
 if f=='prepare.py':t=t.replace('416d9094273ccb24aaeee73feb69a2784395daf49591ce83b0a522adc4239cd7',h).replace('"C"|"W"','"C"|"N"')
 if f=='series.sh':
  t=t.replace('obs0?-W|obs0?-C|obs0?-F','n601-F|n602-N|n603-C').replace('obs1-F|obs2-W|obs3-C|obs4-W','n61-F|n62-N|n63-C|n64-N')
 (P/f).write_text(t)
subprocess.run([sys.executable,'-B',str(P/'prepare.py')],check=True)

