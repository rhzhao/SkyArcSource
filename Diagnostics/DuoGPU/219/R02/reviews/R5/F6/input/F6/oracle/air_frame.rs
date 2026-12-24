//! Isolated CPU model of the air_fs / skin_fs visibility decisions in 218.
//! No shader binding or hardware equivalence claim. The owner supplies immutable
//! revisions, the complete post-articulation receiver hull and its error bound.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Model {
    Arc07,
    Arc49,
    Q4,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    Off,
    Split,
    On,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Period {
    Hardware,
    Daylight,
    ClearDusk,
    Nocturnal,
}
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Stamp {
    pub frame: u64,
    pub scene: u64,
    pub published: u64,
    pub model: Model,
    pub mesh_lod: u64,
    pub pose: u64,
    pub view: u64,
    pub mirror: bool,
    pub blocks: u64,
    pub seed: u64,
    pub lighting: u64,
    pub atmosphere: u64,
    pub period: Period,
    pub sun: [f32; 4],
    pub clock: f32,
    pub marine: [f32; 2],
    pub climate: f32,
}
pub struct Inputs<'a> {
    pub stamp: Stamp,
    // Corresponding to s.p + g.origin.xyz. All receivers, including helper
    // lanes and motion uncertainty, must be contained after expansion.
    pub world: &'a [[f32; 3]],
    pub margin: Option<[f32; 3]>,
    pub blocks: &'a [[f32; 4]],
    pub seed: &'a [u8],
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Cloud {
    Dynamic,
    NoDirect,
    Clear,
    Saturated,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Answer {
    pub town_clear: bool,
    pub cloud: Cloud,
}
const DYNAMIC: Answer = Answer {
    town_clear: false,
    cloud: Cloud::Dynamic,
};
pub struct Proof {
    stamp: Stamp,
    result: Answer,
}
#[derive(Debug)]
pub struct HoldPrevious;

impl Stamp {
    fn validate(self) -> Result<(), HoldPrevious> {
        let valid = self
            .sun
            .into_iter()
            .chain(self.marine)
            .chain([self.clock, self.climate])
            .all(f32::is_finite);
        let period = match self.period {
            Period::Hardware => true,
            Period::Daylight => self.sun[3] > 0.,
            Period::ClearDusk => self.sun[3] == 0.24 && self.climate == 0.,
            Period::Nocturnal => self.sun[3] <= 0.,
        };
        if valid && period {
            Ok(())
        } else {
            Err(HoldPrevious)
        }
    }
}

// Outward-rounded binary32 bounds. Reject overflow instead of clamping
// coordinates or propagating a bad endpoint into a table address.
#[derive(Clone, Copy, Debug)]
struct I(f32, f32);
fn point(x: f32) -> I {
    I(x, x)
}
impl I {
    fn widen(lo: f32, hi: f32) -> Option<Self> {
        let (a, b) = (lo.next_down(), hi.next_up());
        (a.is_finite() && b.is_finite() && a <= b).then_some(I(a, b))
    }
    fn add(self, r: I) -> Option<Self> {
        Self::widen(self.0 + r.0, self.1 + r.1)
    }
    fn mul(self, r: f32) -> Option<Self> {
        let a = self.0 * r;
        let b = self.1 * r;
        Self::widen(a.min(b), a.max(b))
    }
}
fn envelope(world: &[[f32; 3]], margin: [f32; 3]) -> Option<[I; 3]> {
    let mut p = [I(f32::INFINITY, f32::NEG_INFINITY); 3];
    if world.is_empty() {
        return None;
    }
    for v in world {
        for i in 0..3 {
            if !v[i].is_finite() {
                return None;
            }
            p[i].0 = p[i].0.min(v[i]);
            p[i].1 = p[i].1.max(v[i]);
        }
    }
    for i in 0..3 {
        let m = margin[i];
        if !m.is_finite() || m < 0. {
            return None;
        }
        p[i] = p[i].add(I(-m, m))?;
    }
    Some(p)
}

fn town(p: [I; 3], w: f32, blocks: &[[f32; 4]]) -> Option<bool> {
    let axes = [p[0], p[2]];
    if axes.iter().any(|a| a.1 <= -24576. || a.0 >= 24576.) {
        return Some(true);
    }
    if blocks.len() != 768 * 768 {
        return None;
    }
    let cells = |a: I| {
        let r = a.add(point(24576.))?.mul(1. / 64.)?;
        if r.0 < 0. || r.1 >= 768. {
            return None;
        }
        Some(r.0 as usize..=r.1 as usize)
    };
    let xs = cells(axes[0])?;
    let zs = cells(axes[1])?;
    // Bound diagnostic work. Never truncate a footprint.
    if xs.clone().count() * zs.clone().count() > 4096 {
        return None;
    }
    for z in zs {
        for x in xs.clone() {
            let v = blocks[x + 768 * z][2];
            if !(0.0..=16777215.).contains(&v) || v.fract() != 0. {
                return None;
            }
            let packed = if w > 0.5 {
                (v as u32) & 4095
            } else {
                (v as u32) >> 12
            };
            if p[1].0 < packed as f32 - 8. {
                return Some(false);
            }
        }
    }
    Some(true)
}

fn wind(p: [I; 3], s: Stamp) -> Option<[I; 3]> {
    let sy = s.sun[1];
    if sy <= 0. {
        return None;
    }
    let dy = I::widen(2600. - p[1].1, 2600. - p[1].0)?;
    let t = I::widen(dy.0 / sy, dy.1 / sy)?;
    let t = I(t.0.max(0.), t.1.max(0.));
    let mut q = p;
    for i in 0..3 {
        q[i] = p[i].add(t.mul(s.sun[i])?)?;
    }
    let shear = q[1].add(point(-2560.))?.mul(0.00034)?;
    let rates = [point(9.6).add(shear.mul(5.)?)?, point(0.25), point(-3.2)];
    for i in 0..3 {
        let marine = [s.marine[0], 0., s.marine[1]][i];
        let drift = rates[i].mul(s.clock)?.add(point(marine).mul(-1.54)?)?;
        q[i] = q[i]
            .add(drift)?
            .mul([0.00037, 0.00064, 0.00037][i])?
            .add(point([0., 42., 3.81][i]))?;
    }
    Some(q)
}

// CPU reference sampler: repeat, level 0 RG8, convex filtering. Include the
// full cell, both z channels and an extra XY texel on either side. This models
// bounded address uncertainty; it is not a bound on a specific GPU sampler.
fn noise(q: [I; 3], freq: f32, seed: &[u8]) -> Option<I> {
    if seed.len() != 65536 {
        return None;
    }
    let mut ranges = [(0, 0); 3];
    let mut count = 1;
    for i in 0..3 {
        let a = q[i].mul(freq)?;
        if a.0 < -4096. || a.1 > 4096. {
            return None;
        }
        let halo = i32::from(i != 2);
        let r = (a.0.floor() as i32 - halo, a.1.floor() as i32 + 1 + halo);
        count *= r.1 - r.0 + 1;
        if count > 4096 {
            return None;
        }
        ranges[i] = r;
    }
    let [x, y, z] = ranges;
    let (mut lo, mut hi) = (255u8, 0u8);
    for k in z.0..=z.1 {
        for j in y.0..=y.1 {
            for i in x.0..=x.1 {
                let n = seed[((i + 37 * k) & 255) as usize + 256 * ((j + 17 * k) & 255) as usize];
                lo = lo.min(n);
                hi = hi.max(n);
            }
        }
    }
    I::widen(lo as f32 / 255., hi as f32 / 255.)
}
fn cloud(p: [I; 3], s: Stamp, seed: &[u8]) -> Option<Cloud> {
    if p[1].0 >= 3760. {
        return Some(Cloud::Clear);
    }
    if p[1].1 >= 3760. {
        return None;
    }
    let q = wind(p, s)?;
    let m = noise(q, 1., seed)?
        .mul(0.59)?
        .add(noise(q, 2.16, seed)?.mul(0.26)?)?
        .add(noise(q, 4.48, seed)?.mul(0.125)?)?
        .add(point(s.climate).mul(0.052)?)?;
    // Strictly separated from the endpoints. Keep saturation symbolic:
    // the original expression 1 - (0.43 + 0.058 * climate) still applies.
    if m.1 < 0.463 {
        Some(Cloud::Clear)
    } else if m.0 > 0.695 {
        Some(Cloud::Saturated)
    } else {
        None
    }
}

pub fn prepare(
    mode: Mode,
    current: Stamp,
    input: &Inputs<'_>,
) -> Result<Option<Proof>, HoldPrevious> {
    current.validate()?;
    if mode == Mode::Off || input.stamp != current {
        return Ok(None);
    }
    let Some(p) = input.margin.and_then(|m| envelope(input.world, m)) else {
        return Ok(None);
    };
    let result = if current.sun[3] <= 0. {
        Answer {
            town_clear: true,
            cloud: Cloud::NoDirect,
        }
    } else {
        Answer {
            town_clear: town(p, current.sun[3], input.blocks).unwrap_or(false),
            cloud: cloud(p, current, input.seed).unwrap_or(Cloud::Dynamic),
        }
    };
    Ok(Some(Proof {
        stamp: current,
        result: if mode == Mode::On { result } else { DYNAMIC },
    }))
}
pub fn resolve(mode: Mode, current: Stamp, proof: Option<&Proof>) -> Result<Answer, HoldPrevious> {
    current.validate()?;
    Ok(match proof {
        Some(p) if mode == Mode::On && p.stamp == current => p.result,
        _ => DYNAMIC,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn stamp() -> Stamp {
        Stamp {
            frame: 12,
            scene: 1,
            published: 6,
            model: Model::Arc07,
            mesh_lod: 1,
            pose: 3,
            view: 1,
            mirror: false,
            blocks: 12,
            seed: 1,
            lighting: 2,
            atmosphere: 5,
            period: Period::Hardware,
            sun: [0.36, 0.48, 0.8, 1.],
            clock: 4.,
            marine: [0.28, -0.44],
            climate: 0.,
        }
    }
    fn seed() -> Vec<u8> {
        let mut rng = 723899_u32;
        (0..65536)
            .map(|_| {
                rng = rng.wrapping_mul(1664525).wrapping_add(1013904223);
                (rng >> 24) as u8
            })
            .collect()
    }
    #[test]
    fn table_extents_day_dusk_and_invalid_packing() {
        let mut b = vec![[0.; 4]; 768 * 768];
        let p = envelope(&[[-80., 300., -80.], [80., 320., 80.]], [0.; 3]).unwrap();
        let at = |x, z| x + z * 768usize;
        // 4 x 4: each cell alone must be able to prevent a shortcut.
        for z in 382..=385 {
            for x in 382..=385 {
                b[at(x, z)][2] = 309.;
                assert_eq!(town(p, 1., &b), Some(false));
                assert_eq!(town(p, 0.5, &b), Some(true));
                b[at(x, z)][2] = (309 << 12) as f32;
                assert_eq!(town(p, 0.24, &b), Some(false));
                assert_eq!(town(p, 0.5_f32.next_up(), &b), Some(true));
                b[at(x, z)][2] = 0.;
            }
        }
        for bad in [1.5, -1., f32::NAN, 16777216.] {
            b[at(384, 384)][2] = bad;
            assert_eq!(town(p, 1., &b), None);
        }
        b[at(384, 384)][2] = 308.;
        assert_eq!(town(p, 1., &b), Some(false)); // widened at equality
        let same = [point(0.), point(300.), point(0.)];
        assert_eq!(town(same, 1., &b), Some(true));
        assert_eq!(town(same, 1., &b[1..]), None);
        let outside = [point(-24576.), point(10.), point(0.)];
        assert_eq!(town(outside, 1., &[]), Some(true));
        for edge in [
            I(-24577., -24575.),
            point(24576_f32.next_down()),
            I(-24575., 24575.),
        ] {
            assert_eq!(town([edge, point(350.), edge], 1., &b), None);
        }
    }
    #[test]
    fn no_sun_first_high_cloud_and_sampling_edges() {
        let mut s = stamp();
        let mut t = vec![0; 65536];
        let mut p = [point(0.), point(2600.), point(-120.)];
        assert_eq!(cloud(p, s, &[]), None);
        assert_eq!(cloud(p, s, &t), Some(Cloud::Clear));
        t.fill(255);
        assert_eq!(cloud(p, s, &t), Some(Cloud::Saturated));
        t.fill(150);
        assert_eq!(cloud(p, s, &t), None);
        t.fill(0);
        p[1] = I(3759., 3760.);
        assert_eq!(cloud(p, s, &t), None);
        p[1] = point(3760.);
        assert_eq!(cloud(p, s, &[]), Some(Cloud::Clear));
        s.sun[3] = 0.;
        s.period = Period::Nocturnal;
        let input = Inputs {
            stamp: s,
            world: &[[0., 4000., 0.]],
            margin: Some([0.; 3]),
            blocks: &[],
            seed: &[],
        };
        let result = prepare(Mode::On, s, &input).unwrap().unwrap();
        assert_eq!(
            result.result,
            Answer {
                town_clear: true,
                cloud: Cloud::NoDirect
            }
        );
        assert_eq!(
            wind(
                p,
                Stamp {
                    sun: [1., 0., 0., 1.],
                    ..s
                }
            )
            .is_none(),
            true
        );
        assert!(noise([I(-50., 50.); 3], 1., &t).is_none());
        assert!(noise([point(4096.); 3], 4.48, &t).is_none());
        let q = [point(-0.5); 3];
        t[0] = 255; // green channel corner at integer z=0
        let bounds = noise(q, 1., &t).unwrap();
        assert!(bounds.0 <= 0. && bounds.1 >= 1.);
        t[0] = 0;
        t[(256 - 37) + 256 * (256 - 17)] = 255;
        assert!(noise(q, 1., &t).unwrap().1 >= 1.);
    }
    #[test]
    fn sampled_reference_inside_bounds() {
        let seed = seed();
        let mut s = stamp();
        for sy in [0.012, 0.48, 0.95] {
            s.sun[1] = sy;
            for y in [0., 2599., 2600., 2601., 3750.] {
                let p = envelope(&[[-12., y - 2., -9.], [10., y + 3., 9.]], [0.1; 3]).unwrap();
                let w = wind(p, s).unwrap();
                for a in 0..=8 {
                    let t = a as f32 / 8.;
                    let v = [-12. + 22. * t, y - 2. + 5. * t, 9. - 18. * t];
                    let l = ((2600. - v[1]) / sy).max(0.);
                    let q: [f32; 3] = std::array::from_fn(|i| v[i] + s.sun[i] * l);
                    let rates = [9.6 + ((q[1] - 2560.) * 0.00034) * 5., 0.25, -3.2];
                    let coord: [f32; 3] = std::array::from_fn(|i| {
                        let d = rates[i] * s.clock - [s.marine[0], 0., s.marine[1]][i] * 1.54;
                        (q[i] + d) * [0.00037, 0.00064, 0.00037][i] + [0., 42., 3.81][i]
                    });
                    for i in 0..3 {
                        assert!(w[i].0 <= coord[i] && w[i].1 >= coord[i]);
                    }
                    for f in [1., 2.16, 4.48] {
                        let b = noise(w, f, &seed).unwrap();
                        let [x, y, z] = coord.map(|c| (c * f).floor() as i32);
                        // Check each actual octant separately, including RG offset and wrap.
                        for dz in 0..2 {
                            for dy in 0..2 {
                                for dx in 0..2 {
                                    let u = (x + dx + 37 * (z + dz)).rem_euclid(256);
                                    let v = (y + dy + 17 * (z + dz)).rem_euclid(256);
                                    let n = seed[(v * 256 + u) as usize] as f32 / 255.;
                                    assert!(b.0 <= n && b.1 >= n);
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    #[test]
    fn expire_each_dependency_and_never_publish_split() {
        let s = stamp();
        let input = Inputs {
            stamp: s,
            world: &[[25000., 3800., 100.]],
            margin: Some([1.; 3]),
            blocks: &[],
            seed: &[],
        };
        let proof = prepare(Mode::On, s, &input).unwrap();
        let on = resolve(Mode::On, s, proof.as_ref()).unwrap();
        assert_eq!(
            on,
            Answer {
                town_clear: true,
                cloud: Cloud::Clear
            }
        );
        for m in [Mode::Off, Mode::Split] {
            assert_eq!(resolve(m, s, proof.as_ref()).unwrap(), DYNAMIC);
            assert_eq!(
                resolve(Mode::On, s, prepare(m, s, &input).unwrap().as_ref()).unwrap(),
                DYNAMIC
            );
        }
        for other in [
            Stamp { frame: 13, ..s },
            Stamp { scene: 2, ..s },
            Stamp { published: 7, ..s },
            Stamp {
                model: Model::Arc49,
                ..s
            },
            Stamp {
                model: Model::Q4,
                ..s
            },
            Stamp { mesh_lod: 2, ..s },
            Stamp { pose: 4, ..s },
            Stamp { view: 3, ..s },
            Stamp { mirror: true, ..s },
            Stamp { blocks: 13, ..s },
            Stamp { seed: 2, ..s },
            Stamp { lighting: 3, ..s },
            Stamp { atmosphere: 6, ..s },
            Stamp {
                period: Period::Daylight,
                ..s
            },
            Stamp { clock: 7., ..s },
            Stamp {
                marine: [0.; 2],
                ..s
            },
            Stamp { climate: 1., ..s },
            Stamp {
                sun: [0.36, 0.48, 0.8, 0.24],
                ..s
            },
        ] {
            assert!(prepare(Mode::On, other, &input).unwrap().is_none());
            assert_eq!(resolve(Mode::On, other, proof.as_ref()).unwrap(), DYNAMIC);
        }
        for bad in [
            Stamp {
                clock: f32::NAN,
                ..s
            },
            Stamp {
                period: Period::ClearDusk,
                ..s
            },
            Stamp {
                period: Period::Nocturnal,
                ..s
            },
        ] {
            assert!(resolve(Mode::Off, bad, None).is_err());
            assert!(prepare(Mode::On, bad, &input).is_err());
        }
        for missing in [
            Inputs {
                margin: None,
                ..input
            },
            Inputs {
                margin: Some([-1.; 3]),
                ..input
            },
            Inputs {
                world: &[],
                ..input
            },
            Inputs {
                world: &[[f32::NAN; 3]],
                ..input
            },
            Inputs {
                world: &[[f32::MAX; 3]],
                ..input
            },
        ] {
            assert!(prepare(Mode::On, s, &missing).unwrap().is_none());
        }
    }
}
