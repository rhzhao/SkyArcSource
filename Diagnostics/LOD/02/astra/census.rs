#[path = "kit/sky-lod/src/vec.rs"]
mod vec;
use vec::{on_triangle, V3};
fn main() {
    let d = std::env::args().nth(1).unwrap();
    println!("page,cluster,level,tri,source,depth,ray,x,y,z,nx,nz");
    for i in 0..23 {
        let buf = std::fs::read(format!("data/{d}/page{i:02}.lod")).unwrap();
        let b: Vec<_> = buf
            .chunks_exact(4)
            .map(|a| u32::from_le_bytes(a.try_into().unwrap()) as usize)
            .collect();
        let [m, n, k, l] = [2, 3, 4, 5].map(|x| b[x]);
        let o = 10 + m * 18;
        let t = &b[o..o + n * 4];
        let o = o + n * 4;
        let p: Vec<_> = b[o..o + 3 * k]
            .chunks_exact(3)
            .map(|x| V3::of([0, 1, 2].map(|a| f32::from_bits(x[a] as u32))))
            .collect();
        let a = &b[o + 3 * k..];
        let face = |j: usize| if j < l { a[j] } else { a[l + (j - l) * 4] };
        let mut adj = vec![Vec::new(); k];
        let sun = V3(0.63, 0.92, 0.42);
        let sun = sun * (1. / sun.len());
        let xyz = |h: usize| [0, 1, 2].map(|j| p[t[4 * h + j]]);
        for (c, r) in b[10..10 + m * 18].chunks_exact(18).enumerate() {
            for j in r[14]..r[14] + r[15] {
                let f = t[j * 4 + 3];
                if f == 4294967295 {
                    continue;
                }
                let [x, y, z] = xyz(j);
                let normal = (y - x).cross(z - x);
                if r[16] == 0 {
                    if normal.len2() >= 64.
                        && normal.1.abs() < 0.01 * normal.len()
                        && normal.dot(sun) > 0.
                    {
                        for &h in &t[4 * j..4 * j + 3] {
                            adj[h].push(j)
                        }
                    }
                    continue;
                }
                if normal.len2() < 64. || normal.1.abs() > 0.25 * normal.len() {
                    continue;
                }
                let mut best = 0.;
                let mut hit = None;
                for &h in &t[4 * j..4 * j + 3] {
                    for &old in &adj[h] {
                        if face(t[old * 4 + 3]) != face(f) {
                            continue;
                        }
                        let [a, b, c] = xyz(old);
                        let u = (b - a).cross(c - a);
                        let u = u * (1. / u.len());
                        if u.dot(normal) < 0.96 * normal.len() {
                            continue;
                        }
                        let dep = [x, y, z].map(|q| (a - q).dot(u));
                        let depth = dep.into_iter().fold(0f64, f64::max);
                        if depth < 0.02 || depth > 1. || depth <= best {
                            continue;
                        }
                        for (s, v) in [
                            (1. / 3., 1. / 3.),
                            (0.8, 0.1),
                            (0.1, 0.8),
                            (0.1, 0.1),
                            (0.45, 0.45),
                            (0.45, 0.1),
                            (0.1, 0.45),
                        ] {
                            let q = x * s + y * v + z * (1. - s - v) + V3(0., 0.12, 0.);
                            let ray = (a - q).dot(u) / sun.dot(u);
                            if ray < 0.58 {
                                continue;
                            }
                            let point = q + sun * ray;
                            if (point - on_triangle(point, a, b, c)).len() < 0.001 {
                                best = depth;
                                hit = Some((old, ray, u));
                                break;
                            }
                        }
                    }
                }
                if let Some((old, ray, u)) = hit {
                    let q = (x + y + z) * (1. / 3.);
                    println!(
                        "{i},{c},{},{j},{old},{best:.5},{ray:.5},{},{},{},{},{}",
                        r[16], q.0, q.1, q.2, u.0, u.2
                    )
                }
            }
        }
    }
}
