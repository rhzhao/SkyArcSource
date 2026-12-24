"""Apply the 201 diagnostics to an isolated clone of 200, never to production."""
from pathlib import Path
import sys
root=Path(sys.argv[1]).resolve()
assert root.name=='lab201' and 'Diagnostics' in root.parts
def edit(name,*repl):
    p=root/name
    s=p.read_text()
    for a,b in repl:
        assert s.count(a)==1,(a,s.count(a))
        s=s.replace(a,b)
    p.write_text(s)
a='graphics/src/apple/'
for name in ['Cargo.lock','graphics/Cargo.toml']:
    edit(name,('0.10.23','0.10.24'))
edit('platform/Apple/build-native.sh',('CFBundleVersion="200"','CFBundleVersion="201"'))
edit(a+'pipeline.rs',('#[cfg(all(test, target_os = "macos"))]\n    pub(super) fn experiment','pub(super) fn experiment'))
edit(a+'geometry.rs',('    tail: u32,','    pub(super) tail: u32,'))
edit(a+'scene.rs',('struct Cars {','''pub(super) fn lab_arm() -> u8 {
    static ARM: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *ARM.get_or_init(|| {
        let mut args = std::env::args().skip_while(|x| x != "--flight-arm");
        args.nth(1).map_or(0,|x| x.parse::<u8>().unwrap())
    })
}
pub(super) static OBS: std::sync::atomic::AtomicU8 = std::sync::atomic::AtomicU8::new(0);
struct Cars {'''),
('    daylight: Option<Programs>,','    test_d: Option<Programs>,\n    daylight: Option<Programs>,'),
('            daylight,','''            test_d: daylight.as_ref().map(|_|Programs::experiment(d,include_str!("candidate.metal")).unwrap()),
            daylight,'''),
('        let pipes = self.daylight.as_ref().filter(|_| specialized).unwrap_or(pipes);','''        let arm = lab_arm();
        let eligible = specialized && time==TimeOfDay::Dusk;
        let pipes = if eligible && (arm&2)!=0 { self.test_d.as_ref().unwrap() }
            else { self.daylight.as_ref().filter(|_| specialized).unwrap_or(pipes) };
        if eligible && (arm&1)!=0 {
            u.leaf_center = frame::dusk_center(time.sun(),absolute);
        }
        OBS.store(u8::from(eligible),std::sync::atomic::Ordering::Relaxed);'''),
('&& self.stream.active.contains_key(&tile.id)','&& self.stream.active.get(&tile.id).is_some_and(|g| arm&1==0 || g.tail!=0)'),
('                let e = pass("Foliage sunlight"', '                OBS.fetch_or(2,std::sync::atomic::Ordering::Relaxed);\n                let e = pass("Foliage sunlight"'))
edit(a+'frame.rs',('impl Uniforms {','''pub(super) fn dusk_center(sun: Vec3, eye: Vec3) -> [f32; 4] {
    let right = sun.cross(Vec3::Y).normalize();
    let up = right.cross(sun);
    let snap = |a: Vec3| (a.dot(eye) / 120.).round_ties_even() * 120.;
    [snap(right), snap(up), snap(sun), 0.]
}

impl Uniforms {'''))
edit(a+'trial.rs',('        self.frames.push(Row { prefix, stamp });','''        let flags=super::scene::OBS.load(std::sync::atomic::Ordering::Relaxed);
        let prefix=format!("{prefix},{},{},{}",super::scene::lab_arm(),flags&1,(flags>>1)&1);
        self.frames.push(Row { prefix, stamp });'''),('out_w,out_h,present_s','out_w,out_h,arm,specialized,leaf_redraw,present_s'))
edit('platform/Apple/duo-flight.py',('import argparse','import argparse, os\nARM=int(os.environ["LAB_ARM"])\nassert ARM in range(4)'),
    ("    if opts.photo_weather:\n        args", "    args+=['--flight-arm',str(ARM)]\n    if opts.photo_weather:\n        args"),
    ("        if int(r.get('weather'", "        if int(r['arm'])!=ARM or r['specialized']!='1': raise ValueError('Wrong D arm')\n        if int(r.get('weather'"),
    ('    if build < (198','    assert build==201 and opts.period==1\n    if build < (198'),
    ('json.dumps(dict(build=build','json.dumps(dict(arm=ARM,build=build'))
src=(root.parent/'variants/C.metal').read_text()
assert src==(root.parent/'variants/D.metal').read_text().replace('g.optics.x','1.0').replace('g.canopy_origin.z','0.0')
(root/a/'candidate.metal').write_text(src)
