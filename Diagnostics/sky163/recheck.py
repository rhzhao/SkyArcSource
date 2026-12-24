exec(open('/tmp/sky163/edit2.py').read().split('for n in ')[0])
rep('scene.rs','if !map && sides.iter().all(|p| p.w >= -15.) {','''// In daylight the ray hit already supplies the articulated reflection.
            // Night still needs the planar pass for the navigation lights.
            if !map && (hardware.is_none() || night) && sides.iter().all(|p| p.w >= -15.) {''')
rep('lighting.wgsl','// Reverse the octahedral encoding','''// Water and steep terrain vertices use the fixed, water-level mask.
// A roof can clear a ridge even if the street below it is in shadow.
// Query that receiver at its true altitude with the terrain-only BLAS.
// Fade from the ground mask to avoid hits against an adjacent coarse cell.
fn building_eclipse(p:vec3f)->f32{
 let ground=ridge_eclipse(p);
 if ground<=0. || g.optics.x<.5{return ground;}
 let rise=p.y-max(0.,bed(p.xz));
 if rise<=1.5{return ground;}
 let hit=reliefHit(p+vec3f(0.,1.55,0.),g.sun.xyz,12741.,16.);
 let shadow=select(0.,1.,hit.y>=0.);
 return mix(ground,shadow,smoothstep(1.5,7.5,rise));
}
// Reverse the octahedral encoding''')
rep('../../native_shaders.rs',' ("if v.c.w<=-1.",',' ("vis*=1.-.97*ridge_eclipse(p);","vis*=1.-.97*building_eclipse(p);"),\n ("if v.c.w<=-1.",')
rep('render.rs','pub(super) type Gate = Arc<(Mutex<bool>, Condvar)>;','''/// Serializes a single BLAS submission with the foreground transition.
/// Never hold the lifecycle lock across GPU work, allocation or compaction.
#[derive(Default)]
struct BuildState {
    suspended: bool,
    closed: bool,
    submitted: Option<CommandBuffer>,
}
#[derive(Clone,Default)]
pub(super) struct Gate(Arc<(Mutex<BuildState>,Condvar)>);
impl Gate {
    pub fn commit(&self, cmd:&CommandBufferRef)->Result<(),String>{
        let (lock,wake)=&*self.0;
        let mut state=wake.wait_while(lock.lock().unwrap(),|s|s.suspended && !s.closed).unwrap();
        if state.closed {return Err("renderer closed".into());}
        state.submitted=Some(cmd.to_owned());
        cmd.commit();
        drop(state);
        cmd.wait_until_completed();
        lock.lock().unwrap().submitted=None;
        Ok(())
    }
    fn set_active(&self, active:bool){
        let (lock,wake)=&*self.0;
        let mut state=lock.lock().unwrap();
        state.suspended=!active;
        let last=state.submitted.clone();
        drop(state);
        if active {wake.notify_all();}
        else if let Some(cmd)=last{
            // iOS requires submissions to be scheduled before suspension,
            // not completed. The build worker owns the completion wait.
            cmd.wait_until_scheduled();
        }
    }
    fn close(&self){
        self.0.0.lock().unwrap().closed=true;
        self.0.1.notify_all();
    }
}
impl Drop for Renderer {
    fn drop(&mut self){self.gate.close();}
}''')
rep('render.rs','let gate = Arc::new((Mutex::new(true), Condvar::new()));','''let gate = Gate::default();
        let ui=texture(&d,[1,1],MTLPixelFormat::BGRA8Unorm,true).ok_or("Cannot allocate blank overlay")?;
        ui.replace_region(MTLRegion::new_2d(0,0,1,1),0,[0u8;4].as_ptr().cast(),4);''')
rep('render.rs','ui: Option<Texture>,','ui: Texture,')
rep('render.rs','ui: None,','ui,')
rep('render.rs','self.ui = Some(tex);','self.ui = tex;')
rep('render.rs','self.ui.as_deref()','Some(&self.ui)')
cut('render.rs','        *self.gate.0.lock()', '    pub fn drain', '''        self.gate.set_active(active);
        if !active { self.drain(); }
    }
''')
rep('render.rs','''        let Some(drawable) = self.layer.next_drawable() else {
            return false;
        };
''','')
rep('render.rs','        let base = fx.map_or', '''        // Hold a scarce drawable only for scaling and presentation. If
        // acquisition fails, the encoded shadow update was never submitted.
        let Some(drawable) = self.layer.next_drawable() else {
            if let Some(scene)=&mut self.scene {scene.invalidate_shadows();}
            return false;
        };
        let base = fx.map_or''')
cut('scene.rs','            let (lock, wake) = &*gate;', '            let trace = builder','')
rep('scene.rs','.finish(d, q, &airframe, &drone)?;', '.finish(d, q, &gate, &airframe, &drone)?;')
rep('ray.rs','q: &CommandQueueRef,','q: &CommandQueueRef, gate: &super::render::Gate,')
rep('ray.rs','build_inner(d, q, vertices, triangles)','build_inner(d, q, gate, vertices, triangles)')
rep('ray.rs','    cb.commit();\n    cb.wait_until_completed();','    gate.commit(cb)?;')
rep('trace.rs','q: &metal::CommandQueueRef,','q: &metal::CommandQueueRef, gate: &super::render::Gate,')
for k in ['Rays::build_buffer','Rays::build','Vehicle::new']:
 rep('trace.rs',k+'(d, q, ',k+'(d, q, gate, ')
rep('review.rs','    sync::{Arc, Condvar, Mutex},\n','')
rep('review.rs','Arc::new((Mutex::new(true), Condvar::new()))','Default::default()')
rep('review.rs','for n in 1..=40u8 {','for n in (1..=40u8).chain(45..=48) {')
rep('review.rs','map: n <= 32,','map: n <= 32 || n>=45,')
cut('review.rs','            if n <= 32 {','                    .lines()', '''            if v.map {
                let (poses,index,id)=if n>=45{
                    v.period=if n%2==1{1}else{2};
                    (include_str!("../../../reports/apple163/extra.txt"),n-45,n)
                }else{
                    let i=(n-1)%8;
                    (include_str!("../../../reports/apple163/poses.txt"),i,i+1)
                };
                let a = poses
''')
rep('review.rs','assert_eq!(index + 1, a[0] as u8);','assert_eq!(id, a[0] as u8);')
