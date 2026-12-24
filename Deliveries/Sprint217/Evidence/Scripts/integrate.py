"""Install the isolated test harness in D/lab *only*, using D/frozen."""
from pathlib import Path
import os, shutil, importlib.util, sys
here = Path(__file__).resolve().parent
D = Path(os.environ['D']).resolve()
assert D == Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
lab = D/'lab'
src, dst = D/'frozen/graphics', lab/'graphics'
assert not lab.is_symlink() and dst.resolve() == dst and dst != src
def once(text, before, after):
    assert text.count(before)==1, before
    return text.replace(before, after)
def modify(path, fn):
    (dst/path).write_text(fn((src/path).read_text()))
def scene(s):
    anchor = '    pub(super) fn swap_experiment'
    s = once(s,anchor,'''    pub(super) fn exchange211(&mut self, variant: &str, p: &mut Programs) {
        let active = match variant {
            "daylight" => self.daylight.as_mut().unwrap(),
            "clear_dusk" => self.clear_dusk.as_mut().unwrap(),
            "nocturnal" => self.nocturnal.as_mut().unwrap(),
            "hardware" => &mut self.rt.as_mut().unwrap().0,
            _ => unreachable!(),
        };
        std::mem::swap(active, p);
    }
    #[cfg(all(test, target_os = "macos"))]
'''+anchor)
    end = 'let pipes = self.nocturnal.as_ref().filter(|_| eligible_night).unwrap_or(pipes);'
    return once(s,end,end+'''
        #[cfg(all(test, target_os = "macos"))]
        crate::apple::review::ACTIVE211.with(|x| {
            let expected = x.get();
            if !expected.is_empty() {
                let actual = if std::ptr::eq(&self.rt.as_ref().unwrap().0, pipes) { "hardware" }
                else if self.daylight.as_ref().is_some_and(|p| std::ptr::eq(p,pipes)) { "daylight" }
                else if self.clear_dusk.as_ref().is_some_and(|p| std::ptr::eq(p,pipes)) { "clear_dusk" }
                else if self.nocturnal.as_ref().is_some_and(|p| std::ptr::eq(p,pipes)) { "nocturnal" }
                else { "unknown" };
                assert_eq!(expected,actual);
            }
        });''')
modify('src/apple/scene.rs',scene)
modify('src/apple/geometry.rs',lambda s:s)
modify('Cargo.toml',lambda s:once(s,'"wgsl-in","spv-out"','"wgsl-in","spv-out","msl-out"'))
def gen(s):
    s = once(s,"mod arc49;", "pub(super) mod arc49;")
    for name in ['lighting','condensation']:
        path = f'src/apple/{name}.wgsl'
        s = once(s,f'include_str!("{path}")',f'&fs::read_to_string("{path}").unwrap()')
    return s
modify('native_shaders.rs',lambda s:s)
(dst/'generate211.rs').write_text(gen((src/'native_shaders.rs').read_text()))
modify('src/apple/review.rs', lambda s: s+'\n#[path="../../generate211.rs"] mod generate211;\ninclude!("../../../bench/render025/replay.rs");\n')
shutil.copyfile(here/'replay.rs',lab/'bench/render025/replay.rs')
for name in sys.argv[1:]:
    assert name in ('STREAM','SEA')
    spec = importlib.util.spec_from_file_location(name,here/name/'patch.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.apply(lab)

if 'SEA' not in sys.argv[1:]:
    path=lab/'bench/render025/replay.rs'
    path.write_text(''.join(line for line in path.read_text().splitlines(True) if '// SEA211' not in line))
else:
    # Destroy the previous mirror contents on all elided image-check frames. Without
    # this check, an incorrect proof might reuse the previous control image.
    path=dst/'src/apple/scene.rs'
    anchor='        if u.atmosphere[3] > 0. && sea.peek().is_some() && !self.sea_hidden {'
    text=once(path.read_text(),"pub(super) sea_hidden: bool,","pub(super) sea_hidden: bool,\n    pub(super) test_clear_mirror: bool,")
    text=once(text,"sea_hidden: false,","sea_hidden: false,\n            test_clear_mirror: false,")
    path.write_text(once(text,anchor,'''        if self.sea_hidden && self.test_clear_mirror {
            eprintln!("211 clear elided mirror");
            begin_pass(cmd, "Clear elided mirror", Some(&t.mirror), None, false).end_encoding();
        }
'''+anchor))

if 'SEA' in sys.argv[1:]:
    # Identical opt-in track for baseline and candidates. No change to LEGS.
    track=here.parents[1]/'graphics/src/apple/route/nora.rs'
    target=dst/'src/apple/route/nora.rs'
    target.parent.mkdir(exist_ok=True)
    shutil.copyfile(track,target)
    modify('src/apple/route.rs',lambda s: once(s,'pub struct Leg {','#[path="route/nora.rs"] pub mod nora;\n\npub struct Leg {'))
    dest=lab/'bench/render025/nora.rs'
    shutil.copyfile(here/'nora.rs',dest)
    with (dst/'src/apple/review.rs').open('a') as f:f.write('include!("../../../bench/render025/nora.rs");\n')
    text=once(path.read_text(),'pub(super) test_clear_mirror: bool,','pub(super) test_clear_mirror: bool,\n    pub(super) nora_dark: bool,\n    pub(super) nora_planar: bool,')
    text=once(text,'test_clear_mirror: false,','test_clear_mirror: false, nora_dark: false, nora_planar: false,')
    text=once(text,'if self.sea_hidden && self.test_clear_mirror {','if self.nora_dark { self.sea_hidden = true; }\n        if self.sea_hidden && self.test_clear_mirror {')
    path.write_text(once(text,anchor,'''        self.nora_planar = u.atmosphere[3] > 0. && sea.peek().is_some() && !self.sea_hidden;
        if self.nora_planar {'''))
