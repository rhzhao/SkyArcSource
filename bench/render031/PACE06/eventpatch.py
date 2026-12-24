"""Isolated Winit event-to-drawable probe. Not a hardware input sensor.
This variant has an opt-in corner marker and is not used for FPS or power validation."""
from prep_host import once
def add_events(a):
 f=a/'host.rs'
 once(f,'        EventLoop::builder().with_activate_ignoring_other_apps(false).build()', '        EventLoop::<(u32,f64)>::with_user_event().with_activate_ignoring_other_apps(false).build()')
 once(f,'        EventLoop::new()\n    }','        EventLoop::<(u32,f64)>::with_user_event().build()\n    }')
 once(f,'    events.run_app(&mut Host::default()).expect("event loop");','''    if super::pace::enabled() && std::env::var("PACE_EVENT31").as_deref()==Ok("1") {
        let p=events.create_proxy();
        std::thread::Builder::new().name("marker31".into()).spawn(move||{
            std::thread::sleep(Duration::from_millis(3500));
            let mut seed=127193u32;
            for n in 1..=5000u32 {
                // Deliberately asynchronous to the frame limit, no system events.
                seed=seed.wrapping_mul(1664525).wrapping_add(1013904223);
                std::thread::sleep(Duration::from_millis(187+(seed%152) as u64));
                if super::pace::quit_requested() || p.send_event((n,super::pace::media())).is_err(){break;}
            }
        }).unwrap();
    }
    events.run_app(&mut Host::default()).expect("event loop");''')
 once(f,'impl ApplicationHandler for Host {','''impl ApplicationHandler<(u32,f64)> for Host {
    fn user_event(&mut self,_el:&ActiveEventLoop,(id,start):(u32,f64)){
        if !self.drawing(){return;}
        if let Some(t)=self.client.as_mut().and_then(|c|c.trial.as_mut()){
            t.record31(id,start,super::pace::media());
        }
    }''')
 f=a/'trial.rs'
 once(f,'    pub fn pace_input(&mut self, event: f64) {','''    pub(super) fn record31(&mut self,id:u32,at:f64,got:f64){
        if let Some(p)=self.pace.as_mut(){p.record31(id,at,got);}
    }
    pub(super) fn marker31(&self)->u32{
        self.pace.as_ref().map_or(0,|p|p.marker31())
    }
    pub fn pace_input(&mut self, event: f64) {''')
 f=a/'pace.rs'
 once(f,'library31";','library31,event_id,event_origin_s,event_delivered_s,marker,missed";')
 once(f,'    pub(super) traffic31:', '    evt31:(u32,f64,f64,u32,u32),\n    pub(super) traffic31:')
 once(f,'pub(super) struct Pace {','pub(super) struct Pace {\n    evt31:(u32,f64,f64,u32,u32),')
 once(f,'        let mut p = Self {','        let mut p=Self {\n            evt31:Default::default(),')
 once(f,'    pub fn cols(&mut self) -> Cols {','''    pub(super) fn record31(&mut self,id:u32,at:f64,got:f64){
        let (_,_,_,code,drops)=self.evt31;
        // Keep the earliest request for this frame. The visible state only
        // toggles on the first accepted request and persists until the next.
        if self.evt31.0!=0{self.evt31.4+=1;}else{self.evt31=(id,at,got,if code==1{2}else{1},drops);}
    }
    pub(super) fn marker31(&self)->u32{self.evt31.3}
    pub fn cols(&mut self) -> Cols {
        let evt31=self.evt31;
        self.evt31=(0,0.,0.,evt31.3,0);''')
 once(f,'            traffic31:Default::default(),','            traffic31:Default::default(),\n            evt31,')
 once(f,'{latency},{},{},{},{},{},{},{},{}",','{latency},{},{},{},{},{},{},{},{},{},{:.8},{:.8},{},{}",')
 once(f,'c.traffic31.3 as u8,c.traffic31.4\n','c.traffic31.3 as u8,c.traffic31.4,\n            c.evt31.0,c.evt31.1,c.evt31.2,c.evt31.3,c.evt31.4\n')
 once(a/'composite.metal','hud [[texture(1)]]) {','''hud [[texture(1)]], constant uint &marker31 [[buffer(0)]]) {
    if(marker31!=0u && v.p.x>=16.f && v.p.x<28.f && v.p.y>=16.f && v.p.y<28.f){
        return float4(float3(marker31==1u?0.06f:0.35f),1.f);
    }''')
 once(a/'render.rs','        enc.set_render_pipeline_state(&self.overlay);','''        enc.set_render_pipeline_state(&self.overlay);
        let marker31=trial.as_ref().map_or(0u32,|t|t.marker31());
        enc.set_fragment_bytes(0,4,(&marker31 as *const u32).cast());''')
