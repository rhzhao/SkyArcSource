//! Build157 period look table: the one place to tune daylight, dusk,
//! sunset and night. Values reproduce Build156 exactly unless a field's
//! comment says otherwise. Renderer code asks `look(time)` and never
//! matches on the period for these switches again.
use super::Bake;
use crate::gpu::TimeOfDay;

/// High sun, also used for every daylight bake channel.
pub(crate) const DAY_SUN: [f32; 3] = [0.63, 0.92, 0.42];
/// Low sun of the dusk channel. Night keeps this vector with zero intensity.
pub(crate) const LOW_SUN: [f32; 3] = [-0.46, 0.162, -1.];
/// Last light. Drives its own terrain, skyline, canopy and ridge masks.
pub(crate) const SUNSET_SUN: [f32; 3] = [-0.285, 0.086, -1.];

/// Smoothstep fade by eye height above the sea, 1 at `start`, 0 at `end`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Fade {
    pub start: f32,
    pub end: f32,
}
impl Fade {
    pub fn weight(self, height: f32) -> f32 {
        let a = ((self.end - height) / (self.end - self.start)).clamp(0., 1.);
        a * a * (3. - 2. * a)
    }
}
/// Build157: one planar sea reflection range for all periods while scene
/// rays are on (balanced/native flight and the settled map).
pub(crate) const MIRROR_WITH_RAYS: Fade = Fade {
    start: 540.,
    end: 1050.,
};
/// Manual RT-off flight keeps its Build156 ranges. Night stays shorter
/// because the planar texture carries the city lights there.
pub(crate) const MIRROR_FALLBACK: Fade = Fade {
    start: 1180.,
    end: 1900.,
};
pub(crate) const MIRROR_FALLBACK_NIGHT: Fade = Fade {
    start: 540.,
    end: 1050.,
};

/// Bits mirrored into `canopy_origin.w` for shader queries (`period_has`
/// in common.wgsl). Water, wave strength and shore foam are independent.
pub(crate) mod bits {
    pub const PURPLE_SKY: u32 = 1;
    pub const LIT_WATER: u32 = 2;
    pub const COAST_SPRAY: u32 = 4;
    pub const SUNSET_RIDGES: u32 = 8;
    pub const STRONG_WAVES: u32 = 16;
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Look {
    /// Sun direction before normalisation.
    pub sun: [f32; 3],
    /// `g.sun.w`. Exactly 0 means night (`at_night()` compares with ==).
    pub intensity: f32,
    /// Baked terrain/ridge channel. Sunset owns a separate low-sun mask.
    pub ridges: Bake,
    /// `g.atmosphere.y`: purple sunset sky, late fill and `sunset()` gate.
    pub purple_sky: f32,
    /// Sunset exposure curve for lit water (`water_light`).
    pub lit_water: bool,
    /// Larger wave displacement and wind chop, independent of water tint.
    pub strong_waves: bool,
    /// Gather coastline surf into the spray draw.
    pub coast_spray: bool,
    /// Planar sea reflection while scene rays are on.
    pub mirror_with_rays: Fade,
    /// Planar sea reflection for manual RT-off flight.
    pub mirror_fallback: Fade,
}
impl Look {
    pub fn bits(&self) -> u32 {
        let mut b = 0;
        if self.purple_sky > 0.5 {
            b |= bits::PURPLE_SKY;
        }
        if self.lit_water {
            b |= bits::LIT_WATER;
        }
        if self.strong_waves {
            b |= bits::STRONG_WAVES;
        }
        if self.coast_spray {
            b |= bits::COAST_SPRAY;
        }
        if self.ridges == Bake::Sunset {
            b |= bits::SUNSET_RIDGES;
        }
        b
    }
}

pub(crate) const fn look(time: TimeOfDay) -> Look {
    match time {
        TimeOfDay::Day => Look {
            sun: DAY_SUN,
            intensity: 1.,
            ridges: Bake::Sun(true),
            purple_sky: 0.,
            lit_water: false,
            strong_waves: false,
            coast_spray: false,
            mirror_with_rays: MIRROR_WITH_RAYS,
            mirror_fallback: MIRROR_FALLBACK,
        },
        TimeOfDay::Dusk => Look {
            sun: LOW_SUN,
            intensity: 0.24,
            ridges: Bake::Sun(false),
            purple_sky: 0.,
            lit_water: false,
            strong_waves: false,
            coast_spray: false,
            mirror_with_rays: MIRROR_WITH_RAYS,
            mirror_fallback: MIRROR_FALLBACK,
        },
        TimeOfDay::Sunset => Look {
            sun: SUNSET_SUN,
            intensity: 0.12,
            ridges: Bake::Sunset,
            purple_sky: 1.,
            lit_water: true,
            strong_waves: true,
            coast_spray: true,
            mirror_with_rays: MIRROR_WITH_RAYS,
            mirror_fallback: MIRROR_FALLBACK,
        },
        TimeOfDay::Night => Look {
            sun: LOW_SUN,
            intensity: 0.,
            ridges: Bake::Night,
            purple_sky: 0.,
            lit_water: false,
            strong_waves: false,
            coast_spray: false,
            mirror_with_rays: MIRROR_WITH_RAYS,
            mirror_fallback: MIRROR_FALLBACK_NIGHT,
        },
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const ALL: [TimeOfDay; 4] = [
        TimeOfDay::Day,
        TimeOfDay::Dusk,
        TimeOfDay::Sunset,
        TimeOfDay::Night,
    ];

    #[test]
    fn rays_share_one_mirror_range_and_fallback_keeps_build156() {
        for t in ALL {
            let l = look(t);
            assert_eq!(l.mirror_with_rays, MIRROR_WITH_RAYS);
            let fallback = if t == TimeOfDay::Night {
                (540., 1050.)
            } else {
                (1180., 1900.)
            };
            assert_eq!((l.mirror_fallback.start, l.mirror_fallback.end), fallback);
        }
        assert_eq!(MIRROR_WITH_RAYS.weight(540.), 1.);
        assert_eq!(MIRROR_WITH_RAYS.weight(1050.), 0.);
    }

    #[test]
    fn only_sunset_carries_the_late_light_switches() {
        for t in ALL {
            let l = look(t);
            let sunset = t == TimeOfDay::Sunset;
            assert_eq!(l.bits() != 0, sunset);
            assert_eq!(l.purple_sky == 1., sunset);
            assert_eq!(l.intensity == 0., t == TimeOfDay::Night);
        }
        assert_eq!(look(TimeOfDay::Sunset).bits(), 31);
    }
}
