from pathlib import Path
def update(path,*pairs):
    p=Path(path); s=p.read_text()
    for a,b,*n in pairs:
        assert s.count(a)==(n or [1])[0],(path,a,s.count(a))
        s=s.replace(a,b)
    p.write_text(s)
update('crates/sky-view/src/lib.rs',('#[cfg(not(feature = "arc49"))]\n',''),('''#[cfg(feature = "arc49")]
pub const SEAT: Vec3 = Vec3::new(0., 1.0, -6.0);''','''/// Physical eye point shared with the selected cockpit and its shader.
pub const fn seat_for(arc49: bool) -> Vec3 {
    if arc49 { Vec3::new(0., 1.0, -6.0) } else { SEAT }
}'''),('''        // Small drift''','''        self.compose_for(body, seat_from_head, false)
    }
    pub fn compose_for(self, body: Quat, seat_from_head: Mat4, arc49: bool) -> Option<(Vec3, Mat4)> {
        // Small drift'''),('Mat4::from_translation(SEAT)','Mat4::from_translation(seat_for(arc49))'))
with open('crates/sky-view/src/lib.rs','a') as f:f.write('''
#[test]
fn selected_cockpit_tracks_head_without_moving_the_other_seat() {
    let eye = Eye::desktop(1.5);
    let head = Mat4::from_translation(Vec3::new(0.1, -0.1, 0.02));
    let body = Quat::from_rotation_y(0.4);
    for alt in [false, true, false] {
        let (p, _) = eye.compose_for(body, head, alt).unwrap();
        assert!(p.abs_diff_eq(body * seat_for(alt) + body * head.w_axis.truncate(), 1e-5));
        assert_eq!(seat_for(alt).z < -5., alt);
    }
}
''')
g='graphics/src/'
a=g+'apple/'
update(g+'session.rs',('''        Self::create(demo, live, mode, None)
    }
    fn create(demo: usize, live: bool, mode: Profile, quad: Option<quad::Quad>) -> Self {''','''        Self::for_jet(demo, live, mode, false)
    }
    pub fn for_jet(demo: usize, live: bool, mode: Profile, arc49: bool) -> Self {
        assert!(!arc49 || cfg!(feature = "arc49"));
        Self::create(demo, live, mode, None, arc49)
    }
    pub fn is_arc49(&self) -> bool {
        self.flight.arc49()
    }
    fn create(demo: usize, live: bool, mode: Profile, quad: Option<quad::Quad>, arc49: bool) -> Self {'''),('        flight.set_profile(mode);','        flight.set_arc49(arc49);\n        flight.set_profile(mode);'),('Self::with_profile(self.demo, false, self.profile())','Self::for_jet(self.demo, false, self.profile(), self.is_arc49())',2),('            quad: self.is_quad(),','            quad: self.is_quad(),\n            arc49: self.is_arc49(),'),('pub struct Sample {','pub struct Sample {\n    pub arc49: bool,'),('Self{p,time,quad:false,','Self{p,time,quad:false,arc49:false,'))
with open(g+'session.rs','a') as f:f.write('''
#[cfg(all(test, feature = "arc49"))]
#[test]
fn airframe_is_local_to_one_flight_and_survives_rewind() {
    let mut alt = Session::for_jet(0, false, Profile::Legacy, true);
    let mut stock = Session::new(0, false);
    for tick in [12, 3, 25] {
        alt.seek(tick);
        stock.seek(tick);
        assert!(alt.is_arc49() && alt.sample().arc49);
        assert!(!stock.is_arc49() && !stock.sample().arc49);
        assert_eq!(stock.cur().state, alt.cur().state);
    }
    alt.reload(Session::quadcopter(0));
    assert!(alt.is_quad() && !alt.sample().arc49);
    alt.reload(Session::new(10, true));
    assert!(!alt.is_quad() && !alt.is_arc49());
}
''')
update(g+'session/quad.rs',('Some(Quad::new(demo)))','Some(Quad::new(demo)), false)'))
update(g+'vapour.rs',('cfg!(feature="arc49")','s.arc49',5))
update(a+'frame.rs',('seat: sky_view::SEAT','seat: sky_view::seat_for(s.arc49)'))
update(a+'camera.rs',('.compose(s.q, head(orbit))','.compose_for(s.q, head(orbit), s.arc49)'))
