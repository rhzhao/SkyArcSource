exec(open('/tmp/sky163/edit2.py').read().split('for n in ')[0])
cut('trace.rs','/// Targets for','/// Detail classes','''/// These limits apply to reflection / shadow geometry only. Rasterization
/// always draws the same detailed buildings and near terrain on both targets.
const MOBILE_CAP: usize = 5_800_000;
const DESKTOP_CAP: usize = 10_000_000;
''')
rep('trace.rs','    open: usize,','    open: usize,\n    cap:usize,')
rep('trace.rs','impl Default for TraceBuilder {\n    fn default() -> Self {','impl TraceBuilder {\n    pub fn new(d:&DeviceRef) -> Self {')
rep('trace.rs','            open: CLASSES,','            open: CLASSES,\n            cap:device_cap(d),')
rep('trace.rs','self.fit(CAP);','self.fit(self.cap);')
rep('trace.rs','            TERRAIN_RESERVE','            if self.cap < 7_500_000 {2_000_000} else {3_920_000}')
rep('trace.rs','''        self.terrain.reserve(m.indices.len());
        for tri in m.indices.chunks_exact(3) {''','''        let first = if self.cap < 7_500_000 {
            // Retain the actual surveyed heights, full detail on islands,
            // and the western extension (indices after m.cut).
            self.mobile_relief(crate::world::lighting::heights());
            m.cut as usize
        }else{
            self.terrain.reserve(m.indices.len());
            0
        };
        for tri in m.indices[first..].chunks_exact(3) {''')
rep('trace.rs','    fn buildings(&self)', '''    // Spend mobile reflection triangles along the coast and in the
    // playable city/fjord. A coarse cell on the far side of a 2:1 seam
    // shares its midpoint with the fine cells so no bright slit appears.
    fn mobile_relief(&mut self, h:&[f32]){
        use crate::world::{NODES, SPAN};
        const W:usize=(NODES-1)/4;
        let point=|x:usize,z:usize|[x as f32*16.-SPAN,h[z*NODES+x],z as f32*16.-SPAN];
        let mut fine=vec![false;W*W];
        for z in 0..W {
            for x in 0..W {
                let dx=x as f32*64.+32.-SPAN;
                let dz=z as f32*64.+32.-SPAN;
                let mut min=f32::INFINITY;let mut max=f32::NEG_INFINITY;
                for j in 0..=2 {
                    for i in 0..=2 {
                        let y=h[(4*z+2*j)*NODES+4*x+2*i];
                        min=min.min(y);max=max.max(y);
                    }
                }
                fine[z*W+x]=dx*dx+dz*dz<10240.*10240. || (min<3. && max>=-9.);
            }
        }
        let mut push=|a:[f32;3],b:[f32;3],c:[f32;3]|{
            if a[1].max(b[1]).max(c[1])>=-9. {self.terrain.extend([a,b,c]);}
        };
        for z in 0..W {
            for x in 0..W {
                let (u,v)=(x*4,z*4);
                let k=z*W+x;
                if fine[k] {
                    for (a,b) in [(u,v),(u+2,v),(u,v+2),(u+2,v+2)] {
                        let (l,r)=(point(a,b+2),point(a+2,b));
                        push(point(a,b),l,r);
                        push(r,l,point(a+2,b+2));
                    }
                } else {
                    let split=[x>0 && fine[k-1],z+1<W && fine[k+W],x+1<W && fine[k+1],z>0 && fine[k-W]];
                    let corner=[point(u,v),point(u,v+4),point(u+4,v+4),point(u+4,v)];
                    let [a,b,c,d]=corner;
                    if !split.contains(&true) {push(a,b,d);push(d,b,c);continue;}
                    let mid=[point(u,v+2),point(u+2,v+4),point(u+4,v+2),point(u+2,v)];
                    let centre=point(u+2,v+2);
                    for i in 0..4 {
                        let (p,q)=(corner[i],corner[(i+1)%4]);
                        if split[i]{push(p,mid[i],centre);push(mid[i],q,centre);}
                        else{push(p,q,centre);}
                    }
                }
            }
        }
    }
    fn buildings(&self)''')
