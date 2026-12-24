//! C05 R4dyn · offline solver for the frozen destinations and DYN-01..06.
//!
//! Build (CPU only, std + the read-only sky-world crate of dev221c):
//!   rustc --edition 2021 -O --crate-type rlib --crate-name sky_world <src>/crates/sky-world/src/lib.rs -o tmp/libsky_world.rlib
//!   rustc --edition 2021 -O --extern sky_world=tmp/libsky_world.rlib dynamic/tools/views.rs -o tmp/views
//!   tmp/views tmp/occ.bin tmp/k06tris.bin > evidence/views.json
//!
//! Destinations use `dyn219::destination` (the runtime arithmetic, real
//! sky_world::relief::surface/water). Each view looks at the facade facing it, along
//! the shell's ±axis normal. A candidate (distance, elevation) passes when:
//! * eye ≥ 3 m above ground and above water;
//! * the sight line from the eye to each of 9 facade points stays ≥ 1 m above
//!   terrain (1 m steps, f64);
//! * no real structural triangle (all eight packets within 160 m, plus the
//!   K06-340 copies at the other two sites) cuts any of those 9 sight lines;
//! * all 8 corners of the building box are inside a 43° vertical frustum with
//!   aspect 1.0 (conservative) and 2° margin, and the building spans ≥ 18 %
//!   of the frame height.
//! The first passing candidate in a fixed order is frozen. Words are rounded
//! to f32 once; the miss distance of the f32 forward ray at the target is
//! reported.

#[path = "dyn219.rs"]
#[allow(dead_code)]
mod dyn219;

use std::io::Read;

