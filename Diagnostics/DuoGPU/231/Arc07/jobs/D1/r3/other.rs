// Static component registration and sensitivity check with moving aircraft parts at bind pose.
fn articulated(v: Vertex) -> bool {
    if v.paint[3] >= 100. || v.part >= 20. {
        return false;
    }
    if (3. ..=13.).contains(&v.part) || v.part == 15. {
        return true;
    }
    let [x, y, z] = v.p;
    let w = x.abs();
    if y > 0.8 && w > 1.68 && z > 4.58 {
        return z > 4.59 + 0.317 * y;
    }
    if w > 2.23 && y.abs() < 0.4 {
        let edge = 4.52 - ((w - 1.33) * 0.17);
        let hinge = edge - ((1. - (0.112 * (w - 1.3))) * 1.97);
        return z > hinge && z <= edge + 0.15;
    }
    false
}
fn body(frame: &Frame) -> Mat4 {
    let k = ((frame_time(frame.s - 1) + LEAD) * 120.).round() as u32;
    let qa = at((k - 1) as f32 / 120. - LEAD).q.normalize();
    let qb = at(k as f32 / 120. - LEAD).q.normalize();
    let q = qa
        .slerp(if qa.dot(qb) < 0. { -qb } else { qb }, 1.)
        .normalize();
    Mat4::from_quat(q)
}
fn parts(path: &str) -> Vec<Mesh> {
    let d = std::fs::read(path).unwrap();
    assert_eq!(&d[..8], b"ARC09M01");
    let mut k = 8;
    let mut u = || {
        let n = u32::from_le_bytes(d[k..k + 4].try_into().unwrap());
        k += 4;
        n
    };
    let mut parts = vec![];
    for j in 0..u() {
        assert_eq!(u(), j);
        let n = u();
        let ni = u();
        let mut m = Mesh::default();
        for _ in 0..n {
            let mut a = || f32::from_bits(u());
            m.vertices.push(Vertex {
                p: [a(), a(), a()],
                n: [a(), a(), a()],
                paint: [a(), a(), a(), a()],
                part: a(),
            });
        }
        for _ in 0..ni {
            let i = u();
            assert!(i < n);
            m.indices.push(i)
        }
        parts.push(m)
    }
    assert_eq!(k, d.len());
    parts
}
fn aircraft(ff: &mut [Frame], out: &mut Stream, stats: &mut BufWriter<File>) {
    let mut chunks = parts(JET);
    assert_eq!(chunks.len(), 9);
    chunks.truncate(3); // physical gear omitted, per Nora archive
    let mut gear = parts(OUTFIT);
    assert_eq!(gear.len(), 1);
    let mut detail = gear.pop().unwrap();
    extra_lenses(&mut detail);
    chunks.push(detail);
    for f in ff {
        assert!((f.v.eye.length() - 30.5).abs() < 0.001);
        let rot = body(f);
        let (mut prev, mut off) = (0, 0u32);
        for (k, m) in chunks.iter().enumerate() {
            if k == 3 {
                prev = 0;
                off = 0
            }
            let mut touched = 0;
            let start = f.covered;
            for i in (0..m.indices.len()).step_by(3) {
                let idx = [m.indices[i], m.indices[i + 1], m.indices[i + 2]];
                let vertices = idx.map(|q| m.vertices[q as usize]);
                let linked = vertices.iter().any(|&v| articulated(v));
                touched += u64::from(linked);
                let kind = if linked {
                    "air_bind"
                } else if k == 2 {
                    "canopy"
                } else if k == 3 {
                    "outfit"
                } else {
                    "air"
                };
                let points = vertices.map(|v| (rot * Vec3::from(v.p).extend(1.)).truncate());
                f.tri(
                    out,
                    kind,
                    k,
                    k,
                    prev + i,
                    vertices[0].part as i32,
                    idx.map(|q| q + off),
                    points,
                    true,
                );
            }
            writeln!(
                stats,
                "{},air_{k},{},{touched},{}",
                f.s,
                m.indices.len() / 3,
                f.covered - start
            )
            .unwrap();
            prev += m.indices.len();
            off += m.vertices.len() as u32
        }
    }
}
fn fused(ff: &mut [Frame], out: &mut Stream, stats: &mut BufWriter<File>) {
    let bytes = std::fs::read(FUSED).unwrap();
    let mut region = Pack::open(&bytes);
    let mut m = Mesh::default();
    region.append(&mut m.vertices);
    region.append(&mut m.indices);
    assert_eq!((m.vertices.len(), m.indices.len()), (4071886, 10418112));
    m.cluster(0);
    for f in ff.iter_mut() {
        let start = f.covered;
        let mut count = 0;
        for (d, t) in m.scenery.iter().enumerate() {
            let p = t.center - f.v.p;
            let in_frustum = f.v.clip.iter().all(|s| s.dot(p.extend(1.)) >= -t.radius);
            if !in_frustum {
                continue;
            }
            // This cluster omits other page-0 contributors, so draw reach is logged only as a diagnostic.
            let in_range =
                t.center.distance_squared(f.v.p + f.v.eye) <= (t.reach + t.radius).powi(2);
            for i in (t.far.start as usize..t.far.end as usize).step_by(3) {
                let ix = [m.indices[i], m.indices[i + 1], m.indices[i + 2]];
                let vs = ix.map(|j| m.vertices[j as usize]);
                let tag = vs[0].paint[3] as i32;
                let part = vs[0].part;
                assert!(part == 3. || part == 3.5 || part == 7.);
                let kind = if !in_range {
                    "fused_far"
                } else if part == 7. {
                    "fused_water"
                } else if part == 3. {
                    "fused_3"
                } else {
                    "fused_35"
                };
                let xyz = vs.map(|v| Vec3::from(v.p));
                assert!(vs.iter().all(|v| SurveyVertex::quantize(&v).xyz == v.p));
                f.tri(out, kind, 0, d, i, tag, ix, xyz, false);
                count += 1;
            }
        }
        writeln!(stats, "{},fused,{count},0,{}", f.s, f.covered - start).unwrap();
    }
    drop(m);
    let _ = region.slab::<[f32; 12]>();
    let _ = region.slab::<[f32; 12]>();
    let _ = region.slab::<[f32; 4]>();
    let mut street = region.slab::<Vertex>();
    let before = street.len();
    street.retain(|v| !port_clear(v.p[0], v.p[2]));
    writeln!(stats, "0,street_stems,{before},0,{}", street.len()).unwrap();
    let mut w = csv_file("avenue.csv", "serial,id,x,y,z,h,r,variant,reach_m,eye_m");
    for f in ff {
        for (id, v) in street.iter().enumerate() {
            let [h, r, _] = v.n;
            let [x, y, z] = v.p;
            let variant = v.paint[2];
            let reach = if h >= 12. {
                5400.
            } else if h < 4. {
                940.
            } else {
                2300.
            } * (0.68 + 0.32 * variant);
            let delta = Vec3::from(v.p) - f.v.p;
            let dist = (f.v.eye - delta).length();
            let radius = 2. * r + h + 1.;
            if dist > reach + 0.1 || !f.v.clip.iter().all(|s| s.dot(delta.extend(1.)) >= -radius) {
                continue;
            }
            writeln!(
                w,
                "{},{id},{x},{y},{z},{h},{r},{variant},{reach},{dist}",
                f.s
            )
            .unwrap();
        }
    }
}
pub fn run() {
    let mut ff = frames();
    let mut out = Stream::new("other");
    let mut stats = csv_file(
        "others.csv",
        "serial,object,scanned,linked_bind_pose,registered_centers_or_retained_stems",
    );
    aircraft(&mut ff, &mut out, &mut stats);
    fused(&mut ff, &mut out, &mut stats);
    out.finish()
}
