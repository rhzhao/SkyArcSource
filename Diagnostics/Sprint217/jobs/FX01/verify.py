"""Run with python3 -B $J/verify.py. Writes only a new check-* under this directory."""
from pathlib import Path
import hashlib, os, tempfile, shutil, sys, subprocess, importlib.util, difflib

J = Path(__file__).resolve().parent
S = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
K = S / 'bench/render030'
R = Path(tempfile.mkdtemp(dir=J,prefix='check-'))
F, L = R/'frozen', R/'lab'
F.mkdir()
L.mkdir()
A = Path('graphics/src/apple')
scene, geom, rev = [A/f'{name}.rs' for name in ('scene','geometry','review')]
files = [scene, geom, rev, A/'route.rs', A/'route/nora.rs',
    Path('graphics/native_shaders.rs'), Path('graphics/Cargo.toml'),
    Path('graphics/external_aircraft.rs'), Path('graphics/src/session.rs')]
log = []
def note(*a):
    line = ' '.join(map(str,a))
    log.append(line)
    print(line, flush=True)
    (R/'evidence.log').write_text('\n'.join(log)+'\n')
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def snapshot(root):
    return {p.relative_to(root):sha(p) for p in sorted(root.rglob('*')) if p.is_file()}

note(R)
for path in files:
    (F/path).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(S/path, F/path)
frozen = snapshot(F)
for p in [K/'stock_integrate.py',K/'replay.rs',K/'nora.rs',K/'SEA/patch.py',K/'STREAM/patch.py']:
    note(sha(p),p)
for path, digest in frozen.items():
    note(digest,path)
# Keep original script untouched. A temporary copy only substitutes fixture and code paths.
script = (K/'stock_integrate.py').read_text()
for before,after in [('Path(__file__).resolve().parent',repr(str(K))), ('"/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock"',repr(str(R)))]:
    assert script.count(before)==1
    script = script.replace(before, 'Path('+after+')' if 'parent' in before else after)
assert 'Sprint217/stock' not in script
scriptfile=R/'isolated.py'
scriptfile.write_text(script)
def run(reason=None, args=('STREAM','SEA')):
    proc = subprocess.run([sys.executable,'-B',scriptfile,*args],cwd=R,env=dict(os.environ,TMPDIR=str(R)),capture_output=True,text=True)
    if reason is None:
        if proc.returncode: raise RuntimeError(proc.stderr)
    else:
        assert proc.returncode and reason in proc.stderr,proc.stderr
        note('rejected',proc.stderr.strip().splitlines()[-1])

# Hard link into this small fixture, not to the working source.
(L/geom).parent.mkdir(parents=True)
os.link(F/geom,L/geom)
run()
assert snapshot(F)==frozen
result = snapshot(L)
assert len(result)==12 and len(list(L.glob('.stock-*')))==0
for p in [A/'route.rs', A/'route/nora.rs', Path('graphics/src/session.rs'), Path('graphics/external_aircraft.rs'), Path('graphics/native_shaders.rs')]:
    assert result[p] == frozen[p],p
for name in ('nora.rs','replay.rs'):
    assert result[Path('bench/render025')/name]==sha(K/name)
note('fresh run passed; 12 output paths, 5 identical stock files, 2 identical harnesses, frozen hardlink intact')
for p in files:
    if frozen[p]!=result[p]:
        (R/(p.name+'.diff')).write_text(''.join(difflib.unified_diff((F/p).read_text().splitlines(keepends=True),(L/p).read_text().splitlines(keepends=True),'stock/'+str(p),'lab/'+str(p))))
for p,digest in result.items():
    note('lab',digest,p)

def check(p,*markers):
    s=(L/p).read_text()
    for m in markers:
        assert s.count(m)==1,(p,m,s.count(m))
check(geom,'struct StreamProbe {', 'pub uploaded: (u32, u64),','uploaded: (0, 0),','self.uploaded = (0, 0);\n        let began = self.probe.is_some()', 'self.active.insert(id, g);\n                self.uploaded.0 += 1;\n                self.uploaded.1 += size;', 'fn report(&mut self, settle:')
check(scene,'fn exchange211(', 'crate::apple::review::ACTIVE211.with(', 'mod sea_proof {', 'self.nora_planar = self.planar_encoded;\n        if self.planar_encoded {\n            let rev = u.mirror();','self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some() && !self.sea_hidden;', 'self.relief.hidden(v.vp, eye, absolute, cutoff);','if self.nora_dark { self.sea_hidden = true; }','if self.sea_hidden && self.test_clear_mirror {','Scene {\n    pub(super) mist_test:', 'assert_eq!(self.fleet.len(), 2);', '!map && !quad && !arc49 && !s.arc49 && u.seat[2] >= -5.0', 'accel.bind_for(e, quad, arc49);', 'accel.sizes_for(self.block_count, quad, arc49);', 'finish_fleet(')
check(rev,'include!("../../../bench/render025/replay.rs");','include!("../../../bench/render025/nora.rs");','mod generate211;')
check(A/'route.rs','pub mod nora;', '#[path = "route/nora.rs"]')
check('graphics/Cargo.toml', '"wgsl-in","spv-out","msl-out"','version = "0.10.30"')
check('graphics/generate211.rs','pub(super) mod arc49;', 'fs::read_to_string("src/apple/lighting.wgsl")','fs::read_to_string("src/apple/condensation.wgsl")')
check('graphics/src/session.rs','Self::for_jet(demo, live, mode, false)')
check('graphics/external_aircraft.rs','let q = "g.seat.z< -5.";')
note('all guards and counters found once')
# Reapply over deliberately dirty lab.
for p in result:
    (L/p).write_text('dirty')
run()
assert snapshot(L)==result and snapshot(F)==frozen
note('all 12 files restored identically over dirty lab')
run('usage:',('SEA','STREAM'))
for p,before,after,why in [
    (A/'route.rs','pub mod nora;','pub mod nora;\npub mod nora;','expected the single stock'),
    (geom,'self.uploaded.1 += size;', '/* telemetry drift */','expected one match'),
    (scene,'if self.planar_encoded {','if false {','expected one match'),
    (scene,'pub(super) fn swap_experiment','pub(super) fn renamed_experiment','expected one match'),
    (geom,'let (request, rx) = sync_channel(5);','let (request, rx) = sync_channel(6);','STREAM: anchor'),
    (scene,'cover: super::mirror_crop::Cover::new(heights),','cover: bad(),','SEA: Cover::new(heights) anchor changed')]:
    old = (F/p).read_text()
    assert old.count(before)==1
    (F/p).write_text(old.replace(before,after))
    run(why)
    assert snapshot(L)==result
    (F/p).write_text(old)
assert snapshot(F)==frozen
# Reject link redirects; leave a separate copy of the original output.
(L/scene).rename(R/'scene-before-link.rs')
(L/scene).symlink_to(F/scene)
run('unexpected link:')
assert snapshot(F)==frozen
(L/scene).rename(R/'rejected-link.rs')
(R/'scene-before-link.rs').rename(L/scene)
assert snapshot(L)==result
note('PASS. All 8 negatives rejected, no lab changes on drift. No compile, GPU, devices or stock access.')
