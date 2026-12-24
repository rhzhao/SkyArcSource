use sky_world::{kovik, relief::*, water};
fn add(r: &mut [usize; 5], v: f32) {
    r[0] += 1;
    for (i, t) in [0.001, 0.1, 1., 5.].iter().enumerate() {
        if v.abs() > *t {
            r[i + 1] += 1;
        }
    }
}
fn main() {
    assert_eq!((STEP, NODES), (16, 3073));
    let g = grid();
    let mut a = [[0; 5]; 9];
    for j in 0..NODES - 1 {
        for i in 0..NODES - 1 {
            let k = i + j * NODES;
            let x = i as f32 * 16. - 24576.;
            let z = j as f32 * 16. - 24576.;
            let h = [g[k], g[k + 1], g[k + NODES], g[k + NODES + 1]];
            if i % 2 + j % 2 > 0 && h[0] as f64 > water(x as f64, z as f64) + 10. {
                let d = if j % 2 == 0 {
                    1
                } else if i % 2 == 0 {
                    NODES
                } else {
                    NODES - 1
                };
                let v = h[0] - (g[k - d] + g[k + d]) * 0.5;
                add(&mut a[0], v);
                if h[0] > 375. {
                    add(&mut a[1], v);
                }
            }
            if refine(x, z, h) {
                let mut m = 0f32;
                let mut edge = 0f32;
                for u in 0..=8 {
                    for v in 0..=8 {
                        let p = x + 2. * u as f32;
                        let q = z + 2. * v as f32;
                        let delta = (coast_post(p, q) - coarse(p as f64, q as f64)).abs();
                        edge = edge.max(delta);
                        if u > 0 && u < 8 && v > 0 && v < 8 {
                            m = m.max(delta);
                        }
                    }
                }
                add(&mut a[2], m);
                add(&mut a[6], edge);
                if kovik::zone(x as f64, z as f64) {
                    add(&mut a[3], m);
                    add(&mut a[7], edge);
                }
                if (x - 1010.).abs() < 690. && (z - 6200.).abs() < 2150. {
                    add(&mut a[4], m);
                    add(&mut a[8], edge);
                }
                let w = water(x as f64 + 8., z as f64 + 8.) as f32;
                if h.iter().any(|y| *y < w) && h.iter().any(|y| *y >= w) {
                    add(&mut a[5], m);
                }
            }
        }
    }
    println!("{a:?}");
}
