"""Build paired tests in a fresh external tree. Do not alter production feature flags."""
import os,sys,shutil,subprocess
from pathlib import Path
e=Path(os.environ["E"])
o=Path(os.environ["O"])
v=int(sys.argv[1])
assert v in (186,187) and Path('/Volumes/SkyArcStorage/Diagnostics') in e.resolve().parents
lab=e/f'src{v}'
assert not lab.exists()
subprocess.run(['cp','-cR',str(e/'frozen'),str(lab)], check=True)
apple=lab/'graphics/src/apple'
def sub(path,a,b):
    s=path.read_text()
    assert s.count(a)==1,(path,a,s.count(a))
    path.write_text(s.replace(a,b))
for rel in ['graphics/Cargo.toml','Cargo.lock']:
    sub(lab/rel,'version = "0.10.16"',f'version = "0.10.{v-169}"')
sub(lab/'platform/Apple/build-native.sh','CFBundleVersion="185"',f'CFBundleVersion="{v}"')
for name in ['render.rs','trial.rs']:
    shutil.copy2(o/'src181/graphics/src/apple'/name,apple/name)
s=apple/'scene.rs'
p=apple/'pipeline.rs'
n=lab/'graphics/native_shaders.rs'
g=apple/'geometry.rs'
t=apple/'trial.rs'
sub(s,'pub(super) mist_test: MistTest,','pub(super) urban_arm: u8,\n    pub(super) mist_test: MistTest,')
sub(s,'mist_test: MistTest::Normal,',"urban_arm:b'A', mist_test: MistTest::Normal,")
# Fixed-length segments centred around the original photo. Keep the real trajectory, pre-roll
# a full second of movement in every slot. Do not force-settle while measuring.
sub(t,'pub fixed: bool,','pub fixed: bool,\n    pub moving: bool,')
sub(t,'photos, sweep,','photos, sweep, moving:arg("--traverse").is_some(),')
sub(t,'l.photo + (index as f32) / 45.','if self.moving { l.photo - self.seconds*0.5 + elapsed } else {l.photo + (index as f32) / 45.}')
sub(t,'if self.id != id || (self.fixed','if (self.moving && elapsed == 0.) || self.id != id || (self.fixed')
sub(apple/'render.rs','|| t.fixed),','|| (t.fixed && !t.moving)),')
sub(p,'    fn compile(d: &DeviceRef, rt: bool, src: &str)', '    pub(super) fn compile(d: &DeviceRef, rt: bool, src: &str)')
exec(Path(__file__).with_name(f'round{v}.py').read_text())