type V3 = [f64; 3];
fn sub(a: V3, b: V3) -> V3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn add(a: V3, b: V3) -> V3 {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}
fn mul(a: V3, k: f64) -> V3 {
    [a[0] * k, a[1] * k, a[2] * k]
}
fn dot(a: V3, b: V3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: V3, b: V3) -> V3 {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
fn len(a: V3) -> f64 {
    dot(a, a).sqrt()
}

fn load(path: &str) -> Vec<[f32; 9]> {
    let mut b = vec![];
    std::fs::File::open(path)
        .unwrap()
        .read_to_end(&mut b)
        .unwrap();
    let n = u32::from_le_bytes(b[..4].try_into().unwrap()) as usize;
    assert_eq!(b.len(), 4 + n * 36);
    b[4..]
        .chunks_exact(36)
        .map(|c| {
            std::array::from_fn(|i| f32::from_le_bytes(c[i * 4..i * 4 + 4].try_into().unwrap()))
        })
        .collect()
}

/// Uniform xz grid of triangle indices (8 m cells).
struct Grid {
    x0: f64,
    z0: f64,
    nx: usize,
    nz: usize,
    cells: Vec<Vec<u32>>,
}
const CELL: f64 = 8.0;
impl Grid {
    fn new(t: &[[f32; 9]]) -> Self {
        let (mut x0, mut z0, mut x1, mut z1) = (f64::MAX, f64::MAX, f64::MIN, f64::MIN);
        for v in t {
            for k in 0..3 {
                x0 = x0.min(v[3 * k] as f64);
                x1 = x1.max(v[3 * k] as f64);
                z0 = z0.min(v[3 * k + 2] as f64);
                z1 = z1.max(v[3 * k + 2] as f64);
            }
        }
        let nx = ((x1 - x0) / CELL) as usize + 1;
        let nz = ((z1 - z0) / CELL) as usize + 1;
        let mut cells = vec![vec![]; nx * nz];
        for (i, v) in t.iter().enumerate() {
            let xs = [v[0], v[3], v[6]].map(f64::from);
            let zs = [v[2], v[5], v[8]].map(f64::from);
            let ax = ((xs.iter().cloned().fold(f64::MAX, f64::min) - x0) / CELL) as usize;
            let bx = ((xs.iter().cloned().fold(f64::MIN, f64::max) - x0) / CELL) as usize;
            let az = ((zs.iter().cloned().fold(f64::MAX, f64::min) - z0) / CELL) as usize;
            let bz = ((zs.iter().cloned().fold(f64::MIN, f64::max) - z0) / CELL) as usize;
            for x in ax..=bx.min(nx - 1) {
                for z in az..=bz.min(nz - 1) {
                    cells[x * nz + z].push(i as u32);
                }
            }
        }
        Self {
            x0,
            z0,
            nx,
            nz,
            cells,
        }
    }
    /// Candidate triangles for a segment (cells of its xz bounding box).
    fn near(&self, a: V3, b: V3, out: &mut Vec<u32>) {
        out.clear();
        let cx = |x: f64| (((x - self.x0) / CELL).floor().max(0.0) as usize).min(self.nx - 1);
        let cz = |z: f64| (((z - self.z0) / CELL).floor().max(0.0) as usize).min(self.nz - 1);
        for x in cx(a[0].min(b[0]))..=cx(a[0].max(b[0])) {
            for z in cz(a[2].min(b[2]))..=cz(a[2].max(b[2])) {
                out.extend_from_slice(&self.cells[x * self.nz + z]);
            }
        }
        out.sort_unstable();
        out.dedup();
    }
}

/// Möller–Trumbore, segment a→b, hit strictly inside (0.001, 0.999).
fn hits(t: &[f32; 9], a: V3, b: V3) -> bool {
    let p = |k: usize| [t[3 * k] as f64, t[3 * k + 1] as f64, t[3 * k + 2] as f64];
    let (v0, v1, v2) = (p(0), p(1), p(2));
    let d = sub(b, a);
    let e1 = sub(v1, v0);
    let e2 = sub(v2, v0);
    let h = cross(d, e2);
    let det = dot(e1, h);
    if det.abs() < 1e-12 {
        return false;
    }
    let f = 1.0 / det;
    let s = sub(a, v0);
    let u = f * dot(s, h);
    if !(0.0..=1.0).contains(&u) {
        return false;
    }
    let q = cross(s, e1);
    let v = f * dot(d, q);
    if v < 0.0 || u + v > 1.0 {
        return false;
    }
    let tt = f * dot(e2, q);
    tt > 0.001 && tt < 0.999
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let occ = load(&args[1]);
    let k06 = load(&args[2]); let extra=load(&args[3]);
    let terrain = dyn219::Terrain {
        ground: sky_world::relief::surface,
        water: sky_world::water,
    };
    let near = dyn219::destination(terrain, [80.,-72.], &[]).expect("near");
    let far = dyn219::destination(terrain, [-16.,-496.], &[]).expect("far");
    let shell = dyn219::shell_f32();
    let (ax, az) = (shell[6] as f64, shell[7] as f64);
    let bx = dyn219::BOX.map(f64::from);
    let sites = [("old", [0f32; 3]), ("near", near), ("far", far)];
    // Occluders: the real neighbourhood + K06-340 at every other site.
    let shifted = |o: [f32; 3]| -> Vec<[f32; 9]> {
        k06.iter()
            .map(|t| std::array::from_fn(|i| t[i] + o[i % 3]))
            .collect()
    };
    let g = |x: f64, z: f64| sky_world::relief::surface(x, z);
    let w = |x: f64, z: f64| sky_world::water(x, z);
    let mut out = vec![];
    let mut ids = 0;
    for (si, &(site, o)) in sites.iter().enumerate() {
        let mut tris = occ.clone();
        for (sj, &(_, o2)) in sites.iter().enumerate() {
            if sj != si {
                tris.extend(shifted(o2));
            }
        }
        let grid = Grid::new(&tris);
        let o = o.map(f64::from);
        let lo = [bx[0] + o[0], bx[1] + o[1], bx[2] + o[2]];
        let hi = [bx[3] + o[0], bx[4] + o[1], bx[5] + o[2]];
        let c = [
            shell[0] as f64 + o[0],
            (lo[1] + hi[1]) / 2.,
            shell[2] as f64 + o[2],
        ];
        let ground_c = g(c[0], c[2]);
        for side in [1.0f64, -1.0] {
            ids += 1;
            let n = [side * ax, 0., side * az];
            let lat = [az, 0., -ax];
            let (ex, ez) = (shell[3] as f64, shell[5] as f64);
            let face = add(c, mul(n, ex + 0.3));
            let mut pts = vec![];
            for u in [-0.8, 0.0, 0.8] {
                for v in [0.1, 0.5, 0.9] {
                    let y = lo[1] + (hi[1] - lo[1]) * v;
                    let p = add(face, mul(lat, u * ez));
                    pts.push([p[0], y, p[2]]);
                }
            }
            let corners: Vec<V3> = (0..8)
                .map(|i| {
                    [
                        if i & 1 == 0 { lo[0] } else { hi[0] },
                        if i & 2 == 0 { lo[1] } else { hi[1] },
                        if i & 4 == 0 { lo[2] } else { hi[2] },
                    ]
                })
                .collect();
            let mut why = vec![];
            let mut chosen = None;
            let mut cand = vec![];
            'search: for d in [70.0, 60.0, 80.0, 50.0, 90.0, 100.0, 120.0, 140.0] {
                for el in [15.0f64, 10.0, 20.0, 25.0, 30.0, 35.0, 40.0, 50.0] {
                    let r = el.to_radians();
                    let eye = add(c, add(mul(n, d * r.cos()), [0., d * r.sin(), 0.]));
                    let ge = g(eye[0], eye[2]);
                    if eye[1] < ge + 3.0 || eye[1] < w(eye[0], eye[2]) + 3.0 {
                        why.push(format!("d{d} e{el}: eye {:.1} m above ground", eye[1] - ge));
                        continue;
                    }
                    let mut blocked = None;
                    'rays: for p in &pts {
                        let seg = sub(*p, eye);
                        let l = len(seg);
                        let steps = l.ceil() as usize;
                        for k in 0..steps {
                            let q = add(eye, mul(seg, k as f64 / l));
                            if q[1] < g(q[0], q[2]).max(w(q[0],q[2])) + 1.0 {
                                blocked = Some(format!("terrain at {:.0}/{:.0} m", k, l));
                                break 'rays;
                            }
                        }
                        grid.near(eye, *p, &mut cand);
                        if let Some(&i) = cand.iter().find(|&&i| hits(&tris[i as usize], eye, *p)) {
                            blocked = Some(format!("triangle {i}"));
                            break 'rays;
                        }
                    }
                    if let Some(b) = blocked {
                        why.push(format!("d{d} e{el}: {b}"));
                        continue;
                    }
                    let fwd = mul(sub(c, eye), 1.0 / len(sub(c, eye)));
                    let up0 = [0., 1., 0.];
                    let right = {
                        let r = cross(fwd, up0);
                        mul(r, 1.0 / len(r))
                    };
                    let up = cross(right, fwd);
                    let half = (21.5f64 - 2.0).to_radians().tan();
                    let (mut ymin, mut ymax) = (f64::MAX, f64::MIN);
                    let fits = corners.iter().all(|k| {
                        let v = sub(*k, eye);
                        let z = dot(v, fwd);
                        let (x, y) = (dot(v, right) / z, dot(v, up) / z);
                        ymin = ymin.min(y);
                        ymax = ymax.max(y);
                        z > 0.15 && x.abs() < half && y.abs() < half
                    });
                    let span = (ymax - ymin) / (2.0 * 21.5f64.to_radians().tan());
                    if !fits || span < 0.18 {
                        why.push(format!("d{d} e{el}: frustum fits={fits} span={span:.2}"));
                        continue;
                    }
                    chosen = Some((d, el, eye, span, ge));
                    break 'search;
                }
            }
            let (d, el, eye, span, ge) =
                chosen.unwrap_or_else(|| panic!("{site} side {side}: no clear view: {why:?}"));
            // Sanity: the intersector must see the target building itself on a
            // ray through it, and the grid must have offered real candidates.
            let own = shifted(o.map(|x| x as f32));
            let through = add(c, mul(n, -(ex + 0.3)));
            let self_hit = own.iter().any(|t| hits(t, eye, through));
            assert!(
                self_hit,
                "{site} {side}: intersector does not see the building itself"
            );
            let mut tested = 0usize;
            for p in &pts {
                grid.near(eye, *p, &mut cand);
                tested += cand.len();
            }
            assert!(tested > 0 || site != "old", "grid offered no candidates");
            // Brute force over every occluder (no grid) must agree: clear.
            let brute = pts
                .iter()
                .map(|p| tris.iter().filter(|t| hits(t, eye, *p)).count())
                .sum::<usize>();
            assert_eq!(
                brute, 0,
                "{site} {side}: brute force finds {brute} occluding triangles"
            );
            eprintln!(
                "{site} {side}: grid candidates on the 9 rays {tested}; brute force over {} triangles: 0 hits; self-hit {self_hit}",
                tris.len()
            );
            
            let other_hits=pts.iter().map(|p|extra.iter().filter(|t|hits(t,eye,*p)).count()).sum::<usize>();
            eprintln!("other (nonstructural triangle proxy) intersections: {other_hits}");
            let tree_buf=std::fs::read("trees.raw").unwrap();
            let mut crown_hits=0;
            for raw in tree_buf.chunks_exact(36){
              let q:[f64;5]=std::array::from_fn(|i|f32::from_le_bytes(raw[i*4..i*4+4].try_into().unwrap()) as f64);
              for p in &pts{
                let d=sub(*p,eye);
                let u=(((q[0]-eye[0])*d[0]+(q[2]-eye[2])*d[2])/(d[0]*d[0]+d[2]*d[2])).clamp(0.,1.);
                let pt=add(eye,mul(d,u));
                if (pt[0]-q[0]).hypot(pt[2]-q[2])<1.45*q[4]+1. && pt[1]<q[1]+q[3]+1. {crown_hits+=1;}
              }
            }
            eprintln!("trees intersecting the nine rays (height tested at closest xz): {crown_hits}");
            // f32 words, computed once from f64.
            let v = sub(c, eye);
            let yaw = v[0].atan2(-v[2]);
            let pitch = v[1].atan2((v[0] * v[0] + v[2] * v[2]).sqrt());
            let (e32, y32, p32, t32) = (
                eye.map(|x| x as f32),
                yaw as f32,
                pitch as f32,
                c.map(|x| x as f32),
            );
            // Miss distance of the f32 forward ray at the target.
            let (yy, pp) = (y32 as f64, p32 as f64);
            let f = [pp.cos() * yy.sin(), pp.sin(), -pp.cos() * yy.cos()];
            let rel = sub(t32.map(f64::from), e32.map(f64::from));
            let miss = len(sub(rel, mul(f, dot(rel, f))));
            let ulp = |x: f32| f32::from_bits(x.abs().to_bits() + 1) - x.abs();
            out.push(format!(
                "{{\"id\":\"DRY-{ids:02}\",\"site\":\"{site}\",\"side\":\"{}\",\"eye\":[{:.4},{:.4},{:.4}],\"yaw\":{:.7},\"pitch\":{:.7},\"target\":[{:.4},{:.4},{:.4}],\"distance\":{d},\"elevation_deg\":{el},\"eye_agl\":{:.2},\"ground_eye\":{ge:.3},\"ground_target\":{ground_c:.3},\"span\":{span:.3},\"miss_m\":{miss:.6},\"eye_ulp_m\":{:.6},\"bits\":{{\"eye\":[\"{:08x}\",\"{:08x}\",\"{:08x}\"],\"yaw\":\"{:08x}\",\"pitch\":\"{:08x}\",\"target\":[\"{:08x}\",\"{:08x}\",\"{:08x}\"]}},\"rejected_before\":{}}}",
                if side > 0.0 { "front" } else { "back" },
                eye[0], eye[1], eye[2], yaw, pitch, c[0], c[1], c[2], eye[1] - ge,
                ulp(e32[2]).max(ulp(e32[0])),
                e32[0].to_bits(), e32[1].to_bits(), e32[2].to_bits(), y32.to_bits(), p32.to_bits(),
                t32[0].to_bits(), t32[1].to_bits(), t32[2].to_bits(), why.len()
            ));
        }
    }
    println!("{{\"near_offset\":[{:.4},{:.6},{:.4}],\"near_dy_bits\":\"{:08x}\",\"far_offset\":[{:.4},{:.6},{:.4}],\"far_dy_bits\":\"{:08x}\",\"occluders\":{},\"views\":[", near[0], near[1], near[2], near[1].to_bits(), far[0], far[1], far[2], far[1].to_bits(), occ.len());
    println!("{}", out.join(",\n"));
    println!("]}}");
}
