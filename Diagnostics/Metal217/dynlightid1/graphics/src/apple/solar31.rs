// SS07: interval proof for only the native city sunlight ray. No point sampling.
// Created with the same point buffer as the acceleration structure, never shared between
// scenes. Unknown cells, unmodelled light directions and any failed build use hardware.
// Allocation includes just the two fixed day / low-sun profiles.
use crate::period::TimeOfDay;
use glam::{DVec3,Vec3};
use metal::{Buffer,DeviceRef};
use super::super::render::{shared,buffer};
type V = [f32; 3];
type Bin = [f32; 2];  // upper bound of every caster, lower bound for one full-cover caster
const EMPTY: Bin = [-100000., -100000.];
const HEAD: usize = 8;
const PAD: f64 = 0.050;  // world metres, incl. dot and binning error up to 32 km
const BAD: f64 = 32768.;
const SHARDS: usize = 1024;
pub(super) struct Solar {
    pub(super) data: Buffer,
    pub(super) audit: Option<Buffer>,
}

#[derive(Clone, Copy)]
struct View {
    grid: [usize;2],
    dx:f64,dy:f64,
    // Projections use exactly the f32 coefficients installed in the shader.
    u:DVec3,v:DVec3,d:DVec3, u0:f64,v0:f64, s:Vec3,
}
impl View {
    fn new(s:Vec3, grid:[usize;2], dx:f32,dy:f32) -> Self {
        let u=(Vec3::Y.cross(s)).normalize().as_dvec3();
        let v=s.cross(u.as_vec3()).as_dvec3();
        // Domain centroid of the permanent Kovik atlas. Cameras never participate.
        use sky_world::kovik::{W,H,X,Z};
        let c=DVec3::new((X as f64)+8.*(W-1) as f64,96.,(Z as f64)+8.*(H-1) as f64);
        Self{grid,dx:dx as f64,dy:dy as f64,u,v,d:s.as_dvec3(),s,
            u0:((c.dot(u)-(grid[0] as f64)*0.5*dx as f64) as f32) as f64,
            v0:((c.dot(v)-(grid[1] as f64)*0.5*dy as f64) as f32) as f64}
    }
    fn heading(&self, base:usize) -> [Bin;HEAD] {
        let mut a=[0f32;HEAD*2];
        a[0..3].copy_from_slice(&self.s.to_array());a[3]=base as f32;
        a[4..7].copy_from_slice(&self.u.as_vec3().to_array());a[7]=self.u0 as f32;
        a[8..11].copy_from_slice(&self.v.as_vec3().to_array());a[11]=self.v0 as f32;
        a[12]=self.grid[0] as f32;a[13]=self.grid[1] as f32;
        a[14]=self.dx as f32;a[15]=self.dy as f32;
        bytemuck::cast(a)
    }
    #[inline(always)]
    fn project(&self,a:V)->DVec3 {
        let p=Vec3::from_array(a).as_dvec3();
        DVec3::new((self.u.dot(p)-self.u0)/self.dx,(self.v.dot(p)-self.v0)/self.dy,self.d.dot(p))
    }
    fn raster(&self,src:&[V],dst:&mut [Bin])->Option<usize> {
        let [w,h]=self.grid;
        if dst.len()!=w*h || src.len()%3!=0 {return None;}
        let rx=PAD/self.dx; let ry=PAD/self.dy;
        let mut visits=0usize;
        for t in src.chunks_exact(3) {
            let a=self.project(t[0]); let b=self.project(t[1]); let c=self.project(t[2]);
            let lo=a.min(b).min(c); let hi=a.max(b).max(c);
            if hi.x < -rx || hi.y < -ry || lo.x>= w as f64+rx || lo.y >= h as f64+ry {continue;}
            let x0=(lo.x-rx).floor().max(0.) as usize;
            let x1=((hi.x+rx).floor() as usize+1).min(w);
            let y0=(lo.y-ry).floor().max(0.) as usize;
            let y1=((hi.y+ry).floor() as usize+1).min(h);
            if x0>=x1 || y0>=y1 { continue; }
            visits=visits.checked_add((x1-x0)*(y1-y0))?;
            if visits>350_000_000 { return None; }
            let ab=b-a;let ac=c-a;
            let normal=ab.cross(ac);
            let area=normal.z;
            let stable=area.abs()>0.00001*normal.length().max(1.);
            let sign=area.signum();
            // The signed, unnormalised half-plane extrema over an expanded cell.
            // A degenerate or grazing face can widen the uncertain range, never
            // certify occlusion. No small projected triangle is discarded.
            let edge=|p:DVec3,q:DVec3| {
                let x=sign*(p.y-q.y);let y=sign*(q.x-p.x);
                let extent=x.abs()*(0.5+rx)+y.abs()*(0.5+ry)+1e-6;
                (x,y,-x*p.x-y*p.y,extent)
            };
            let e0=edge(a,b);let e1=edge(b,c);let e2=edge(c,a);
            let (gx,gy)=if stable{(-normal.x/area,-normal.y/area)}else{(0.,0.)};
            let radius=gx.abs()*(0.5+rx)+gy.abs()*(0.5+ry)+PAD;
            let high=hi.z+PAD;let low=lo.z-PAD;
            for j in y0..y1 {
                let y=j as f64+0.5;
                let row=&mut dst[j*w+x0..j*w+x1];
                for (i,val) in row.iter_mut().enumerate() {
                    let x=(x0+i) as f64+0.5;
                    let mut maximum=high;
                    if stable {
                        let aa=e0.0*x+e0.1*y+e0.2;
                        let bb=e1.0*x+e1.1*y+e1.2;
                        let cc=e2.0*x+e2.1*y+e2.2;
                        if aa< -e0.3 || bb< -e1.3 || cc< -e2.3 { continue; }
                        let z=a.z+gx*(x-a.x)+gy*(y-a.y);
                        maximum=maximum.min(z+radius);
                        if aa>e0.3 && bb>e1.3 && cc>e2.3 && area.abs()>0.001 {
                            val[1]=val[1].max(low.max(z-radius) as f32);
                        }
                    }
                    val[0]=val[0].max(maximum as f32);
                }
            }
        }
        Some(visits)
    }
}
fn table(points:&[V], mode:&str)->Option<Vec<Bin>>{
    if points.is_empty()||points.len()%3!=0||!points.iter().flatten().all(|x| x.is_finite()&&(*x as f64).abs()<=BAD){
        return None;
    }
    let (day,low)=match mode{
        "coarse" => (View::new(TimeOfDay::Day.sun(),[1024,1024],4.,4.),View::new(TimeOfDay::Dusk.sun(),[1536,512],2.,2.)),
        "fine" => (View::new(TimeOfDay::Day.sun(),[3072,2048],1.,1.),View::new(TimeOfDay::Dusk.sun(),[4096,1536],0.75,0.5)),
        "1" => (View::new(TimeOfDay::Day.sun(),[2048,2048],2.,2.),View::new(TimeOfDay::Dusk.sun(),[3072,1024],1.,1.)),
        _=>return None,
    };
    let offset=2*HEAD; let split=day.grid[0]*day.grid[1];
    let count=offset+split+low.grid[0]*low.grid[1];
    assert!(count<(1<<24));
    let mut a=Vec::new();a.try_reserve_exact(count).ok()?;a.resize(count,EMPTY);
    let (left,right)=a[offset..].split_at_mut(split);
    let visits=std::thread::scope(|scope|{
        let b=std::thread::Builder::new().spawn_scoped(scope,||low.raster(points,right));
        (day.raster(points,left),b.ok().and_then(|t|t.join().ok()).flatten())
    });
    eprintln!("SS07 intersections of cell boxes {:?} {:?}",visits.0?,visits.1?);
    a[..HEAD].copy_from_slice(&day.heading(offset));
    a[HEAD..offset].copy_from_slice(&low.heading(offset+split));
    Some(a)
}

