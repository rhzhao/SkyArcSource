//! Short stretches of coastline for the existing depth-tested spray draw.
//! Sample fixed world grid edges, never the camera-relative ocean tessellation.
use glam::{Vec2, Vec3};
use sky_world::{relief, water};

pub(super) const LIMIT: usize = 128;
const REACH: f32 = 128.;
type Anchor = [f32; 12];

// Fixed shoreline and sun. Rebuild only on a grid crossing, rebase each
// frame for the moving origin. The half-diagonal covers all eyes in a cell.
#[derive(Default)]
pub(super) struct Coast {
    cell: Option<(Vec3, Vec3)>,
    anchors: Vec<Anchor>,
}
impl Coast {
    pub(super) fn gather(
        &mut self,
        eye: Vec3,
        origin: Vec3,
        sun: Vec3,
        out: &mut [Anchor],
    ) -> usize {
        let cell = (eye / 16.).floor();
        if self.cell != Some((cell, sun)) {
            self.cell = Some((cell, sun));
            self.anchors.clear();
            locate(cell * 16. + Vec3::splat(8.), sun, &mut self.anchors);
        }
        let mut count = 0;
        for anchor in &self.anchors {
            if count == out.len() {
                break;
            }
            let p = Vec3::from_slice(anchor);
            if p.distance_squared(eye) < REACH * REACH {
                out[count] = *anchor;
                out[count][..3].copy_from_slice(&(p - origin).to_array());
                count += 1;
            }
        }
        count
    }
}

fn locate(eye: Vec3, sun: Vec3, anchors: &mut Vec<Anchor>) {
    let radius = REACH + 14.;
    // Include elevated banks even when the eye is just outside a lake.
    let level = water(eye.x.into(), eye.z.into()) as f32;
    if (eye.y - level).abs() >= radius
        && [Vec2::X, Vec2::Y, Vec2::NEG_X, Vec2::NEG_Y]
            .iter()
            .all(|v| {
                let p = Vec2::new(eye.x, eye.z) + *v * radius;
                (eye.y - water(p.x.into(), p.y.into()) as f32).abs() >= radius
            })
    {
        return;
    }
    let tile = (Vec2::new(eye.x, eye.z) / 16.).floor();
    for j in -9..=9 {
        for i in -9..=9 {
            let a = (tile + Vec2::new(i as f32, j as f32)) * 16.;
            if a.abs().max_element() >= 24576. {
                continue;
            }
            let h = water(a.x.into(), a.y.into()) as f32;
            if (eye.y - h).abs() >= radius {
                continue;
            }
            let da = relief::post(a.x, a.y) - h;
            for axis in [Vec2::X, Vec2::Y] {
                let b = a + 16. * axis;
                let db = relief::post(b.x, b.y) - h;
                if (da > 0.) == (db > 0.) || (water(b.x.into(), b.y.into()) as f32 - h).abs() > 0.05
                {
                    continue;
                }
                let mut edge = a.lerp(b, da / (da - db));
                let toward = axis * (db - da).signum();
                // Refine only at wet/dry boundaries against the 2 m shore.
                let mut wet = if da > 0. { b } else { a };
                let mut dry = if da > 0. { a } else { b };
                for _ in 0..5 {
                    if relief::surface(edge.x.into(), edge.y.into()) > h as f64 {
                        dry = edge;
                    } else {
                        wet = edge;
                    }
                    edge = (wet + dry) * 0.5;
                }
                let center = Vec3::new(edge.x, h, edge.y);
                if center.distance_squared(eye) >= radius * radius {
                    continue;
                }

                // A negative tick distinguishes these instances from aircraft wakes.
                anchors.push([
                    center.x,
                    center.y,
                    center.z,
                    -1.,
                    toward.x,
                    toward.y,
                    edge.x,
                    edge.y,
                    (h > 0.) as u8 as f32,
                    ((db - da).abs() / 10.).clamp(0.3, 1.),
                    1. - crate::world::lighting::eclipse(center, sun),
                    0.,
                ]);
            }
        }
    }
}

#[test]
fn coast_lake_and_high_altitude() {
    let mut coast = Coast::default();
    let sun = super::TimeOfDay::Sunset.sun();
    let mut points = [[0.; 12]; LIMIT];
    for (p, lake) in [
        (Vec3::new(-1210., 10., 1810.), 0.),
        (Vec3::new(-6820., 748., 3294.), 1.),
    ] {
        let n = coast.gather(p, p, sun, &mut points);
        assert!(n > 0 && n < LIMIT);
        assert!(points[..n]
            .iter()
            .all(|v| v[8] == lake && v[3] < 0. && v[1] == -10.));
        let first = Vec3::from_slice(&points[0]);
        assert_eq!(coast.gather(p, p + Vec3::X, sun, &mut points), n);
        assert_eq!(Vec3::from_slice(&points[0]), first - Vec3::X);
        assert_eq!(coast.gather(p + Vec3::Y * 200., p, sun, &mut points), 0);
    }
}
