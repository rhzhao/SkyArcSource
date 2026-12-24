from pathlib import Path
import hashlib,subprocess,sys
P=Path(__file__).resolve().parent;D=P.parents[1];Q=P.parent/'witness'
if not __debug__ or not sys.dont_write_bytecode:raise RuntimeError()
def once(t,a,b):
 assert t.count(a)==1,(a,t.count(a))
 return t.replace(a,b,1)
s=(Q/'shader.py').read_text()
s=once(s,'ordered_depth, exposure;','ordered_depth, exposure, terrain_d;')
s=once(s,'metal::uint2 d [[color(4)]];','metal::uint2 d [[color(4)]];\n    uint e [[color(5)]];')
s=once(s,'metal::uint2(0)};','metal::uint2(0),0u};')
s=once(s,"1u+uint(_e72.y));","1u+uint(_e72.y)); w231.terrain_d=as_type<uint>(_e72.x);")
s=once(s,'w231.ordered_depth,w231.exposure)};','w231.ordered_depth,w231.exposure),w231.terrain_d};')
s=once(s,'stamp<63.0f)?uint(stamp):63u','stamp<127.0f)?uint(stamp):127u')
s=once(s,'w_base.x << 20u','w_base.x << 19u');s=once(s,'mat<<25u','mat<<24u')
(P/'shader.py').write_text(s)
subprocess.run([sys.executable,'-B',str(P/'shader.py')],check=True)
h=hashlib.sha256((P/'witness.metal').read_bytes()).hexdigest()
for f in ['main.rs','prepare.py','run.sh','series.sh']:
 t=(Q/f).read_text().replace('labwitness','labw2').replace('tools/witness/','tools/watch2/')
 t=t.replace('MTLPixelFormat::RG32Uint].','MTLPixelFormat::RG32Uint,MTLPixelFormat::R32Uint].')
 if f=='main.rs':t=once(t,'aux:[Texture;4]','aux:[Texture;5]')
 if f=='series.sh':t=t.replace('watch0?-','obs0?-').replace('watch1-F|watch2-W|watch3-C|watch4-W','obs1-F|obs2-W|obs3-C|obs4-W').replace('maclab/witness-lock.sha256','maclab/watch2-lock.sha256')
 if f=='prepare.py':
  t=once(t,'a9516a32ccb2c829be6f9498d74d8d2b861c4d506091702b9b53a67b375c081d',h)
  t=once(t,'ix.end/3 < (1<<20)','ix.start%3==0 && ix.end%3==0 && ix.start<ix.end && ix.end/3 <= (1<<19)')
  t=once(t,'["a","b","c","d"]','["a","b","c","d","e"]')
  t=once(t,'MTLPixelFormat::RGBA32Uint=>16,','MTLPixelFormat::RGBA32Uint=>16,\n            MTLPixelFormat::R32Uint=>4,')
 (P/f).write_text(t)
subprocess.run([sys.executable,'-B',str(P/'prepare.py')],check=True)