pub(super) struct Pending{cpu:Vec<Bin>,casters:usize,build_ms:f64,mode:String}
pub(super) fn prepare(points:&[V])->Option<Pending>{
    let mode=std::env::var("SS07").ok()?;
    if !matches!(mode.as_str(),"1"|"coarse"|"fine"){return None;}
    if std::env::var("SS07_FAIL").as_deref()==Ok("prepare"){return None;}
    let start=std::time::Instant::now();
    let cpu=table(points,&mode)?;
    let build_ms=start.elapsed().as_secs_f64()*1000.;
    Some(Pending{cpu,casters:points.len()/3,mode,build_ms})
}
impl Pending {
    pub(super) fn upload(self,d:&DeviceRef)->Option<Solar>{
        let begin=std::time::Instant::now();
        let injected=std::env::var("SS07_FAIL").unwrap_or_default();
        if injected=="upload"{return None;}
        let data=buffer(d,bytemuck::cast_slice(&self.cpu))?;
        let audit=if std::env::var("SS07_AUDIT").as_deref()==Ok("1"){
            if injected=="audit"{return None;}
            Some(shared(d,(SHARDS*8*4) as u64).ok()?)
        }else{None};
        eprintln!("SS07 ready=true mode={} bytes={} ms={:.5} casters={} gpu_upload_ms={:.5}",self.mode,data.length(),self.build_ms,self.casters,begin.elapsed().as_secs_f64()*1000.);
        Some(Solar{data,audit})
    }
}
impl Solar {
    pub(super) fn snapshot(&self)->u64 {
        // Snapshot is immutable after upload, before submission to an encoder.
        use std::hash::Hasher;
        let data=unsafe{std::slice::from_raw_parts(self.data.contents().cast::<u8>(),self.data.length() as usize)};
        let mut h=std::collections::hash_map::DefaultHasher::new();h.write(data);h.finish()
    }
    // Diagnostic context only. Each caller drains its sole command buffer before
    // reading. No counter is ever on the timing path.
    pub(super) fn drain(&self)->[u64;8]{
        let mut out=[0u64;8];let Some(buf)=&self.audit else{return out;};
        let bins=unsafe{std::slice::from_raw_parts(buf.contents().cast::<[u32;8]>(),SHARDS)};
        for row in bins {for (a,x) in out.iter_mut().zip(row){*a+=*x as u64;}}
        out
    }
    pub(super) fn clear(&self){
        let Some(buf)=&self.audit else{return;};
        unsafe{std::ptr::write_bytes(buf.contents().cast::<u32>(),0,SHARDS*8)}
    }
}
#[test]
fn ss07_guard() {
    assert!(table(&[[0.;3];3],"0").is_none());
    for val in [32769.,f32::INFINITY,f32::NAN,-600000.] {
        assert!(table(&[[val,0.,0.];3],"1").is_none());
    }
    let v=View{grid:[8,8],u:DVec3::X,v:DVec3::Y,d:DVec3::Z,s:Vec3::Z,u0:0.,v0:0.,dx:1.,dy:1.};
    let mut dst=[EMPTY;64];
    assert_eq!(v.raster(&[[0.0,0.,4.],[8.,0.,12.],[0.,8.,4.]],&mut dst),Some(64));
    assert!(dst[9][0]>6. && dst[9][1]<5. && dst[9][1]>4.);
    assert!(dst[7][0]>11. && dst[7][1]==EMPTY[1]);
    assert_eq!(dst[63],EMPTY);
    // Exactly grazing wall never certifies shadow, both adjacent cells uncertain.
    v.raster(&[[6.,5.,20.],[6.,8.,21.],[6.,6.,24.]],&mut dst).unwrap();
    for i in [5,6] {assert_eq!(dst[7*8+i],[24.05,EMPTY[1]]);}
}
