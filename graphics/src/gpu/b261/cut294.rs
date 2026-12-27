const SENTINEL: f32 = 1.0e30;

#[repr(C)]
#[derive(Clone, Copy, Debug, bytemuck::Pod, bytemuck::Zeroable)]
struct Cluster {
    bounds: [f32; 4],
    own: [f32; 4],
    parent: [f32; 4],
    error: f32,
    parent_error: f32,
    first: u32,
    count: u32,
}
struct Data {
    vertices: Vec<u8>,
    indices: Vec<u32>,
    clusters: Vec<Cluster>,
}

#[repr(C)]
#[derive(Clone, Copy, Debug, bytemuck::Pod, bytemuck::Zeroable)]
struct Cut {
    side: [[f32; 4]; 4],
    eye: [f32; 4],
    origin: [f32; 4],
    extra: [f32; 4],
}
const _: () = assert!(size_of::<Cluster>() == 64 && size_of::<Cut>() == 112);

#[derive(Debug, Clone, Copy, PartialEq)]
struct Config {
    gpu: bool,
    tau: f32,
}
impl Config {
    #[cfg(test)]
    fn parse(value: &str) -> Option<Self> {
        let (gpu, number) = match value.as_bytes().first()? {
            b'g' => (true, &value[1..]),
            b'c' => (false, &value[1..]),
            b'1' if value == "1" => (true, value),
            _ => return None,
        };
        let tau: f32 = number.parse().ok()?;
        (tau == 0. || (0.001..=10_000.).contains(&tau)).then_some(Self { gpu, tau })
    }

    fn cut(
        self,
        vp: Mat4,
        height: u32,
        planes: [Vec4; 4],
        origin: Vec3,
        eye: Vec3,
        cutoff: f32,
    ) -> Option<Cut> {
        // Both external and cockpit lenses are infinite reversed-Z. The
        // transformed depth numerator is a constant equal to the near plane.
        let vp=lens::normalize(vp,None)?;
        let depth = vp.row(2);
        if !depth.is_finite() || depth.w <= 0. || depth.truncate().length_squared() > 1e-12 {
            return None;
        }
        let scale = 0.5 * vp.row(1).truncate().length() * height as f32;
        let gain = if self.tau == 0. {
            SENTINEL
        } else {
            scale / self.tau
        };
        if !scale.is_finite()
            || scale <= 0.
            || !gain.is_finite()
            || !origin.is_finite()
            || !eye.is_finite()
            || !planes.iter().all(|v| v.is_finite())
            || !(cutoff > 0.)
        {
            return None;
        }
        Some(Cut {
            side: planes.map(|p| p.to_array()),
            eye: eye.extend(gain).to_array(),
            origin: origin.extend(depth.w).to_array(),
            extra: [cutoff.min(SENTINEL), 0., 0., 0.],
        })
    }
}
