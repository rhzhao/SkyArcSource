// FX11 CPU only. Extracted stock and patched modules are compiled independently.
// No host clip, sea mesh, mirror weight, encoding, graphics or timing extrapolation.
#![allow(dead_code)]
mod before;
mod after;
mod route;

use glam::{Mat4, Vec3};
use std::{env, fs::{self,File}, hint::black_box, io::{BufWriter, Write}, path::Path, time::Instant};

#[cfg(target_os="macos")]
#[macro_use]
extern crate objc;
#[cfg(target_os="macos")]
#[link(name = "Foundation", kind = "framework")]
extern "C" { static NSFoundationVersionNumber: f64; }

#[cfg(target_os="macos")]
fn heat() -> isize {
    objc::rc::autoreleasepool(|| unsafe {
        black_box(NSFoundationVersionNumber);
        let process: *mut objc::runtime::Object = msg_send![class!(NSProcessInfo), processInfo];
        assert!(!process.is_null());
        let state: isize = msg_send![process, thermalState];
        state
    })
}
#[cfg(not(target_os="macos"))]
fn heat() -> isize { -1 }

#[derive(Clone,Copy,Debug)]
struct Camera {
    vp: Mat4, local: Vec3, eye: Vec3, cutoff: f32,
}
#[derive(Clone,Copy,Debug)]
struct Row {
    group: &'static str, id: usize, stamp: i32, q: usize, vis: usize,
    input: Camera, expected: Option<bool>,
}
fn aspect(q: usize) -> f32 {
    match q { 1 => 1536. / 1081., 2 => 2853. / 2007., 3 => 2048. / 1440., _ => unreachable!() }
}
fn fixed(group: &'static str, id: usize, local: f32, q: usize, vis: usize) -> Row {
    let i = (id - 1) % 14;
    let (eye,vp) = route::at(i,local).camera(aspect(q));
    // replay.rs uses the requested camera time, but the aircraft position is at a rounded tick.
    let ticks = ((local + route::start(i) + 2.) * 120.).round() as u32;
    let t = ticks as f32 / 120. - 2.;
    let leg = if i < 5 { (0..5).rev().find(|&k| route::start(k) <= t).unwrap_or(0) } else { i };
    let p = route::at(leg,t-route::start(leg)).p;
    let cutoff = if vis==0 { f32::INFINITY } else { [0.,16000.,8000.,3500.][vis]*1.35 };
    let stamp = (local*1000.).round() as i32;
    let input = Camera { vp, local:eye, eye:p+eye, cutoff };
    Row { group,id,stamp,q,vis,input,expected:None }
}
fn cases() -> Vec<Row> {
    let mut result=Vec::new();
    let mut observed=[None;57];
    for line in include_str!("input_fixed.csv").lines().skip(1) {
        let cols: Vec<_>=line.split(',').collect();
        let id:usize=cols[0].parse().unwrap();
        observed[id]=Some((cols[1].parse::<i32>().unwrap(),cols[2]=="1"));
    }
    for id in 1..=56 {
        let leg=(id-1)%14;
        let photo=route::LEGS[leg].photo;
        for q in 1..=3 {
            for vis in 0..4 {
                let mut r=fixed("photo",id,photo,q,vis);
                if q==2 && vis==0 {
                    if let Some((ms,skip))=observed[id] {
                        assert_eq!(r.stamp,ms);
                        r.expected=Some(skip);
                    }
                }
                result.push(r);
            }
        }
        if leg==13 {
            for i in 234..=273 { result.push(fixed("motion",id,i as f32/30.,2,0)); }
        } else {
            for i in 0..16 { result.push(fixed("motion",id,photo+(i as f32-8.)/30.,2,0)); }
        }
        if matches!(id,10|24) {
            for i in -60..150 { result.push(fixed("lake_flight",id,i as f32/30.,2,0)); }
        }
    }
    for (index,line) in include_str!("input_nora.csv").lines().skip(1).enumerate() {
        let c:Vec<_>=line.split(',').collect();
        let parse=|j:usize| c[j].parse::<f32>().unwrap();
        let frame=c[0].parse::<i32>().unwrap();
        let id=c[1].parse::<usize>().unwrap();
        assert_eq!(frame,index as i32-60);
        let local=frame as f32/30.;
        assert_eq!(route::nora::marker(local),id);
        assert_eq!(parse(2),local);
        let tick=((local+route::nora::LEAD)*120.).round() as u32;
        let pose=route::nora::at(tick as f32/120.-route::nora::LEAD);
        let p=Vec3::new(parse(3),parse(4),parse(5));
        let eye=Vec3::new(parse(6),parse(7),parse(8));
        assert_eq!(pose.p,p,"Nora pose {frame}");
        for q in 1..=2 {
            let (local,vp)=route::nora::camera(pose,aspect(q));
            assert_eq!(p+local,eye,"Nora eye {frame}");
            let input=Camera{vp,local,eye,cutoff:f32::INFINITY};
            let expected=(q==1).then_some(c[12]=="1");
            result.push(Row{group:"nora",id,stamp:frame,q,vis:0,input,expected});
        }
    }
    // Rotated and degenerate cases are synthetic and never timed.
    let r=fixed("roll",10,2.,2,0);
    for k in -36..=36 {
        let mut s=r;
        s.stamp=k;
        s.input.vp=Mat4::from_rotation_z((k as f32*5.).to_radians()) * s.input.vp;
        result.push(s);
    }
    for (i, cutoff) in [f32::NAN, f32::NEG_INFINITY, 0., 200., 2000., 16_000.].into_iter().enumerate() {
        let mut s=r;
        s.group="cutoff";
        s.stamp=i as i32;
        s.input.cutoff=cutoff;
        result.push(s);
    }
    result
}

