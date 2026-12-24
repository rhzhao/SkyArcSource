"""Trace the two varying pixels in image 49. Run after window_light.py on a test-only copy."""
from pathlib import Path
import os,sys,hashlib,re
src=Path(sys.argv[1])
assert src.parent.name=='fallback-proof' and src.name=='src'
p=src/'graphics/src/apple'
out=src.parent
s=(Path(os.environ["Y"])/"ship5/variants/N.metal").read_text()
assert hashlib.sha256(s.encode()).hexdigest()=='70652b933c071b2799e005badb272dab45c07387d7f95b3ce127912090ee00d4'
def sub(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
sub('using metal::uint;', '''using metal::uint;
struct Observed { metal::atomic_uint count; metal::float4 rows[512]; };''')
for name,count in [('night_scene',2),('hills',4),('landscape',5)]:
    s,k=re.subn(' = '+name+r'\(', ' = '+name+'(probe, ',s)
    assert k==count,(name,k)
    sub(' '+name+'(\n', ' '+name+'(device Observed& probe,\n')
for name in ['ridge_fs','mirror_ridge_fs','mirror_land_fs','land_fs','facade_fs','facade_clip_fs','terrain_fs']:
    sub('fragment '+name+'Output '+name+'(\n','fragment '+name+'Output '+name+'(\n  device Observed& probe [[buffer(12)]],\n')
tag='        float strength = (0.14 + (0.68 * metal::pow(1.0 - _e256, 3.0)))'
# Reproduce the ID of the nearest city hit with the same single-ray intersector.
anchor='        if (_e305.d >= 850.0) {'
sub(anchor,'''        uint px_020=uint(s_20.clip.x),py_020=uint(s_20.clip.y);
        bool focus020=(px_020==1349 && py_020==942)||(px_020==1348 && py_020==949);
        uint key020=512;
        if (focus020) {
            uint slot020=metal::atomic_fetch_add_explicit(&probe.count,1u,metal::memory_order_relaxed);
            if (slot020<64u) {
                key020=slot020*8u;
                auto raw020=nativeHit(p_58+metal::float3(0,0.05,0),ray_11,850.0,0.11,nativeScene);
                probe.rows[key020]=metal::float4(px_020,py_020,s_20.part,k_8);
                probe.rows[key020+1u]=metal::float4(p_58,fp_16);
                probe.rows[key020+2u]=metal::float4(ray_11,_e305.d);
                probe.rows[key020+3u]=metal::float4(_e305.face,raw020.y);
                probe.rows[key020+4u]=_e305.color;
                probe.rows[key020+5u]=metal::float4(0);
                probe.rows[key020+6u]=metal::float4(0);
                probe.rows[key020+7u]=metal::float4(raw020.x,range_1,strength,_e256);
            }
        }
'''+anchor)
anchor='        metal::float3 glow_1 = _e327'
sub(anchor,'''        if (key020<512u) {
            probe.rows[key020+5u]=metal::float4(_e325,0);
            probe.rows[key020+6u]=metal::float4(_e327,0);
        }
'''+anchor)
(out/'record.metal').write_text(s)
path=p/'scene.rs'
s=path.read_text()
if 'pub tap020:' not in s:
    sub('pub(super) struct Scene {','pub(super) struct Scene {\n    pub tap020: Buffer,')
    sub('        Ok(Self {','        Ok(Self {\n            tap020:d.new_buffer(16384,MTLResourceOptions::StorageModeShared),')
    for view in ['u','rev']:
        tag='self.bind(e, &'+view+', t);'
        sub(tag,tag+'\n        e.set_fragment_buffer(12,Some(&self.tap020),0);')
    path.write_text(s)
path=p/'review.rs'
s=path.read_text().split('// Ray observer 020')[0]
s+='''// Ray observer 020
#[test]
#[ignore="Measure the selected ray independent of process-local Metal state"]
fn observe_ray_020() {
    use super::{route,pipeline::Programs};
    use std::{fs,io::Write};
    let out=std::path::PathBuf::from(std::env::var_os("SKYARC_DOCK").unwrap());
    let alt=fs::read_to_string(out.parent().unwrap().join("record.metal")).unwrap();
    fs::create_dir(&out).unwrap();
    let mut file=fs::File::create(out.join("rays.csv")).unwrap();
    writeln!(file,"weather,frame,x,y,part,k,px,py,pz,fp,rx,ry,rz,dist,nx,ny,nz,triangle,r,g,b,material,roomR,roomG,roomB,pad0,lampR,lampG,lampB,pad1,query_dist,range,weight,nv").unwrap();
    objc::rc::autoreleasepool(|| {
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        scene.use_reference();
        let targets=Targets::new(&d,[1536,1081]).unwrap();
        let mut normal=Programs::experiment(&d,include_str!(concat!(env!("OUT_DIR"),"/nocturnal.metal"))).unwrap();
        let mut observe=Programs::experiment(&d,&alt).unwrap();
        let leg=6;
        let tm=route::LEGS[leg].photo;
        let (eye,vp)=route::at(leg,tm).camera(1536./1081.);
        for weather in 0..3 {
            let mut flight=Session::new(10,true);
            flight.set_weather(weather);
            route::fly(&mut flight,leg,tm);
            let v=View{eye,vp,pose:flight.sample(),camera:0,period:3,quality:1,preview:false,map:false,rays:true};
            for i in 0..5 {
                let index=weather as u32 * 10+i;
                let p=scene.tap020.contents() as *mut u32;
                unsafe {p.write(0);}
                let lib=if i==2 || i==3 {&mut observe} else {&mut normal};
                scene.swap_experiment(lib);
                objc::rc::autoreleasepool(|| {
                    let cmd=q.new_command_buffer();
                    scene.encode(&d,cmd,&targets,&v,Some(&flight),true);
                    assert!(!scene.streaming());
                    let c=SampledFrame::take(&d,cmd,&targets,&out,49,index);
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                    c.save();
                });
                scene.swap_experiment(lib);
                let n=unsafe {p.read()} as usize;
                assert!(n<=64);
                if i==2 || i==3 {assert!(n>0);}else{assert_eq!(n,0);}
                for j in 0..n {
                    let rec=unsafe{std::slice::from_raw_parts(p.add(4+j*32) as *const f32,32)};
                    write!(file,"{weather},{index}").unwrap();
                    for x in rec { write!(file,",{x}").unwrap(); }
                    writeln!(file).unwrap();
                }
            }
        }
    });
}
'''
path.write_text(s)
