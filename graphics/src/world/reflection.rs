//! The same transforms that place the city supply oriented building proxies
//! for view-dependent glass rays. One 64 m cell header per map square.
//! A building spanning several cells is indexed in all of them.
use glam::{Vec2, Vec3};

const STEP: f32 = 64.;
const SIDE: usize = 768;
const CELLS: usize = SIDE * SIDE;

#[derive(Clone, Copy)]
pub(super) struct Shell {
    pub(super) center: Vec3,
    pub(super) extent: Vec3,
    pub(super) axis: Vec2,
    tint: [f32; 4],
}

#[cfg(all(test, feature = "survey143"))]
impl Shell {
    pub(super) fn is_market_counter(&self) -> bool {
        self.tint[3] == -14.
    }
}

impl super::Mesh {
    pub(super) fn reflector(&mut self, center: Vec3, size: Vec3, axis: Vec3, tint: [f32; 4]) {
        let Some(axis) = Vec2::new(axis.x, axis.z).try_normalize() else {
            return;
        };
        if size.y < 3. || size.x.min(size.z) < 3. || size.max_element() > 600. {
            return;
        }
        self.shells.push(Shell {
            center,
            extent: size * 0.5,
            axis,
            tint,
        });
    }
    // Awning panels and market counters cast shadows but must not turn
    // into building lots, window grids or obstacles for the planner.
    #[cfg_attr(not(feature = "survey143"), allow(dead_code))]
    pub(super) fn market_screen(
        &mut self,
        center: Vec3,
        size: Vec3,
        axis: Vec3,
        mut tint: [f32; 4],
    ) {
        let Some(axis) = Vec2::new(axis.x, axis.z).try_normalize() else {
            return;
        };
        if size.x.min(size.z) < 2.5 || size.max_element() > 20. {
            return;
        }
        tint[3] = -tint[3];
        self.screens.push(Shell {
            center,
            extent: size.max(Vec3::Y * 0.09) * 0.5,
            axis,
            tint,
        });
    }
    pub(crate) fn isolation_boxes(
        &self,
    ) -> impl Iterator<Item = (Vec3, Vec3, Vec2, [f32; 4])> + '_ {
        self.shells
            .iter()
            .chain(&self.screens)
            .map(|s| (s.center, s.extent, s.axis, s.tint))
    }
    pub fn reflection_grid(&self) -> Vec<[f32; 4]> {
        assert_eq!(super::SPAN * 2., STEP * SIDE as f32);
        let mut data = vec![[0f32; 4]; CELLS];
        let bin = |v: f32| (((v + super::SPAN) / STEP).floor() as usize).min(SIDE - 1);
        let visit = |f: &mut dyn FnMut(usize, Shell)| {
            for &shell in self.shells.iter().chain(&self.screens) {
                let a = shell.axis.abs();
                // Include the contact falloff strip in adjacent cells. The ray
                // traversal still intersects the original, unexpanded box.
                let e = a * shell.extent.x + Vec2::new(a.y, a.x) * shell.extent.z + Vec2::splat(7.);
                let p = shell.center;
                for z in bin(p.z - e.y)..=bin(p.z + e.y) {
                    for x in bin(p.x - e.x)..=bin(p.x + e.x) {
                        f(z * SIDE + x, shell);
                    }
                }
            }
        };
        visit(&mut |i, b| {
            data[i][1] += 1.;
            data[i][2] = data[i][2].max(b.center.y + b.extent.y);
        });
        // Store local light positions immediately after the oriented boxes.
        // The fraction of header.y is count / 256, leaving floor(y) as
        // the original box count. No additional bindings or full-map grid.
        let mut lamps = std::collections::BTreeMap::<usize, Vec<glam::Vec4>>::new();
        for &light in &self.lamps {
            for z in bin(light.z - 35.)..=bin(light.z + 35.) {
                for x in bin(light.x - 35.)..=bin(light.x + 35.) {
                    lamps.entry(z * SIDE + x).or_default().push(light);
                }
            }
        }
        for (&i, lights) in &lamps {
            assert!(lights.len() < 256);
            data[i][1] += lights.len() as f32 / 256.;
        }
        let mut end = CELLS;
        for h in &mut data {
            h[0] = end as f32;
            end += 3 * h[1] as usize + (h[1].fract() * 256.) as usize;
        }
        assert!(end < 1 << 24);
        data.resize(end, [0.; 4]);
        visit(&mut |i, b| {
            let at = (data[i][0] + 3. * data[i][3]) as usize;
            data[i][3] += 1.;
            data[at] = b.center.extend(b.axis.x).to_array();
            data[at + 1] = b.extent.extend(b.axis.y).to_array();
            data[at + 2] = b.tint;
        });
        for (i, lights) in lamps {
            let h = data[i];
            let first = h[0] as usize + 3 * h[1] as usize;
            for (j, p) in lights.into_iter().enumerate() {
                data[first + j] = p.to_array();
            }
        }
        // The fourth header word is scratch while filling, then bounds
        // solar rays. Overscan one cell on each axis for arbitrary origins.
        for h in &mut data[..CELLS] {
            h[3] = 0.;
        }
        // Conservative height bounds for real-time ray queries. The survey
        // shares a grid across both sun directions, flights only need one.
        for day in [true, false] {
            if !self.bake.needs(day) {
                continue;
            }
            let sun = self.bake.direction(day);
            for i in 0..CELLS {
                let top = data[i][2];
                if top <= 0. {
                    continue;
                }
                let x = (i % SIDE) as i32;
                let z = (i / SIDE) as i32;
                for n in 0..=18 {
                    let offset = sun * (n as f32);
                    let ceiling = top - offset.y * STEP + 1.;
                    if ceiling < -2. {
                        break;
                    }
                    let u = x - offset.x.round() as i32;
                    let v = z - offset.z.round() as i32;
                    for row in (v - 1).max(0)..=(v + 1).min(SIDE as i32 - 1) {
                        for col in (u - 1).max(0)..=(u + 1).min(SIDE as i32 - 1) {
                            let cell = &mut data[row as usize * SIDE + col as usize];
                            cell[3] = cell[3].max((ceiling + 8.).ceil().min(4095.));
                        }
                    }
                }
            }
        }
        let grid_start = data.len();
        // Append two conservative receiver ceilings per downtown cell.
        // Shell indices and light offsets in the variable-length prefix stay intact.
        data.extend((0..128 * 128).map(|i| {
            let p = Vec3::new(
                (i % 128) as f32 * STEP - 2048.,
                0.,
                (i / 128) as f32 * STEP - 7168.,
            );
            let limit = |day| {
                if self.bake.needs(day) {
                    ridge_limit(p, self.bake.direction(day))
                } else {
                    0.
                }
            };
            [limit(true), limit(false), 0., 0.]
        }));
        // Two 18-bit integer masks in unused channels of the downtown grid.
        #[cfg(not(feature = "survey143"))]
        if self.atlas.is_none() {
            super::kovik::paving(&mut data[grid_start..]);
        }
        if cfg!(feature = "survey143") || self.atlas.is_some() {
            for &(i, lo, hi) in super::district::studio06::PAVING {
                data[grid_start + i][2] = lo as f32;
                data[grid_start + i][3] = hi as f32;
            }
        }
        #[cfg(not(feature = "survey143"))]
        if let Some(mask) = self.atlas {
            super::kovik::replace_paving(&mut data[grid_start..], mask);
        }
        data
    }
}

