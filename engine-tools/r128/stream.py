from pathlib import Path
p=Path('graphics/src/gpu/stream.rs')
s=p.read_text().replace('Only the render thread touches the device.', 'GPU resources stay with the renderer, including during background startup.')
a=s.index('pub struct Stream')
s=s[:a]+'''const CRITICAL: usize = 16;
#[derive(Clone, Copy, PartialEq)]
pub(super) enum Mode {
    Full, // offline capture
    Start, // skyarc-prepare
    Fly,
}

#[derive(Clone, Copy)]
pub(super) struct View {
    pub focus: Vec3,
    pub velocity: Vec3,
    pub forward: Vec3,
}

impl View {
    // Preserve the full surrounding 3x3 even when looking behind the aircraft.
    // Within the existing search radius only change order, not coverage.
    fn score(self, center: Vec3, dist: f32, ahead: f32) -> f32 {
        let offset = center - self.focus;
        let direction = offset.normalize_or_zero();
        let near = (center.x / 1024. - (self.focus.x / 1024.).floor() - 0.5).abs() <= 1.
            && (center.z / 1024. - (self.focus.z / 1024.).floor() - 0.5).abs() <= 1.;
        let runway = [sky_world::FIELD[0], sky_world::FJORD_FIELD[0]].iter()
            .any(|&[x,z,half,length]| (center.x-x).abs() <= half + 512.
                && (center.z-z).abs() <= length + 512.);
        let sight = direction.dot(self.forward).max(0.);
        let travel = direction.dot(self.velocity.clamp_length_max(430.) / 430.).max(0.);
        dist.min(ahead + 0.17 * dist)
            - if near { 10000. } else { 0. }
            - (1. - dist / DETAIL).max(0.) *
               (950. * sight * sight + 700. * travel + if runway { 850. } else { 0. })
    }
}

fn missing(wanted: &[(usize, f32)], ready: impl Fn(usize) -> bool) -> usize {
    wanted.iter().take(CRITICAL).filter(|(id,_)| !ready(*id)).count()
}

'''+s[a:]
s=s.replace('pub fn advance(&mut self, d: &w::Device, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {','''pub(super) fn advance(&mut self, d: &w::Device, tiles: &[Tile], view: View, mode: Mode) -> usize {
        let View {focus:p, velocity:v, ..} = view;''').replace('wanted.push((t.id, dist.min(ahead + 0.17 * dist)));','wanted.push((t.id, view.score(t.center, dist, ahead)));').replace('a.1.total_cmp(&b.1));','a.1.total_cmp(&b.1).then(a.0.cmp(&b.0)));').replace('        let mut keep =','''        if mode == Mode::Start {
            wanted.truncate(CRITICAL);
        }
        let mut keep =''').replace('if settle {','if mode != Mode::Fly {').replace('        self.candidates = wanted;', '''        let remaining = missing(&wanted, |id| self.active.contains_key(&id) || self.costs[id] == Some(0));
        self.candidates = wanted;''').replace('            .count();\n    }','            .count();\n        remaining\n    }')
s+='''
#[test]
fn wrong_residents_cannot_complete_a_jump() {
    let ids: Vec<_> = (8..40).map(|id|(id,0.)).collect();
    assert_eq!(missing(&ids, |id| id < 16),8);
    assert_eq!(missing(&ids, |id| (8..24).contains(&id)),0);
}

#[test]
fn priority_tracks_turns_motion_and_airport_approach() {
    let mut view = View {focus:Vec3::new(1536.,100.,9728.),velocity: Vec3::ZERO,forward:Vec3::X};
    let rank = |v:View,x:f32,z:f32| {
        let c=v.focus+Vec3::new(x,0.,z);
        v.score(c,c.distance(v.focus),c.distance(v.focus+v.velocity*1.15))
    };
    assert!(rank(view,2048.,0.) < rank(view,-2048.,0.));
    view.forward=-Vec3::X;
    assert!(rank(view,2048.,0.) > rank(view,-2048.,0.));
    assert!(rank(view,0.,-2048.) < rank(view,0.,2048.));
    view.forward=Vec3::Y;
    view.velocity=Vec3::X*430.;
    assert!(rank(view,2048.,0.) < rank(view,-2048.,0.));
    assert!(rank(view,-1024.,1024.) < rank(view,2048.,0.));
}
'''
p.write_text(s)
p=Path('graphics/src/gpu.rs')
s=p.read_text().replace('session::{point, velocity, Session}', 'session::{point, velocity, Sample, Session}')
a=s.index('        let (eye, vp) = if cabin')
b=s.index('        // Freeze tile',a)
matrix=s[a:b].replace('let (eye, vp) = if cabin','if settings.camera == 7').rstrip()[:-1]
s=s[:a]+'''        let (eye, vp) = Self::camera_frame(&s, settings, aspect);
'''+s[b:]
s=s.replace('.advance(&gpu.device, &self.land.tiles, focus, drift, false);','''.advance(&gpu.device, &self.land.tiles, stream::View {
                    focus, velocity: drift, forward: vp.row(3).truncate().normalize_or_zero(),
                }, stream::Mode::Fly);''')
a=s.index('    #[cfg(any(target_os = "ios"',s.index('    pub fn resize(')) if False else s.rindex('    #[cfg(any(target_os',0,s.index('fn needs_terrain'))
b=s.index('    pub fn prime(',a)
s=s[:a]+'''    fn camera_frame(s: &Sample, settings: Settings, aspect: f32) -> (Vec3, Mat4) {
'''+matrix+'''
    }

    // First call on the preparation thread. Subsequent jumps reuse the normal
    // terrain worker and poll for the *destination* IDs with the clock stopped.
    pub fn interactive_tiles(&self, gpu: &Gpu, s: Sample, settings: Settings, startup: bool) -> usize {
        let aspect = self.dim[0] as f32 / self.dim[1] as f32;
        let (eye, vp) = Self::camera_frame(&s, settings, aspect);
        let (focus, velocity) = s.streaming_focus(settings.camera, eye);
        let view = stream::View { focus, velocity, forward: vp.row(3).truncate().normalize_or_zero() };
        let mode = if startup { stream::Mode::Start } else { stream::Mode::Fly };
        self.terrain.borrow_mut().advance(&gpu.device, &self.land.tiles, view, mode)
    }
'''+s[b:]
s=s.replace('.advance(&gpu.device, &self.land.tiles, focus, velocity, true);','''.advance(&gpu.device, &self.land.tiles, stream::View {
                focus, velocity, forward: Vec3::ZERO,
            }, stream::Mode::Full);''')
s=''.join(x for x in s.splitlines(True) if 'primed:' not in x and 'self.primed.set(' not in x)
p.write_text(s)
p=Path('graphics/src/main.rs')
s=p.read_text().replace('renderer.prime(&d.gpu, &self.s);','renderer.interactive_tiles(&d.gpu, self.s.sample(), self.opt, true);').replace('renderer.prime(&gpu, &self.s);','renderer.interactive_tiles(&gpu, self.s.sample(), self.opt, true);')
p.write_text(s)
