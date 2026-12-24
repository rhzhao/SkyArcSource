use std::{cell::RefCell, ops::Range, fs::File, io::{BufWriter,Write}};
use glam::{Vec3, Vec4, Mat4, Quat};
pub struct Tile {
    pub center: Vec3,
    pub radius: f32,
    pub reach: f32,
    pub id: usize,
    pub far: Range<u32>,
}

#[derive(Clone, Copy)]
pub struct Pose {
    pub p: Vec3,
    pub v: Vec3,
    pub q: Quat,
    pub bank: f32,
    pub pitch: f32,
    pub yaw: f32,
}
pub const LEAD: f32 = 2.;
pub const DURATION: f32 = 21.;
pub const PHOTOS: [usize; 5] = [150, 264, 429, 504, 549]; // 30 Hz, excluding lead
pub const LABELS: [&str; 5] = [
    "Nora-01 港铁",
    "Nora-02 绿穹顶",
    "Nora-03 湖心",
    "Nora-04 东岸越顶",
    "Nora-05 高楼越顶",
];
pub fn frame_time(index: usize) -> f32 {
    (index as f32 - LEAD * 30.) / 30.
}

type Knot = (f64, [f64; 3], [f64; 3], [f64; 3], f64, f64);
const PATH: [Knot; 8] = [
    (
        -2.,
        [-825., 534., -2490.],
        [149., -18., -23.],
        [3., -1., 0.],
        0.,
        14.,
    ),
    (
        5.,
        [304., 371., -2703.],
        [175., -27., -38.],
        [6., -2., -4.3],
        -24.,
        15.8,
    ),
    (
        8.8,
        [1015., 263., -2867.],
        [199., -29., -45.],
        [6., 3., 4.5],
        31.,
        13.6,
    ),
    (
        11.1,
        [1484., 209., -2975.],
        [210., -17., -48.],
        [5., 2., 0.],
        10.,
        12.,
    ),
    (
        14.3,
        [2187., 167.6, -3122.],
        [227., -10., -47.],
        [5., 1., 0.],
        1.,
        10.65,
    ),
    (
        16.8,
        [2769., 152.6, -3238.],
        [241., 15., -44.],
        [2., 33., 1.],
        0.,
        7.8,
    ),
    (
        18.3,
        [3123., 207., -3300.],
        [231., 48., -40.],
        [-3., 0., 2.],
        0.,
        -1.,
    ),
    (
        21.,
        [3739., 321., -3398.],
        [226., 34., -33.],
        [-1., -4., 2.],
        6.,
        -1.,
    ),
];
pub fn at(t: f32) -> Pose {
    let t = (t as f64).clamp(PATH[0].0, DURATION as f64);
    let i = PATH[1..].partition_point(|k| k.0 < t);
    let (a, b) = (PATH[i], PATH[i + 1]);
    let h = b.0 - a.0;
    let u = (t - a.0) / h;
    let mut p = Vec3::ZERO;
    let mut v = Vec3::ZERO;
    for j in 0..3 {
        let (c0, c1, c2) = (a.1[j], h * a.2[j], 0.5 * h * h * a.3[j]);
        let (d, e, f) = (
            b.1[j] - c0 - c1 - c2,
            h * b.2[j] - c1 - 2. * c2,
            h * h * b.3[j] - 2. * c2,
        );
        let (c3, c4, c5) = (
            10. * d - 4. * e + 0.5 * f,
            -15. * d + 7. * e - f,
            6. * d - 3. * e + 0.5 * f,
        );
        p[j] = (c0 + u * (c1 + u * (c2 + u * (c3 + u * (c4 + u * c5))))) as f32;
        v[j] = ((c1 + u * (2. * c2 + u * (3. * c3 + u * (4. * c4 + u * 5. * c5)))) / h) as f32;
    }
    let ease = u * u * u * (10. + u * (-15. + 6. * u));
    let bank = (a.4 + ease * (b.4 - a.4)) as f32;
    let pitch = (a.5 + ease * (b.5 - a.5)) as f32;
    // Smooth chase heading offset for the harbour and dome, independent
    // of the aircraft velocity vector. No camera cuts at the markers.
    let pan = [0., -3.2, 2.15, 1., 1.5, 2.25, 0., 0.];
    let offset = (pan[i] + ease * (pan[i + 1] - pan[i])) as f32;
    let heading = v.x.atan2(-v.z);
    let q = Quat::from_rotation_y(-heading)
        * Quat::from_rotation_x((v.y / v.length()).asin())
        * Quat::from_rotation_z(-bank.to_radians());
    Pose {
        p,
        v,
        q,
        bank,
        yaw: heading.to_degrees() + offset,
        pitch,
    }
}
pub fn camera(p: Pose, aspect: f32) -> (Vec3, Mat4) {
    let rot =
        Quat::from_rotation_y(-p.yaw.to_radians()) * Quat::from_rotation_x(-p.pitch.to_radians());
    let eye = rot * Vec3::Z * 30.5;
    let proj = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), aspect, 0.55);
    (eye, proj * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y))
}
fn planes(vp: Mat4) -> [Vec4; 4] {
    let m = vp.transpose();
    let w = m.w_axis;
    [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
        .map(|p| p / p.truncate().length().max(1e-5))
}

fn subset<'a>(
    m: &Geometry,
    e: &Encoder,
    tiles: &'a [Tile],
    mut visible: impl FnMut(&'a Tile) -> bool,
) {
    let mut ix: Range<u32> = 0..0;
    for t in tiles.iter().filter(|t| visible(t)) {
        if ix.end != t.far.start {
            m.draw(e, ix);
            ix = t.far.clone()
        } else {
            ix.end = t.far.end;
        }
    }
    m.draw(e, ix);
}


#[derive(Debug,Default,PartialEq)]
struct Encoder {
    psos: RefCell<Vec<u8>>,
    calls: RefCell<Vec<(usize,u32,u32)>>,
}
impl Encoder {
    fn set_render_pipeline_state(&self,p:&u8) { self.psos.borrow_mut().push(*p); }
}
struct Geometry { page:usize, facade:bool, scenery:Vec<Tile> }
impl Geometry {
    fn draw(&self, e:&Encoder, ix:Range<u32>) {
        if !ix.is_empty() {
            assert_eq!(ix.start%3 + ix.end%3,0);
            e.calls.borrow_mut().push((self.page,ix.start,ix.end));
        }
    }
}
struct Pipes { facade: u8 }
struct Context { map:bool, preview:bool, period:u8, quality:u8 }
struct Uniform { origin:[f32;4] }
struct World { city:Vec<Geometry> }
type Audit = [[u64;6];2];
impl World {
    fn run(&self, half231:bool, gate:u8, baseline:bool,
           clip:[Vec4;4], visible:impl Fn(&[Vec4;4],&Tile)->bool,
           range:impl Fn(&Tile,f32)->bool) -> (bool, Audit, Encoder) {
        let e=&Encoder::default();
        let pipes=Pipes{ facade:22 };
        let town=&11;
        let measured=gate!=1; let map=gate==2;
        let v=Context {map:gate==3,preview:gate==4,period:u8::from(gate==7),
            quality:if gate==8 {2} else {1}};
        let quad=gate==5; let arc49=gate==6;
        let hardware=(gate!=9).then_some(());
        let u=Uniform{origin:[0.,0.,0.,if gate==10 {1.} else {0.}]};
        let mode219=(gate==11).then_some(());
        let detail=1.0;
        let (used, stats) = if baseline {
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }

            (false,[[0;6];2])
        } else {
            // Caller supplies the diagnostic flight selector (H or KH only).
            let applied231 = half231 && measured && !map && !v.map && !v.preview
                && !quad && !arc49 && v.period == 0 && v.quality == 1
                && hardware.is_some() && u.origin[3] == 0. && mode219.is_none();
            // Rows: base, facade. Columns: F tiles/tris/draws, H tiles/tris/draws.
            // Compute both on the same selected tiles, independent of the arm.
            let mut city231 = [[0u64; 6]; 2];
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                let counts231 = &mut city231[usize::from(m.facade)];
                let mut full_end231 = None;
                let mut half_end231 = None;
                subset(m, e, &m.scenery, |t| {
                    if !visible(&clip, t) || !range(t, detail) {
                        return false;
                    }
                    // Page-local IDs. Alternate within each group of eight,
                    // reversing the phase in the next group (omit IDs 7 and 8).
                    let keep231 = ((t.id ^ (t.id >> 3)) & 1) == 0;
                    let tris231 = u64::from((t.far.end - t.far.start) / 3);
                    counts231[0] += 1;
                    counts231[1] += tris231;
                    counts231[2] += u64::from(full_end231 != Some(t.far.start));
                    full_end231 = Some(t.far.end);
                    if keep231 {
                        counts231[3] += 1;
                        counts231[4] += tris231;
                        counts231[5] += u64::from(half_end231 != Some(t.far.start));
                        half_end231 = Some(t.far.end);
                    }
                    !applied231 || keep231
                });
            }

            (applied231,city231)
        };
        let result=Encoder{psos:RefCell::new(e.psos.take()),calls:RefCell::new(e.calls.take())};
        (used,stats,result)
    }
    fn verify(&self,clip:[Vec4;4],visible:impl Fn(&[Vec4;4],&Tile)->bool,
              range:impl Fn(&Tile,f32)->bool, gates:bool) -> (Audit, Encoder, Encoder) {
        let run=|h,g,b|self.run(h,g,b,clip,&visible,&range);
        let (_,_,original)=run(false,0,true);
        let (applied_f,stats,full)=run(false,0,false);
        let (applied_h,stats_h,half)=run(true,0,false);
        assert!(!applied_f && applied_h);
        assert_eq!(full,original);
        assert_eq!(stats,stats_h);
        assert_eq!(full.psos,half.psos);
        assert_eq!(full.psos.borrow().len(),self.city.len());
        if gates {
            for gate in 1..=11 {
                let (used,s,c)=run(true,gate,false);
                assert!(!used);
                assert_eq!(s,stats);
                assert_eq!(c,original,"gate {gate} must preserve full calls");
            }
        }
        // Independent per-tile oracle. Decode coalesced ranges and compare
        // against immutable page membership, including tile identity/order.
        for (arm,e) in [(0,&full),(1,&half)] {
            let mut independent=[[0u64;3];2];
            let mut expected=Vec::new();
            let mut got=Vec::new();
            let mut prev=None;
            for m in &self.city {
                for tile in &m.scenery {
                    if !visible(&clip,tile)||!range(tile,1.) {continue}
                    if arm==1 && !matches!(tile.id%16,0|2|4|6|9|11|13|15) {continue}
                    expected.push((m.page,tile.id));
                    let row=&mut independent[usize::from(m.facade)];
                    row[0]+=1;
                    row[1]+=tile.far.len() as u64/3;
                    row[2]+=u64::from(prev!=Some((m.page,tile.far.start)));
                    prev=Some((m.page,tile.far.end));
                }
            }
            for &(p,l,r) in e.calls.borrow().iter() {
                let m=&self.city[p];
                let mut x=l;
                for t in m.scenery.iter().filter(|t|t.far.start>=l && t.far.end<=r) {
                    assert_eq!(t.far.start,x);
                    got.push((p,t.id));
                    x=t.far.end;
                }
                assert_eq!(r,x);
                if p==3 && arm==1 {assert_eq!(l%2,0);}
            }
            assert_eq!(expected,got);
            for k in 0..2 {assert_eq!(independent[k],stats[k][arm*3..arm*3+3]);}
            assert_eq!(e.calls.borrow().len() as u64,independent.iter().map(|s|s[2]).sum::<u64>());
        }
        (stats,full,half)
    }
}
fn simple() {
    let mut w=World{city:Vec::new()};
    for p in 0..2 {
        let mut at=0;
        let scenery=(0..17).map(|id|{
            let lo=at;
            at+=3*(1+((id+p)%5) as u32);
            Tile{id,far:lo..at,center:Vec3::ZERO,radius:1.,reach:1.}
        }).collect();
        w.city.push(Geometry{page:p,facade:p==1,scenery});
    }
    let all=[Vec4::ZERO;4];
    for mask in 0u32..(1<<17) {
        let v=|_:&[Vec4;4],t:&Tile| (mask & (1<<t.id))!=0;
        w.verify(all,v,|_,_|true,mask==0x1ffff);
    }
    let (_,_,h)=w.verify(all,|_,_|true,|t,_| t.id!=0 && t.id!=6, true);
    let calls=h.calls.borrow();
    assert_eq!(calls[0].1,w.city[0].scenery[2].far.start);
    println!("PASS synthetic base + facade, all 131072 visibility masks, independent reach, 11 exclusion gates, original F vs instrumented F, fixed H lookup and order");
}
fn main() {
    simple();
    let d=std::path::PathBuf::from(std::env::args().nth(1).unwrap());
    let input=|file:&str|std::fs::read_to_string(d.join(file)).unwrap();
    let mut w=World{city:(0..=22).map(|page| Geometry{page,facade:page!=0,scenery:Vec::new()}).collect()};
    for line in input("tiles.csv").lines().skip(1) {
        let x:Vec<_>=line.split(',').collect();
        let p:usize=x[0].parse().unwrap();
        let id:usize=x[1].parse().unwrap();
        let page=&mut w.city[p].scenery;
        assert_eq!(id,page.len());
        let f=|i:usize| x[i].parse::<f32>().unwrap();
        let start=x[2].parse().unwrap(); let end=x[3].parse().unwrap();
        assert!(start<end && start==page.last().map_or(0,|t|t.far.end) && end%3==0);
        page.push(Tile{id,far:start..end,center:Vec3::new(f(4),f(5),f(6)),radius:f(7),reach:f(8)});
    }
    assert_eq!(w.city[3].scenery.iter().filter(|t|t.far.start%2!=0).map(|t|t.id).collect::<Vec<_>>(),[7,8]);
    let mut reference=vec![Vec::new();691];
    for line in input("parent.csv").lines().skip(1) {
        let x:Vec<_>=line.split(',').collect();
        let j:usize=x[0].parse().unwrap();
        reference[j].push((x[2].parse::<usize>().unwrap(),x[3].parse::<u32>().unwrap(),x[4].parse::<u32>().unwrap()));
    }
    let mut out=BufWriter::new(File::create("facade.csv").unwrap());
    let mut anchor=BufWriter::new(File::create("commands325.csv").unwrap());
    writeln!(out,"serial,t,shot,f_tiles,f_tris,f_draws,h_tiles,h_tris,h_draws").unwrap();
    writeln!(anchor,"arm,page,start_index,end_index,byte_offset").unwrap();
    let poses=input("poses.csv");
    assert_eq!(poses.lines().count(),690);
    for (j,line) in std::iter::once("0,-3,0").chain(poses.lines()).enumerate() {
        let x:Vec<f32>=line.split(',').map(|s|s.parse().unwrap()).collect();
        let t=if j==0 {-3.} else {frame_time(j-1)};
        let s=at(((t+LEAD)*120.).round()/120.-LEAD);
        let (eye,vp)=camera(s,2853./2007.);
        let absolute=s.p+eye;
        let cutoff=f32::INFINITY;
        assert_eq!(x[0] as usize,j);
        assert!((t-x[1]).abs()<0.000006);
        if j>0 {
            assert_eq!(PHOTOS.contains(&j.wrapping_sub(61)), x[2]==1.);
            for (a,b) in s.p.to_array().into_iter().chain(absolute.to_array()).zip(&x[3..]) {assert!((a-b).abs()<=0.00075);}
        }
        let visible = |sides: &[Vec4; 4], tile: &Tile| {
            let c = tile.center - s.p;
            (c - eye).length_squared() <= (cutoff + tile.radius).powi(2)
                && sides
                    .iter()
                    .all(|side| side.dot(c.extend(1.)) >= -tile.radius)
        };
        let range = |tile: &Tile, ratio: f32| {
            tile.center.distance_squared(absolute) <= (tile.reach * ratio + tile.radius).powi(2)
        };

        let (stats,full,half)=w.verify(planes(vp),|c,t|j==0 || visible(c,t),|t,d|j==0 || range(t,d),j==325);
        assert_eq!(*full.calls.borrow(),reference[j],"F draw mismatch on {j}");
        assert_eq!(stats[0],[0;6]);
        let a=stats[1];
        writeln!(out,"{j},{t:.5},{},{},{},{},{},{},{}",x[2],a[0],a[1],a[2],a[3],a[4],a[5]).unwrap();
        if j==325 {
            for (arm,c) in [("F",&full),("H",&half)] {
                for &(p,l,r) in c.calls.borrow().iter() {
                    writeln!(anchor,"{arm},{p},{l},{r},{}",l*if p==3 {2} else {4}).unwrap();
                }
            }
            println!("325 F/H counts {a:?}");
        }
    }
    println!("PASS static + 690 archived Nora poses. 22 facade pages, 455 tiles, all F ranges identical to D1. H order, membership, counts and offsets checked. Base page tested on synthetic fixtures only.");
}
