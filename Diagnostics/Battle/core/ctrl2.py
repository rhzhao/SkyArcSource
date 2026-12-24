from pathlib import Path
p=Path("graphics/src/session.rs")
s=p.read_text().replace('mod quad;','mod quad;\n#[cfg(feature="dev")]\nmod sortie;')
s=s.replace('    pub battle: Option<sky_battle::Battle>,','    pub battle: Option<sky_battle::Battle>,\n    #[cfg(feature="dev")]\n    sortie: Option<sortie::Sortie>,')
s=s.replace('            battle: None,','            battle: None,\n            #[cfg(feature="dev")]\n            sortie: None,')
s=s.replace('    pub fn exit_battle(&mut self) {','    pub fn exit_battle(&mut self) {\n        self.sortie=None;')
s=s.replace('        self.step_frame(input, |_| {});','''        #[cfg(feature="dev")]
        if self.sortie.is_some() {self.sortie_tick();return;}
        self.step_frame(input, |_| {});''')
s=s.replace('        let mut f = if wreck {','''        #[cfg(feature="dev")]
        let guided=self.sortie.is_some() && index>=sortie::HANDOFF;
        #[cfg(not(feature="dev"))]
        let guided=false;
        let mut f = if wreck || guided {''')
s=s.replace('    pub fn seek(&mut self, tick: u32) {','''    pub fn seek(&mut self, tick: u32) {
        #[cfg(feature="dev")]
        if self.sortie.is_some(){
            if tick<self.cur().tick{self.start_sortie()}
            while self.cur().tick<tick && self.sortie_active() {self.tick(Default::default())}
            self.blend=1.;
            return
        }''')
s=s.replace('        Sample {\n            quad:', '''        Sample {
            #[cfg(feature="dev")]
            director:self.sortie.as_ref().and_then(|s|s.camera(self,p)),
            quad:''').replace('pub struct Sample {','''pub struct Sample {
    #[cfg(feature="dev")]
    director:Option<(Vec3,Vec3,f32)>,''')
s=s.replace('Self{p,time,quad:false','Self{#[cfg(feature="dev")] director:None,p,time,quad:false').replace('        if camera >= 8 {','''        #[cfg(feature="dev")]
        if self.director.is_some() {return (self.p+eye,Vec3::ZERO)}
        if camera >= 8 {''',1)
s=s.replace('        if self.quad { return self.quad_camera', '''        #[cfg(feature="dev")]
        if let Some((pos,aim,fov))=self.director{
            let eye=pos-self.p;
            let view=Mat4::look_at_rh(eye,aim-self.p,Vec3::Y);
            return (eye, Mat4::perspective_infinite_reverse_rh(fov.to_radians(),aspect,0.55)*view)
        }
        if self.quad { return self.quad_camera''')
p.write_text(s)
p=Path("crates/sky-battle/src/engine.rs")
s=p.read_text().replace('                f.p.y = f.p.y.min(y + 2.5);','''                if f.p.y>y+2.5 {
                    // No new flame at a former roof height on a late first draw.
                    self.snap.events.retain(|e| !(e.kind==EventKind::Fire && e.building==f.building && e.time==f.start && e.p==f.p));
                    f.p.y=y+2.5;
                }''')
p.write_text(s)
