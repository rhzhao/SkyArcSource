exec(open(__file__.replace('crewui.py','crew.py')).read().split("update('crates")[0])
a='graphics/src/apple/'
m=a+'mod.rs'
z=Path(m).read_text()
update(m,('    Aircraft,\n    Cold,','    Aircraft(u8),\n    Cold,') if '    Aircraft,\n    Cold,' in z else ('\n    Aircraft,','\n    Aircraft(u8),'),('    drone: bool,\n','    drone: bool,\n    arc49: bool,\n'),('''        let mut c = Self {
            gpu:''','''        let trial = trial::Trial::new(&args);
        let drone = trial.is_none() && args.iter().any(|s| s == "--drone");
        let arc49 = cfg!(feature = "arc49") && !drone && trial.as_ref().map_or_else(
            || args.iter().any(|s| s == "--arc49"), |t| t.inspecting_arc49());
        let mut c = Self {
            gpu:'''),('drone: args.iter().any(|s| s == "--drone"),','drone,\n                arc49,'),('trial: trial::Trial::new(&args),','trial,'),('Aircraft => self.ui.drone = !self.ui.drone,','''Aircraft(id) => {
                self.ui.drone = id == 2;
                self.ui.arc49 = id == 1 && cfg!(feature = "arc49");
            }'''),('scene_session(id, self.ui.drone, false)','scene_aircraft(id, self.ui.drone, false, self.ui.arc49)'),('scene_session(n, drone, true)','scene_aircraft(n, drone, true, self.ui.arc49)'),('''    fn enter(&mut self, next: Session) {
        self.release_controls();''','''    fn enter(&mut self, next: Session) {
        self.ui.drone = next.is_quad();
        self.ui.arc49 = next.is_arc49();
        eprintln!("SkyArc selected aircraft={}", if next.is_quad() { "Quad" } else if next.is_arc49() { "Arc49" } else { "Arc07" });
        self.release_controls();'''),('''                Aircraft,
                Start,
                View,
                Home,
                Aircraft,''','''                Aircraft(1),
                Start,
                View,
                Instruments,
                Reset,
                Home,
                Aircraft(2),
                Start,
                View,
                Home,
                Aircraft(0),'''),('''fn scene_session(n: usize, drone: bool, replay: bool) -> Session {
    if drone {
        Session::quadcopter(n)
    } else if !replay {
        Session::new(n, true)
    } else if n == 2 {
        Session::with_profile(n, false, sky_sim::Profile::Arcade)
    } else {
        Session::new(n, false)
    }
}''','''fn scene_aircraft(n: usize, drone: bool, replay: bool, arc49: bool) -> Session {
    if drone {
        return Session::quadcopter(n);
    }
    let profile = if !replay || n == 2 { sky_sim::Profile::Arcade } else { sky_sim::Profile::Legacy };
    Session::for_jet(n, !replay, profile, arc49)
}

#[cfg(test)]
fn scene_session(n: usize, drone: bool, replay: bool) -> Session {
    scene_aircraft(n, drone, replay, false)
}'''))
p=a+'ui.rs'
u=Path(p).read_text()
start=u.index('    let hw = (bw - gap) * 0.5;',u.index('"开始飞行"'))
end=u.index('    // Bottom-right',start)
update(p,(u[start:end],'''    let choices = R::new(x, y, bw, bh * 0.86);
    if cfg!(feature = "arc49") {
        c.segments(choices, &["Arc 07", "Arc 49", "无人机"],
            if s.drone { 2 } else { usize::from(s.arc49) }, 13.,
            |i| Action::Aircraft(i as u8));
    } else {
        c.segments(choices, &["Arc 07", "无人机"], usize::from(s.drone), 13.,
            |i| Action::Aircraft((i * 2) as u8));
    }
    y += bh * 0.86 + 10.0 * k;
    let hw = (bw - gap) * 0.5;
    c.button(R::new(x, y, hw, bh * 0.8), "地图", 14., Style::Plain, Some(Action::Map));
    c.button(
        R::new(x + hw + gap, y, hw, bh * 0.8),
        if s.cold { "冷启动" } else { "掠海起飞" },
        13., Style::Plain, Some(Action::Cold),
    );

'''))
update(a+'trial.rs',('    pub nora_stats:','    nora_throttle: f64,\n    pub nora_stats:'),('            nora_stats:','            nora_throttle: 0.,\n            nora_stats:'),('    pub fn settle(&self)','    pub fn inspecting_arc49(&self) -> bool { self.airframe }\n    pub fn settle(&self)'),('self.pose = nora::fly(s, self.local);','self.pose = nora::fly(s, self.local);\n        self.nora_throttle = s.cur().extra[0];'),('*s = Session::new(demo, true);','*s = Session::for_jet(demo, true, sky_sim::Profile::Arcade, true);'),('sky_sim::LIVE_NET_THRUST_GAIN, s.cur().end','if s.is_arc49() { 1.12 } else { 1.0 }, s.cur().end'),('''        if self.capture() {
            let size''','''        let aircraft = if v.pose.arc49 { "Arc49" } else { "Arc07" };
        if self.frames.is_empty() {
            eprintln!("Duo aircraft={aircraft}");
        }
        if v.pose.arc49 != self.airframe {
            self.interrupted = true;
        }
        if self.capture() {
            let size'''),('{:.4},{}",\n                self.id,self.local,tiles','{:.4},{},{aircraft},{:.4}",\n                self.id,self.local,tiles'),('v.pose.act[3],shot as u8));','v.pose.act[3],shot as u8,self.nora_throttle));'),('agl,gear,shot"','agl,gear,shot,aircraft,throttle"'))
update('platform/Apple/build-native.sh',(' "") features=apple-native;;\n --arc49) features=apple-native,arc49;;',' ""|--arc49) features=apple-native,arc49;;\n --arc07-only) features=apple-native;;'),('[--arc49]','[--arc49|--arc07-only]'))
