//! Local Blender frames are +Y up, -Z forward. Only the parked exhibits
//! enter the static shadow map. The rescue orbit has a separate swept bound.
use super::{decode, Mesh};
use glam::{Quat, Vec3};

pub(super) const BAYS: [f32; 5] = [5500., 5564., 5628., 5692., 5756.];
pub(super) const GATES: [f32; 11] = [
    4920., 4984., 5048., 5112., 5176., 7050., 7114., 7178., 7242., 7306., 7370.,
];
const RESCUE: &[u8] = include_bytes!("../../assets/fleet-rescue.mesh");
const LINER: &[u8] = include_bytes!("../../assets/fleet-liner.mesh");
const WING: &[u8] = include_bytes!("../../assets/fleet-wing.mesh");

impl Mesh {
    fn exhibit(&mut self, bytes: &[u8], position: [f32; 3], yaw: f32, flying: bool) {
        let mut model = decode(bytes);
        let first = self.indices.len();
        let root = self.vertices.len() as u32;
        let turn = Quat::from_rotation_y(yaw);
        for v in &mut model.vertices {
            v.p = (turn * Vec3::from(v.p) + Vec3::from(position)).to_array();
            v.n = (turn * Vec3::from(v.n)).to_array();
            v.part = if flying { 91. + v.part } else { 90. };
        }
        self.vertices.extend(model.vertices);
        self.indices
            .extend(model.indices.into_iter().map(|i| i + root));
        if !flying {
            self.day_site(first, "parked-aircraft", Vec3::from(position), 0);
        }
    }
    pub(super) fn fleet(&mut self) {
        self.exhibit(
            LINER,
            [1314.5, 24.10, 6425.],
            -std::f32::consts::FRAC_PI_2,
            false,
        );
        for (gate, z) in GATES.into_iter().enumerate() {
            let first = self.vertices.len();
            self.exhibit(
                LINER,
                [1348., 24.18, z],
                -std::f32::consts::FRAC_PI_2,
                false,
            );
            // Reuse the liner's baked panel variation. Identify just the
            // enamel ribbons by palette ratio (tools/fleet.py), leaving
            // cabin glass, engines' metallic rims and lights unchanged.
            let (dark, bright) = match gate % 5 {
                0 | 3 => continue,
                1 => ([0.63, 0.085, 0.025], [0.98, 0.4, 0.045]),
                2 => ([0.107, 0.074, 0.33], [0.56, 0.39, 0.86]),
                _ => ([0.033, 0.38, 0.21], [0.39, 0.78, 0.25]),
            };
            for v in &mut self.vertices[first..] {
                let [r, g, b, k] = v.paint;
                if k != 1. || b <= 0. || r >= 0.03 * b {
                    continue;
                }
                let ratio = g / b;
                let (tint, level) = if (ratio - 0.255 / 0.382).abs() < 0.001 {
                    (dark, b / 0.382)
                } else if (ratio - 0.56 / 0.675).abs() < 0.001 {
                    (bright, b / 0.675)
                } else {
                    continue;
                };
                v.paint = [tint[0] * level, tint[1] * level, tint[2] * level, k];
            }
        }
        for (i, z) in BAYS.into_iter().enumerate() {
            self.exhibit(
                if i == 0 || i == 4 { RESCUE } else { LINER },
                [630., 24.10, z],
                -std::f32::consts::FRAC_PI_2,
                false,
            );
        }
        self.exhibit(RESCUE, [660., 24.10, 6070.], 0., false);
        self.exhibit(WING, [660., 24.10, 6190.], 0., false);
        self.exhibit(RESCUE, [3065., 2.89, 20594.], 0., false);
    }
    pub(super) fn patrol(&mut self) {
        let start = self.indices.len();
        self.exhibit(RESCUE, [0.; 3], 0., true);
        self.sector(start, Some(Vec3::new(2860., 59., 20675.)), 142.);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn packed_models_have_contact_and_moving_rotors() {
        for data in [LINER, RESCUE, WING] {
            let mesh = decode(data);
            let lowest = mesh
                .vertices
                .iter()
                .map(|v| v.p[1])
                .fold(f32::INFINITY, f32::min);
            assert!(lowest.abs() < 0.12, "contact {lowest}");
            assert!(mesh
                .vertices
                .iter()
                .all(|v| Vec3::from(v.n).is_normalized()));
        }
        let mut m = Mesh::default();
        m.patrol();
        for part in [91., 92., 93.] {
            assert!(m.vertices.iter().any(|v| v.part == part));
        }
    }
}
