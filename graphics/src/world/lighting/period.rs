//! Build157 period look table: the one place to tune daylight, dusk,
//! sunset and night. Values reproduce Build156 exactly unless a field's
//! comment says otherwise. Renderer code asks `look(time)` and never
//! matches on the period for these switches again.
use super::Bake;
use crate::period::TimeOfDay;

/// High sun, also used for every daylight bake channel.
pub(crate) const DAY_SUN: [f32; 3] = [0.63, 0.92, 0.42];
/// Low sun of the dusk channel. Night keeps this vector with zero intensity.
pub(crate) const LOW_SUN: [f32; 3] = [-0.46, 0.162, -1.];
/// Same azimuth as slot 2 in Build 190. The sun is below the horizon.
/// This direction is for scattering, never a ray to a direct light.
pub(crate) const TWILIGHT_SUN: [f32; 3] = [-0.285, -0.038128457, -1.];
/// Historical +4.73° reference. No current period selects this bake.
pub(crate) const SUNSET_SUN: [f32; 3] = [-0.285, 0.086, -1.];

/// Smoothstep fade by eye height above the sea, 1 at `start`, 0 at `end`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Fade {
    pub start: f32,
    pub end: f32,
}
impl Fade {
    /// A usable range is finite and strictly increasing.
    pub fn is_valid(self) -> bool {
        self.start.is_finite() && self.end.is_finite() && self.end > self.start
    }
    /// Non-finite heights and degenerate or reversed ranges return 0 (no
    /// planar reflection) instead of NaN, which would reach `atmosphere.w`.
    pub fn weight(self, height: f32) -> f32 {
        if !height.is_finite() || !self.is_valid() {
            return 0.;
        }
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
    /// `g.sun.w`. Direct intensity. Both twilight and night are unlit.
    pub intensity: f32,
    /// Baked direct-light channels. Night denotes no direct-light bake.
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
            sun: TWILIGHT_SUN,
            intensity: 0.,
            ridges: Bake::Night,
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
            assert_eq!(l.intensity == 0., sunset || t == TimeOfDay::Night);
        }
        assert_eq!(look(TimeOfDay::Sunset).bits(), 23);
    }

    #[test]
    fn twilight_direction_does_not_select_a_direct_bake() {
        let t = TimeOfDay::Sunset;
        let l = t.look();
        let [x, y, z] = sun_unit(&l).unwrap();
        assert!((y.asin().to_degrees() + 2.1).abs() < 0.001);
        assert!((x.atan2(-z).to_degrees() + 15.91).abs() < 0.02);
        assert!(!t.direct_sun() && t != TimeOfDay::Night);
        assert!(!l.ridges.needs(true) && !l.ridges.needs(false));
        assert_eq!(l.bits() & bits::SUNSET_RIDGES, 0);
        assert!(l.lit_water && l.strong_waves && l.coast_spray);
    }

    // Unit sun as uploaded to `g.sun.xyz` (same arithmetic as glam's
    // Vec3::normalize: multiply by 1/length). None if non-finite or zero.
    fn sun_unit(l: &Look) -> Option<[f32; 3]> {
        let [x, y, z] = l.sun;
        let len = (x * x + y * y + z * z).sqrt();
        let inv = 1. / len;
        (len.is_finite() && len > 1e-6).then(|| [x * inv, y * inv, z * inv])
    }
    // Every uploaded field is finite and in range.
    fn valid(l: &Look) -> bool {
        sun_unit(l).is_some()
            && (0.0..=1.).contains(&l.intensity)
            && (0.0..=1.).contains(&l.purple_sky)
            && l.mirror_with_rays.is_valid()
            && l.mirror_fallback.is_valid()
    }

    fn name(t: TimeOfDay) -> &'static str {
        match t {
            TimeOfDay::Day => "day",
            TimeOfDay::Dusk => "dusk",
            TimeOfDay::Sunset => "twilight",
            TimeOfDay::Night => "night",
        }
    }
    fn ridge_name(b: Bake) -> &'static str {
        match b {
            Bake::Survey => "survey",
            Bake::Sun(true) => "sun_day",
            Bake::Sun(false) => "sun_low",
            Bake::Sunset => "sunset",
            Bake::Night => "night",
        }
    }

    // Build158 lock: the current table, field by field. Changing a period
    // value must update this test and the exported CSV deliberately.
    #[test]
    fn four_periods_are_locked() {
        type Row = (
            TimeOfDay,
            [f32; 3],
            f32,
            Bake,
            f32,
            [bool; 3],
            (f32, f32),
            (f32, f32),
            u32,
        );
        let rows: [Row; 4] = [
            (
                TimeOfDay::Day,
                DAY_SUN,
                1.,
                Bake::Sun(true),
                0.,
                [false; 3],
                (540., 1050.),
                (1180., 1900.),
                0,
            ),
            (
                TimeOfDay::Dusk,
                LOW_SUN,
                0.24,
                Bake::Sun(false),
                0.,
                [false; 3],
                (540., 1050.),
                (1180., 1900.),
                0,
            ),
            (
                TimeOfDay::Sunset,
                TWILIGHT_SUN,
                0.,
                Bake::Night,
                1.,
                [true; 3],
                (540., 1050.),
                (1180., 1900.),
                23,
            ),
            (
                TimeOfDay::Night,
                LOW_SUN,
                0.,
                Bake::Night,
                0.,
                [false; 3],
                (540., 1050.),
                (540., 1050.),
                0,
            ),
        ];
        assert_eq!(DAY_SUN, [0.63, 0.92, 0.42]);
        assert_eq!(LOW_SUN, [-0.46, 0.162, -1.]);
        assert_eq!(SUNSET_SUN, [-0.285, 0.086, -1.]);
        for (t, sun, intensity, ridges, purple, [lit, waves, spray], rays, fallback, bits) in rows {
            let l = look(t);
            assert_eq!(l.sun, sun, "{t:?}");
            assert_eq!(l.intensity, intensity, "{t:?}");
            assert_eq!(l.ridges, ridges, "{t:?}");
            assert_eq!(l.purple_sky, purple, "{t:?}");
            assert_eq!(
                [l.lit_water, l.strong_waves, l.coast_spray],
                [lit, waves, spray],
                "{t:?}"
            );
            assert_eq!(
                (l.mirror_with_rays.start, l.mirror_with_rays.end),
                rays,
                "{t:?}"
            );
            assert_eq!(
                (l.mirror_fallback.start, l.mirror_fallback.end),
                fallback,
                "{t:?}"
            );
            assert_eq!(l.bits(), bits, "{t:?}");
            assert!(valid(&l), "{t:?}");
        }
    }

    // The shader reads the same bits from canopy_origin.w (common.wgsl).
    #[test]
    fn bits_match_common_wgsl() {
        let wgsl = include_str!("../../../shaders/common.wgsl");
        let constant = |name: &str| -> u32 {
            let key = format!("const {name}=");
            let line = wgsl
                .lines()
                .find(|l| l.trim_start().starts_with(&key))
                .unwrap_or_else(|| panic!("{name} missing in common.wgsl"));
            line.trim_start()[key.len()..]
                .trim_end_matches(';')
                .trim()
                .trim_end_matches('u')
                .parse()
                .unwrap_or_else(|_| panic!("{name}: {line}"))
        };
        let expected = [
            ("PERIOD_PURPLE_SKY", bits::PURPLE_SKY),
            ("PERIOD_LIT_WATER", bits::LIT_WATER),
            ("PERIOD_COAST_SPRAY", bits::COAST_SPRAY),
            ("PERIOD_SUNSET_RIDGES", bits::SUNSET_RIDGES),
            ("PERIOD_STRONG_WAVES", bits::STRONG_WAVES),
        ];
        let mut all = 0;
        for (name, bit) in expected {
            assert_eq!(constant(name), bit, "{name}");
            assert_eq!(bit.count_ones(), 1, "{name}");
            assert_eq!(all & bit, 0, "{name} overlaps");
            all |= bit;
        }
        // No shader-side period bit without a Rust counterpart.
        let declared = wgsl
            .lines()
            .filter(|l| l.trim_start().starts_with("const PERIOD_"))
            .count();
        assert_eq!(declared, expected.len());
        let compact: String = wgsl.chars().filter(|c| !c.is_whitespace()).collect();
        assert!(compact
            .contains("fnperiod_has(bit:u32)->bool{return(u32(g.canopy_origin.w)&bit)!=0u;}"));
        assert!(compact.contains("fnsunset()->bool{returnperiod_has(PERIOD_PURPLE_SKY);}"));
        // Every table entry fits exactly in the f32 the uniform carries.
        for t in ALL {
            assert_eq!(look(t).bits() as f32 as u32, look(t).bits());
        }
    }

    #[test]
    fn non_finite_and_degenerate_inputs_are_contained() {
        for h in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
            assert_eq!(MIRROR_WITH_RAYS.weight(h), 0.);
        }
        for fade in [
            Fade {
                start: 1050.,
                end: 540.,
            },
            Fade {
                start: 540.,
                end: 540.,
            },
            Fade {
                start: f32::NAN,
                end: 1050.,
            },
            Fade {
                start: 540.,
                end: f32::INFINITY,
            },
        ] {
            assert!(!fade.is_valid());
            for h in [0., 540., 800., 2000.] {
                assert_eq!(fade.weight(h), 0., "{fade:?} at {h}");
            }
        }
        for h in [-1e30, -1., 0., 539.9, 777.7, 1049.9, 1e30, f32::MAX] {
            let w = MIRROR_WITH_RAYS.weight(h);
            assert!(w.is_finite() && (0.0..=1.).contains(&w), "{h}: {w}");
        }
        let mut bad = look(TimeOfDay::Day);
        bad.sun = [0.; 3];
        assert!(sun_unit(&bad).is_none() && !valid(&bad));
        bad.sun = [f32::NAN, 1., 0.];
        assert!(sun_unit(&bad).is_none());
        let mut bad = look(TimeOfDay::Dusk);
        bad.intensity = f32::NAN;
        assert!(!valid(&bad));
        for t in ALL {
            let [x, y, z] = sun_unit(&look(t)).unwrap();
            assert!(((x * x + y * y + z * z) - 1.).abs() < 1e-6);
        }
    }

    /// Machine-readable export of the live table. Run on demand:
    /// `SKYARC_LOOK_CSV=out.csv cargo test -p sky-arc --lib export_looks -- --ignored`
    /// sun_x/y/z are the unit vector uploaded to `g.sun.xyz`. Elevation is
    /// asin(sun_y); azimuth is atan2(sun_x, -sun_z) in [0, 360), measured
    /// from -Z toward +X. Both stay empty at night, where intensity is 0.
    #[test]
    #[ignore]
    fn export_looks() {
        let path =
            std::env::var_os("SKYARC_LOOK_CSV").expect("set SKYARC_LOOK_CSV to the output file");
        let mut csv = String::from(
            "time,sun_x,sun_y,sun_z,intensity,elevation_deg,azimuth_deg,ridges,purple_sky,\
             lit_water,strong_waves,coast_spray,sunset_ridges,bits,\
             mirror_rays_start_m,mirror_rays_end_m,mirror_fallback_start_m,mirror_fallback_end_m\n",
        );
        for t in ALL {
            let l = look(t);
            assert!(valid(&l), "{t:?}");
            let [x, y, z] = sun_unit(&l).unwrap();
            let (elevation, azimuth) = if t == TimeOfDay::Night {
                (String::new(), String::new())
            } else {
                let az = x.atan2(-z).to_degrees().rem_euclid(360.);
                (format!("{:.4}", y.asin().to_degrees()), format!("{az:.4}"))
            };
            let flag = |b: bool| u8::from(b);
            let b = l.bits();
            csv += &format!(
                "{},{x},{y},{z},{},{elevation},{azimuth},{},{},{},{},{},{},{b},{},{},{},{}\n",
                name(t),
                l.intensity,
                ridge_name(l.ridges),
                l.purple_sky,
                flag(l.lit_water),
                flag(l.strong_waves),
                flag(l.coast_spray),
                flag(b & bits::SUNSET_RIDGES != 0),
                l.mirror_with_rays.start,
                l.mirror_with_rays.end,
                l.mirror_fallback.start,
                l.mirror_fallback.end,
            );
        }
        std::fs::write(&path, csv).expect("write SKYARC_LOOK_CSV");
    }
}
