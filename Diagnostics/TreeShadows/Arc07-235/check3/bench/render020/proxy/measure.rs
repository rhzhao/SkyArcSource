//! Small measurement: real sky-world terrain tiles and graphics/assets/cabin.mesh.
//! Usage: measure <path-to-cabin.mesh>   (prints JSON lines)
#[path = "../../../graphics/src/world/proxy.rs"]
#[allow(dead_code)]
mod proxy;
use proxy::*;
use std::time::Instant;

fn report(name: &str, src: &Source, mode: Mode, label: &str) {
    let t = Instant::now();
    let r = build(src, mode);
    let ms = t.elapsed().as_secs_f64() * 1e3;
    let proj = Projection::from_fov(0.9, 900., 1800., 0.4);
    match r {
        Ok(p) => {
            let t = Instant::now();
            let v = verify(src, &p, (p.error_m * 4.).max(0.05), 50_000_000);
            let vms = t.elapsed().as_secs_f64() * 1e3;
            // px error at 3 km receiver distance with the detail.rs formula
            let px = |near: f32| p.error_m * proj.focal_in_px.max(proj.focal_out_px) * (1. + proj.off_axis) / (near - p.error_m);
            println!(
                "{{\"case\":\"{name}\",\"mode\":\"{label}\",\"src_tris\":{},\"proxy_tris\":{},\"ratio\":{:.4},\"error_m\":{:.6},\"sampled_m\":{:.6},\"px_at_3km\":{:.4},\"px_at_10km\":{:.4},\"ms\":{ms:.1},\"verify_m\":{},\"verify_ms\":{vms:.1},\"seam_hash\":\"{:016x}\",\"source_hash\":\"{:016x}\"}}",
                p.source_triangles, p.indices.len() / 3, (p.indices.len() / 3) as f64 / p.source_triangles as f64,
                p.error_m, p.sampled_m, px(3000.), px(10000.), v.map_or("null".into(), |x| format!("{x:.6}")), p.seam_hash, p.source_hash
            );
        }
        Err(e) => println!("{{\"case\":\"{name}\",\"mode\":\"{label}\",\"error\":\"{e:?}\",\"ms\":{ms:.1}}}"),
    }
}

fn main() {
    // Terrain: 512 m tiles, 4 m posts, from the real relief (sky_world::ground).
    let n = 129;
    let idx = grid_indices(n, n);
    for (name, cx, cz) in [("terrain_origin", 0f64, 0f64), ("terrain_e6k", 6144., -2048.), ("terrain_far", -14336., 12288.)] {
        let mut p = Vec::with_capacity(n * n);
        for z in 0..n {
            for x in 0..n {
                let (wx, wz) = (cx - 256. + x as f64 * 4., cz - 256. + z as f64 * 4.);
                p.push([wx as f32, sky_world::ground(wx, wz) as f32, wz as f32]);
            }
        }
        let src = Source { positions: &p, indices: &idx, materials: None, locked: &[] };
        report(name, &src, Mode::Exact, "exact");
        for e in [0.5f32, 1., 4.] {
            report(name, &src, Mode::Bounded { max_error_m: e, target_ratio: 0.005 }, &format!("bounded_{e}m"));
        }
    }
    // Real asset: ARC09M01, 44-byte vertices (p, n, paint, part).
    let path = std::env::args().nth(1).expect("cabin.mesh path");
    let d = std::fs::read(path).unwrap();
    assert_eq!(&d[..8], b"ARC09M01");
    let u = |i: usize| u32::from_le_bytes(d[i..i + 4].try_into().unwrap());
    let f = |i: usize| f32::from_le_bytes(d[i..i + 4].try_into().unwrap());
    let (mut pos, mut parts, mut ind, mut mats) = (vec![], vec![], vec![], vec![]);
    let mut c = 12;
    for _ in 0..u(8) {
        let (nv, ni) = (u(c + 4) as usize, u(c + 8) as usize);
        c += 12;
        let base = pos.len() as u32;
        for _ in 0..nv {
            pos.push([f(c), f(c + 4), f(c + 8)]);
            parts.push(f(c + 40) as u32);
            c += 44;
        }
        for _ in 0..ni {
            ind.push(base + u(c));
            c += 4;
        }
    }
    for t in ind.chunks_exact(3) {
        mats.push(parts[t[0] as usize]);
    }
    let src = Source { positions: &pos, indices: &ind, materials: Some(&mats), locked: &[] };
    report("cabin_mesh", &src, Mode::Exact, "exact");
    for e in [0.01f32, 0.05] {
        report("cabin_mesh", &src, Mode::Bounded { max_error_m: e, target_ratio: 0.1 }, &format!("bounded_{e}m"));
    }
    // Dynamic bookkeeping cost: 4000 objects, demolish + low sun + publish.
    let mut reg = Registry::new([0.8, 0.6, 0.], Reach::default());
    for i in 0..4000u64 {
        let (x, z) = ((i % 64) as f32 * 60., (i / 64) as f32 * 60.);
        reg.apply(Change::Add(Object { id: i, class: Class::Building, bounds: Aabb { min: [x, 0., z], max: [x + 20., 30. + (i % 7) as f32 * 10., z + 20.] }, reflective: i % 13 == 0, local_space: false, seam_group: None }));
    }
    let t = Instant::now();
    let imp = reg.apply(Change::Remove(2080));
    let rm = t.elapsed().as_secs_f64() * 1e3;
    let t = Instant::now();
    let sun = reg.apply(Change::Sun([5f32.to_radians().cos(), 5f32.to_radians().sin(), 0.]));
    let sm = t.elapsed().as_secs_f64() * 1e3;
    let t = Instant::now();
    let snap = reg.publish(1, 0, |_| None);
    let pm = t.elapsed().as_secs_f64() * 1e3;
    println!("{{\"case\":\"registry_4000\",\"remove_ms\":{rm:.3},\"remove_affected\":{},\"sun_ms\":{sm:.3},\"sun_affected\":{},\"publish_ms\":{pm:.3},\"items\":{}}}", imp.affected.len(), sun.affected.len(), snap.items.len());
}
