// Test sensitivity of polygon AREA to the arithmetic used in edge intersections.
// Baseline is unchanged. Both arms use identical f32 vertex shader inputs,
// clipping planes, viewport and f64 fan measurement after the clip.
#[allow(private_interfaces)]
mod lab {
    include!("project.rs");
    #[derive(Default)]
    struct Metric {
        count: u64,
        clipped: u64,
        f64_area: f64,
        fp32_area: f64,
        max_delta: f64,
        witness: (usize, usize),
        changed_count: u64,
    }
    const ANCHORS: [usize; 5] = [211, 325, 490, 565, 610];
    fn fp32(mut q: Vec<Vec4>, mask: u8) -> f64 {
        for i in 0..6 {
            if mask & (1 << i) == 0 {
                continue;
            }
            let d = |p: Vec4| distance(p.as_dvec4(), i) as f32;
            let mut next = Vec::with_capacity(10);
            let mut a = *q.last().unwrap();
            let mut da = d(a);
            for &b in &q {
                let db = d(b);
                if (da < 0.) != (db < 0.) {
                    next.push(a + (b - a) * (da / (da - db)));
                }
                if db >= 0. {
                    next.push(b);
                }
                da = db;
                a = b;
            }
            if next.len() < 3 {
                return 0.;
            }
            q = next;
        }
        let s = q.iter().map(|v| screen(v.as_dvec4())).collect::<Vec<_>>();
        area2(&s)
    }
    pub fn run() {
        let mut frames: Vec<_> = ANCHORS
            .into_iter()
            .map(|sn| {
                (
                    Render::new(sn),
                    std::array::from_fn::<_, 5, _>(|_| Metric::default()),
                )
            })
            .collect();
        let mut pg = 0;
        for pack in PACKS {
            let bytes = std::fs::read(pack).unwrap();
            append_city(
                &mut Mesh::default(),
                true,
                &bytes,
                Some(&mut |m| {
                    pg += 1;
                    for (f, acc) in &mut frames {
                        for &(p, lo, hi) in &f.draws {
                            if p != pg {
                                continue;
                            }
                            for first in (lo..hi).step_by(3) {
                                let q = [first, first + 1, first + 2].map(|ix| {
                                    let a = Vec3::from(m.vertices[m.indices[ix] as usize].p);
                                    f.vp * (a - f.view.p).extend(1.)
                                });
                                let s = clip(q.map(|p| p.as_dvec4()));
                                if s.and != 0 {
                                    continue;
                                }
                                let alt = if s.or == 0 {
                                    area2(&s.v[..s.len])
                                } else {
                                    fp32(q.to_vec(), s.or)
                                };
                                if s.kind == 0 || s.kind == 1 {
                                    assert_eq!(alt, 0.);
                                    continue;
                                }
                                let j = if s.a < 0.25 {
                                    0
                                } else if s.a < 1. {
                                    1
                                } else if s.a < 4. {
                                    2
                                } else if s.a < 16. {
                                    3
                                } else {
                                    4
                                };
                                let delta = (s.a - alt.abs() * 0.5).abs();
                                let t = &mut acc[j];
                                t.count += 1;
                                t.clipped += (s.or != 0) as u64;
                                t.f64_area += s.a;
                                t.fp32_area += alt.abs() * 0.5;
                                t.changed_count += (bin(alt) != s.kind
                                    || ((s.a < 16.) != (alt.abs() < 32.)))
                                    as u64;
                                if delta > t.max_delta {
                                    t.max_delta = delta;
                                    t.witness = (pg, first);
                                }
                            }
                        }
                    }
                }),
            );
        }
        println!("serial,bin,triangles,side_clipped,d1_f64_clip_area,alt_f32_clip_area,area_delta,max_abs_triangle_delta,witness_page,witness_first_index,changed_bin_or_winding");
        for (f, acc) in frames {
            for (name, m) in ["lt025", "025_1", "1_4", "4_16", "ge16"]
                .into_iter()
                .zip(acc)
            {
                println!(
                    "{},{name},{},{},{:.12},{:.12},{:.12},{:.12},{},{},{}",
                    f.serial,
                    m.count,
                    m.clipped,
                    m.f64_area,
                    m.fp32_area,
                    m.f64_area - m.fp32_area,
                    m.max_delta,
                    m.witness.0,
                    m.witness.1,
                    m.changed_count
                );
            }
        }
    }
}
fn main() {
    lab::run();
}
