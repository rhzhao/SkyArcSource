"""Isolate three aircraft rollouts in a test-only copy of the release.
Allocate T01..T14 per surface. Do not mix these with any numbered flight.
"""
from pathlib import Path
import shutil, sys
root=Path(sys.argv[1]).resolve()
assert root.name=='lab207' and 'Diagnostics' in root.parts and not root.exists()
shutil.copytree(root.parent/'lab202',root,symlinks=True,ignore=shutil.ignore_patterns('candidate.metal','dbg_tmp.rs','landing.rs'))
for path in ('graphics/src','graphics/shaders','graphics/native_shaders.rs','crates/sky-sim/src','platform/Apple/build-native.sh','platform/Apple/duo-flight.py','bench/render024/roll.rs','bench/render024/roll_review.rs','bench/render024/edges.rs'):
    p=Path(path)
    (root/p).parent.mkdir(exist_ok=True,parents=True)
    if p.is_dir():shutil.copytree(p,root/p,dirs_exist_ok=True)
    else:shutil.copy2(p,root/p)
def change(path,a,b):
    p=root/path
    s=p.read_text()
    assert s.count(a)==1,(path,a)
    p.write_text(s.replace(a,b))
change('platform/Apple/build-native.sh','CFBundleVersion="208"','CFBundleVersion="207"')
change('graphics/src/session.rs','#[cfg(all(test, feature = "apple-native", target_os = "macos"))]\ninclude!("../../bench/render024/roll.rs");','include!("../../bench/render024/roll.rs");')
change('graphics/src/apple/trial.rs','''            route::fly(s, i, t);
            self.pose = route::at(i, t);
            self.local = t;''','''            let lane = std::env::args().find_map(|a| a.strip_prefix("--touchdown=").and_then(|v| v.parse::<usize>().ok())).unwrap();
            assert!(self.period==1 && (self.photos || self.diagnostic));
            let x = [1160.,1276.,1233.][lane];
            let ticks = [1,13,21,25,29,33,41,53,73,97,121,157,237,4800][i];
            *s=Session::touchdown_sample(x,ticks);
            let a=s.sample();
            let (heading,pitch,roll)=a.q.to_euler(glam::EulerRot::YXZ);
            self.pose=route::Pose{p:a.p,v:a.v,q:a.q,bank:-roll.to_degrees(),
                pitch:-pitch.to_degrees(),yaw:-heading.to_degrees()};
            self.local=a.time;
            let f=s.cur();
            if i==13 {assert_eq!(f.end,sky_sim::End::Landed);}
            eprintln!("Touchdown T{:02} tick={} speed={:.3} agl={:.4} ground={} nose={:.4} left={:.4} right={:.4} end={:?}",
              i+1,f.tick,a.v.length(),a.power[3],f.state[27],a.wheel[0],a.wheel[1],a.wheel[2],f.end);''')
change('graphics/src/apple/trial.rs','self.id,v.period,LEGS[i].name,LEGS[i].city as u8,self.local', 'self.id,v.period,"Touchdown",0,self.local')
change('graphics/src/apple/mod.rs','|t| t.pose.camera(w / h)','''|_| {
                    let eye=Vec3::new(22.,3.2,-3.);
                    (eye,Mat4::perspective_infinite_reverse_rh(43f32.to_radians(),w/h,0.55)
                       *Mat4::look_at_rh(eye, Vec3::new(0.,-0.35,0.),Vec3::Y))
                }''')
path='platform/Apple/duo-flight.py'
change(path,'import argparse','import argparse\nimport os\nLANE=int(os.environ["LANE"])\nassert 0<=LANE<=2')
change(path,"    if opts.photo_weather:\n        args",'''    args.append(f'--touchdown={LANE}')
    if opts.photo_weather:
        args''')
change(path,"    run = f'{opts.mode}-","    assert build==207 and opts.mode in ('photos','stages') and opts.period==1 and not opts.shot\n    run = f'touch-{opts.mode}-")
change(path,'dict(build=build, mode=', 'dict(landing=True, lane=LANE,build=build, mode=')
