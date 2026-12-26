//! The same transforms that place the city supply oriented building proxies
//! for view-dependent glass rays. One 64 m cell header per map square.
//! A building spanning several cells is indexed in all of them.
use glam::{Vec2, Vec3};
#[cfg(all(feature = "dev", target_os = "macos", not(any(feature = "apple-native", feature = "survey143"))))]
#[path = "e1_shell.rs"]
mod e1_shell;
#[cfg(all(feature = "dev", target_os = "macos", not(any(feature = "apple-native", feature = "survey143"))))]
#[path = "e1_sun.rs"]
mod e1_sun;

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
    // The city-ray early out relies on boxes overlapping the cells next
    // to their walls. Keep its validation in sync with the actual binning.
    pub(crate) const RAY_GRID_PADDING: f32 = 7.;

    pub fn reflection_grid(&self) -> Vec<[f32; 4]> {
        assert_eq!(super::SPAN * 2., STEP * SIDE as f32);
        let mut data = vec![[0f32; 4]; CELLS];
        let bin = |v: f32| (((v + super::SPAN) / STEP).floor() as usize).min(SIDE - 1);
        let visit = |f: &mut dyn FnMut(usize, Shell)| {
            for &shell in self.shells.iter().chain(&self.screens) {
                let a = shell.axis.abs();
                // Include the contact falloff strip in adjacent cells. The ray
                // traversal still intersects the original, unexpanded box.
                let e = a * shell.extent.x + Vec2::new(a.y, a.x) * shell.extent.z + Vec2::splat(Self::RAY_GRID_PADDING);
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
        super::vessels::append(&mut data, &self.vessels, self.bake);
        let mut end = data.len();
        for h in &mut data[..CELLS] {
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
            #[cfg(all(feature = "dev", target_os = "macos", not(any(feature = "apple-native", feature = "survey143"))))]
            if e1_sun::enabled() {
                let boxes = self.shells.iter().chain(&self.screens).map(|s| [
                    s.center.x, s.center.y, s.center.z, s.extent.x, s.extent.y, s.extent.z,
                    s.axis.x, s.axis.y,
                ]);
                if e1_sun::sweep(&mut data[..CELLS], boxes, sun.to_array()) { continue; }
                eprintln!("SKY261_E unrecognized solar data, restoring Dev sweep");
            }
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
        // Keep the last 128² records at their usual offset from the end.
        super::street_shadows::append(&mut data, &self.street_trees, self.bake);
        let grid_start = data.len();
        // Keep the city's paving lookup at the same tail offset. The
        // sunward sweep supersedes the old coarsely estimated ceilings.
        data.resize(grid_start + 128 * 128, [0.; 4]);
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
