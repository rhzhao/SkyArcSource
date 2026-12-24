// Small frozen district fixtures. Independent CPU checks, no timed execution.
use super::*;
use std::{collections::BTreeMap, io::Write};

fn packet(raw: &[u8]) -> Mesh {
    assert_eq!(&raw[..8], b"KOVIK005");
    let read = |i: usize| u32::from_le_bytes(raw[i..i + 4].try_into().unwrap());
    let mut ptr = 20;
    let mut m = Mesh::default();
    let mut bins = BTreeMap::new();
    for _ in 0..read(8) {
        let n = raw[ptr];
        let detail = raw[ptr + 1];
        let k = raw[ptr + 2];
        assert!((3..=4).contains(&n) && detail <= 3);
        let a = m.vertices.len() as u32;
        ptr += 6;
        for _ in 0..n {
            let p = [0, 4, 8].map(|offset| f32::from_bits(read(ptr + offset)));
            ptr += 12;
            m.vertices.push(Vertex {
                p,
                part: 3.5,
                paint: [0., 0., 0., k as f32],
            });
        }
        if (24..=27).contains(&k) {
            ptr += 12;
        }
        let p = m.vertices[a as usize].p;
        let key = (
            detail,
            (p[0] / 448.).floor() as i32,
            (p[2] / 448.).floor() as i32,
        );
        let ix = bins.entry(key).or_insert_with(Vec::new);
        ix.extend([a, a + 1, a + 2]);
        if n == 4 {
            ix.extend([a, a + 2, a + 3]);
        }
    }
    for (_, ix) in bins {
        m.indices.extend(ix);
        m.parent(true, true);
    }
    assert_eq!(m.vertices.len(), read(12) as usize);
    assert_eq!(m.indices.len(), read(16) as usize);
    assert!(m.vertices.len() < 1_000_000);
    m
}

// Deliberately independent of V1. Compute both FMA and non-FMA forward clip
// coordinates *per actual vertex*. All must be outside the nominated side.
fn check_vertex(u: Uniforms, p: [f32; 3], side: u8) -> f32 {
    let [x, y, z] = [0, 1, 2].map(|j| p[j] - u.origin[j]);
    let m = u.vp;
    let mut least = f32::INFINITY;
    for fused in [true, false] {
        let row = |r: usize| {
            if fused {
                m[r].mul_add(x, m[r + 4].mul_add(y, m[r + 8].mul_add(z, m[r + 12])))
            } else {
                ((m[r] * x + m[r + 4] * y) + m[r + 8] * z) + m[r + 12]
            }
        };
        let w = row(3);
        assert!(w > row(2) && row(2) > 0.);
        let d = match side {
            1 => -row(0) - w,
            2 => row(0) - w,
            3 => -row(1) - w,
            4 => row(1) - w,
            _ => panic!(),
        };
        assert!(d > 0., "side={side} vertex={p:?} margin={d}");
        least = least.min(d);
    }
    least
}

fn flight(xyz: [f32; 3], yaw: f32, pitch: f32, aspect: f32) -> Uniforms {
    let (s, c) = yaw.to_radians().sin_cos();
    let (d, h) = pitch.to_radians().sin_cos();
    let ky = 1. / 19.5f32.to_radians().tan();
    let kx = ky / aspect;
    Uniforms {
        origin: [xyz[0], xyz[1], xyz[2], 0.],
        vp: [
            c * kx,
            s * d * ky,
            0.,
            s * h,
            0.,
            h * ky,
            0.,
            -d,
            s * kx,
            -c * d * ky,
            0.,
            -c * h,
            0.,
            0.,
            0.55,
            30.5,
        ],
    }
}

