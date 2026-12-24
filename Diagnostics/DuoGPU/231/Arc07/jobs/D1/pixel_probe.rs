// Reconcile the single-sample D1 vs B3 footprint difference. This is a
// CPU-only precision probe against two OTHER CPU models, not a GPU oracle.
#[allow(private_interfaces)]
mod lab {
    include!("project.rs");
    const ARMS: [&str; 4] = [
        "clipped_f64",
        "unclipped_sides_f64",
        "xy32_edges64",
        "xy32_edges32_z32",
    ];
    struct Buffer {
        z: Vec<f32>,
        ids: Vec<Owner>,
        count: u64,
    }
    impl Buffer {
        fn new() -> Self {
            Self {
                z: vec![0.; W * H],
                ids: vec![Owner::default(); W * H],
                count: 0,
            }
        }
        fn add(&mut self, q: [DVec3; 3], o: Owner) {
            self.count += raster(q[0], q[1], q[2], o, &mut self.z, &mut self.ids).0;
        }
        fn f32(&mut self, q: [Vec3; 3], o: Owner) {
            let edge =
                |a: Vec3, b: Vec3, p: Vec3| (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x);
            let inclusive = |a: Vec3, b: Vec3| a.y > b.y || (a.y == b.y && a.x < b.x);
            let [a, mut b, mut c] = q;
            let d = edge(a, b, c);
            if d == 0. {
                return;
            }
            if d < 0. {
                std::mem::swap(&mut b, &mut c)
            }
            let d = d.abs().recip();
            let lo = a.min(b).min(c);
            let hi = a.max(b).max(c);
            let cl = [inclusive(b, c), inclusive(c, a), inclusive(a, b)];
            for y in (lo.y - 0.5).ceil().max(0.) as usize
                ..((hi.y - 0.5).floor() + 1.).clamp(0., H as f32) as usize
            {
                for x in (lo.x - 0.5).ceil().max(0.) as usize
                    ..((hi.x - 0.5).floor() + 1.).clamp(0., W as f32) as usize
                {
                    let p = Vec3::new(x as f32 + 0.5, y as f32 + 0.5, 0.);
                    let [u, v, w] = [edge(b, c, p), edge(c, a, p), edge(a, b, p)];
                    if !accepts(u as f64, cl[0])
                        || !accepts(v as f64, cl[1])
                        || !accepts(w as f64, cl[2])
                    {
                        continue;
                    }
                    let l0 = u * d;
                    let l1 = v * d;
                    let z = l0 * a.z + l1 * b.z + (1. - l0 - l1) * c.z;
                    if !(0. ..=1.).contains(&z) {
                        continue;
                    }
                    self.count += 1;
                    let j = y * W + x;
                    if z >= self.z[j] {
                        self.z[j] = z;
                        self.ids[j] = o;
                    }
                }
            }
        }
    }
    pub fn run() {
        let mut frames: Vec<_> = [325usize, 565]
            .into_iter()
            .map(|sn| {
                (
                    Render::new(sn),
                    std::array::from_fn::<_, 4, _>(|_| Buffer::new()),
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
                    for (f, buf) in &mut frames {
                        for (j, &(p, lo, hi)) in f.draws.iter().enumerate() {
                            if p != pg {
                                continue;
                            }
                            for first in (lo..hi).step_by(3) {
                                let q = [first, first + 1, first + 2].map(|i| {
                                    let a = Vec3::from(m.vertices[m.indices[i] as usize].p);
                                    f.vp * (a - f.view.p).extend(1.)
                                });
                                let s = clip(q.map(|p| p.as_dvec4()));
                                if s.kind < 2 {
                                    continue;
                                }
                                assert_eq!(s.or & 3, 0);
                                let tag = m.vertices[m.indices[first] as usize].paint[3] as i8;
                                let key = Key {
                                    page: pg as u8,
                                    draw: (j + 1) as u8,
                                    tile: 0,
                                    mat: tag,
                                    kind: s.kind,
                                };
                                let owner = Owner {
                                    key,
                                    first: first as u32,
                                };
                                for n in 2..s.len {
                                    buf[0].add([s.v[0], s.v[n - 1], s.v[n]], owner);
                                }
                                buf[1].add(q.map(|p| screen(p.as_dvec4())), owner);
                                let a = q.map(|p| {
                                    let iw = 1. / p.w;
                                    Vec3::new(
                                        (1. + p.x * iw) * 768.,
                                        (1. - p.y * iw) * 540.5,
                                        p.z * iw,
                                    )
                                });
                                buf[2].add(
                                    std::array::from_fn(|j| {
                                        DVec3::new(
                                            a[j].x as f64,
                                            a[j].y as f64,
                                            q[j].z as f64 / q[j].w as f64,
                                        )
                                    }),
                                    owner,
                                );
                                buf[3].f32(a, owner);
                            }
                        }
                    }
                }),
            );
        }
        let mut diffs=csv_file("owner_diff.csv","serial,arm,x,y,d1_page,d1_first_index,d1_source_tag,alt_page,alt_first_index,alt_source_tag");
        println!("serial,arm,center_samples,facade_only_pixels,winning_triangles,d1_only,alt_only,diff_owner_among_shared,diff_tag_among_shared");
        for (f, buf) in &frames {
            for (k, b) in buf.iter().enumerate() {
                let mut tri = BTreeSet::new();
                let (mut n, mut l, mut r, mut id, mut tag) = (0, 0, 0, 0, 0);
                for (i, (&a, &c)) in buf[0].ids.iter().zip(&b.ids).enumerate() {
                    if c.key.page != 0 {
                        n += 1;
                        tri.insert((c.key.page, c.first));
                    }
                    if a == c {
                        continue;
                    }
                    if a.key.page == 0 {
                        r += 1;
                    } else if c.key.page == 0 {
                        l += 1;
                    } else {
                        id += 1;
                        tag += (a.key.mat != c.key.mat) as i32;
                    }
                    writeln!(
                        diffs,
                        "{},{},{},{},{},{},{},{},{},{}",
                        f.serial,
                        ARMS[k],
                        i % W,
                        i / W,
                        a.key.page,
                        a.first,
                        a.key.mat,
                        c.key.page,
                        c.first,
                        c.key.mat
                    )
                    .unwrap();
                }
                println!(
                    "{},{},{},{},{},{l},{r},{id},{tag}",
                    f.serial,
                    ARMS[k],
                    b.count,
                    n,
                    tri.len()
                );
            }
        }
    }
}
fn main() {
    lab::run()
}