type Relief=after::sea_proof::Relief;
#[inline(never)]
fn test(relief:&Relief, mode:u8, c:Camera) -> bool {
    relief.hidden_mode(mode,c.vp,c.local,c.eye,c.cutoff)
}
fn verify(out:&Path, stock:&before::sea_proof::Relief, relief:&Relief, rows:&[Row]) {
    let mut csv=BufWriter::new(File::create_new(out.join("decisions.csv")).unwrap());
    writeln!(csv,"group,id,ms_or_nora_frame,aspect_id,vis,x,y,z,cutoff,stock_hidden,mode0,mode1,mode2,host_skip_if_recorded").unwrap();
    let mut skips=0;
    let mut matched=0;
    let mut count=0;
    for &r in rows {
        let c=r.input;
        let original=stock.hidden(c.vp,c.local,c.eye,c.cutoff);
        let baseline=test(relief,0,c);
        let candidate=test(relief,1,c);
        let audit=test(relief,2,c);
        let observed=r.expected.map_or(-1,i32::from);
        writeln!(csv,"{},{:02},{},{},{},{},{},{},{},{},{},{},{},{}",r.group,r.id,r.stamp,r.q,r.vis,
            c.eye.x,c.eye.y,c.eye.z,c.cutoff,original as u8,baseline as u8,candidate as u8,audit as u8,observed).unwrap();
        assert_eq!((baseline,candidate,audit),(original,original,original),"FX11 mismatch {r:?}");
        skips+=usize::from(original);
        if let Some(host)=r.expected {
            // For these logged samples only: eye >= 1050 disables planar with RT
            // before SEA is called. The CPU harness otherwise forces hidden().
            assert_eq!(original && c.eye.y < 1050.,host,"recorded skip differs {r:?}");
            matched+=1;
        }
        count+=1;
    }
    csv.flush().unwrap();
    assert_eq!(matched,690+8);
    println!("verified {count} cases, {skips} hidden before host gates, {matched} logged comparisons");
}

