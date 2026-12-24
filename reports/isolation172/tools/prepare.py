"""Instrument a scratch copy of 172. Usage from repo: prepare.py COPY original/hardware.metal
Requires platform/Apple/build-native.sh in COPY. Never patches the shipping tree."""
import hashlib,sys,shutil
from pathlib import Path
from shaders import make_shaders
root=Path(__file__).resolve().parents[3]
tmp=Path(sys.argv[1]).resolve()
assert tmp!=root and not (tmp/'.git').exists() and root not in tmp.parents
old=Path(sys.argv[2]).read_text()
assert hashlib.sha256(old.encode()).hexdigest()=='b6f14ba3f7ea4031f0105e4effb0d6147a1d8a5ce89a16ca53ce36e4390baecc'
base=Path('graphics/src/apple')
def edit(file,*pairs):
    path=base/file if '/' not in file else Path(file)
    s=(root/path).read_text()
    for x,y in pairs:
        assert s.count(x)==1,(file,x,s.count(x))
        s=s.replace(x,y)
    (tmp/path).write_text(s)
edit('platform/Apple/build-native.sh',('CFBundleVersion="172"','CFBundleVersion="173"'))
edit('trial.rs',
('    pub photos: bool,','''    pub photos: bool,
    pub iso:u8, pub fixed:bool, segment:f32, seconds:f32, samples:usize,
    plan:Vec<(u8,u8,u8,usize)>, // pipeline, block, slot, sample pose
    '''),
('        if order.is_empty() {','''        let mut plan=Vec::new();
        let mut seconds=2.15;
        let mut samples=11;
        if let Some(arms)=arg("--isolate"){
            let ids=arg("--shots")?.split(',').map(|x|x.parse::<usize>().ok()).collect::<Option<Vec<_>>>()?;
            seconds=arg("--seconds").and_then(|s|s.parse::<f32>().ok()).unwrap_or(seconds).clamp(1.8,10.);
            samples=arg("--samples").and_then(|s|s.parse::<usize>().ok()).unwrap_or(samples).clamp(6,60);
            let series=arg("--series").and_then(|s|s.parse::<usize>().ok()).unwrap_or(1).clamp(1,61);
            if !matches!(mode,"stages"|"photos"|"timing")||!arms.bytes().all(|v|b"ABCDEFGHKLMNOP".contains(&v))||arms.len()>24||(!photos&&series!=1){return None}
            order.clear();
            for id in ids{
                if !(1..=LEGS.len()*4).contains(&id) {return None}
                if photos {
                    for (slot,x) in arms.bytes().enumerate(){
                        for k in 0..series {order.push(id-1);plan.push((x,x,slot as u8,k));}
                    }
                }else{
                    for x in arms.bytes(){
                        for (slot,v) in [b'A',x,x,b'A'].into_iter().enumerate(){
                            order.push(id-1);plan.push((v,x,slot as u8,0));
                        }
                    }
                }
            }
        }
        if order.is_empty() {'''),
('            photos,','''            photos, fixed:!plan.is_empty(),plan,iso:b'A',seconds,samples,segment:0.,'''),
('            let t = if self.photos || self.diagnostic {','''            self.segment=elapsed;
            if self.fixed && !self.photos && !self.diagnostic && elapsed>=self.seconds {
                self.cursor+=1; self.epoch=None; continue;
            }
            let t = if self.fixed {
                let (v,arm,slot,index)=self.plan[self.cursor]; self.iso=v;
                if self.repeat==0 && (self.photos || self.diagnostic || elapsed==0.) && slot==0 && index==0 {
                    eprintln!("ISO {:02} {} thermal={}",n+1,arm as char,self.thermal.0);
                }
                l.photo+(index as f32)/45.
            }else if self.photos || self.diagnostic {'''),
('as_secs_f32() >= 0.5)', 'as_secs_f32() >= if self.fixed{0.1}else{0.5})'),
('            if self.id != id {','''            if self.id!=id || (self.fixed && self.photos && self.plan[self.cursor].3==0) {'''),
('                if cut || self.photos || self.diagnostic {','                if cut || self.photos || self.diagnostic || self.fixed {'),
('        self.frames.push(Row { prefix, stamp });','''        if self.fixed && !self.diagnostic && !self.photos && self.segment==0. {
            self.epoch=Some(Instant::now());
        }
        let (arm,block,slot,k)=self.plan.get(self.cursor).copied().unwrap_or((b'A',b'A',0,0));
        let prefix=format!("{prefix},{},{},{},{},{},{},{:.6}",self.cursor,arm as char,block as char,slot,self.repeat,k,self.segment);
        self.frames.push(Row { prefix, stamp });'''),
('super::stages::finish(self.id, self.repeat);','super::stages::finish(if self.fixed {self.cursor}else{self.id}, self.repeat);'),
('if self.repeat >= 9 {','if self.repeat >= if self.fixed{self.samples}else{9} {'),
('let dest = self.path.join(format!("{:02}.png", self.id));','''let dest = self.path.join(if self.fixed{let (arm,_,slot,k)=self.plan[self.cursor];format!("{:02}-{:02}-{}-{:02}.png",self.id,slot,arm as char,k)}else{format!("{:02}.png", self.id)});'''),
('out_w,out_h,present_s','out_w,out_h,step,variant,block,slot,rep,pose,segment_s,present_s'))
edit('render.rs',('            scene.mist_test =','''            scene.iso=trial.as_ref().map_or(b'A',|t|t.iso);
            scene.mist_test ='''),('t.photos || t.diagnostic','t.photos || t.diagnostic || t.fixed'))
