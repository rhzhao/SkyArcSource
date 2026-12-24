// Included in the diagnostic clone only. No production CLI or pipeline changes.
thread_local! {pub(super) static ACTIVE211: std::cell::Cell<&'static str> = const {std::cell::Cell::new("")};}

#[test]
#[ignore]
fn generate_211() {
    let list = ["waves","common","radiance","grove","city_rays","reflections","sun",
        "district","vapour","air","scene","traffic","spray","deck","facade"];
    let shader = |name:&str| std::fs::read_to_string(format!("shaders/{name}.wgsl")).unwrap();
    let source = list.map(shader).concat();
    for src in [source,shader("post"),shader("hud")] {
        let m = naga::front::wgsl::parse_str(&src).unwrap_or_else(|e| panic!("{}",e.emit_to_string(&src)));
        let info = naga::valid::Validator::new(naga::valid::ValidationFlags::all(),naga::valid::Capabilities::empty()).validate(&m).unwrap();
        for e in &m.entry_points {
            let cfg=naga::back::spv::PipelineOptions {shader_stage:e.stage,entry_point:e.name.clone()};
            let code=naga::back::spv::write_vec(&m,&info,&Default::default(),Some(&cfg)).unwrap();
            assert_eq!(code.first(),Some(&0x07230203));
        }
        println!("Dev validated {} entry points",m.entry_points.len());
    }
    generate211::generate();
}

fn pixels211(sample: SampledFrame) -> Vec<u8> {
    let (w,h)=(sample.texture.width(),sample.texture.height());
    let mut bytes=vec![0;(w*h*4) as usize];
    sample.texture.get_bytes(bytes.as_mut_ptr().cast(),w*4,MTLRegion::new_2d(0,0,w,h),0);
    for pixel in bytes.chunks_exact_mut(4) { pixel.swap(0,2); }
    bytes
}
fn save211(dst:&Path, w:u32,h:u32, data:&[u8]) {
    std::fs::create_dir_all(dst.parent().unwrap()).unwrap();
    let mut enc=png::Encoder::new(std::io::BufWriter::new(std::fs::File::create(dst).unwrap()),w,h);
    enc.set_color(png::ColorType::Rgba);
    enc.set_depth(png::BitDepth::Eight);
    enc.set_compression(png::Compression::Fast);
    enc.write_header().unwrap().write_image_data(data).unwrap();
}
fn diff211(a:&[u8], b:&[u8], w:usize) -> String {
    assert_eq!(a.len(), b.len());
    let (mut n,mut p,mut x,mut y,mut g8,mut g32,mut alpha)=(0,0,0,0,0,0,0);
    for (i,(u,v)) in a.chunks_exact(4).zip(b.chunks_exact(4)).enumerate() {
        if u==v {continue;}
        let d=(0..3).map(|k|u[k].abs_diff(v[k])).max().unwrap();
        if d>p {p=d; x=i%w; y=i/w;}
        n+=usize::from(d>0); g8+=usize::from(d>8);g32+=usize::from(d>32);
        alpha+=usize::from(u[3]!=v[3]);
    }
    format!("{n},{g8},{g32},{p},{x},{y},{alpha}")
}

#[test]
#[ignore]
fn flight_211() {
    use super::{pipeline::Programs,route,stages};
    use std::{env,fs,io::Write,path::PathBuf};
    assert!(super::mobile_profile());
    let src=PathBuf::from(env::var("M211_SRC").unwrap());
    let dst=PathBuf::from(env::var("M211_DST").unwrap());
    let mode=env::var("M211_MODE").unwrap();
    let ids=env::var("M211_IDS").unwrap().split(',').map(|n| n.parse::<usize>().unwrap()).collect::<Vec<_>>();
    let native=env::var("M211_QUALITY").unwrap()=="2";
    let quality=if native {2} else {1};
    let (w,h)=if native {(2853u32,2007u32)} else {(1536,1081)};
    let timed=mode=="time";
    let trace=mode=="stream";
    let continuous=env::var("M211_FLIGHT").ok();
    if let Some(arm)=&continuous {assert!(native && trace && matches!(arm.as_str(),"A"|"B"));}
    let landing=mode=="landing";
    let switches=env::var("M211_SEA").unwrap_or_else(|_|"00".into()); assert!(matches!(switches.as_str(),"00"|"01"|"10"|"11")); // SEA211
    let bounds217=match env::var("M217_BOUND") {
        Err(env::VarError::NotPresent) => "00".to_owned(),
        other => other.expect("M217_BOUND requires UTF-8"),
    };
    assert!(matches!(bounds217.as_str(),"00"|"01"|"10"|"11"), "bad M217_BOUND");
    let compare217=matches!(bounds217.as_str(),"01"|"10");
    if compare217 {
        assert!(matches!(switches.as_str(),"00"|"11"), "FX08 isolate SEA");
    }
    eprintln!("FX08 M217_BOUND={bounds217} M211_SEA={switches} aircraft=Arc07");
    let mut slots217=std::io::BufWriter::new(fs::File::create(dst.join("bound217.csv")).unwrap());
    writeln!(slots217,"id,ms,weather,vis,lib,quality,rep,slot,arm,mask,selected,first_serial,last_serial,sea,skip").unwrap();
    let stages_run=mode=="stages";
    assert!(timed || trace || landing || stages_run || matches!(mode.as_str(),"photo"|"motion"|"weather"));
    let photos=!(timed||trace||stages_run);
    let mut raw=fs::File::create(dst.join("raw.csv")).unwrap();
    let mut delta=fs::File::create(dst.join("diff.csv")).unwrap();
    writeln!(raw,"id,ms,weather,vis,lib,quality,rep,slot,arm,frame,serial,heat,gpu_ms,encode_ms,allocated,pending,sea,skip").unwrap();
    writeln!(delta,"id,ms,weather,vis,lib,quality,pair,n,gt8,gt32,peak,x,y,alpha").unwrap();
    let started=Instant::now();
    objc::rc::autoreleasepool(||{
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build217(&d,&q,Default::default(),true).unwrap();
        assert!(scene.supports_rt());
        let t=Targets::new(&d,[w,h]).unwrap();
        eprintln!("211 {} {w}x{h} init={:?}",d.name(),started.elapsed());
        if stages_run { stages::begin(&d,&dst).unwrap(); }
        let mut serial=0;
        let mut loaded=std::collections::HashMap::<&str,Programs>::new();
        for id in ids {
            assert!((1..=56).contains(&id));
            let leg=(id-1)%14;
            let period=if landing {[1,1,0,1,1,3,2,1][id-1]} else {(id-1)/14};
            let photo=route::LEGS[leg].photo;
            let samples:Vec<f32>=if mode=="motion" && leg==13 {
                let mut seq: Vec<_>=(234..=273).map(|i|i as f32/30.).collect();
                if env::var_os("M217_HALF").is_some() { seq.insert(9,242.5/30.); }
                seq
            } else if mode=="motion" {
                (0..16).map(|i|photo+(i as f32-8.)/30.).collect()
            } else if continuous.is_some() {
                let start=-(route::warm(leg)*30.).round() as i32;
                let end=(route::LEGS[leg].seconds*30.).round() as i32;
                (start..end).map(|i|i as f32/30.).collect()
            } else if trace {
                (0..60).map(|i|i as f32/30.).collect()
            } else {vec![photo]};
            let states:&[(u8,u8)]=if mode=="weather" {&[(0,0),(1,0),(2,0),(0,1),(0,2),(0,3),(0,0)]} else {&[(0,0)]};
            for (state,&(weather,vis)) in states.iter().enumerate() {
                let lib=if native {"hardware"} else {match period {
                    0=>"daylight",1 if weather==0 && vis==0=>"clear_dusk",1=>"daylight",2=>"hardware",_=>"nocturnal"}};
                ACTIVE211.with(|x|x.set(lib));
                let other=loaded.entry(lib).or_insert_with(|| {
                    let code=fs::read_to_string(src.join(format!("{lib}.metal"))).unwrap();
                    if let Some(dir)=env::var_os("M211_BASE") {
                        let base=fs::read_to_string(PathBuf::from(dir).join(format!("{lib}.metal"))).unwrap();
                        if compare217 {assert!(base==code, "FX08 unequal shader sources {lib}");}
                        let mut p=objc::rc::autoreleasepool(||Programs::experiment(&d,&base)).unwrap();
                        scene.exchange211(lib,&mut p);
                        scene.invalidate_shadows();
                        eprintln!("211 reference override {lib}");
                    } else if compare217 {
                        let original=match lib {
                            "hardware"=>include_str!(concat!(std::env!("OUT_DIR"), "/hardware.metal")),
                            "daylight"=>include_str!(concat!(std::env!("OUT_DIR"), "/daylight.metal")),
                            "clear_dusk"=>include_str!(concat!(std::env!("OUT_DIR"), "/clear_dusk.metal")),
                            "nocturnal"=>include_str!(concat!(std::env!("OUT_DIR"), "/nocturnal.metal")),
                            _=>unreachable!(),
                        };
                        assert!(original==code.as_str(), "FX08 source differs from embedded {lib}");
                    }
                    let clock=Instant::now();
                    let pipes=objc::rc::autoreleasepool(||Programs::experiment(&d,&code)).unwrap();
                    eprintln!("211 loaded {lib} {:?} alloc={}",clock.elapsed(),d.current_allocated_size());
                    pipes
                });
                let mut flight=Session::new(if landing {14} else {10},true);
                flight.set_weather(weather);
                flight.visibility=vis;
                for &local in &samples {
                    if !landing {route::fly(&mut flight,leg,local);}
                    let ms=if landing {0} else {(local*1000.).round() as i32};
                    let (eye,vp)=route::at(leg,local).camera(w as f32/h as f32);
                    let v=if landing {
                        let i=id-1;
                        let side=Vec3::new(-22.,3.2,-3.);
                        let rear=Vec3::new(-12.,13.,24.);
                        let (x,eye)=[(1160.,side),(1160.,rear),(1160.,side),(1276.,side),(1233.,side),(1160.,side),(1160.,side),(1160.,side)][i];
                        let period=period as u8;
                        
            let mut pose = flight.sample();
            let agl = if i==7 {5.} else {1.84};
            pose.p = Vec3::new(x,sky_world::relief::surface(x as f64,6370.) as f32+agl,6370.);
            pose.q=Quat::from_rotation_x(if i==7 {0.08} else {0.});
            pose.v = Vec3::new(0.,0.,-49.);
            pose.power[0]=49.;
            pose.power[3]=agl;
            pose.act[3]=1.;
            pose.wheel= if i==7 {[0.;4]} else {[0.08,0.16,0.16,0.]};
            let vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(),w as f32/h as f32,0.55)
                * Mat4::look_at_rh(eye, Vec3::new(0.,-0.35,0.),Vec3::Y);
            let v=View{eye,vp,pose,camera:0,period,quality,preview:false,map:false,rays:true};

                        v
                    } else {View{eye,vp,pose:flight.sample(),camera:0,period:period as u8,quality,preview:false,map:false,rays:true}};
                    let mut images=Vec::new();
                    let reps=if timed {4} else {1};
                    for rep in 0..reps {
                        let order=if trace {continuous.as_deref().unwrap_or("A")} else if rep%2==0 {"ABBA"} else {"BAAB"};
                        for (slot,arm) in order.chars().enumerate() {
                            // The preceding slot waited for its final command. Select once
                            // here, before any priming, passes, or measured encodes.
                            let requested217=bounds217.as_bytes()[usize::from(arm=='B')]==b'1';
                            let selected217=scene.select_bound217(requested217);
                            assert_eq!(selected217,requested217);
                            let first217=serial+1;
                            if arm=='B' {scene.exchange211(lib,other);}
                            // Equal cache history at each timed slot. Photo pairs A/B start
                            // fresh, B2 reuses B1, A2 forces a full shadow recomputation.
                            if !trace && !(photos && slot==2) {scene.invalidate_shadows();}
                            let sea=switches.as_bytes()[usize::from(arm=='B')]==b'1';
                            scene.sea_proof=sea;scene.test_clear_mirror=photos; // SEA211
                            let warm=if photos||trace {0} else {3};
                            let count=if timed {8} else if stages_run {4} else {1};
                            for idx in 0..warm+count {
                                objc::rc::autoreleasepool(|| {
                                    let begin=Instant::now();
                                    let cmd=q.new_command_buffer();
                                    if stages_run { stages::clear(); }
                                    scene.encode(&d,cmd,&t,&v,Some(&flight), !trace && rep==0 && slot==0 && idx==0);
                                    let cpu=begin.elapsed().as_secs_f64()*1e3;
                                    if sea && idx==warm {eprintln!("SEA {id:02} {ms} {arm} {slot} skip={}",scene.sea_hidden);} // SEA211
                                    if !trace {assert!(!scene.streaming());}
                                    let read=photos.then(||SampledFrame::take(&d,cmd,&t,&dst,id as u32,ms as u32));
                                    cmd.commit();cmd.wait_until_completed();
                                    assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                                    if let Some(r)=read {images.push(pixels211(r));}
                                    if idx<warm {return;}
                                    serial+=1;
                                    if stages_run {stages::finish(id,serial);}
                                    unsafe {
                                        let lo:f64=msg_send![cmd,GPUStartTime];
                                        let hi:f64=msg_send![cmd,GPUEndTime];
                                        let info:*mut objc::runtime::Object=msg_send![objc::class!(NSProcessInfo),processInfo];
                                        let heat:isize=msg_send![info,thermalState];
                                        let gpu=(hi-lo)*1e3;
                                        assert!(gpu>0.);
                                        writeln!(raw,"{id:02},{ms},{weather},{vis},{lib},{quality},{rep},{slot},{arm},{idx},{serial},{heat},{gpu:.6},{cpu:.6},{},{},{},{}",d.current_allocated_size(),scene.streaming(),scene.sea_proof as u8,scene.sea_hidden as u8).unwrap();
                                    }
                                });
                            }
                            writeln!(slots217,"{id:02},{ms},{weather},{vis},{lib},{quality},{rep},{slot},{arm},{bounds217},{},{first217},{serial},{},{}",
                                selected217 as u8,scene.sea_proof as u8,scene.sea_hidden as u8).unwrap();
                            if arm=='B' {scene.exchange211(lib,other);}
                        }
                    }
                    if photos {
                        let file=if landing {format!("L{id:02}.png")} else if mode=="photo" {format!("{id:02}.png")} else {format!("{id:02}-{ms:05}-{state}.png")};
                        for (i,j,pair) in [(0,3,"AA"),(1,2,"BB"),(0,1,"AB"),(3,2,"AB2")] {
                            let detail=diff211(&images[i],&images[j],w as usize);
                            writeln!(delta,"{id:02},{ms},{weather},{vis},{lib},{quality},{pair},{detail}").unwrap();
                            if i+j==3 && images[i]!=images[j] {save211(&dst.join(format!("repeat{pair}")).join(&file),w,h,&images[j]);}
                        }
                        for (i,label) in [(0,"A"),(1,"B")] {save211(&dst.join(label).join(&file),w,h,&images[i]);}
                        // Preserve all four samples through the original A/B/repeat
                        // outputs and the original diff rows before rejecting this run.
                        if compare217 && images.windows(2).any(|p| p[0]!=p[1]) {
                            slots217.flush().unwrap();
                            delta.flush().unwrap();
                            raw.flush().unwrap();
                            panic!("FX08 IMAGE ALARM {file} mask={bounds217}, inspect AA/BB/AB/AB2");
                        }
                    }
                }
            }
            eprintln!("211 {id:02} serial={serial} {:?}",started.elapsed());
        }
        slots217.flush().unwrap();
        if stages_run {stages::reset();}
    });
}