// Each translated 64 m cell spans four survey intervals. Include both
// interpolation endpoints and a guard texel at either end for GPU rounding.
// The max bounds every triangular sample, including the soft shadow fringe.
fn ridge_limit(p: Vec3, sun: Vec3) -> f32 {
    use super::{lighting, NODES};
    let heights = lighting::heights();
    let mut ceiling = f32::NEG_INFINITY;
    let mut t = 16.;
    for _ in 0..20 {
        let q = p + sun * t;
        let index = |v: f32| {
            ((v / 16. + (NODES / 2) as f32).floor() as usize)
                .saturating_sub(1)
                .min(NODES - 8)
        };
        let x = index(q.x);
        let z = index(q.z);
        let mut hi = f32::NEG_INFINITY;
        for j in z..z + 8 {
            for &a in &heights[j * NODES + x..j * NODES + x + 8] {
                hi = hi.max(a);
            }
        }
        ceiling = ceiling.max(hi - q.y + 1.6 + 0.013 * t);
        t = t * 1.37 + 6.;
    }
    ceiling
}

#[test]
fn downtown_ridge_bound_preserves_sunlight() {
    use super::lighting::{light, Bake};
    for sun in [light(true), light(false), Bake::Sunset.direction(false)] {
        for i in 0..2048 {
            let p = Vec3::new(
                ((i * 47) % 128) as f32 * STEP - 2048.,
                0.,
                ((i * 71 + i / 128) % 128) as f32 * STEP - 7168.,
            );
            let y = ridge_limit(p, sun);
            for x in [0., 27.9, 63.999] {
                for z in [0., 41.7, 63.999] {
                    assert_eq!(super::lighting::eclipse(p + Vec3::new(x, y, z), sun), 0.);
                }
            }
        }
    }
}

