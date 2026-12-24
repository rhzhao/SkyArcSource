// Mac lab only. Run inside review.rs so the fixed route and projections come
// from exactly the same source as the display tests. No GPU is required.
#[path = "detail.rs"]
mod detail;

#[test]
#[ignore]
fn detail_views() {
    use super::route;
    use crate::world::{self, lighting, NODES, SPAN};
    use detail::*;
    use std::io::Write;
    let base = std::path::PathBuf::from(std::env::var("X").unwrap());
    let mut report =
        std::io::BufWriter::new(std::fs::File::create(base.join("survey.csv")).unwrap());
    writeln!(report,"id,class,total,in_view,guarded,visual_screen,texture_screen,shadow_flat_screen,native_screen,ray_screen,reflection_screen,switched").unwrap();
    // Geometry-only sensitivities. These are NOT material bounds. No proxy
    // can be enabled by this probe. Shell deviations are explicit what-ifs.
    struct Part {
        c: Vec3,
        r: f32,
        dh: f32,
        pinned: bool,
    }
    let shells = {
        let mut m = world::map_settlements(true, lighting::Bake::Survey, Some(127));
        world::kovik::districts(&mut m, |_| {});
        world::lab_shells(&m)
            .into_iter()
            .map(|(c, r)| Part {
                c,
                r,
                dh: 0.25,
                pinned: r >= 65.,
            })
            .collect::<Vec<_>>()
    };
    let mut shore = Vec::new();
    let cells = std::fs::read_to_string(base.join("terrain/a-188-r1/out/cells.csv")).unwrap();
    let mut lines = cells.lines();
    let header = lines.next().unwrap().split(',').collect::<Vec<_>>();
    assert_eq!(
        (header[10], header[18], header[33], header[50]),
        ("dh_all81", "n_shade_max_deg", "tile_edges", "inland")
    );
    for line in lines {
        let fields = line.split(',').collect::<Vec<_>>();
        let val = |i: usize| fields[i].parse::<f32>().unwrap();
        if val(5) == 0. {
            continue;
        }
        let (x, z) = (val(3) + 8., val(4) + 8.);
        let dh = val(10).max(val(11));
        let y = sky_world::relief::surface(x as f64, z as f64) as f32;
        let pinned = dh > 0.001
            || val(18) > 1.
            || val(19) > 1.
            || (23..=28)
                .chain(30..=33)
                .chain(39..=50)
                .any(|i| val(i) != 0.);
        // The sphere is deliberately loose. Pinned samples are counted but
        // cannot be queued for decimation.
        shore.push(Part {
            c: Vec3::new(x, y, z),
            r: 32. + val(22),
            dh: dh + 0.0001,
            pinned,
        });
    }
    let h = lighting::heights();
    assert_eq!(h.len(), NODES * NODES);
    let mut high = Vec::new();
    // A deterministic interior 32 m patch per 128 m cell. Compare its
    // 16 m reference diagonals at all nine vertices. Exclude tile fans.
    for j in (2..NODES - 2).step_by(8) {
        for i in (2..NODES - 2).step_by(8) {
            let idx = j * NODES + i;
            let height = |u: usize, v: usize| h[idx + u + v * NODES];
            let y = height(1, 1);
            if y < 800. {
                continue;
            }
            let (a, b, c, d) = (height(0, 0), height(2, 0), height(0, 2), height(2, 2));
            let mut dh = 0f32;
            let mut spread = 0f32;
            for v in 0..3 {
                for u in 0..3 {
                    let (s, t) = (u as f32 / 2., v as f32 / 2.);
                    let coarse = if s + t <= 1. {
                        a + (b - a) * s + (c - a) * t
                    } else {
                        d + (c - d) * (1. - s) + (b - d) * (1. - t)
                    };
                    dh = dh.max((coarse - height(u, v)).abs());
                    spread = spread.max((y - height(u, v)).abs());
                }
            }
            let x = (i + 1) as f32 * 16. - SPAN;
            let z = (j + 1) as f32 * 16. - SPAN;
            let pinned = spread > 8. || y > a.max(b).max(c).max(d) || y < b.min(c).min(d).min(a);
            high.push(Part {
                c: Vec3::new(x, y, z),
                r: 23. + spread,
                dh: dh + 0.001,
                pinned,
            });
        }
    }
    assert!(!shells.is_empty() && !shore.is_empty() && !high.is_empty());
    for id in 1..=56usize {
        let leg = (id - 1) % 14;
        let sun_y = match (id - 1) / 14 {
            0 => lighting::light(true).y,
            1 => lighting::light(false).y,
            2 => Vec3::from_array(lighting::period::SUNSET_SUN).normalize().y,
            _ => 0.,
        };
        let samples = (0..8)
            .map(|frame| {
                let pose = route::at(leg, route::LEGS[leg].photo - (7 - frame) as f32 / 45.);
                let (eye, vp) = pose.camera(1536. / 1081.);
                let m = vp.transpose();
                let w = m.w_axis;
                let sides = [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
                    .map(|s| s / s.truncate().length());
                (pose.p, eye, vp, sides, m.y_axis.truncate().length() * 0.5)
            })
            .collect::<Vec<_>>();
        for (category, (kind, parts)) in [("shell", &shells), ("coast", &shore), ("high", &high)]
            .into_iter()
            .enumerate()
        {
            let mut counts = [0usize; 9];
            for (index, part) in parts.iter().enumerate() {
                let mut history: [State; 6] = std::array::from_fn(|_| State::default());
                for (frame, (p, eye, vp, sides, focal)) in samples.iter().enumerate() {
                    let q = (part.c - *p).extend(1.);
                    if sides.iter().any(|s| s.dot(q) < -part.r) {
                        continue;
                    }
                    let depth = (*vp * q).w - part.r;
                    if frame == 7 {
                        counts[0] += 1;
                        counts[1] += part.pinned as usize;
                    }
                    let offset = (part.c - *p - *eye).length() + part.r;
                    for (k, eff) in [
                        Effect::Visual,
                        Effect::Texture,
                        Effect::Shadow,
                        Effect::Visual,
                        Effect::Ray,
                        Effect::Reflection,
                    ]
                    .into_iter()
                    .enumerate()
                    {
                        // Shadow only models a flat receiver at the same
                        // distance. Actual off-screen receivers remain full.
                        let decision = history[k].decide(Evidence {
                            key: Key {
                                object: (category as u64) << 56 | index as u64,
                                view: id as u64,
                                effect: eff,
                                revision: 188,
                            },
                            frame: frame as u64,
                            near_m: depth,
                            focal_in: focal * 1081.,
                            focal_out: focal * 2007.,
                            off_axis: offset / depth,
                            footprint_px: 2. * part.r * focal * 1081. / depth,
                            error_m: Some(if k == 1 { 0.05 } else { part.dh }),
                            sun_y,
                            projection_gain: (k == 2).then_some(1.),
                            uncovered: 1.,
                            transmittance: 1.,
                            contrast: 1.,
                            protected: part.pinned,
                            hidden_proof: None,
                            seam_locked: kind == "coast" && part.pinned,
                            rt_revision: 188,
                            checked: true,
                            ready: false,
                            mode: if k == 3 {
                                Mode::Native
                            } else {
                                Mode::UpscaledFlight
                            },
                        });
                        if frame == 7 {
                            counts[k + 2] += decision.eligible as usize;
                            counts[8] += (decision.tier != Tier::Full) as usize;
                        }
                    }
                }
            }
            assert_eq!(&counts[5..], &[0, 0, 0, 0]);
            writeln!(
                report,
                "{id:02},{kind},{},{},{},{},{},{},{},{},{},{}",
                parts.len(),
                counts[0],
                counts[1],
                counts[2],
                counts[3],
                counts[4],
                counts[5],
                counts[6],
                counts[7],
                counts[8]
            )
            .unwrap();
        }
    }
    report.flush().unwrap()
}
