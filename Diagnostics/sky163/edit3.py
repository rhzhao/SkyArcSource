exec(open('/tmp/sky163/edit2.py').read().split('for n in ')[0])
n='trace.rs'
cut(n,'//! `TraceBuilder`','//! Excluded:', '''//! Keep architecture and relief in separate Metal acceleration structures.
//! The height survey can reflect mountains without casting the coarse mesh's
//! shadow over the detailed ground beneath it. Buildings carry linear RGB
//! and an exactly representable normal/material key at buffer 3. Coral
//! preserves its own colour and uses -1. Independent aircraft models are
//! queried in model space, including the moving tails and landing gear.
//!
''')
rep(n,'/// Hard triangle ceilings', '/// Targets for trimming optional reflectors')
rep(n,'    terrain: Store,','    terrain: Vec<[f32;3]>,')
rep(n,'            terrain: Store::default(),','            terrain: Vec::new(),')
cut(n,'pub(super) struct Trace {','impl TraceBuilder {','''pub(super) struct Trace {
    rays:Rays,
    terrain:Rays,
    surfaces:Buffer,
    aircraft:[Vehicle;2],
}

struct Vehicle {
    rays:Rays,
    paint:Buffer,
}
impl Vehicle {
    fn new(d:&DeviceRef,q:&metal::CommandQueueRef,m:&Mesh)->Result<Self,String>{
        let mut store=Store::default();
        for tri in m.indices.chunks_exact(3){
            let Some(v)=corners(m,tri) else{continue;};
            let Some(p)=solid(&v) else{continue;};
            let part=v[0].part as usize;
            let group=match part{
                15=>1+usize::from(p[0].x>0.),
                0..=2|9|14|20=>0,
                3..=8=>part,
                _=>continue,
            };
            // Bound each local query to the enclosing sphere. Separating
            // rigid groups by 64 m keeps all nine in a single Metal BLAS.
            let shift=Vec3::X*(group as f32*64.);
            let rgb=if part==2{Vec3::new(0.034,0.096,0.155)}else{
                (v.iter().map(|v|Vec3::from_slice(&v.paint)).sum::<Vec3>()/3.).max(Vec3::ZERO).powf(1.78)
            };
            let face=(p[1]-p[0]).cross(p[2]-p[0]);
            store.push(p.map(|a|a+shift),rgb.extend(encode_face(face,0.)).to_array());
        }
        let rays=Rays::build(d,q,&store.points)?;
        let paint=super::render::buffer(d,bytemuck::cast_slice(&store.surfaces)).ok_or("vehicle material allocation")?;
        Ok(Self{rays,paint})
    }
}

impl Trace {
    pub fn bind(&self,enc:&RenderCommandEncoderRef,quad:bool){
        self.rays.bind(enc,2);
        enc.set_fragment_buffer(SURFACE_INDEX,Some(&self.surfaces),0);
        self.terrain.bind(enc,5);
        let plane=&self.aircraft[quad as usize];
        plane.rays.bind(enc,6);
        enc.set_fragment_buffer(7,Some(&plane.paint),0);
    }
    pub fn triangles(&self)->usize{self.rays.triangles()+self.terrain.triangles()}
    pub fn sizes(&self,block_count:usize,quad:bool)->[u32;3]{
        [block_count,self.rays.triangles(),self.aircraft[quad as usize].rays.triangles()].map(|n|n as u32*16)
    }
}

''')
rep(n,'        self.terrain.points.reserve(m.indices.len());\n        self.terrain.surfaces.reserve(m.indices.len() / 3);','        self.terrain.reserve(m.indices.len());')
rep(n,'            self.terrain.push(p, if rock(v[0].part) { rock_surface(&v,p) } else { terrain_surface(&v, p) });','''            if rock(v[0].part) {self.classes[0].push(p,rock_surface(&v,p));}
            else {self.terrain.extend(p.map(|a|a.to_array()));}''')
rep(n,'if self.terrain.len() > 0 {\n            self.terrain.len()', 'if !self.terrain.is_empty() {\n            self.terrain.len()/3')
rep(n,'q: &metal::CommandQueueRef) -> Result<Trace, String>', 'q: &metal::CommandQueueRef,proxy:&Mesh,drone:&Mesh) -> Result<Trace, String>')
rep(n,'let total = self.buildings() + self.terrain.len();','''let terrain=Rays::build(d,q,&self.terrain)?;
        self.terrain=Vec::new();
        let total = self.buildings();
        eprintln!("A1 RT detail levels {:?} · relief {} · target {}",self.classes.each_ref().map(Store::len),terrain.triangles(),device_cap(d));''')
