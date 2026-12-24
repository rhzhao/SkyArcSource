#![allow(dead_code)]
use glam::Vec4;
use glam::{Vec3,Quat,Mat4};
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

pub fn marker(t: f32) -> usize {
    1 + PHOTOS
        .windows(2)
        .filter(|pair| t * 60. >= (pair[0] + pair[1]) as f32)
        .count()
}

// t, world position, velocity, acceleration, roll (right wing down positive),
// chase pitch. Derivatives are in SI units. The final turn targets E085,
// not the older business district on the north shore.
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

#[derive(Clone, Copy)]
struct Uniforms {
    vp:[f32;16], inv:[f32;16], eye:[f32;4], origin:[f32;4],
}
pub(crate) const DAY_SUN: [f32; 3] = [0.63, 0.92, 0.42];
pub(crate) const LOW_SUN: [f32; 3] = [-0.46, 0.162, -1.];
fn light(sun: Vec3) -> Mat4 {
    Mat4::orthographic_rh(-12., 12., -12., 12., 0.01, 2250.)
        * Mat4::look_at_rh(sun * 32., Vec3::ZERO, Vec3::Y)
}

/// Dev district shadow matrix, quantised to the 192 m focus cell.
fn district(sun: Vec3, focus: Vec3, p: Vec3) -> Mat4 {
    let basis = Mat4::look_to_rh(Vec3::ZERO, -sun, Vec3::Y);
    let cell = ((focus.x / 192.).round(), (focus.z / 192.).round());
    let aim = basis.transform_vector3(Vec3::new(cell.0 * 192., 35., cell.1 * 192.));
    let shift = basis.transform_vector3(p) - (aim * 0.5).round() * 2. - Vec3::Z * 3000.;
    Mat4::orthographic_rh(-2048., 2048., -2048., 2048., 0.01, 6000.)
        * Mat4::from_translation(shift)
        * basis
}

fn leaf_center(sun: Vec3, eye: Vec3, step: f32) -> [f32; 4] {
    let right = sun.cross(Vec3::Y).normalize();
    let up = right.cross(sun);
    let snap = |a: Vec3| (a.dot(eye) / step).round_ties_even() * step;
    [snap(right), snap(up), snap(sun), 0.]
}

impl Uniforms {
    /// Planar sea reflection camera (Dev `rev`): reflect about the sea
    /// plane y = -origin.y in local space and flag `origin.w` = 1.
    pub fn mirror(&self) -> Self {
        let y = self.origin[1];
        let reflect =
            Mat4::from_translation(Vec3::Y * (-2. * y)) * Mat4::from_scale(Vec3::new(1., -1., 1.));
        let vp = Mat4::from_cols_array(&self.vp) * reflect;
        let mut rev = *self;
        rev.vp = vp.to_cols_array();
        rev.inv = vp.inverse().to_cols_array();
        rev.eye[1] = -2. * y - self.eye[1];
        rev.origin[3] = 1.;
        rev
    }
}


