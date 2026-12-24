//! Host-independent input preparation. No rendering API, no mutation of the
//! source rows and no transfer to another process. Retain the actual source
//! Trace, its AS, and these allocations through both completions.
#[path = "gb219.rs"]
mod gb219;

#[path = "source.rs"]
mod source;
pub use source::Source;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Stamp {
    pub session: u64,
    pub generation: u32,
    pub frame: u32,
    pub publication: [u8; 32],
    pub inputs: [u8; 32],
    pub source: Source,
}

pub struct Capture<'a> {
    pub stamp: Stamp,
    pub points: &'a [[f32; 3]],
    pub surfaces: &'a [[f32; 4]],
    pub primitives: usize,
}

#[repr(C)]
pub struct Ray {
    pub origin_bound: [f32; 4],
    pub direction_bias: [f32; 4],
    pub stamp: [u32; 4],
}

pub struct Prepared<'a> {
    pub surfaces: &'a [[f32; 4]],
    pub rays: &'a [Ray],
    pub mask: Vec<u32>,
    pub proof: [u32; 2],
    pub sizes: [u32; 4],
}

impl<'a> Capture<'a> {
    pub fn prepare(&self, expected: Stamp, rays: &'a [Ray], count: usize) -> Option<Prepared<'a>> {
        let n = self.primitives;
        let g = self.stamp.generation;
        let f = self.stamp.frame;
        if self.stamp != expected
            || g == 0
            || f == 0
            || expected.session == 0
            || expected.publication == [0; 32]
            || expected.inputs == [0; 32]
            || !(1..=1 << 24).contains(&n)
            || self.points.len() != 3 * n
            || self.surfaces.len() != n
            || count != rays.len()
            || count == 0
            || count > u32::MAX as usize
        {
            return None;
        }
        for (lane, ray) in rays.iter().enumerate() {
            if ray.stamp != [g, f, lane as u32, 0]
                || ray
                    .origin_bound
                    .iter()
                    .chain(&ray.direction_bias)
                    .any(|v| !v.is_finite())
                || ray.origin_bound[3] <= 0.
                || ray.origin_bound[3] > 1100.
                || ray.direction_bias[3] != 0.11
                || ray.direction_bias[..3] == [0.; 3]
            {
                return None;
            }
        }
        let mask = gb219::build(self.points, n, g).unwrap_or_default();
        Some(Prepared {
            surfaces: self.surfaces,
            rays,
            proof: [(mask.len() * 4) as u32, f],
            sizes: [n as u32, (n * 16) as u32, g, count as u32],
            mask,
        })
    }
}
