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
