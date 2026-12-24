"""Recreate the measurement-only 159.1 adapter from a verified 159 tree, A1 and bridge.rs."""
from pathlib import Path
import os
Z,L,V=map(lambda key:Path(os.environ[key]),('Z','L','V'))
g=Path('graphics/src')
a=g/'apple'
d=Path('platform/Apple/FlightLab')
def edit(file,*changes):
    src=(Z/file).read_text()
    for k,v in changes:
        assert src.count(k)==1,(file,k,src.count(k))
        src=src.replace(k,v)
    (L/file).write_text(src)
def span(text,start,end):
    return text[text.index(start):text.index(end,text.index(start))]
(L/'graphics/Cargo.toml').write_text((Z/'graphics/Cargo.toml').read_text()+"""
[target.'cfg(target_os = "ios")'.dependencies]
objc = "0.2.7"
block2 = "=0.5.1"
""")
(L/g/'mobile/route.rs').write_bytes((a/'route.rs').read_bytes())
session=(g/'session.rs').read_text()
tick=span(session,'    pub fn tick(&mut self, input: PilotInput)','        if let Some(drone) = &mut self.quad {').replace('    #[cfg(feature = "apple-native")]\n','')
edit(g/'session.rs',('    pub fn tick(&mut self, mut input: PilotInput) {\n',tick),('let f = self.flight.step(input).expect("flight integration");','let mut f = self.flight.step(input).expect("flight integration");\n        render_pose(&mut f);'))
edit(g/'mobile.rs',('let time = period(initial, TimeOfDay::Day);','let time = survey::desired().unwrap_or_else(||period(initial, TimeOfDay::Day));'),('opening.select(period(i, opening.time))','opening.select(survey::desired().unwrap_or_else(||period(i, opening.time)))'))
with (L/g/'mobile.rs').open('a') as f:f.write('\nmod route;\npub(crate) mod survey;\n')
sig='fn camera_frame(s: &Sample, settings: Settings, aspect: f32) -> (Vec3, Mat4) {'
edit(g/'gpu.rs',(sig,sig+'\n        if let Some(frame)=crate::mobile::survey::camera(){return frame;}'),('&self.land.tiles, focus, drift, false);','&self.land.tiles, focus, drift, crate::mobile::survey::photos());'))
edit(g/'mobile/fx.rs',('self.advance(i, false);','''if super::survey::active(){
            if !super::survey::begin(&mut self.session,self.opt.time_of_day){
                return ArcInfo{status:3,..Default::default()};
            }
            self.opt.camera=0; self.opt.fx=true; self.opt.economy=false; self.first=false;
        } else { self.advance(i, false); }'''),('gpu.queue.submit(Some(enc.finish()));','''if super::survey::active(){
            let tracked=wgpu::hal::metal::flight_time::track_submission(||{gpu.queue.submit(Some(enc.finish()));});
            super::survey::submitted(tracked,self.session.sample(),self.session.rays,self.renderer.map_pending(),dim);
        } else {gpu.queue.submit(Some(enc.finish()));}'''))
t=(a/'trial.rs').read_text()
t=t.replace(span(t,'use super::{','use crate::session::Session;'),'use super::route::{self,LEGS};\nuse foreign_types::{ForeignType,ForeignTypeRef};\n')
t=t.replace('pub mist_test: super::scene::MistTest,','pub mist_test:u8, flushed:bool,').replace(span(t,'mist_test: match arg','repeat: 0,'),'mist_test:0, flushed:false, ')
t=t.replace(span(t,'    pub fn start_diagnostic','    pub fn save_photo'),'').replace('super::stages::reset();','').replace(' | "stages"','')
t=t.replace('pub fn advance(&mut self, s: &mut Session, now: Instant)','pub fn advance(&mut self, s: &mut Session, now: Instant,current:u8)').replace('let warm = route::warm(i);','if current!=self.period{self.epoch=None;return false;} let warm = route::warm(i);')
t=t.replace('v: &View,','pose:&Sample, rays:bool, first:&CommandBufferRef,').replace('v.pose.','pose.').replace('v.period','self.period').replace('v.quality,v.rays as u8','1,rays as u8').replace('size, COLOR, true','size,base.pixel_format(),true')
t=t.replace('let complete = RcBlock','let first=first.to_owned();\n        let complete = RcBlock').replace('msg_send![obj, GPUStartTime]', 'msg_send![first.as_ref(), GPUStartTime]').replace('msg_send![obj, status],','if first.status()==MTLCommandBufferStatus::Completed{msg_send![obj, status]}else{-1},')
r=(a/'render.rs').read_text()
for n in ['allocate_texture','texture']:
    t+='\n'+span(r,'pub(super) fn '+n+'(', '\n}')+'\n}\n'
(L/g/'mobile/survey.rs').write_text(t+'\n'+(V/'bridge.rs').read_text())
edit(d/'SkyArc.swift',('let direct = ["--verify"','let direct = ["--duo", "--verify"'))
edit(d/'Display.swift',('if !idleTest && !verify && !args.contains("--capture") && !args.contains("--ui-test") {','if !args.contains("--duo") && !idleTest && !verify && !args.contains("--capture") && !args.contains("--ui-test") {'),('if verify || idleTest || args.contains("--ui-test") { quality = .balanced }','if args.contains("--duo") || verify || idleTest || args.contains("--ui-test") { quality = .balanced }'),('let w = 2 * UInt32(bounds.width','let w = deck.args.contains("--duo") ? UInt32(1536) : 2 * UInt32(bounds.width'),('let h = 2 * UInt32(bounds.height','let h = deck.args.contains("--duo") ? UInt32(1081) : 2 * UInt32(bounds.height'),('let redraw = refresh','let redraw = deck.args.contains("--duo") || refresh'),('if out.status == 2 {','''if deck.args.contains("--duo") {
      if out.status == 3 { return }
      if out.status == 2 { prepared = false; timestamp = 0; switchingPeriod = true; return }
    }
    if out.status == 2 {'''),('case .noDrawable:\n            // Drop','case .noDrawable:\n            if deck.args.contains("--duo") { arc_lab_missed(0) }\n            // Drop'))
(L/d/'Game.h').write_text((Z/d/'Game.h').read_text()+"""
void arc_lab_observe(void *,void *,void *,double);
void arc_lab_committed(void *);
void arc_lab_missed(int32_t);
""")
edit(d/'FlightFX.swift',('guard active(), let drawable','let waitStart = CACurrentMediaTime()\n      guard active(), let drawable'),('layer.nextDrawable(), active() else { return .noDrawable }','layer.nextDrawable(), active() else { return .noDrawable }\n      let waited = (CACurrentMediaTime()-waitStart)*1000'),('cmd.present(drawable)','''let ptr = Unmanaged.passUnretained(cmd as AnyObject).toOpaque()
      arc_lab_observe(ptr, Unmanaged.passUnretained(drawable as AnyObject).toOpaque(),
                      Unmanaged.passUnretained(target as AnyObject).toOpaque(), waited)
      cmd.present(drawable)'''),('cmd.commit()','cmd.commit()\n      arc_lab_committed(ptr)'))
display=L/d/'Display.swift'
display.write_text(display.read_text().replace('if !active {\n        deck?.neutral()', 'if !active {\n        if deck?.args.contains("--duo") == true { arc_lab_missed(1) }\n        deck?.neutral()'))
