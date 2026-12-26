// Vertex geometry only. No texture, fragment, depth or rendered image inputs.
use glam::{Mat4, Vec2, Vec3};
#[derive(Clone, Copy)]
pub struct Stem {
    pub p: Vec3,
    pub height: f32,
    pub radius: f32,
    pub variant: f32,
}
#[derive(Clone, Copy)]
pub struct View {
    pub origin: Vec3,
    pub eye: Vec3,
    pub vp: Mat4,
    pub clock: f32,
    pub climate: f32,
}
#[derive(Default)]
pub struct Counts {
    pub submitted: u32,
    pub close: u32,
    pub pair: u32,
    pub side: u32,
    pub nearest: f32,
}
impl Counts {
    pub fn add(&mut self, v: &Stem, c: &View) {
        self.submitted += 1;
        let root = v.p - c.origin;
        let eye = c.eye - root;
        let d2 = eye.length_squared();
        let rise = eye.y * eye.y;
        let l = 0.68 + 0.32 * v.variant;
        let reach = if v.height < 4. {
            940.
        } else if v.height < 12. {
            2300.
        } else {
            5400.
        };
        let b = (17. * v.height).min(282.) * l;
        // 12..24 are both close and not overhead in the actual vertex shader.
        if d2 > (reach * l) * (reach * l) || d2 > b * b || rise > d2 * 0.972 {
            return;
        }
        self.close += 1;
        let right =
            Vec2::new(eye.z, -eye.x) * (eye.x * eye.x + eye.z * eye.z).max(0.0001).sqrt().recip();
        let phase = v.p.x * 0.049 + v.p.z * 0.082 + c.clock * (1.47 + 0.54 * c.climate);
        let wave = (c.clock * 0.89 + 0.016 * v.p.x - 0.019 * v.p.z).sin();
        let wind = (phase.sin() + 0.37 * wave) * (1. + c.climate * 0.66);
        let mut left = true;
        let mut right_side = true;
        // Require every corner of both cards in front and inside the clip
        // volume with extra margin. Exclude the centre for the off-axis count.
        for sign in [-1., 1.] {
            let turn = right * 0.50 + sign * 0.866 * Vec2::new(-right.y, right.x);
            for (x, y) in [(-1., 0.), (1., 0.), (1., 1.), (-1., 1.)] {
                let tip = 0.21 + 0.79 * y;
                let lean = right * sign * tip * v.radius * 0.14;
                let bough = turn * x * v.radius * 0.89;
                let flex = wind * (v.height * 0.023).min(0.28) * tip * tip;
                let p = root
                    + Vec3::new(
                        bough.x + lean.x + flex,
                        tip * v.height * 0.92,
                        bough.y + lean.y + flex * (0.23 + 0.11 * wave),
                    );
                let q = c.vp * p.extend(1.);
                if !(q.w > 0.
                    && q.z >= 0.
                    && q.z <= q.w
                    && q.x.abs() < 0.94 * q.w
                    && q.y.abs() < 0.94 * q.w)
                {
                    return;
                }
                left &= q.x < -0.28 * q.w;
                right_side &= q.x > 0.28 * q.w;
            }
        }
        self.pair += 1;
        if left || right_side {
            self.side += 1;
        }
        if self.nearest == 0. || self.nearest > d2.sqrt() {
            self.nearest = d2.sqrt();
        }
    }
}
