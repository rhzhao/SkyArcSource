use glam::{Vec3, Vec4, Mat4, Quat};
struct Tile { page: u32, first: u32, end: u32, center: Vec3, radius: f32, reach: f32 }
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

fn main(){
    let files: Vec<_>=std::env::args().collect();
    let tiles: Vec<_>=std::fs::read_to_string(&files[1]).unwrap().lines().skip(1).map(|l| {
        let x:Vec<_>=l.split(',').collect();
        let tile=Tile{page:x[0].parse().unwrap(),first:x[2].parse().unwrap(),end:x[3].parse().unwrap(),
            center:Vec3::new(x[4].parse().unwrap(),x[5].parse().unwrap(),x[6].parse().unwrap()),
            radius:x[7].parse().unwrap(),reach:x[8].parse().unwrap()};
        assert!(tile.first<tile.end && tile.first%3==0 && tile.end%3==0);
        assert!(tile.center.is_finite() && tile.radius>0. && tile.reach>0.);
        tile
    }).collect();
    assert_eq!(tiles.len(),455);
    assert_eq!((tiles.first().unwrap().page,tiles.last().unwrap().page),(1,22));
    for p in tiles.windows(2) {
        assert!((p[0].page==p[1].page && p[0].end==p[1].first) ||
                (p[0].page+1==p[1].page && p[1].first==0));
    }
    println!("serial,view,triangles,tiles,best_plane_range_margin_m,contiguous_intervals");
    for (j,line) in std::fs::read_to_string(&files[2]).unwrap().lines().enumerate() {
        let x:Vec<f32>=line.split(',').map(|a|a.parse().unwrap()).collect();
        let t=frame_time(j);
        let ticks=((t+LEAD)*120.).round() as u32;
        let s=at(ticks as f32/120.-LEAD);
        let (eye,vp)=camera(s,2853./2007.);
        let absolute=s.p+eye;
        assert_eq!(x.len(),9);
        assert_eq!(j+1,x[0] as usize);
        assert!((x[1]-t).abs()<0.000006);
        assert_eq!(PHOTOS.contains(&j.wrapping_sub(60)),x[2]==1.);
        for (v,&expected) in s.p.to_array().into_iter().chain(absolute.to_array()).zip(&x[3..]){
            assert!((v-expected).abs()<=0.00075);
        }
        // With infinite cutoff a negative control is conservative for finite cutoff as well.
        let cutoff=f32::INFINITY;
        let y=s.p.y;
        let reflect =
            Mat4::from_translation(Vec3::Y * (-2. * y)) * Mat4::from_scale(Vec3::new(1., -1., 1.));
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

        for (view,sides,detail) in [("main",planes(vp),1.0f32),("mirror",planes(vp*reflect),0.18f32)] {
            let mut runs:Vec<(u32,u32,u32)>=Vec::new();
            let (mut tri,mut count,mut best)=(0,0,f32::NEG_INFINITY);
            for tile in &tiles {
                let c=tile.center-s.p;
                let side_margin=sides.iter().map(|p|p.dot(c.extend(1.))+tile.radius).fold(f32::INFINITY,f32::min);
                let range_margin=tile.reach*detail+tile.radius-tile.center.distance(absolute);
                best=best.max(side_margin.min(range_margin));
                if visible(&sides,tile) && range(tile,detail) {
                    tri+=(tile.end-tile.first)/3;
                    count+=1;
                    if let Some(last)=runs.last_mut() {
                        if last.0==tile.page && last.2==tile.first { last.2=tile.end; continue; }
                    }
                    runs.push((tile.page,tile.first,tile.end));
                }
            }
            let spec=runs.iter().map(|(p,a,b)|format!("{p}:{a}:{b}")).collect::<Vec<_>>().join("|");
            println!("{},{},{},{},{},{}",j+1,view,tri,count,best,spec);
        }
    }
}