mod traffic {
//! The same route samples, vehicle order and offsets as the Web authoring scene.
//! Positions are a pure function of the replay clock, including pause and seek.
use glam::{Quat, Vec3};
use std::sync::OnceLock;
const DATA: &[u8] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/traffic.bin");
pub struct Car {
    route: usize,
    offset: f32,
    speed: f32,
    lane: f32,
    pub tint: [f32; 3],
}
pub struct Model {
    #[cfg_attr(not(feature = "survey143"), allow(dead_code))]
    pub batch: u32,
    #[cfg_attr(not(any(feature = "survey143", test)), allow(dead_code))]
    pub total: u32,
    pub source_moving: u32,
    pub cars: Vec<Car>,
    pub vertices: &'static [u8],
    pub triangles: &'static [u8],
}
pub struct Fleet {
    pub(crate) roads: Vec<Vec<Vec3>>,
    pub models: Vec<Model>,
    pub count: usize,
}
struct Cursor(&'static [u8]);
impl Cursor {
    fn take(&mut self, n: usize) -> &'static [u8] {
        let (head, rest) = self.0.split_at(n);
        self.0 = rest;
        head
    }
    fn word(&mut self) -> u32 {
        u32::from_le_bytes(self.take(4).try_into().unwrap())
    }
    fn real(&mut self) -> f32 {
        f32::from_bits(self.word())
    }
    fn vec(&mut self) -> [f32; 3] {
        [self.real(), self.real(), self.real()]
    }
}
pub fn fleet() -> &'static Fleet {
    for_map(false)
}
pub(crate) fn for_map(atlas:bool)->&'static Fleet {
    static F: OnceLock<Fleet> = OnceLock::new();
    static BASE: OnceLock<Fleet> = OnceLock::new();
    let store=if atlas{&BASE}else{&F};
    store.get_or_init(|| {
        let mut src = Cursor(DATA);
        assert_eq!(src.word(), 0x31524143);
        let (nr, nm, count) = (src.word(), src.word(), src.word() as usize);
        let mut roads: Vec<Vec<Vec3>> = (0..nr)
            .map(|_| (0..src.word()).map(|_| Vec3::from(src.vec())).collect())
            .collect();
        #[cfg(not(feature = "survey143"))]
        if !atlas{crate::world::kovik::traffic(&mut roads);}
        if atlas || cfg!(feature="survey143"){
            // Keep the two approach streets up to the next surviving junction.
            // Divert vehicles from the three closed links onto the perimeter.
            roads[17].truncate(80);
            roads[26].drain(..45);
            for id in [113, 114, 134] {
                roads[id].clear();
            }
            // Keep the longest surviving approach of a severed two-way route.
            // The turnaround needs space for the lane offset and the car nose.
            for path in &mut roads {
                if !path.iter().any(|p| crate::world::downtown(p.x, p.z)) {
                    continue;
                }
                let mut best = 0..0;
                let mut start = 0;
                for end in 0..=path.len() {
                    if end < path.len() && !crate::world::downtown(path[end].x, path[end].z) {
                        continue;
                    }
                    let segment = start..end;
                    if segment.len() > best.len() {
                        best = segment;
                    }
                    start = end + 1;
                }
                if best.len() < 32 {
                    path.clear();
                    continue;
                }
                if best.start != 0 {
                    best.start += 7;
                }
                if best.end != path.len() {
                    best.end -= 7;
                }
                *path = path[best].to_vec();
            }
        }
        let models: Vec<_> = (0..nm)
            .map(|_| {
                let (batch, total, moving) = (src.word(), src.word(), src.word());
                let (v, i) = (src.word() as usize, src.word() as usize);
                let vertices = src.take(v * 40);
                let triangles = src.take(i * 4);
                let cars = (0..moving)
                    .map(|_| Car {
                        route: match src.word() {
                            113 => 10,
                            114 => 8,
                            134 => 12,
                            id => id as usize,
                        },
                        offset: src.real(),
                        speed: src.real(),
                        lane: src.real(),
                        tint: src.vec(),
                    })
                    .filter(|car| !roads[car.route].is_empty())
                    .collect();
                Model {
                    source_moving: moving,
                    batch,
                    total,
                    cars,
                    vertices,
                    triangles,
                }
            })
            .collect();
        assert!(src.0.is_empty());
        assert_eq!(
            count,
            models
                .iter()
                .map(|m| m.source_moving as usize)
                .sum::<usize>()
        );
        let count = models.iter().map(|m| m.cars.len()).sum();
        Fleet {
            roads,
            models,
            count,
        }
    })
}
impl Fleet {
    // Each open road is a two-lane loop with semicircular ends. Smooth the
    // tangent across sample boundaries so the lane offset never snaps sideways.
    pub fn pose(&self, car: &Car, time: f32) -> (Vec3, Quat) {
        use std::f32::consts::PI;
        let path = &self.roads[car.route];
        let end = path.len() - 1;
        let length = end as f32;
        let half = length + PI * 0.5;
        let d = (car.offset + time * car.speed).rem_euclid(half * 2.);
        let (leg, sign) = if d < half { (d, 1.) } else { (d - half, -1.) };
        let t = if sign > 0. {
            leg.min(length)
        } else {
            (length - leg).max(0.)
        };
        let j = (t as usize).min(end - 1);
        let f = t - j as f32;
        let dir =
            |k: usize| (path[(k + 1).min(end)] - path[k.saturating_sub(1)]).normalize_or_zero();
        let tangent = dir(j).lerp(dir(j + 1), f) * sign;
        let forward = Vec3::new(tangent.x, 0., tangent.z).normalize_or_zero();
        let turn = (leg - length).max(0.) * 2.;
        let (sin, cos) = turn.sin_cos();
        let offset = car.lane * (sin * forward + cos * forward.cross(Vec3::Y));
        let pivot = path[j].lerp(path[j + 1], f) + offset;
        let yaw = forward.x.atan2(forward.z) + turn;
        let pitch = -tangent.y.atan2(tangent.x.hypot(tangent.z)) * cos;
        (
            pivot,
            Quat::from_rotation_y(yaw) * Quat::from_rotation_x(pitch),
        )
    }
}

}
mod world {
mod studio06 {
pub(in crate::world) const DOWNTOWN: &[[f32; 2]] = &[
    [1549.0308_f32, -2576.4966_f32],
    [1542.3702_f32, -2589.615_f32],
    [1536.5366_f32, -2601.1047_f32],
    [1529.9163_f32, -2614.1443_f32],
    [1523.0795_f32, -2627.6099_f32],
    [1514.696_f32, -2644.1223_f32],
    [1507.3887_f32, -2658.5151_f32],
    [1502.1652_f32, -2668.8035_f32],
    [1495.9716_f32, -2681.0024_f32],
    [1490.5602_f32, -2691.6606_f32],
    [1483.2499_f32, -2708.7542_f32],
    [1480.0901_f32, -2720.7178_f32],
    [1477.6254_f32, -2733.5085_f32],
    [1474.7257_f32, -2748.7185_f32],
    [1471.8441_f32, -2764.2188_f32],
    [1468.9777_f32, -2776.7969_f32],
    [1465.5669_f32, -2793.6467_f32],
    [1462.8584_f32, -2809.156_f32],
    [1461.0978_f32, -2825.406_f32],
    [1459.5331_f32, -2837.6367_f32],
    [1457.6343_f32, -2854.8662_f32],
    [1457.1226_f32, -2870.3267_f32],
    [1456.523_f32, -2882.6414_f32],
    [1455.8191_f32, -2897.0405_f32],
    [1455.5757_f32, -2909.9856_f32],
    [1454.8124_f32, -2921.7266_f32],
    [1454.3307_f32, -2934.9285_f32],
    [1453.3654_f32, -2947.3145_f32],
    [1452.7784_f32, -2958.8723_f32],
    [1451.9558_f32, -2974.587_f32],
    [1450.9856_f32, -2989.7927_f32],
    [1450.9855_f32, -3007.0469_f32],
    [1452.1748_f32, -3025.6758_f32],
    [1452.2716_f32, -3040.343_f32],
    [1452.203_f32, -3053.5435_f32],
    [1451.1726_f32, -3066.0105_f32],
    [1451.0447_f32, -3078.638_f32],
    [1450.9303_f32, -3094.782_f32],
    [1449.693_f32, -3114.5898_f32],
    [1447.423_f32, -3129.2168_f32],
    [1446.2926_f32, -3141.3313_f32],
    [1445.2699_f32, -3153.3337_f32],
    [1445.4896_f32, -3165.2048_f32],
    [1446.042_f32, -3177.6008_f32],
    [1445.97_f32, -3191.8813_f32],
    [1446.4552_f32, -3203.4504_f32],
    [1448.7644_f32, -3220.4072_f32],
    [1452.0107_f32, -3231.5996_f32],
    [1455.2328_f32, -3246.6033_f32],
    [1460.3883_f32, -3261.8918_f32],
    [1469.3883_f32, -3283.7969_f32],
    [1476.9073_f32, -3301.7659_f32],
    [1484.451_f32, -3317.387_f32],
    [1491.6923_f32, -3333.2212_f32],
    [1496.9359_f32, -3345.5608_f32],
    [1502.3027_f32, -3358.6013_f32],
    [1506.7489_f32, -3372.7004_f32],
    [1510.11_f32, -3383.9995_f32],
    [1512.5968_f32, -3395.6545_f32],
    [1515.0536_f32, -3410.2654_f32],
    [1514.5925_f32, -3423.624_f32],
    [1514.4928_f32, -3436.5835_f32],
    [1512.3376_f32, -3450.0046_f32],
    [1510.5067_f32, -3461.6658_f32],
    [1508.2548_f32, -3476.4404_f32],
    [1506.7117_f32, -3491.9802_f32],
    [1505.4172_f32, -3507.2385_f32],
    [1505.1459_f32, -3521.4824_f32],
    [1505.573_f32, -3534.6238_f32],
    [1506.08_f32, -3549.345_f32],
    [1507.3258_f32, -3562.8994_f32],
    [1508.8307_f32, -3574.9143_f32],
    [1512.329_f32, -3590.541_f32],
    [1517.0793_f32, -3605.5889_f32],
    [1524.4507_f32, -3616.6672_f32],
    [1533.1003_f32, -3627.2056_f32],
    [1541.339_f32, -3637.2307_f32],
    [1548.2771_f32, -3647.2393_f32],
    [1554.9246_f32, -3658.4211_f32],
    [1558.8557_f32, -3669.215_f32],
    [1556.0629_f32, -3657.7402_f32],
    [1544.4569_f32, -3658.5786_f32],
    [1539.2046_f32, -3671.0535_f32],
    [1540.3856_f32, -3689.779_f32],
    [1542.3319_f32, -3712.4539_f32],
    [1543.7546_f32, -3732.1907_f32],
    [1545.5458_f32, -3751.1992_f32],
    [1546.7328_f32, -3764.9688_f32],
    [1549.4375_f32, -3779.205_f32],
    [1561.438_f32, -3778.899_f32],
    [1570.7512_f32, -3785.6714_f32],
    [1578.5027_f32, -3794.142_f32],
    [1592.6603_f32, -3802.2756_f32],
    [1606.3866_f32, -3806.1365_f32],
    [1619.0564_f32, -3809.3486_f32],
    [1630.6526_f32, -3812.2769_f32],
    [1641.649_f32, -3815.5388_f32],
    [1653.3043_f32, -3821.3706_f32],
    [1664.5414_f32, -3824.1758_f32],
    [1678.2164_f32, -3823.1655_f32],
    [1690.0402_f32, -3824.8835_f32],
    [1696.6113_f32, -3835.5417_f32],
    [1708.2788_f32, -3842.9746_f32],
    [1719.9346_f32, -3850.4465_f32],
    [1732.0581_f32, -3858.9854_f32],
    [1744.8762_f32, -3869.109_f32],
    [1754.9905_f32, -3877.9338_f32],
    [1765.523_f32, -3884.3694_f32],
    [1777.027_f32, -3887.2585_f32],
    [1788.6547_f32, -3887.5544_f32],
    [1799.9879_f32, -3885.3804_f32],
    [1811.7557_f32, -3883.9148_f32],
    [1823.0015_f32, -3886.6042_f32],
    [1834.549_f32, -3889.4868_f32],
    [1826.5305_f32, -3881.0203_f32],
    [1814.6177_f32, -3879.0894_f32],
    [1803.9241_f32, -3874.4023_f32],
    [1784.2286_f32, -3862.6206_f32],
    [1762.1558_f32, -3855.586_f32],
    [1748.417_f32, -3852.1565_f32],
    [1760.0696_f32, -3855.0654_f32],
    [1775.2461_f32, -3858.8538_f32],
    [1794.2706_f32, -3863.603_f32],
    [1814.1385_f32, -3868.5625_f32],
    [1836.6007_f32, -3874.1697_f32],
    [1850.1133_f32, -3877.9944_f32],
    [1868.6106_f32, -3885.5293_f32],
    [1909.6516_f32, -3892.4048_f32],
    [1925.7668_f32, -3888.6152_f32],
    [1938.2915_f32, -3885.7031_f32],
    [1950.2487_f32, -3882.38_f32],
    [1972.1451_f32, -3873.6733_f32],
    [2088.0212_f32, -3806.8894_f32],
    [2111.0117_f32, -3790.2815_f32],
    [2124.2598_f32, -3782.129_f32],
    [2139.8755_f32, -3755.3386_f32],
    [2153.2751_f32, -3727.451_f32],
    [2159.5393_f32, -3713.5295_f32],
    [2163.4304_f32, -3702.0796_f32],
    [2166.2632_f32, -3690.7908_f32],
    [2168.9507_f32, -3679.7776_f32],
    [2171.7668_f32, -3668.5544_f32],
    [2173.6304_f32, -3657.0774_f32],
    [2170.3645_f32, -3646.2268_f32],
    [2169.706_f32, -3633.138_f32],
    [2167.6536_f32, -3619.0242_f32],
    [2179.4192_f32, -3614.0146_f32],
    [2198.151_f32, -3610.6973_f32],
    [2214.429_f32, -3608.6638_f32],
    [2225.764_f32, -3608.6243_f32],
    [2238.668_f32, -3608.8208_f32],
    [2252.1926_f32, -3610.9102_f32],
    [2264.1528_f32, -3613.7512_f32],
    [2278.6414_f32, -3617.3677_f32],
    [2292.1157_f32, -3620.7314_f32],
    [2311.3733_f32, -3625.5386_f32],
    [2326.2751_f32, -3628.6226_f32],
    [2338.1191_f32, -3626.0225_f32],
    [2347.0479_f32, -3617.8652_f32],
    [2356.7139_f32, -3606.9941_f32],
    [2366.4824_f32, -3595.3003_f32],
    [2376.2908_f32, -3586.24_f32],
    [2388.4727_f32, -3584.5269_f32],
    [2400.0725_f32, -3584.2678_f32],
    [2409.089_f32, -3574.8945_f32],
    [2406.4636_f32, -3563.5493_f32],
    [2400.8494_f32, -3551.7563_f32],
    [2413.8298_f32, -3560.3325_f32],
    [2423.3254_f32, -3566.5735_f32],
    [2437.71_f32, -3576.3037_f32],
    [2447.7449_f32, -3583.465_f32],
    [2461.1155_f32, -3590.2073_f32],
    [2475.9358_f32, -3596.4033_f32],
    [2489.1782_f32, -3600.7476_f32],
    [2500.4888_f32, -3603.6272_f32],
    [2514.5166_f32, -3602.5283_f32],
    [2524.4365_f32, -3596.514_f32],
    [2535.296_f32, -3590.765_f32],
    [2543.917_f32, -3598.628_f32],
    [2557.649_f32, -3597.8474_f32],
    [2576.1191_f32, -3595.8547_f32],
    [2587.323_f32, -3593.2717_f32],
    [2590.953_f32, -3582.393_f32],
    [2588.7644_f32, -3564.0955_f32],
    [2584.1555_f32, -3545.2327_f32],
    [2580.0625_f32, -3534.4053_f32],
    [2580.2053_f32, -3546.6233_f32],
    [2582.3582_f32, -3559.3528_f32],
    [2583.0793_f32, -3570.828_f32],
    [2584.5012_f32, -3584.272_f32],
    [2585.8447_f32, -3601.8389_f32],
    [2587.2498_f32, -3618.583_f32],
    [2587.8457_f32, -3634.126_f32],
    [2587.074_f32, -3649.2302_f32],
    [2584.4585_f32, -3665.473_f32],
    [2581.978_f32, -3680.8772_f32],
    [2577.7915_f32, -3693.576_f32],
    [2572.6238_f32, -3704.4946_f32],
    [2567.2283_f32, -3715.6096_f32],
    [2576.6628_f32, -3723.0254_f32],
    [2591.3718_f32, -3728.1328_f32],
    [2614.241_f32, -3734.0322_f32],
    [2637.416_f32, -3736.654_f32],
    [2652.914_f32, -3731.0732_f32],
    [2669.9253_f32, -3726.6914_f32],
    [2687.9453_f32, -3725.981_f32],
    [2705.4956_f32, -3730.159_f32],
    [2721.27_f32, -3734.0967_f32],
    [2735.1738_f32, -3737.5674_f32],
    [2748.822_f32, -3739.1633_f32],
    [2761.1472_f32, -3736.2815_f32],
    [2772.769_f32, -3739.717_f32],
    [2770.5781_f32, -3726.231_f32],
    [2765.8416_f32, -3712.7078_f32],
    [2760.7236_f32, -3701.7434_f32],
    [2769.159_f32, -3711.1067_f32],
    [2799.0679_f32, -3734.4639_f32],
    [2855.1042_f32, -3760.2698_f32],
    [2914.0913_f32, -3777.2207_f32],
    [2984.3828_f32, -3790.9233_f32],
    [3030.0073_f32, -3786.1528_f32],
    [3045.7395_f32, -3784.2075_f32],
    [3047.5872_f32, -3767.3933_f32],
    [3044.1147_f32, -3753.7783_f32],
    [3038.9084_f32, -3734.5361_f32],
    [3033.0818_f32, -3723.9307_f32],
    [3044.879_f32, -3726.9873_f32],
    [3062.3281_f32, -3734.5715_f32],
    [3099.4717_f32, -3750.1453_f32],
    [3130.3538_f32, -3764.2566_f32],
    [3158.6235_f32, -3777.4238_f32],
    [3170.4824_f32, -3780.384_f32],
    [3183.9834_f32, -3782.5417_f32],
    [3207.4138_f32, -3763.7505_f32],
    [3221.4734_f32, -3760.952_f32],
    [3238.913_f32, -3764.8467_f32],
    [3255.4177_f32, -3768.216_f32],
    [3270.6614_f32, -3770.0483_f32],
    [3256.893_f32, -3765.182_f32],
    [3253.746_f32, -3754.1758_f32],
    [3263.723_f32, -3747.8257_f32],
    [3278.883_f32, -3734.5613_f32],
    [3289.1702_f32, -3723.8428_f32],
    [3297.7605_f32, -3714.141_f32],
    [3307.178_f32, -3704.9082_f32],
    [3316.2769_f32, -3696.8716_f32],
    [3323.9849_f32, -3687.6675_f32],
    [3327.7673_f32, -3675.124_f32],
    [3328.3171_f32, -3662.5774_f32],
    [3321.324_f32, -3633.4583_f32],
    [3299.4285_f32, -3574.8396_f32],
    [3273.0044_f32, -3522.8638_f32],
    [3230.1606_f32, -3458.9924_f32],
    [3201.1638_f32, -3409.6316_f32],
    [3191.2498_f32, -3383.515_f32],
    [3185.2505_f32, -3366.9143_f32],
    [3180.8784_f32, -3356.314_f32],
    [3179.5212_f32, -3344.1387_f32],
    [3179.9893_f32, -3330.1658_f32],
    [3180.5654_f32, -3312.9578_f32],
    [3187.7505_f32, -3288.1445_f32],
    [3196.5203_f32, -3261.7825_f32],
    [3203.0588_f32, -3245.5173_f32],
    [3210.768_f32, -3233.8743_f32],
    [3218.66_f32, -3224.9504_f32],
    [3224.4773_f32, -3212.0815_f32],
    [3228.6936_f32, -3200.8828_f32],
    [3229.763_f32, -3179.401_f32],
    [3230.6106_f32, -3141.4473_f32],
    [3231.0396_f32, -3122.0564_f32],
    [3231.3142_f32, -3109.882_f32],
    [3229.399_f32, -3098.66_f32],
    [3225.6975_f32, -3086.6814_f32],
    [3217.5789_f32, -3073.8533_f32],
    [3205.4927_f32, -3061.859_f32],
    [3193.169_f32, -3054.727_f32],
    [3179.5603_f32, -3047.615_f32],
    [3166.057_f32, -3039.3413_f32],
    [3151.5977_f32, -3029.9304_f32],
    [3140.702_f32, -3022.863_f32],
    [3130.8335_f32, -3015.4739_f32],
    [3123.7688_f32, -3006.3145_f32],
    [3119.6145_f32, -2992.9827_f32],
    [3119.9082_f32, -2970.555_f32],
    [3115.7031_f32, -2957.589_f32],
    [3104.563_f32, -2949.6309_f32],
    [3091.2783_f32, -2941.3152_f32],
    [3069.7122_f32, -2929.3489_f32],
    [3049.3638_f32, -2916.5225_f32],
    [3038.152_f32, -2908.4963_f32],
    [3029.6062_f32, -2899.2563_f32],
    [3028.1182_f32, -2884.3718_f32],
    [3034.1624_f32, -2870.885_f32],
    [3042.2468_f32, -2858.9902_f32],
    [3047.0972_f32, -2847.9395_f32],
    [3048.852_f32, -2832.6172_f32],
    [3056.0017_f32, -2819.398_f32],
    [3064.4143_f32, -2802.3945_f32],
    [3071.443_f32, -2786.5203_f32],
    [3069.7134_f32, -2774.0552_f32],
    [3060.9277_f32, -2761.2437_f32],
    [3051.388_f32, -2744.1914_f32],
    [3043.6843_f32, -2733.375_f32],
    [3035.6382_f32, -2722.896_f32],
    [3024.3354_f32, -2715.379_f32],
    [3013.0286_f32, -2709.5618_f32],
    [3000.4766_f32, -2701.2188_f32],
    [2990.4094_f32, -2693.271_f32],
    [2982.3093_f32, -2685.3345_f32],
    [2982.075_f32, -2673.9617_f32],
    [2972.9463_f32, -2666.509_f32],
    [2961.6516_f32, -2663.4187_f32],
    [2949.6064_f32, -2668.6274_f32],
    [2937.2798_f32, -2669.7747_f32],
    [2928.0886_f32, -2658.0576_f32],
    [2919.745_f32, -2645.5964_f32],
    [2911.4548_f32, -2632.7456_f32],
    [2901.8203_f32, -2615.1853_f32],
    [2896.0356_f32, -2604.51_f32],
    [2884.5718_f32, -2593.7397_f32],
    [2873.6519_f32, -2583.2463_f32],
    [2863.1228_f32, -2573.4963_f32],
    [2854.2751_f32, -2564.0398_f32],
    [2847.531_f32, -2552.6914_f32],
    [2843.2917_f32, -2541.8267_f32],
    [2832.822_f32, -2534.8_f32],
    [2820.9712_f32, -2531.7693_f32],
    [2809.3274_f32, -2528.8628_f32],
    [2797.1072_f32, -2523.5737_f32],
    [2784.4253_f32, -2515.8354_f32],
    [2772.3184_f32, -2508.699_f32],
    [2761.0984_f32, -2505.8982_f32],
    [2749.2288_f32, -2502.935_f32],
    [2736.3076_f32, -2499.7097_f32],
    [2720.8723_f32, -2495.8567_f32],
    [2702.035_f32, -2491.1545_f32],
    [2689.1653_f32, -2487.232_f32],
    [2677.6765_f32, -2483.4707_f32],
    [2665.6567_f32, -2481.962_f32],
    [2650.1948_f32, -2482.6404_f32],
    [2638.8936_f32, -2479.819_f32],
    [2609.4976_f32, -2467.8315_f32],
    [2599.5789_f32, -2461.0442_f32],
    [2584.5427_f32, -2451.7678_f32],
    [2572.2502_f32, -2445.227_f32],
    [2559.7173_f32, -2438.76_f32],
    [2547.004_f32, -2435.0173_f32],
    [2531.8088_f32, -2428.9895_f32],
    [2520.1174_f32, -2423.6106_f32],
    [2503.9778_f32, -2413.7515_f32],
    [2492.3884_f32, -2405.7837_f32],
    [2478.6924_f32, -2397.6716_f32],
    [2465.03_f32, -2393.137_f32],
    [2453.1243_f32, -2393.564_f32],
    [2442.3137_f32, -2399.7573_f32],
    [2432.435_f32, -2406.7341_f32],
    [2423.6902_f32, -2415.094_f32],
    [2415.1313_f32, -2422.715_f32],
    [2406.7463_f32, -2430.739_f32],
    [2397.5808_f32, -2437.4214_f32],
    [2386.592_f32, -2440.578_f32],
    [2375.9985_f32, -2444.6746_f32],
    [2364.6821_f32, -2441.9392_f32],
    [2358.529_f32, -2431.588_f32],
    [2360.5078_f32, -2420.0571_f32],
];
}
fn inside(poly: &[[f32; 2]], x: f32, z: f32) -> bool {
    let mut hit = false;
    let mut prev = poly[poly.len() - 1];
    for &[u, v] in poly {
        if (v > z) != (prev[1] > z) && x < u + (prev[0] - u) * (z - v) / (prev[1] - v) {
            hit = !hit;
        }
        prev = [u, v];
    }
    hit
}
pub(crate) fn downtown(x: f32, z: f32) -> bool {
    (1440. ..=3330.).contains(&x)
        && (-3900. ..=-2390.).contains(&z)
        && inside(studio06::DOWNTOWN, x, z)
}
pub mod kovik {
fn atlas_cell(x: f32, z: f32) -> Option<usize> {
    if !(-512. ..4608.).contains(&x) || !(-5632. ..-512.).contains(&z) {
        return None;
    }
    let row = (z.floor() as i32 + 5632) as usize / 4;
    let col = (x.floor() as i32 + 512) as usize / 4;
    Some(row * 1280 + col)
}

pub(crate) fn zone(x: f32, z: f32) -> u8 {
    let zones: &[u8; 1280 * 1280] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas152/zones.bin");
    atlas_cell(x, z).map_or(0, |i| zones[i])
}


}
}
fn planes(vp: Mat4) -> [Vec4; 4] {
    let m = vp.transpose();
    let w = m.w_axis;
    [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
        .map(|p| p / p.truncate().length().max(1e-5))
}

fn main(){
    let f=traffic::for_map(true);
    for j in 0..690 {
        let ticks=(4*j) as f32;
        let p=at(ticks/120.-LEAD);
        let (relative,vp)=camera(p,2853./2007.);
        let eye=p.p+relative;
        let time=(ticks+2.)/120.;
        let clip=planes(vp);
        let cut=f32::INFINITY;
        let mut poses=Vec::<[u32;11]>::new();
        for m in &f.models {
            let nose=m
                        .vertices
                        .chunks_exact(40)
                        .map(|v| f32::from_le_bytes(v[8..12].try_into().unwrap()))
                        .fold(0., f32::max);
            for car in &m.cars {
                let (pos,q)=f.pose(car,time);
                if crate::world::kovik::zone(pos.x, pos.z) & 127 != 0
                    || pos.distance_squared(eye) > cut.min(1350.).powi(2)
                    || clip.iter().any(|p| p.truncate().dot(pos - eye) < -8.)
                {
                    continue;
                }

                let [r,g,b]=car.tint;
                poses.push([pos.x,pos.y,pos.z,q.x,q.y,q.z,q.w,r,g,b,nose].map(f32::to_bits));
            }
        }
        println!("{:?}",poses);
    }
}