#[test]
fn frozen_port_geometry() {
    // Samples derived from nora.rs path knots. Keep every parent admitted for
    // this test, including ones rejected by the unmodified LOD/frustum gate.
    let root = std::path::PathBuf::from(std::env::var_os("FIXTURES219").unwrap());
    let mut csv = std::fs::File::create_new(root.join("port.csv")).unwrap();
    writeln!(
        csv,
        "packet,sample,tile,first,count,plane,vertices,min_clip_margin,x0,y0,z0,x1,y1,z1"
    )
    .unwrap();
    let mut total_checked = 0usize;
    for id in ["01", "08"] {
        let bytes = std::fs::read(root.join(format!("{id}.bin"))).unwrap();
        let mesh = packet(&bytes);
        let mut s = scene(Arm::VO, mesh.clone());
        let m = &s.city[1];
        assert!(m.facade && m.cuts219().is_some());
        let size = m.len;
        let count = m.scenery.len();
        let mut total = 0;
        let mut skipped = 0;
        let mut skipped_vertices = 0;
        let mut draws = 0;
        let mut least = f32::INFINITY;
        let times = std::fs::read_to_string(root.join("poses.txt")).unwrap();
        for row in times.lines() {
            let f: Vec<f32> = row.split_whitespace().map(|s| s.parse().unwrap()).collect();
            let u = flight([f[1], f[2], f[3]], f[4], f[5], 2853. / 2007.);
            ARM.with(|a| a.set(Arm::VO));
            let r = records(&s, u);
            let (vo, vo_stats) = run(&mut s, u, false, View::default());
            assert_eq!(vo, [0..size]);
            assert_eq!(vo_stats.batches, r.len() as u32);
            if total == 0 {
                let weighted = r
                    .iter()
                    .map(|rec| {
                        let b = rec.bounds;
                        (b[3] - b[0]).hypot(b[5] - b[2]) as f64 * rec.count as f64
                    })
                    .sum::<f64>()
                    / size as f64;
                println!("fixture {id} runs={} weighted_xz={weighted:.3}m", r.len());
                if id == "01" {
                    assert!(weighted < 150. && r.len() > 129);
                }
            }
            ARM.with(|a| a.set(Arm::VS));
            let (vs, vs_stats) = run(&mut s, u, false, View::default());
            assert!(vs.iter().cloned().flatten().eq(0..size));
            assert_eq!(vs, vo);
            assert_eq!(vs_stats.batches, r.len() as u32);
            assert_eq!(vs_stats.rejected, 0);
            ARM.with(|a| a.set(Arm::V));
            let (v, v_stats) = run(&mut s, u, false, View::default());
            assert_eq!(v_stats, vo_stats);
            assert!(v.iter().cloned().flatten().eq(r
                .iter()
                .filter(|r| r.plane == 0)
                .flat_map(|r| r.first..r.first + r.count)));
            assert!(v.windows(2).all(|w| w[0].end < w[1].start));
            total += r.len();
            draws += v.len();
            let mut prev = 0;
            for entry in r {
                assert_eq!(entry.first, prev);
                prev = entry.first + entry.count;
                let ix = &mesh.indices[entry.first as usize..prev as usize];
                assert_eq!(ix[0] + 1, ix[1]);
                let mut margin = f32::INFINITY;
                let mut low = [f32::INFINITY; 3];
                let mut high = [f32::NEG_INFINITY; 3];
                let mut vertex_count = 0;
                let mut last = None;
                for &i in ix {
                    let p = mesh.vertices[i as usize].p;
                    for j in 0..3 {
                        low[j] = low[j].min(p[j]);
                        high[j] = high[j].max(p[j]);
                    }
                    if entry.plane != 0 {
                        total_checked += 1;
                        margin = margin.min(check_vertex(u, p, entry.plane));
                    }
                    if last.is_none_or(|l| i > l) {
                        vertex_count += 1;
                        last = Some(i);
                    }
                }
                assert_eq!(
                    entry.bounds,
                    [low[0], low[1], low[2], high[0], high[1], high[2]]
                );
                if entry.plane != 0 {
                    skipped += ix.len();
                    skipped_vertices += vertex_count;
                    least = least.min(margin);
                }
                let evidence = if entry.plane == 0 {
                    String::new()
                } else {
                    format!("{margin:.5}")
                };
                writeln!(
                    csv,
                    "{id},{},{},{},{},{},{vertex_count},{evidence},{},{},{},{},{},{}",
                    f[0],
                    entry.tile,
                    entry.first,
                    entry.count,
                    entry.plane,
                    low[0],
                    low[1],
                    low[2],
                    high[0],
                    high[1],
                    high[2]
                )
                .unwrap();
            }
            assert_eq!(prev, size);
        }
        println!("fixture {id} full-parent tiles={count} idx={size} samples={} VS_records={total} V_draws={draws} checked_indices={skipped} checked_vertices={skipped_vertices} min_clip_margin={least}",times.lines().count());
    }
    assert!(total_checked > 10000);
}

#[test]
fn randomized_extremes_and_near_boundary() {
    let mut state = 0x5e8219u32;
    let mut unit = || {
        state = state.wrapping_mul(1664525).wrapping_add(1013904223);
        (state >> 9) as f32 / 8388608.
    };
    let mut hits = [0usize; 4];
    let mut kept = 0;
    for _ in 0..4096 {
        let p = [0; 3].map(|_| (unit() * 2. - 1.) * 30000.);
        let origin = [0; 3].map(|j| p[j] + (unit() * 2. - 1.) * 500.);
        let u = flight(
            origin,
            unit() * 360.,
            unit() * 178. - 89.,
            0.4 + unit() * 2.5,
        );
        let view = CoreView::new(&u.vp, &u.origin).unwrap();
        let mut mesh = Mesh::default();
        mesh.blocks(p[0], p[1], p[2], 1);
        for v in &mut mesh.vertices {
            for j in 0..3 {
                v.p[j] += (unit() * 2. - 1.) * 100.;
            }
        }
        mesh.parent(true, true);
        let t = Page::build(
            &mesh.vertices,
            &mesh.indices,
            &mesh.scenery,
            1,
            true,
            |_, _| 1.,
        )
        .unwrap();
        t.visit(
            0,
            &mesh.scenery,
            Some(&view),
            |_| true,
            |_, r| {
                if r.plane == 0 {
                    kept += 1;
                    return;
                }
                for v in &mesh.vertices {
                    check_vertex(u, v.p, r.plane);
                }
                hits[r.plane as usize - 1] += 1;
            },
        );
    }
    println!("4096 rotated boxes per-plane hits={hits:?} keep={kept}");
    assert!(hits.iter().all(|n| *n > 20) && kept > 1000);
}
