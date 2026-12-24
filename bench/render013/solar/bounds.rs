// Device laboratory only. Candidate B: encode the blocker roof, not the
// receiver ceiling. Ceil logarithm keeps the bound conservative. 15 = unknown.
fn roof_code(y: f32) -> u32 {
    let mm = y.max(1.).ceil().min(32768.) as u32;
    (32 - (mm - 1).leading_zeros()).clamp(1, 15)
}

// C: refine the blocker raster only where a 1150 m ray cannot leave the
// guarded survey. Preserve all three original caps and all edge headers.
impl TraceBuilder {
    pub fn refined(&self, blocks: &mut [[f32; 4]]) {
        use crate::period::TimeOfDay;
        const S: i32 = 1024;
        const X: f32 = -2048.;
        const Z: f32 = -7168.;
        let mut grid = vec![f32::NEG_INFINITY; (S * S) as usize];
        for store in &self.classes {
            for t in store.points.chunks_exact(3) {
                let [a, b, c] = [Vec3::from(t[0]), Vec3::from(t[1]), Vec3::from(t[2])];
                let l = a.min(b).min(c) - Vec3::splat(0.25);
                let h = a.max(b).max(c) + Vec3::splat(0.25);
                let cell = |a: f32, origin: f32| ((a - origin) / 8.).floor() as i32;
                for z in cell(l.z, Z).max(0)..=cell(h.z, Z).min(S - 1) {
                    for x in cell(l.x, X).max(0)..=cell(h.x, X).min(S - 1) {
                        let p = &mut grid[(x + S * z) as usize];
                        *p = (*p).max(h.y);
                    }
                }
            }
        }
        let mut changed = [0; 3];
        for (which, t) in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset]
            .into_iter()
            .enumerate()
        {
            let sun = t.sun();
            let mut receivers = vec![0u32; 128 * 128];
            // Sweep each occupied 8m square in 24m intervals. The swept
            // AABB covers every horizontal point, including both endpoints.
            for (i, &top) in grid.iter().enumerate() {
                if top <= -8. {
                    continue;
                }
                let l = Vec3::new((i as i32 % S * 8) as f32, 0., (i as i32 / S * 8) as f32);
                for r in (0..1150).step_by(24) {
                    let h = top + 8.25 - r as f32 * sun.y;
                    if h <= 0. {
                        break;
                    }
                    let a = l - sun * (r as f32);
                    let b = l - sun * ((r + 24) as f32);
                    let lo = (a.min(b) - Vec3::splat(0.25)) / 64.;
                    let hi = (a.max(b) + Vec3::splat(8.25)) / 64.;
                    for z in (lo.z.floor() as i32).max(19)..=(hi.z.floor() as i32).min(108) {
                        for x in (lo.x.floor() as i32).max(19)..=(hi.x.floor() as i32).min(108) {
                            let q = &mut receivers[(x + 128 * z) as usize];
                            *q = (*q).max(h.ceil().min(4095.) as u32);
                        }
                    }
                }
            }
            for z in 19..=108 {
                for x in 19..=108 {
                    let block = &mut blocks[352 + x + (272 + z) * 768];
                    let v = &mut block[if which == 2 { 3 } else { 2 }];
                    let shift = if which == 0 { 0 } else { 12 };
                    let old = (*v as u32 >> shift) & 4095;
                    let new = receivers[x + 128 * z].min(old);
                    if new < old {
                        changed[which] += 1;
                    }
                    *v = ((*v as u32 & !(4095 << shift)) | (new << shift)) as f32;
                }
            }
        }
        eprintln!("Solar refined cells {changed:?}");
    }
}

// D: the hardware path uses these records only for street_contact and
// lighting. Filter in place and move the lamp suffix, retaining its order.
pub(super) fn compact_streets(data: &mut [[f32; 4]]) {
    let mut counts = [0usize; 2];
    for i in 0..768 * 768 {
        let h = data[i];
        let first = h[0] as usize;
        let len = h[1] as usize;
        if len == 0 {
            continue;
        }
        let x = (i % 768) as f32 * 64. - 24544.;
        let z = (i / 768) as f32 * 64. - 24544.;
        let mut keep = 0;
        for j in 0..len {
            let src = first + j * 3;
            if data[src + 2][3] < 0. {
                continue;
            }
            let b = data[src];
            let e = data[src + 1];
            let (u, v) = (b[3], e[3]);
            let (dx, dz) = (x - b[0], z - b[2]);
            let pad = 32. * (u.abs() + v.abs()) + 5.25;
            if (dx * u + dz * v).abs() > e[0] + pad || (dz * u - dx * v).abs() > e[2] + pad {
                continue;
            }
            data.copy_within(src..src + 3, first + 3 * keep);
            keep += 1;
        }
        let lights = (h[1].fract() * 256.) as usize;
        let src = first + 3 * len;
        data.copy_within(src..src + lights, first + 3 * keep);
        data[i][1] = keep as f32 + h[1].fract();
        counts[0] += len;
        counts[1] += keep;
    }
    eprintln!("Solar contact records {counts:?}");
}