fn timing(out:&Path, relief:&Relief, rows:&[Row]) {
    let mut slots=BufWriter::new(File::create_new(out.join("slots.csv")).unwrap());
    let mut samples=BufWriter::new(File::create_new(out.join("samples.csv")).unwrap());
    writeln!(slots,"set,rep,pair,order,slot,arm,mode,n,hidden,heat0,heat1,batch_ns_per_call,p50_ns,p95_ns,p99_ns,max_ns").unwrap();
    writeln!(samples,"set,rep,pair,order,slot,arm,mode,index,id,stamp,ns,hidden").unwrap();
    let photo=|r: &Row| r.group=="photo" && r.q==2 && r.vis==0;
    for (set,repeats) in [("10",32),("24",32),("urban28",64),("nora1",1),("nora2",1)] {
        let inputs:Vec<_>=rows.iter().filter(|r| match set {
            "10" => photo(r) && r.id==10,
            "24" => photo(r) && r.id==24,
            "urban28" => photo(r) && matches!(r.id,20|21|27|28),
            "nora1" => r.group=="nora" && r.q==1,
            "nora2" => r.group=="nora" && r.q==2,
            _ => unreachable!(),
        }).collect();
        let n=inputs.len()*repeats;
        let mut data=vec![(0u64,false);n];
        assert!(n>0);
        let expected=inputs.iter().filter(|r|test(relief,0,r.input)).count()*repeats;
        for rep in 0..4 {
            let order=if rep%2==0 {"ABBA"} else {"BAAB"};
            for pair in ["AA","AB","BB"] {
                for (slot,arm) in order.chars().enumerate() {
                    let mode=pair.as_bytes()[usize::from(arm=='B')]-b'A';
                    for i in 0..3 { black_box(test(relief,mode,inputs[i%inputs.len()].input)); }
                    let heat0=heat();
                    let clock=Instant::now();
                    for (sample,r) in data.iter_mut().zip(inputs.iter().cycle()) {
                        let now=Instant::now();
                        let hidden=black_box(test(black_box(relief),black_box(mode),black_box(r.input)));
                        *sample=(now.elapsed().as_nanos() as u64,hidden);
                    }
                    let avg=clock.elapsed().as_nanos() as f64/n as f64;
                    let heat1=heat();
                    let count=data.iter().filter(|(_,skipped)| *skipped).count();
                    assert_eq!(count,expected,"timing changed decisions");
                    for (idx,(&(ns,hidden),r)) in data.iter().zip(inputs.iter().cycle()).enumerate() {
                        writeln!(samples,"{set},{rep},{pair},{order},{slot},{arm},{mode},{idx},{:02},{},{ns},{}",r.id,r.stamp,hidden as u8).unwrap();
                    }
                    data.sort_unstable();
                    let p=|k:usize| data[(k*n).div_ceil(100)-1].0;
                    writeln!(slots,"{set},{rep},{pair},{order},{slot},{arm},{mode},{n},{count},{heat0},{heat1},{avg:.2},{},{},{},{}",p(50),p(95),p(99),p(100)).unwrap();
                }
            }
        }
        slots.flush().unwrap();
        samples.flush().unwrap();
        println!("timed {set} n={n} hidden={expected}");
    }
}

fn main() {
    let args:Vec<_>=env::args_os().collect();
    assert!(args.len()==2 || args.len()==3 && args[2]=="--check-only","fx11 NEW_OUTPUT_DIRECTORY [--check-only]");
    let out=Path::new(&args[1]);
    fs::create_dir(out).unwrap();
    let rows=cases();
    let start=Instant::now();
    let heights=sky_world::relief::grid();
    assert!(heights.iter().all(|x|x.is_finite()),"invalid survey");
    let stock=before::sea_proof::Relief::new(heights);
    let relief=Relief::new(heights);
    println!("grid and two relief builds outside measurement {:?}, thermal={}",start.elapsed(),heat());
    verify(out,&stock,&relief,&rows);
    drop(stock);
    if args.len()==2 { timing(out,&relief,&rows); }
}
