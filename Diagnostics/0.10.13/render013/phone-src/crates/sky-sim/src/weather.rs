//! Local, deterministic coastal weather. World axes are east/up/south.
//! No wall clock, per-frame RNG, or direct writes to position or attitude.
use crate::assist::smooth;
use sky_aero::DT;

#[derive(Default)]
pub(crate) struct Weather {
    pub level: u8,
    pub wind: [f32; 3],
    intensity: f64,
}

fn gust(t: f64, span: f64) -> f64 {
    if !(0.0..span).contains(&t) {
        return 0.;
    }
    0.5 - 0.5 * (std::f64::consts::TAU * t / span).cos()
}

impl Weather {
    pub fn advance(&mut self, tick: u32, position: &[f32], agl: f64) -> f32 {
        let t = tick as f64 * DT;
        let x = f64::from(position[0]);
        let y = f64::from(position[1]);
        let z = f64::from(position[2]);
        let target = self.level as f64;
        // 1.5 s per step. Slow transitions avoid an instantaneous jump in TAS.
        self.intensity += (target - self.intensity).clamp(-DT / 1.5, DT / 1.5);
        if self.intensity == 0. {
            self.wind = [0.; 3];
            return 0.;
        }
        let h = agl.max(0.);
        let breeze = self.intensity.min(1.);
        let storm = (self.intensity - 1.).max(0.);
        let softness = smooth(0., 14., h);
        let strength = (h.min(220.) / 10.).powf(0.14);
        // Airflow strengthens above surface obstacles, gusts fade aloft.
        let shear = strength * (1. - 0.26 * smooth(2400., 8500., y));
        let layer = 1. - smooth(1000., 5500., h);
        let pulse = gust((t + x * 0.0009).rem_euclid(21.), 6.5)
            - 0.55 * gust((t + 9. + z * 0.0002).rem_euclid(21.), 5.);
        let gust_scale = layer * (0.35 * breeze + 1.35 * storm);
        let eddies = 0.48 * (0.63 * t + 0.0061 * z).sin()
            + 0.29 * (0.009 * x - 0.012 * z + 1.09 * t).sin()
            + 0.23 * (1.84 * t - 0.023 * x + 0.021 * z).sin();
        self.wind = [
            (shear * (1.1 * breeze + 1.28 * storm + gust_scale * (pulse + eddies * 0.72))) as f32,
            (softness * gust_scale * (eddies + 0.3 * pulse)) as f32,
            (shear * (3.85 * breeze + 3.6 * storm + gust_scale * (1.35 * pulse - eddies))) as f32,
        ];
        // The coastal moisture layer is defined by the weather state.
        ((0.78 * breeze + 0.19 * storm) * (1. - smooth(350., 4300., y))) as f32
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn gust_rises_and_returns_and_respects_the_surface() {
        assert_eq!(gust(0., 6.), 0.);
        assert_eq!(gust(3., 6.), 1.);
        assert_eq!(gust(6., 6.), 0.);
        let mut w = Weather {
            level: 2,
            ..Default::default()
        };
        for tick in 0..390 {
            w.advance(tick, &[0., 0., 0.], 0.);
            assert_eq!(w.wind, [0.; 3]);
        }
        let wet = w.advance(390, &[0., 10., 0.], 10.);
        let surface = w.wind;
        assert!((wet - 0.97).abs() < 1e-5);
        w.advance(390, &[0., 220., 0.], 220.);
        assert!(w.wind[2] > surface[2]);
        assert_eq!(w.advance(390, &[0., 6000., 0.], 6000.), 0.);
        assert!(w.wind[1] == 0.);
        w.level = 0;
        for tick in 391..780 {
            w.advance(tick, &[0., 10., 0.], 10.);
        }
        assert_eq!(w.wind, [0.; 3]);
    }
}
