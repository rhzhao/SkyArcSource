from pathlib import Path
import runpy,hashlib
M=Path(__file__).resolve().parents[1];J=M/'jobs'
def config(t,period,binary):
 tag=t.removeprefix('e_')
 if tag.startswith('a_'):
  return runpy.run_path(str(J/'A/r2/arms.py'))['config'](tag[2:],period,binary)
 if tag.startswith('W'):
  if tag in ('Wc','Wcn'):
   assert binary=='native04' and (M/'work/host4/graphics/src/apple/mac_b_route.rs').read_bytes()==(J/'B/r2/route.rs').read_bytes()
  return runpy.run_path(str(J/'B/r2/tags.py'))['config'](tag,period,binary)
 if tag in ('a1n',):
  import run3
  return run3.config('A1',period,binary)
 import cd_ops
 return cd_ops.config(tag,period,binary)
