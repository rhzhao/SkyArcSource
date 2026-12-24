from pathlib import Path
import os,sys,subprocess as sp
s=Path('/Volumes/SkyArcStorage');r=s/'Workspace/SkyArcBattle'; src=r/'battle'
dest=s/'Diagnostics/Battle/core/wave2'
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
jobs={'0':'crates/sky-battle/src/engine.rs graphics/src/session.rs graphics/src/session/sortie.rs','1':'graphics/src/main.rs graphics/src/battle_check.rs graphics/src/battle_demo.rs graphics/src/hud.rs graphics/src/hud/tactical.rs','2':'crates/sky-battle/src/weapons.rs crates/sky-battle/src/strike.rs','3':'crates/sky-battle/src/ai.rs','4':'crates/sky-sim/src/ordnance.rs','5':'crates/sky-sim/src/broken.rs','6':'crates/sky-world/src/battle/registry.rs crates/sky-world/src/battle/damage.rs graphics/src/world/kovik.rs','7':'crates/sky-world/src/battle/save.rs','8':'crates/sky-world/src/battle/wildfire.rs','9':'crates/sky-world/src/battle/fuel.rs crates/sky-world/src/battle/grove-clearance.bin graphics/src/world/grove.rs graphics/shaders/scorch.wgsl','10':'graphics/src/gpu.rs graphics/src/gpu/illumination.rs graphics/shaders','11':'graphics/src/gpu/fire_shadow.rs graphics/shaders/fire_shadow.wgsl','12':'graphics/src/gpu/demolition.rs graphics/src/world/reflection.rs','13':'graphics/src/gpu/wild_fx.rs graphics/src/gpu/flight_fx.rs graphics/src/gpu/effects.rs'}
for tag in sys.argv[1:]:
 for f in jobs[tag].split():
  path=(r/('2-'+tag) if tag!='0' else src)/f
  if path.exists():
   clone(path,dest/f)
   if path.is_file(): (dest/f).touch()
