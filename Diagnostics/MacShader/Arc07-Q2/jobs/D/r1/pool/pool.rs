// ---- replaces D1 main(): classify the winning facade pixel at each pose ----
const SUNS: [(&str, [f32; 3]); 2] = [("day", [0.63, 0.92, 0.42]), ("dusk", [-0.46, 0.162, -1.])];
const POSE: [usize; 6] = [211, 325, 407, 490, 530, 565];
#[derive(Clone, Copy, Default)]
struct Px { page: u8, mat: i8, p: [f32; 3], n: [f32; 3] }
fn cellf(x: f32) -> i32 { ((x + 24576.) / 64.).floor() as i32 }
fn main() {
    let mut frames: Vec<_> = POSE.into_iter().map(Render::new).collect();
    let mut px: Vec<Vec<Px>> = POSE.iter().map(|_| vec![Px::default(); W * H]).collect();
    let mut tops = vec![f32::NEG_INFINITY; 768 * 768];
    let mut log = csv_file("draws.tmp", "x");
    let mut page = 0;
    for pack in PACKS.iter() {
        let bytes = std::fs::read(pack).unwrap();
        append_city(&mut Mesh::default(), true, &bytes, Some(&mut |m: Mesh| {
            page += 1;
            let packed: Vec<i8> = m.vertices.iter().map(|v| FacadeVertex::encode(v).normal_material[3]).collect();
            // trace.rs:sun_bounds input. Ribbons 24..28, water 31 and lamps are not blockers there.
            for t in m.indices.chunks_exact(3) {
                let k = packed[t[0] as usize];
                if matches!(k, 24..=28 | 31) { continue; }
                let q = [0, 1, 2].map(|j| Vec3::from(m.vertices[t[j] as usize].p));
                let lo = q[0].min(q[1]).min(q[2]) - Vec3::splat(0.125);
                let hi = q[0].max(q[1]).max(q[2]) + Vec3::splat(0.125);
                for z in cellf(lo.z).max(0)..=cellf(hi.z).min(767) { for x in cellf(lo.x).max(0)..=cellf(hi.x).min(767) {
                    let h = &mut tops[(x + z * 768) as usize]; *h = h.max(hi.y);
                } }
            }
            let id = Identity { page, n: (m.indices.len() / 3) as u32, w: 4 };
            for (f, out) in frames.iter_mut().zip(&mut px) {
                f.page(id, &m, &packed, &mut log);
                let eye = f.view.p + f.view.eye;
                let inv = f.vp.inverse();
                for (i, o) in f.owners.iter().enumerate() {
                    if o.key.page as usize != page { continue; }
                    let t = [0, 1, 2].map(|j| m.indices[o.first as usize + j] as usize);
                    let q = t.map(|j| Vec3::from(m.vertices[j].p));
                    let v = &m.vertices[t[0]];
                    let geo = (q[1] - q[0]).cross(q[2] - q[0]).normalize_or_zero();
                    let c = inv * Vec4::new((i % W) as f32 / 768. + 1. / 1536. - 1., 1. - ((i / W) as f32 + 0.5) / 540.5, f.depth[i], 1.);
                    let p = f.view.p + c.truncate() / c.w;
                    let e = FacadeVertex::encode(v).normal_material;
                    let mut n = if e[0] == 0 && e[1] == 0 && e[2] == 0 { geo } else { Vec3::new(e[0] as f32, e[1] as f32, e[2] as f32).normalize() };
                    if n.dot(p - eye) > 0. { n = -n; }
                    out[i] = Px { page: page as u8, mat: o.key.mat, p: p.into(), n: n.into() };
                }
            }
        }));
    }
    let mut out = csv_file("pool.csv", "serial,sun,material,pixels,back,ray,ray_back_glass,ray_unlit,quads_with_ray,quads_all_skipped");
    for (name, sun) in SUNS {
        let sun = Vec3::from(sun).normalize();
        // Exact copy of trace.rs:sun_bounds projection (map-edge guard included).
        let mut cap = vec![0u16; 768 * 768];
        for (i, top) in tops.iter().copied().enumerate() {
            if top <= -8. { continue; }
            for step in 0..=18 {
                let o = sun * step as f32;
                let h = top + 8. - sun.y * ((step as f32 - 0.5) * 64.).max(0.);
                if h <= 0. { break; }
                let h = h.ceil().min(4095.) as u16;
                let x = i as i32 % 768 - o.x.round() as i32; let z = i as i32 / 768 - o.z.round() as i32;
                for j in (z - 1).max(0)..=(z + 1).min(767) { for k in (x - 1).max(0)..=(x + 1).min(767) {
                    let b = &mut cap[(k + j * 768) as usize]; *b = (*b).max(h);
                } }
            }
        }
        for (f, px) in frames.iter().zip(&px) {
            let eye = f.view.p + f.view.eye;
            let mut by: BTreeMap<i8, [u64; 7]> = BTreeMap::new();
            // 0 none, 1 needs ray, 2 ray skipped
            let mut st = vec![0u8; W * H];
            for (i, q) in px.iter().enumerate() {
                if q.page == 0 { continue; }
                let p = Vec3::from(q.p); let back = Vec3::from(q.n).dot(sun) < -1e-5;
                let (x, z) = (cellf(p.x), cellf(p.z));
                let guard = x.min(z).min(767 - x).min(767 - z) < 20;
                let c = if guard { 4095. } else { cap[(x + z * 768) as usize] as f32 };
                let ray = (p - eye).length() <= 3250. && p.y < c - 8.;
                let glass = matches!(q.mat, 32 | 37 | 59 | 63); let unlit = matches!(q.mat, 47 | 49 | 51 | 52 | 53);
                let r = by.entry(q.mat).or_default();
                r[0] += 1; r[1] += back as u64; r[2] += ray as u64;
                let s = ray && back && glass; r[3] += s as u64; r[4] += (ray && unlit) as u64;
                if ray { st[i] = 1 + s as u8; }
            }
            let (mut any, mut all) = (0u64, 0u64);
            for y in (0..H - 1).step_by(2) { for x in (0..W).step_by(2) {
                let k = [st[y * W + x], st[y * W + x + 1], st[(y + 1) * W + x], st[(y + 1) * W + x + 1]];
                if k.iter().any(|&a| a > 0) { any += 1; all += k.iter().all(|&a| a != 1) as u64; }
            } }
            let mut t = [0u64; 7];
            for (m, r) in &by { writeln!(out, "{},{name},{m},{},{},{},{},{},,", f.serial, r[0], r[1], r[2], r[3], r[4]).unwrap(); for j in 0..5 { t[j] += r[j]; } }
            writeln!(out, "{},{name},all,{},{},{},{},{},{any},{all}", f.serial, t[0], t[1], t[2], t[3], t[4]).unwrap();
        }
    }
    out.flush().unwrap();
}