edit('graphics/src/world/reflection.rs',('    pub fn reflection_grid','''    pub(crate) fn isolation_boxes(&self)->impl Iterator<Item=(Vec3,Vec3,Vec2,[f32;4])>+'_ {
        self.shells.iter().chain(&self.screens).map(|s| (s.center,s.extent,s.axis,s.tint))
    }
    pub fn reflection_grid'''))
edit('trace.rs',('fn concatenate<T:', '''pub(super) struct Proxy { rays:Rays, tint:Buffer, grid:Buffer }
impl Proxy {
    pub fn bind(&self,e:&RenderCommandEncoderRef)->u32{
        self.rays.bind(e,2);
        e.set_fragment_buffer(3,Some(&self.tint),0);
        e.set_vertex_buffer(4,Some(&self.grid),0);
        e.set_fragment_buffer(4,Some(&self.grid),0);
        self.rays.triangles() as u32 * 16
    }
}
impl TraceBuilder{
    pub fn boxes(&mut self,city:&Mesh){
        for (p,e,axis,c) in city.isolation_boxes(){
            let u=Vec3::new(axis.x,0.,axis.y)*e.x;
            let v=Vec3::Y*e.y;
            let w=Vec3::new(-axis.y,0.,axis.x)*e.z;
            let points=[p-u-v-w,p+u-v-w,p+u+v-w,p-u+v-w,p-u-v+w,p+u-v+w,p+u+v+w,p-u+v+w];
            for [i,j,k,l] in [[0,3,2,1],[4,5,6,7],[0,1,5,4],[3,7,6,2],[0,4,7,3],[1,2,6,5]]{
                let [a,b,d,f]=[i,j,k,l].map(|j:usize|points[j]);
                let norm=(b-a).cross(d-a);
                if !norm.is_finite() || norm.length_squared()<1e-12 {continue;}
                let material=[c[0],c[1],c[2],encode_face(norm,c[3])];
                self.classes[0].push([a,b,d],material);
                self.classes[0].push([a,d,f],material);
            }
        }
    }
    pub fn keep_rocks(&mut self,orig:&mut TraceBuilder){
        orig.fit(orig.cap);
        let count=self.buildings();
        assert!(count>0);
        for store in &orig.classes {
            for (p,&c) in store.points.chunks_exact(3).zip(&store.surfaces){
                if c[3]<=0. { self.classes[0].push([p[0],p[1],p[2]].map(Vec3::from),c); }
            }
        }
        eprintln!("ISO geometry full={} proxy={} common_rock={}",orig.buildings(),self.buildings(),self.buildings()-count);
    }
    pub fn proxy(&self,d:&DeviceRef,q:&metal::CommandQueueRef,gate:&super::render::Gate,grid:&[[f32;4]])->Result<Proxy,String>{
        let s=&self.classes[0];
        let rays=Rays::build(d,q,gate,&s.points)?;
        let tint=super::render::buffer(d,bytemuck::cast_slice(&s.surfaces)).ok_or("proxy materials")?;
        let grid=super::render::buffer(d,bytemuck::cast_slice(grid)).ok_or("proxy grid")?;
        Ok(Proxy{rays,tint,grid})
    }
}
fn concatenate<T:'''))
edit('scene.rs',
('pub(super) struct Scene {','''pub(super) struct Scene {
    pub(super) iso:u8, boxes: Option<super::trace::Proxy>, diagnostic: Vec<(u8,u8,Programs)>,'''),
('        pages.insert(0, Geometry::upload(d, city)?);','''        let flags=std::env::args().collect::<Vec<_>>();
        let option=|name:&str| flags.windows(2).find(|w| w[0]==name).map_or("",|w|w[1].as_str());
        let arms=option("--isolate");
        let mut proxy_grid=Vec::new();
        let mut proxy=arms.contains('G').then(||{
            let mut b=TraceBuilder::new(d);b.boxes(&city);b
        });
        pages.insert(0, Geometry::upload(d, city)?);'''),
('            b.sun_bounds(&mut blocks);','''            if let Some(alt)=proxy.as_mut(){
                alt.keep_rocks(b);
                proxy_grid=blocks.clone();alt.sun_bounds(&mut proxy_grid);
            }
            b.sun_bounds(&mut blocks);'''),
('        // Each channel uses','''        let boxes=proxy.map(|v|v.proxy(d,q,&gate,&proxy_grid)).transpose()?;
        drop(proxy_grid);
        // Each channel uses'''),
('        let sampler = SamplerDescriptor::new();','''        let mut diagnostic=Vec::new();
        for x in arms.bytes(){
            if x==b'A'||x==b'G'{continue}
            for period in 0..4u8{
                if x!=b'N' && period>0 {continue}
                if x==b'N' && !option("--shots").split(',').filter_map(|n| n.parse::<u8>().ok()).any(|n|n>0&&(n-1)/14==period) {continue}
                if diagnostic.iter().any(|&(a,p,_)|a==x&&p==period){continue}
                let pipes=objc::rc::autoreleasepool(||Programs::isolation(d,x,period))?;
                diagnostic.push((x,period,pipes));
                eprintln!("ISO ready {} period={}",x as char,period);
            }
        }
        let sampler = SamplerDescriptor::new();'''),
('            mist_test: MistTest::Normal,','            iso:b\'A\',boxes,diagnostic, mist_test: MistTest::Normal,'),
('            sizes = accel.sizes(self.block_count, quad);','''            sizes = accel.sizes(self.block_count, quad);
            if self.iso==b'G'{sizes[1]=self.boxes.as_ref().unwrap().bind(e);}'''),
('        let pipes = hardware.map_or(&self.raster, |(p, _)| p);','''        let pipes=if self.iso==b'A'||self.iso==b'G' {
            hardware.map_or(&self.raster,|(p,_)|p)
        }else{
            assert!(hardware.is_some());
            &self.diagnostic.iter().find(|(x,p,_)|*x==self.iso && (*x!=b'N'||*p==v.period)).unwrap().2
        };'''),
('        if !night && quality >= 0 {',"        if self.iso!=b'F' && !night && quality >= 0 {"))
code=make_shaders(old,tmp/base)
edit('pipeline.rs',('        let opt = CompileOptions::new();','''        Self::compile(d,rt,src)
    }
    pub(super) fn isolation(d:&DeviceRef,arm:u8,period:u8)->Result<Self,String>{
        let src=match (arm,period){'''+code+'''
            _=>return Err("unknown diagnostic pipeline".into()),
        };
        Self::compile(d,true,src)
    }
    fn compile(d:&DeviceRef,rt:bool,src:&str)->Result<Self,String>{
        let opt = CompileOptions::new();'''))
edit('mod.rs',('        let out = [w, h].map','''        #[cfg(target_os="macos")]
        let (w,h)=if self.trial.as_ref().is_some_and(|a|a.fixed){(2853.0/scale,2007.0/scale)}else{(w,h)};
        let out = [w, h].map'''),('fn mobile_profile() -> bool {','''fn mobile_profile() -> bool {
    #[cfg(target_os="macos")]
    if std::env::var_os("ISO_MOBILE").is_some(){return true;}'''))
