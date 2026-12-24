from pathlib import Path
import os,sys,subprocess as sp
s=Path('/Volumes/SkyArcStorage');r=s/'Workspace/SkyArcBattle'; src=r/'battle'
dest=s/'Diagnostics/Battle/core/assembly'
dest.mkdir(parents=True,exist_ok=True)
def clone(f,g):
 if f.is_dir():
  if not g.exists(): sp.run(['cp','-cR',f,g],check=True)
  else:
   for p in f.iterdir():
    if p.name!='.git':clone(p,g/p.name)
 elif not g.exists() or (f.stat().st_mtime_ns!=g.stat().st_mtime_ns and f.read_bytes()!=g.read_bytes()):
  sp.run(['cp','-cp',f,g],check=True)
if not (dest/'Cargo.toml').exists():clone(src,dest)
jobs={'1-9':'crates/sky-world/src/battle/parts.rs','1-1':'graphics/src/main.rs graphics/src/battle_check.rs graphics/src/hud.rs graphics/src/hud','1-11':'graphics/src/gpu.rs graphics/src/gpu/effects.rs graphics/src/gpu/fleet.rs graphics/src/gpu/battle_test.rs graphics/shaders','1-12':'graphics/src/gpu/flight_fx.rs'}
for tag in sys.argv[1:]:
 for f in jobs[tag].split():clone(r/tag/f,dest/f)
