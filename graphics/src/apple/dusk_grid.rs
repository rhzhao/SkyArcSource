//! Conservative empty-ray proof for the single clear Dusk solar preset.
//! The caller owns the final fitted nativeScene geometry. Each build starts
//! empty. A rejected build must never reuse an index from another scene.
use glam::Vec3;

const DIRECTORY: usize = 1024 * 256 / 2;
const PAGE: usize = 16 * 16;
const MAX_PAGES: usize = 7680; // 8 MiB total including the directory
const PAD: f32 = 0.125;
const EMPTY: u32 = 0xffff_0000;

pub(super) fn valid(sun: Vec3) -> bool {
    sun.is_finite()
        && (sun.length_squared() - 1.).abs() <= 8. * f32::EPSILON
        && sun == Vec3::new(-0.46, 0.162, -1.).normalize()
        && (sun.x - 0.46 * sun.z).abs() < 1e-6
        && (sun.y + 0.162 * sun.z).abs() < 1e-6
        && (-0.899..0.).contains(&sun.z)
}

#[inline]
fn project([x, y, z]: [f32; 3]) -> Vec3 {
    Vec3::new(x - 0.46 * z, y + 0.162 * z, z)
}

pub(super) fn build<'a>(
    sun: Vec3,
    stores: impl IntoIterator<Item = &'a [[f32; 3]]>,
) -> Result<Vec<u32>, &'static str> {
    if !valid(sun) {
        return Err("solar contract");
    }
    let mut words = Vec::<u32>::new();
    words
        .try_reserve_exact(DIRECTORY + 4096 * PAGE)
        .map_err(|_| "allocation")?;
    words.resize(DIRECTORY, 0);
    let mut pages = 0usize;
    let mut left = 64_000_000usize;
    for points in stores {
        if points.len() % 3 != 0 {
            return Err("incomplete triangle");
        }
        for t in points.chunks_exact(3) {
            let [a, b, c] = [project(t[0]), project(t[1]), project(t[2])];
            if !(a.is_finite() && b.is_finite() && c.is_finite()) {
                return Err("coordinate domain");
            }
            // Affine projection: the entire footprint lies inside the three
            // projected vertex extrema. Enlarge before binning, including
            // depth. A ray outside the indexed rectangle always traces.
            let low = a.min(b).min(c) - Vec3::splat(PAD);
            let high = a.max(b).max(c) + Vec3::splat(PAD);
            if low.x >= 16384. || high.x < -16384. || low.y >= 4096. || high.y < -4096. {
                continue;
            }
            // World diagonals can project beyond 32768 m. Disjoint
            // triangles consume no cells. Only Z is packed into 16 bits.
            if low.z < -32768. || high.z > 32767. {
                return Err("depth domain");
            }
            // Preserve the projection error budget even for a triangle
            // entering from outside the normal world coordinate range.
            if low.x < -65536. || high.x > 65536. || low.y < -65536. || high.y > 65536. {
                return Err("coordinate domain");
            }
            let x0 = ((low.x + 16384.) * 0.5) as usize;
            let y0 = ((low.y + 4096.) * 0.5) as usize;
            let x1 = (((high.x + 16384.) * 0.5) as usize).min(16383);
            let y1 = (((high.y + 4096.) * 0.5) as usize).min(4095);
            if x0 > x1 || y0 > y1 {
                return Err("cell domain");
            }
            left = left
                .checked_sub((x1 - x0 + 1) * (y1 - y0 + 1))
                .ok_or("work cap")?;
            let z0 = (low.z.floor() as i32 + 32768) as u32;
            let z1 = (high.z.ceil() as i32 + 32768) as u32;
            for y in y0..=y1 {
                for x in x0..=x1 {
                    let key = (x >> 4) + (y >> 4) * 1024;
                    let shift = (key & 1) * 16;
                    let mut id = ((words[key >> 1] >> shift) & 65535) as usize;
                    if id == 0 {
                        if pages == MAX_PAGES {
                            return Err("page cap");
                        }
                        if words.len() + PAGE > words.capacity() {
                            words
                                .try_reserve_exact(512 * PAGE)
                                .map_err(|_| "allocation")?;
                        }
                        pages += 1;
                        id = pages;
                        words[key >> 1] |= (id as u32) << shift;
                        words.resize(words.len() + PAGE, EMPTY);
                    }
                    let record = DIRECTORY + (id - 1) * PAGE + (y & 15) * 16 + (x & 15);
                    let span = &mut words[record];
                    *span = (z0.min(*span >> 16) << 16) | z1.max(*span & 65535);
                }
            }
        }
    }
    Ok(words)
}
