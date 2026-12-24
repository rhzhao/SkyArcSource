exec(open('/tmp/sky163/edit2.py').read().split('for n in ')[0])
rep('scene.rs','stream:Stream,avenues:','stream:Stream, settle_at: Option<(Vec3,Vec3)>,avenues:')
rep('scene.rs','stream:Stream::new(bake),avenues','stream:Stream::new(bake),settle_at:None,avenues')
rep('scene.rs',' pub fn pending(&self)->bool{self.stream.pending()}',''' // While the camera is stationary, accept completed uploads without
 // submitting frames. Present once when the new terrain set has settled.
 pub fn pump(&mut self, d:&DeviceRef)->bool{
 let Some((focus,drift))=self.settle_at else {return false;};
 self.stream.advance(d,&self.land.tiles,focus,drift,false);
 if self.stream.pending() {return false;}
 self.settle_at=None;
 true
 }''')
rep('scene.rs','self.stream.advance(d,&self.land.tiles,focus,drift,settle);','''self.stream.advance(d,&self.land.tiles,focus,drift,settle);
 self.settle_at=self.stream.pending().then_some((focus,drift));''')
rep('render.rs','        changed || self.scene.as_ref().is_some_and(Scene::pending)','''        changed
    }
    pub fn pump(&mut self) -> bool {
        self.scene.as_mut().is_some_and(|scene|scene.pump(&self.d))''')
rep('mod.rs','''        if !self.dirty && !self.redraw && !fly {
            return;
        }''','''        if !self.dirty && !self.redraw && !fly && !self.gpu.pump() {
            return;
        }''')
rep('geometry.rs','    jobs: HashSet<usize>,','    jobs: HashSet<usize>,\n    stopped:bool,')
rep('geometry.rs','        std::thread::Builder::new()', '        let worker=std::thread::Builder::new()')
rep('geometry.rs','            })\n            .expect("terrain worker");','''            });
        if let Err(ref e)=worker{eprintln!("Terrain worker unavailable, using base survey: {e}");}''')
rep('geometry.rs','            jobs: HashSet::new(),','            jobs: HashSet::new(),\n            stopped:worker.is_err(),')
rep('geometry.rs','        self.step(d, tiles, p, v, settle);','''        if self.stopped{return;}
        self.step(d, tiles, p, v, settle);''')
rep('geometry.rs','    fn step(&mut self, d:', '''    fn stop(&mut self) {
        eprintln!("Terrain worker disconnected, retaining the last tiles and base survey");
        self.stopped=true;
        self.jobs.clear();
        self.candidates.clear();
    }
    fn step(&mut self, d:''')
rep('geometry.rs','=> panic!("terrain worker stopped"),','=> return self.stop(),')
rep('geometry.rs','        !self.jobs.is_empty()', '        if self.stopped{return false;}\n        !self.jobs.is_empty()')
rep('geometry.rs','                eprintln!("{} tiles, {resident} of {charged} B", s.active.len());\n            }','''                eprintln!("{} tiles, {resident} of {charged} B", s.active.len());
            }
            // Losing a worker must leave a stable fallback, not an
            // exception or a never-ending stream of redraw requests.
            let last=s.active.len();
            s.complete=sync_channel(1).1;
            s.jobs.insert(0);
            s.advance(&d,&tiles,Vec3::X*9000.,Vec3::ZERO,true);
            assert!(s.stopped && !s.pending() && s.active.len()==last);''')
