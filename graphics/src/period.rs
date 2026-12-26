use crate::world;
use glam::Vec3;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TimeOfDay {
    Day,
    Dusk,
    Sunset,
    Night,
}
impl TimeOfDay {
    pub fn next(self) -> Self {
        match self {
            Self::Day => Self::Dusk,
            Self::Dusk => Self::Sunset,
            Self::Sunset => Self::Night,
            Self::Night => Self::Day,
        }
    }
    pub fn daylight(self) -> bool {
        self == Self::Day
    }
    /// Central per-period look (world/lighting/period.rs).
    pub(crate) fn look(self) -> world::lighting::period::Look {
        world::lighting::period::look(self)
    }
    pub(crate) fn bake(self) -> world::lighting::Bake {
        self.look().ridges
    }
    /// Separate illumination from the time slot and the scattering direction.
    pub(crate) fn direct_sun(self) -> bool {
        let l = self.look();
        l.intensity > 0. && l.sun[1] > 0.
    }
    pub(crate) fn sun(self) -> Vec3 {
        Vec3::from_array(self.look().sun).normalize()
    }
}
impl From<bool> for TimeOfDay {
    fn from(day: bool) -> Self {
        if day {
            Self::Day
        } else {
            Self::Dusk
        }
    }
}

// TW01–07 use the same world coordinates and solar azimuth as the
// independent Blender reference. Kept separate from the 01–56 route.
#[cfg(test)]
pub(crate) fn twilight_camera(id: u8) -> (Vec3, f32, f32) {
    let (y, yaw, pitch) = match id {
        1..=4 => (15., 90. * f32::from(id - 1), 0f32),
        5 => (15., 0., 90.),
        6 => (3100., 0., -3.),
        7 => (11000., 0., -46.),
        _ => unreachable!(),
    };
    (
        Vec3::new(26000., y, 19000.),
        (344.09245 + yaw).to_radians(),
        pitch.to_radians(),
    )
}