rep(n,'if total > u32::MAX as usize {','if total > (1<<24) {')
rep(n,'self.classes.iter_mut().chain(std::iter::once(&mut self.terrain))','self.classes.iter_mut()')
rep(n,'Ok(Trace { rays, surfaces, triangles: total })','''let aircraft=[Vehicle::new(d,q,proxy)?,Vehicle::new(d,q,drone)?];
        Ok(Trace { rays, terrain,surfaces,aircraft })''')
n='ray.rs'
cut(n,'/// Fragment buffer index','/// Owns the','')
rep(n,'fn bind(&self, encoder: &RenderCommandEncoderRef)','fn bind(&self, encoder: &RenderCommandEncoderRef,slot:u64)')
rep(n,'set_fragment_acceleration_structure(BIND_INDEX','set_fragment_acceleration_structure(slot')
rep(n,'    #[allow(dead_code)]\n','')
rep(n,'#[allow(dead_code)]\n','')
n='scene.rs'
rep(n,'let proxy=Geometry::upload(d,world::aircraft_proxy(&outfit))?;', 'let airframe=world::aircraft_proxy(&outfit);let drone=world::quad::model();')
rep(n,'.finish(d,q)?;', '.finish(d,q,&airframe,&drone)?;')
rep(n,'?,proxy,','?,proxy: Geometry::upload(d,airframe)?,')
rep(n,'drone:Geometry::upload(d,world::quad::model())?', 'drone:Geometry::upload(d,drone)?')
cut(n,' if let Some((_,accel))=', ' fn traffic(',''' self.bind_rays(e,u);
 }
 fn bind_rays(&self,e:&Encoder,u:&Uniforms){
 let mut sizes=[self.block_count as u32*16,0,0];
 if let Some((_,accel))=self.rt.as_ref().filter(|_|u.optics[0]>0.5){
 let quad=u.flap[3]>0.5;
 accel.bind(e,quad);
 sizes=accel.sizes(self.block_count,quad);
 }
 // Naga's buffer size table follows the original runtime array declarations.
 e.set_fragment_bytes(20,12,sizes.as_ptr().cast());e.set_vertex_bytes(20,12,sizes.as_ptr().cast());
 }
''')
rep(n,'send(e,&u);e.set_render_pipeline_state(&pipes.shadow);\n proxy.draw(e,0..end);e.end_encoding();','''send(e,&u);
 if let Some(solar)=&pipes.solar{self.bind_rays(e,&u);triangle(e,solar,3);}
 else{e.set_render_pipeline_state(&pipes.shadow);proxy.draw(e,0..end);}
 e.end_encoding();''')
n='pipeline.rs'
rep(n,'fs!="leaf_fs"','!matches!(fs,"leaf_fs"|"solar_depth")')
rep(n,'pub shadow:Pipe,','pub shadow:Pipe,pub solar:Option<Pipe>,')
rep(n,'shadow:pipe("shadow_vs","")?,','shadow:pipe("shadow_vs","")?,solar:rt.then(||pipe("sky_vs","solar_depth")).transpose()?,')
n='../../native_shaders.rs'
rep(n,' @group(0) @binding(11) var<storage,read> surfaceColors:array<vec4f>;',''' @group(0) @binding(11) var<storage,read> surfaceColors:array<vec4f>;
 @group(0) @binding(12) var<uniform> nativeRelief:vec4f;
 @group(0) @binding(13) var<uniform> nativeVehicle:vec4f;
 @group(0) @binding(14) var<storage,read> vehicleColors:array<vec4f>;
 fn reliefHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return nativeRelief.xy;}
 fn airHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return nativeVehicle.xy;}
 fn vehiclePaint(index:f32)->vec4f{return vehicleColors[u32(index)];}''')
rep(n,' fn material(index:f32)->vec4f{return vec4f(0.);}', ''' fn material(index:f32)->vec4f{return vec4f(0.);}
 fn reliefHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}
 fn airHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}
 fn vehiclePaint(index:f32)->vec4f{return vec4f(0.);}''')