#[test]
fn sun_corridors_cover_receivers_in_empty_cells() {
    let mut m = super::Mesh::default();
    let center = Vec3::new(20., 95., 29.);
    m.reflector(center, Vec3::new(12., 190., 16.), Vec3::X, [1.; 4]);
    m.lamps.push(glam::Vec4::new(63., 28., 63., 22.));
    let grid = m.reflection_grid();
    for x in [384, 385] {
        let header = grid[384 * SIDE + x];
        assert_eq!(header[1].fract() * 256., 1.);
        assert_eq!(
            grid[header[0] as usize + 3 * header[1] as usize],
            [63., 28., 63., 22.]
        );
    }
    use super::lighting::Bake;
    for bake in [Bake::Sun(true), Bake::Sun(false), Bake::Sunset] {
        m.bake = bake;
        let period = m.reflection_grid();
        let dir = bake.direction(bake.needs(true));
        for i in 0..100 {
            let p = center + Vec3::Y * 90. - dir * i as f32 * 1.8 / dir.y;
            if (p - center).length() > 1100. {
                continue;
            }
            let cell = |v: f32| ((v + super::SPAN) / STEP) as usize;
            let index = cell(p.z) * SIDE + cell(p.x);
            assert!(period[index][3] - 8. > p.y);
            // The two-channel survey stores day and dusk only.
            if bake != Bake::Sunset {
                assert!(grid[index][3] >= period[index][3]);
            }
        }
    }
    m.bake = super::lighting::Bake::Night;
    assert!(m.reflection_grid()[..CELLS].iter().all(|h| h[3] == 0.));
}

#[cfg(all(test, feature = "survey143"))]
impl Shell {
    pub(super) fn export(self) -> [f32; 12] {
        let [a, b, c, d] = self.tint;
        [
            self.center.x,
            self.center.y,
            self.center.z,
            self.extent.x,
            self.extent.y,
            self.extent.z,
            self.axis.x,
            self.axis.y,
            a,
            b,
            c,
            d,
        ]
    }
}
#[cfg(not(feature = "survey143"))]
pub(super) fn import([x, y, z, w, h, d, a, b, r, g, blue, k]: [f32; 12]) -> Shell {
    Shell {
        center: Vec3::new(x, y, z),
        extent: Vec3::new(w, h, d),
        axis: Vec2::new(a, b),
        tint: [r, g, blue, k],
    }
}