rep('trace.rs','''        self.fit(device_cap(d));
        let terrain=Rays::build(d,q,&self.terrain)?;
        self.terrain=Vec::new();
        let total = self.buildings();
        eprintln!("A1 RT detail levels {:?} · relief {} · target {}",self.classes.each_ref().map(Store::len),terrain.triangles(),device_cap(d));''','''        self.fit(self.cap);
        let count=self.terrain.len()/3;
        let total=self.buildings();
        if count+total>self.cap{return Err(format!("mandatory RT geometry {} exceeds budget {}",count+total,self.cap));}
        // Release the CPU staging vector before allocating the AS scratch.
        let positions=super::render::buffer(d,bytemuck::cast_slice(&self.terrain)).ok_or("relief buffer allocation")?;
        drop(self.terrain);
        let terrain=Rays::build_buffer(d,q,positions,count)?;
        eprintln!("A1 RT detail levels {:?} · relief {} · target {}",self.classes.each_ref().map(Store::len),terrain.triangles(),self.cap);''')
rep('trace.rs','    let obj = d as *const DeviceRef as *mut Object;','''    let cap = if super::mobile_profile() { MOBILE_CAP } else { DESKTOP_CAP };
    let obj = d as *const DeviceRef as *mut Object;''')
rep('trace.rs','return CAP / 2;', 'return cap;')
rep('trace.rs','.clamp(TERRAIN_RESERVE + 500_000, CAP)', '.clamp(MOBILE_CAP, cap)')
rep('scene.rs','can_trace.then(TraceBuilder::default)','can_trace.then(||TraceBuilder::new(d))')
append('mod.rs','''
/// Exercise the iOS scene budget and cloud sample count in host GPU tests.
/// Production builds always use their compiled target.
fn mobile_profile()->bool{
 #[cfg(test)]
 if std::env::var_os("SKYARC_MOBILE_BUDGET").is_some(){return true;}
 cfg!(target_os="ios")
}
''')
rep('frame.rs','u8::from(cfg!(target_os = "ios"))','u8::from(super::mobile_profile())')
rep('scene.rs','let mirror=size.map(|n|n.div_ceil(if size[0]>2000{3}else{2}));','let mirror=mirror_size(size);')
rep('scene.rs','impl Targets {','''/// Avoid the former 1/2 to 1/3 discontinuity at 2000 px. A larger
/// input must never make the reflection coarser at the same aspect.
fn mirror_size(size:[u32;2])->[u32;2]{
    let longest=size[0].max(size[1]).max(3072);
    size.map(|n|(n*1536).div_ceil(longest).max(1))
}
impl Targets {''')
append('scene.rs','''
#[test]
fn mirrors_scale_monotonically(){
 assert_eq!(mirror_size([1536,960]),[768,480]);
 assert_eq!(mirror_size([2112,1320]),[1056,660]);
 assert_eq!(mirror_size([2560,4096]),[960,1536]);
 let mut last=0;
 for n in 1..=8192{
  let current=mirror_size([n,n])[0];
  assert!(current>=last && current<=1536);
  last=current;
 }
}
''')
rep('scene.rs','let height=heights[(i/side*world::NODES+i%side)*2].max(0.);\n let p=Vec3::new((i%side) as f32*32.-world::SPAN,height,(i/side) as f32*32.-world::SPAN);','''let x=(i%side) as f32*32.-world::SPAN;
 let z=(i/side) as f32*32.-world::SPAN;
 let height=heights[(i/side*world::NODES+i%side)*2].max(0.).max(sky_world::water(x as f64,z as f64) as f32);
 let p=Vec3::new(x,height,z);''')
rep('../world.rs','if bake == lighting::Bake::Sunset {\n            // Split','if bake == lighting::Bake::Sunset || (cfg!(feature="apple-native") && bake == lighting::Bake::Survey && atlas.is_some()) {\n            // Split')
rep('../world.rs','let sun = bake.direction(false);\n            let vertex','let sun = lighting::Bake::Sunset.direction(false);\n            let vertex')
rep('../../native_shaders.rs','"if v.c.w<=-1. && !sunset()"','"if v.c.w<=-1. && sunset()"')
rep('ui.rs','SKYARC   /   APPLE     163','SKYARC   /   APPLE  A1   163')