rep(n,' source.push_str(include_str!("src/apple/lighting.wgsl"));',''' // Reuse the exact pose and material equations. Every local-space
 // intersection is supplied by the aircraft acceleration structure.
 if rt{source.push_str(section(&sun,"@fragment fn solar_depth(","// A local receiver").replace("best=flight_hit(id,a,b,b,best,false);","best=air_intersection(id,a,b,b,best,true);").as_str());}
 source.push_str(section(&reflections,"fn flying(","// Traverse the actual elevation").replace("best=flight_hit(id,a,b,l,best,false);","best=air_intersection(id,a,b,l,best,false);").as_str());
 source.push_str(include_str!("src/apple/lighting.wgsl"));''')
rep(n,'   "blocks"=>dest.buffer=Some(4),','''   "blocks"=>dest.buffer=Some(4),
   "nativeRelief"=>dest.buffer=Some(5),
   "nativeVehicle"=>dest.buffer=Some(6),
   "vehicleColors"=>dest.buffer=Some(7),''')
cut(n,'  assert!(out.contains("constant metal::float4& nativeScene"));','  out.insert_str(0,','''  for (symbol,query) in [("nativeScene","nativeHit"),("nativeRelief","reliefHit"),("nativeVehicle","airHit")]{
   let ty=format!("constant metal::float4& {symbol}");
   assert!(out.contains(&ty),"native argument {symbol} was removed");
   out=out.replace(&ty,&format!("metal::raytracing::primitive_acceleration_structure {symbol}"));
   let start=out.find(&format!(" {query}(")).unwrap();
   let body=start+out[start..].find('{').unwrap()+1;
   let end=body+out[body..].find('}').unwrap();
   out.replace_range(body..end,&include_str!("src/apple/intersection.metal").replace("nativeScene",symbol));
  }
''')
n='lighting.wgsl'
cut(n,'fn scene_ray(', 'fn terrainReturn(','''// Bound each transformed aircraft ray to the local model before entering
// its submesh in the packed Metal structure. Roll and gear transforms
// come from the same code as Dev's solar pass.
fn air_intersection(id:u32,o:vec3f,r:vec3f,sun:vec3f,best:Bounce,depthOnly:bool)->Bounce{
 if g.flap.w>.5 && id>0u {return best;}
 let center=-dot(o,r)/max(dot(r,r),.00001);
 let start=max(0.,center-15.);
 let span=min(center+15.,best.d)-start;
 if span<=.035 {return best;}
 let group=select(id,id-5u,id>=8u);
 let h=airHit(o+r*start+vec3f(f32(group)*64.,0.,0.),r,span,.035);
 if h.y<0. {return best;}
 let d=start+h.x;
 if depthOnly{return Bounce(d,vec3f(0.),1.);}
 let data=vehiclePaint(h.y);
 let n=surface_hit(d,r,data).face;
 let paint=data.rgb;
 let edge=pow(1.-sat(-dot(r,n)),4.);
 let gloss=pow(sat(dot(reflect(r,n),sun)),76.);
 var color=paint*(vec3f(.19,.245,.31)+sunColor()*sat(dot(n,sun)))+horizon()*(.046+.27*edge)+sunColor()*gloss;
 color+=paint*vec3f(.047,.098,.135)*sat(-n.y)+vec3f(.009,.023,.032);
 if id==0u{
    let p=o+r*d;
    let radial=max(abs(abs(p.x)-.925),abs(p.y)*2.78);
    if p.z>6.29 && p.z<6.81 && radial<.66 {color+=vec3f(1.,.237,.046)*(2.15*g.power.z);}
 }
 return Bounce(d,color,1.);
}
fn scene_ray(p:vec3f,r:vec3f,fp:f32,dist:f32,water:bool)->Bounce{
 var hit=Bounce(12600.,vec3f(0.),0.);
 if g.optics.x<.5{return hit;}
 if g.canopy_origin.z<.5 {hit=flying(p,r,hit);}
 let reach=mix(500.,1100.,1.-smoothstep(650.,2450.,dist));
 if !water || abs(p.z)<7750. {
    let limit=min(reach,hit.d);
    let b=city_ray(p,r,limit);
    if b.d<limit {
       hit=Bounce(b.d,building_light(p,r,b,fp,dist),1.-smoothstep(.80*reach,reach,b.d));
    }
 }
 if r.y<=.78 && (!water || r.y>0.) && hit.d>6. {
    let t=reliefHit(p,r,hit.d,6.);
    if t.y>=0. && (!water || p.y+t.x*r.y>p.y+.26) {hit=terrainReturn(p,r,t.x,water);}
 }
 let extinction=select(.000035,3.912/max(1.,g.atmosphere.x),g.atmosphere.x>0.);
 hit.weight*=exp(-hit.d*extinction);
 return hit;
}
''')
