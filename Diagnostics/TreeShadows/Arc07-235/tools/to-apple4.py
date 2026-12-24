from patchlib import change,Path
import os,subprocess,shutil
D=Path(__file__).resolve().parents[1]
assert (D/'dev4-checked').exists() and (D/'shots/Dev235-dusk-verify4/complete.txt').exists()
os.chdir(D/'work/graphics/src/apple')
for src in ['host.rs','mod.rs']:
 assert Path(src).read_bytes()==(D/'check3/graphics/src/apple'/src).read_bytes()
 shutil.copyfile(D/'jobs/ui/r4'/src,src)
change('scene.rs','                self.city[0].draw_vessel(e, ship.indices.clone(), slot as u64);','''                let [x, y, w] = world::vessels::tile(slot, self.vessels.len());
                e.set_scissor_rect(MTLScissorRect {
                    x: x.into(), y: y.into(), width: w.into(), height: w.into(),
                });
                self.city[0].draw_vessel(e, ship.indices.clone(), slot as u64);''')
os.chdir(D)
assert not (D/'check4').exists()
subprocess.run(['cp','-cR','work','check4'],check=True)
subprocess.run(['python3','tools/guarded-source.py','freeze','check4','dev4-checked'],check=True)
