//! A breakable stand-in for one registered building: wall panels, floor slabs,
//! loose masonry and the heap they end in. Everything follows from (id, seed),
//! so a saved Ward rebuilds the same ruin.
//!
//! `collapse` is a timeline, not a speed:
//!   0            nothing is returned, keep drawing the original mesh
//!   0..HELD      hide the original. A breach opens and its debris lands
//!   HELD..FAILS  at rest, a damaged building may stay here indefinitely
//!   FAILS..1     the frame gives way, 1 is the permanent ruin
//! The low two bits of `seed` name the struck side: 0 +Z, 1 +X, 2 -Z, 3 -X in
//! the building's own axes. The other bits only vary the pieces.
use super::*;
use glam::{Mat3, Quat};
use std::f32::consts::FRAC_PI_2;

const HELD: f32 = 0.30;
const FAILS: f32 = 0.32;
const WALL: f32 = 0.175; // half thickness
const SLAB: f32 = 0.16;
const GLASS: Vec3 = Vec3::new(0.022, 0.036, 0.046);
const SILL: f32 = 0.42; // share of a storey below its window

/// Linear colours and proportions of one kind of construction.
struct Fabric {
    wall: Vec3,
    pier: Vec3,
    slab: Vec3,
    dust: Vec3,
    storey: f32,
    stub: f32, // how much wall is left standing
}

/// Building.material as the registry writes it: 0 concrete and render, 1 brick,
/// 2 stone, 3 timber, 4 steel and sheet, 5 curtain glass. Later codes are
/// guessed from the height.
fn fabric(material: u8, height: f32) -> Fabric {
    let kind = match material {
        0..=5 => material,
        _ if height > 42. => 5,
        _ => 1,
    };
    let screed = [0.30, 0.285, 0.26];
    let (wall, pier, slab, dust, storey, stub) = match kind {
        0 => (
            [0.46, 0.42, 0.35],
            [0.41, 0.375, 0.31],
            screed,
            [0.31, 0.285, 0.245],
            3.4,
            1.,
        ),
        1 => (
            [0.24, 0.095, 0.053],
            [0.21, 0.08, 0.046],
            screed,
            [0.20, 0.13, 0.095],
            3.6,
            1.,
        ),
        2 => (
            [0.33, 0.31, 0.27],
            [0.29, 0.27, 0.23],
            screed,
            [0.25, 0.235, 0.205],
            4.,
            1.,
        ),
        3 => (
            [0.23, 0.12, 0.06],
            [0.19, 0.10, 0.05],
            [0.20, 0.11, 0.06],
            [0.13, 0.085, 0.055],
            2.9,
            0.6,
        ),
        4 => (
            [0.33, 0.36, 0.37],
            [0.19, 0.20, 0.21],
            [0.22, 0.23, 0.24],
            [0.20, 0.19, 0.18],
            6.,
            0.7,
        ),
        _ => (
            [0.055, 0.10, 0.125],
            [0.17, 0.19, 0.20],
            screed,
            [0.24, 0.24, 0.23],
            4.,
            0.55,
        ),
    };
    Fabric {
        wall: Vec3::from(wall),
        pier: Vec3::from(pier),
        slab: Vec3::from(slab),
        dust: Vec3::from(dust),
        storey,
        stub,
    }
}

struct Dice(u32);
impl Dice {
    fn new(key: u32, group: u32, index: u32) -> Self {
        let mut d = Self(key ^ group.wrapping_mul(0x9e37_79b9) ^ index.wrapping_mul(0x85eb_ca6b));
        d.unit();
        d
    }
    /// 0..1
    fn unit(&mut self) -> f32 {
        self.0 = self.0.wrapping_add(0x6d2b_79f5);
        let mut h = self.0;
        h = (h ^ (h >> 16)).wrapping_mul(0x21f0_aaad);
        h = (h ^ (h >> 15)).wrapping_mul(0x735a_2d97);
        ((h ^ (h >> 15)) >> 8) as f32 / 16_777_216.
    }
    /// -1..1
    fn sway(&mut self) -> f32 {
        self.unit() * 2. - 1.
    }
}

/// Half the vertical extent of a turned box.
fn reach_y(q: Quat, half: Vec3) -> f32 {
    let m = Mat3::from_quat(q);
    (Vec3::new(m.x_axis.y, m.y_axis.y, m.z_axis.y).abs()).dot(half)
}

fn ramp(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Frame, // visible from the start
    Pane,  // window glass, breaks up as it falls
    Loose, // appears when it breaks away
    Heap,  // grows from the ground during the fall
}

/// What one bay of one storey is made of.
#[derive(Clone, Copy, PartialEq)]
enum Cell {
    Sill,
    Pier,
    Glass,
}

/// Local frame: origin at the centre of the base, Y up, building axes.
struct Piece {
    kind: Kind,
    half: Vec3,
    from: Vec3,
    to: Vec3,
    q0: Quat,
    q1: Quat,
    start: f32, // above 1: never falls
    span: f32,
    rgb: Vec3,
    soot: f32,
}

struct Site {
    base: Vec3,
    yaw: Quat,
    half: Vec3, // y holds the full height
    skirt: f32, // how far debris spreads past the walls
    crest: f32, // height of the heap
    side: u32,
    wound: Vec3,
    radius: f32,
}

impl Site {
    fn new(b: &Building, key: u32, side: u32) -> Self {
        let height = b.half.y * 2.;
        let axis = b.axis.try_normalize().unwrap_or(Vec2::X);
        let mut d = Dice::new(key, 0, 0);
        let (run, off) = span_of(side, b.half);
        let along = 0.5 * run * d.sway();
        let y = height * (0.12 + 0.2 * d.unit());
        Self {
            base: b.center - Vec3::Y * b.half.y,
            // Local X is (axis.x, axis.y) in XZ and local Z is (-axis.y, axis.x).
            yaw: Quat::from_rotation_y((-axis.y).atan2(axis.x)),
            half: Vec3::new(b.half.x, height, b.half.z),
            skirt: (0.18 * height).clamp(1.2, 9.),
            crest: (0.16 * height).clamp(0.5, 13.),
            side,
            wound: side_turn(side) * Vec3::new(along, 0., off) + Vec3::Y * y,
            radius: (0.3 * height.min(2. * run)).clamp(1., 12.),
        }
    }
    /// Simplified ground below a local point: a level plot that blends into the
    /// rendered terrain over 1.5 m, within limits. Close to the wall of a building
    /// on a slope the two differ.
    fn floor(&self, p: Vec3) -> f32 {
        let out = (p.x.abs() - self.half.x)
            .max(p.z.abs() - self.half.z)
            .max(0.);
        if out == 0. {
            return 0.;
        }
        let w = self.base + self.yaw * Vec3::new(p.x, 0., p.z);
        let g = crate::relief::surface(w.x as f64, w.z as f64) as f32 - self.base.y;
        g.clamp(-6., 5.) * (out / 1.5).min(1.)
    }
    fn heap(&self, p: Vec3) -> f32 {
        let x = (p.x / (self.half.x + self.skirt)).powi(2);
        let z = (p.z / (self.half.z + self.skirt)).powi(2);
        self.crest * (1. - x.hypot(z)).max(0.)
    }
    fn far(&self, p: Vec3) -> f32 {
        let size = Vec3::new(2. * self.half.x, self.half.y, 2. * self.half.z);
        (p.distance(self.wound) / size.length()).min(1.)
    }
    /// Distance from the hit in breach radii. Below 1 the piece goes at once.
    fn blast(&self, p: Vec3) -> f32 {
        p.distance(self.wound) / self.radius
    }
    fn soot(&self, p: Vec3) -> f32 {
        (1. - 0.5 * self.blast(p)).max(0.)
    }
    /// Give a piece its moment of failure and a fall time that follows gravity,
    /// so an upper storey never overtakes the one below it.
    fn release(&self, mut p: Piece, blast: f32, jitter: f32) -> Piece {
        p.to.y = p.to.y.min(p.from.y);
        let fall = ((p.from.y - p.to.y) / self.half.y).clamp(0., 1.).sqrt();
        (p.start, p.span) = if blast < 1. {
            (0.01 + 0.12 * blast, (0.16 * fall).max(0.05))
        } else {
            let wait = 0.11 * self.far(p.from) + 0.1 * p.from.y / self.half.y + 0.04 * jitter;
            (FAILS + wait, (0.38 * fall).max(0.1))
        };
        p
    }
    fn place(&self, p: &Piece, c: f32) -> Option<Block> {
        let s = ((c - p.start) / p.span).clamp(0., 1.);
        let mut half = p.half;
        match p.kind {
            Kind::Loose if s <= 0. => return None,
            Kind::Pane => {
                half.x *= 1. - 0.75 * s;
                half.y *= 1. - 0.75 * s;
            }
            Kind::Heap => {
                let grown = ramp(FAILS + 0.1, 0.92, c);
                if grown < 0.02 {
                    return None;
                }
                half.y *= grown;
            }
            _ => {}
        }
        let q = p.q0.slerp(p.q1, s);
        let mut at = p.from.lerp(p.to, s);
        at.y = p.from.y + (p.to.y - p.from.y) * s * s;
        let rest = self.floor(at) + reach_y(q, half);
        at.y = if p.kind == Kind::Heap {
            rest
        } else {
            at.y.max(rest)
        };
        Some(Block {
            center: self.base + self.yaw * at,
            half,
            rotation: (self.yaw * q).normalize(),
            rgb: p.rgb * (1. - 0.75 * p.soot * (c / HELD).min(1.)),
        })
    }
}

/// Side frame: X along the wall, Z out of it.
fn side_turn(side: u32) -> Quat {
    Quat::from_rotation_y(side as f32 * FRAC_PI_2)
}
/// Half length of a side and its distance from the middle.
fn span_of(side: u32, half: Vec3) -> (f32, f32) {
    if side % 2 == 0 {
        (half.x, half.z)
    } else {
        (half.z, half.x)
    }
}

fn tilt(d: &mut Dice, most: f32) -> Quat {
    let a = d.unit() * std::f32::consts::TAU;
    Quat::from_axis_angle(Vec3::new(a.cos(), 0., a.sin()), d.sway() * most)
}

fn assemble(b: &Building, seed: u32) -> (Site, Vec<Piece>) {
    let height = b.half.y * 2.;
    let look = fabric(b.material, height);
    let levels = (height / look.storey).round().clamp(1., 16.);
    let storey = height / levels;
    // Large blocks get wider bays, which bounds the number of pieces.
    let bay = (8. * (b.half.x + b.half.z) / 2. * levels / 250.).max(4.2);
    let key = b.id.wrapping_mul(0xc2b2_ae35) ^ (seed >> 2).wrapping_mul(0x27d4_eb2f);
    let site = Site::new(b, key, seed & 3);
    let mut out = vec![];
    let shade = |rgb: Vec3, d: &mut Dice| rgb * (1. + 0.13 * d.sway());

    for side in 0..4 {
        let turn = side_turn(side);
        let (run, off) = span_of(side, b.half);
        let thick = WALL.min(off * 0.4);
        let wound = turn.inverse() * site.wound;
        let n = (2. * run / bay).round().max(1.) as u32;
        let w = 2. * run / n as f32;
        for i in 0..n {
            let mut column = Dice::new(key, 1 + side, i);
            let snap = column.unit();
            let mut rooted = true; // a remnant needs wall all the way down
            for level in 0..levels as u32 {
                for part in [Cell::Sill, Cell::Pier, Cell::Glass] {
                    let mut d = Dice::new(key, 5 + side, i * 64 + level * 3 + part as u32);
                    let sill = SILL * storey;
                    let left_edge = -run + i as f32 * w;
                    let pier = 0.32 * w;
                    let (x0, wide, y0, tall, depth, rgb) = match part {
                        Cell::Sill => (0., w, 0., sill, thick, look.wall),
                        Cell::Pier => (0., pier, sill, storey - sill, thick, look.pier),
                        Cell::Glass => (pier, w - pier, sill, storey - sill, 0.03, GLASS),
                    };
                    let glass = part == Cell::Glass;
                    let foot = level as f32 * storey + y0;
                    let half = Vec3::new(wide / 2., tall / 2., depth);
                    let from =
                        turn * Vec3::new(left_edge + x0 + wide / 2., foot + tall / 2., off - thick);
                    // Windows go well beyond the hole in the wall.
                    let mut blast = site.blast(from) * if glass { 0.55 } else { 1. };
                    // The cell that was hit always goes, however wide it is.
                    if side == site.side
                        && (left_edge..left_edge + w).contains(&wound.x)
                        && (site.wound.y / storey) as u32 == level
                    {
                        blast = blast.min(0.5);
                    }
                    let struck = blast < 1.;
                    let left = height * look.stub * (0.12 + 0.75 * site.far(from) * snap);
                    let outward = struck || d.unit() < 0.55;
                    let shove = if outward {
                        d.unit() * site.skirt
                    } else {
                        -0.7 * off.min(height) * d.unit()
                    };
                    let mut to = from + turn * Vec3::new(1.2 * d.sway(), 0., shove);
                    // Panels land on their faces, tipping the way they fell.
                    let face = if outward { FRAC_PI_2 } else { -FRAC_PI_2 };
                    let q1 = turn
                        * Quat::from_rotation_y(0.5 * d.sway())
                        * tilt(&mut d, 0.28)
                        * Quat::from_rotation_x(face);
                    // The heap is not there yet when the breach opens.
                    let bed = if struck {
                        0.
                    } else {
                        site.heap(to) * (0.7 + 0.35 * d.unit())
                    };
                    to.y = bed + 0.6 * reach_y(q1, half);
                    let piece = Piece {
                        kind: if glass { Kind::Pane } else { Kind::Frame },
                        half,
                        from,
                        to,
                        q0: turn,
                        q1,
                        start: 0.,
                        span: 1.,
                        rgb: shade(rgb, &mut d),
                        soot: site.soot(from),
                    };
                    let mut piece = site.release(piece, blast, d.unit());
                    if !glass {
                        rooted &= !struck && foot + tall <= left.min(9.).min(0.55 * height);
                        if rooted {
                            piece.start = 2.;
                        }
                    }
                    out.push(piece);
                }
            }
        }
    }

    // Floors and roof, each storey cut into a few plates that end up stacked.
    let inner = Vec3::new(
        b.half.x - 2. * WALL.min(b.half.x * 0.4),
        0.,
        b.half.z - 2. * WALL.min(b.half.z * 0.4),
    );
    let plates = |h: f32| (2. * h / 5.5).round().clamp(1., 4.) as u32;
    let (nx, nz) = (plates(inner.x), plates(inner.z));
    for level in 1..=levels as u32 {
        for i in 0..nx * nz {
            let mut d = Dice::new(key, 9, level * 64 + i);
            let (px, pz) = (inner.x / nx as f32, inner.z / nz as f32);
            let half = Vec3::new(px, SLAB.min(storey * 0.2), pz);
            let from = Vec3::new(
                -inner.x + px * (2 * (i % nx) + 1) as f32,
                level as f32 * storey - half.y,
                -inner.z + pz * (2 * (i / nx) + 1) as f32,
            );
            // The roof bridges the breach until the frame fails.
            let blast = site
                .blast(from)
                .max(if level == levels as u32 { 1. } else { 0. });
            let mut to = from + Vec3::new(d.sway(), 0., d.sway()) * 0.6 * px.min(pz);
            // Long plates tilt less, or their ends would stand above the ruin.
            let lean = (0.5 * site.crest / px.max(pz)).min(0.42);
            let q1 = Quat::from_rotation_y(0.4 * d.sway()) * tilt(&mut d, lean);
            let bed = if blast < 1. {
                0.
            } else {
                site.heap(to) * (0.25 + 0.4 * level as f32 / levels + 0.3 * d.unit())
            };
            to.y = bed + 0.5 * reach_y(q1, half);
            let rgb = shade(look.slab, &mut d);
            let jitter = d.unit();
            out.push(site.release(
                Piece {
                    kind: Kind::Frame,
                    half,
                    from,
                    to,
                    q0: Quat::IDENTITY,
                    q1,
                    start: 0.,
                    span: 1.,
                    rgb,
                    soot: site.soot(from),
                },
                blast,
                jitter,
            ));
        }
    }

    // Broken masonry and bent members. Every fourth comes from the breach.
    let loose = (4. * (b.half.x + b.half.z) * height / 14.).clamp(24., 110.) as u32;
    for i in 0..loose {
        let mut d = Dice::new(key, 10, i);
        let side = if i % 4 == 0 {
            seed & 3
        } else {
            (i - i / 4 - 1) % 4 // the rest take the four sides in turn
        };
        let turn = side_turn(side);
        let (run, off) = span_of(side, b.half);
        let mut from = turn * Vec3::new(run * d.sway(), 0., off - WALL.min(off * 0.4));
        from.y = height * d.unit();
        if i % 4 == 0 {
            let r = 0.6 * site.radius;
            from = site.wound + turn * Vec3::new(r * d.sway(), r * d.sway(), 0.);
            let along = (turn.inverse() * from).x;
            from += turn * Vec3::X * (along.clamp(-run, run) - along);
            from.y = from.y.clamp(0., height);
        }
        let blast = site.blast(from);
        let struck = blast < 1.;
        let member = i % 6 == 1;
        let half = if member {
            Vec3::new(0.7 + 1.1 * d.unit(), 0.09, 0.09)
        } else {
            let size = 0.12 + 0.45 * d.unit().powi(2);
            size * Vec3::new(1., 0.45 + 0.4 * d.unit(), 0.6 + 0.4 * d.unit())
        };
        let shove = if struck || d.unit() < 0.7 {
            1.5 * site.skirt * d.unit()
        } else {
            -off.min(height) * d.unit()
        };
        let mut to = from + turn * Vec3::new(2. * d.sway(), 0., shove);
        let q0 = turn * tilt(&mut d, 1.);
        let q1 = Quat::from_rotation_y(3. * d.sway()) * tilt(&mut d, 0.5);
        to.y = if struck { 0. } else { site.heap(to) } + reach_y(q1, half);
        let rgb = shade(
            if member {
                look.pier
            } else {
                look.wall.lerp(look.dust, 0.5)
            },
            &mut d,
        );
        let jitter = d.unit();
        out.push(site.release(
            Piece {
                kind: Kind::Loose,
                half,
                from,
                to,
                q0,
                q1,
                start: 0.,
                span: 1.,
                rgb,
                soot: 0.6 * site.soot(from),
            },
            blast,
            jitter,
        ));
    }

    // Crushed fill below the slabs, so nothing in the ruin rests on air.
    let (rx, rz) = (b.half.x + site.skirt, b.half.z + site.skirt);
    let cells = |r: f32| (2. * r / 2.5).round().clamp(2., 10.) as u32;
    let (gx, gz) = (cells(rx), cells(rz));
    for i in 0..gx * gz {
        let mut d = Dice::new(key, 11, i);
        let (cx, cz) = (rx / gx as f32, rz / gz as f32);
        let at = Vec3::new(
            -rx + cx * ((2 * (i % gx) + 1) as f32 + 0.4 * d.sway()),
            0.,
            -rz + cz * ((2 * (i / gx) + 1) as f32 + 0.4 * d.sway()),
        );
        let deep = site.heap(at) * (0.78 + 0.27 * d.unit());
        if deep < 0.2 {
            continue;
        }
        let lean = (0.3 * deep / cx.max(cz)).min(0.16);
        let q = Quat::from_rotation_y(0.8 * d.sway()) * tilt(&mut d, lean);
        out.push(Piece {
            kind: Kind::Heap,
            half: Vec3::new(1.2 * cx, deep / 2., 1.2 * cz),
            from: at,
            to: at,
            q0: q,
            q1: q,
            start: 2.,
            span: 1.,
            rgb: shade(look.dust, &mut d),
            soot: 0.4 * site.soot(at),
        });
    }
    (site, out)
}

pub fn blocks(building: &Building, collapse: f32, seed: u32) -> Vec<Block> {
    let sound = building.center.is_finite()
        && building.half.is_finite()
        && building.half.min_element() > 0.;
    if collapse.is_nan() || collapse <= 0. || !sound {
        return vec![];
    }
    let c = collapse.min(1.);
    let (site, pieces) = assemble(building, seed);
    pieces.iter().filter_map(|p| site.place(p, c)).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn house(id: u32, half: Vec3, turn: f32, material: u8) -> Building {
        let (x, z) = (1779., -2359.);
        Building {
            id,
            key: "test",
            district: 6,
            center: Vec3::new(
                x,
                crate::relief::surface(x as f64, z as f64) as f32 + half.y,
                z,
            ),
            half,
            axis: Vec2::new(turn.cos(), turn.sin()),
            material,
        }
    }
    fn samples() -> Vec<Building> {
        let mut all = vec![
            house(1, Vec3::new(9., 9., 7.), 0.6, 1), // old town, five storeys
            house(2, Vec3::new(24., 6., 14.), -1.1, 4), // works hall
            house(3, Vec3::new(20., 75., 20.), 2.4, 5), // tower
            house(4, Vec3::new(3.5, 2.6, 3.), 0., 3), // cabin
            house(5, Vec3::new(2., 20., 2.), 0.2, 1), // chimney
            house(6, Vec3::new(110., 14., 80.), 0.9, 200), // unknown material, huge plan
        ];
        // Real entries once the registry is merged.
        all.extend(buildings().iter().step_by(40).copied());
        all
    }
    fn top(blocks: &[Block], b: &Building) -> f32 {
        let base = b.center.y - b.half.y;
        blocks
            .iter()
            .map(|k| k.center.y + reach_y(k.rotation, k.half) - base)
            .fold(0., f32::max)
    }

    #[test]
    fn a_building_is_breached_stands_then_falls_into_the_same_ruin() {
        for b in samples() {
            let height = 2. * b.half.y;
            for seed in [0, 1, 6, 4_000_000_003] {
                let label = format!("building {} seed {seed}", b.id);
                assert!(blocks(&b, 0., seed).is_empty(), "{label}");
                // The stand-in fills the original outline when it takes over.
                let whole = blocks(&b, 0.001, seed);
                let turn = Quat::from_rotation_y((-b.axis.y).atan2(b.axis.x)).inverse();
                let mut size = Vec3::ZERO;
                for k in &whole {
                    let m = Mat3::from_quat(turn * k.rotation);
                    let e = m.x_axis.abs() * k.half.x
                        + m.y_axis.abs() * k.half.y
                        + m.z_axis.abs() * k.half.z;
                    size = size.max((turn * (k.center - b.center)).abs() + e);
                }
                assert!(
                    (size - b.half).abs().max_element() < 0.02,
                    "{label}: {size}"
                );
                // Breached, but standing and at rest.
                let held = blocks(&b, HELD, seed);
                assert_eq!(
                    format!("{held:?}"),
                    format!("{:?}", blocks(&b, FAILS, seed)),
                    "{label}: hangs in mid-air"
                );
                let moved = whole
                    .iter()
                    .zip(&held)
                    .filter(|(a, z)| a.center.distance(z.center) > 0.3)
                    .count();
                assert!(moved > 0 && held.len() > whole.len(), "{label}: no breach");
                assert!(top(&held, &b) > 0.95 * height, "{label}: fell early");
                // Collapsed for good, with some wall left upright.
                let ruin = blocks(&b, 1., seed);
                let peak = top(&ruin, &b);
                assert!(
                    peak < 0.62 * height && peak > 0.3,
                    "{label}: {peak} of {height}"
                );
                assert_eq!(format!("{ruin:?}"), format!("{:?}", blocks(&b, 1., seed)));
                assert_eq!(format!("{ruin:?}"), format!("{:?}", blocks(&b, 9., seed)));
            }
            assert_ne!(
                format!("{:?}", blocks(&b, 1., 0)),
                format!("{:?}", blocks(&b, 1., 4))
            );
        }
        // Debris leaves every side, whichever one was hit.
        for seed in 0..4 {
            let (_, pieces) = assemble(&samples()[0], seed);
            for side in 0..4 {
                let out = side_turn(side) * Vec3::Z;
                let edge = span_of(side, samples()[0].half).1 - 2. * WALL;
                let some = |p: &Piece| p.kind == Kind::Loose && p.from.dot(out) > edge;
                assert!(
                    pieces.iter().any(some),
                    "seed {seed}: nothing from side {side}"
                );
            }
        }
        let b = house(1, Vec3::new(9., 9., 7.), 0.6, 1);
        // Some wall must still show above the debris.
        let (site, pieces) = assemble(&b, 0);
        assert!(pieces.iter().any(|p| {
            let top = p.from.y + p.half.y;
            p.kind == Kind::Frame && p.start > 1. && top > site.heap(p.from) + 2.
        }));
        // and none of it may hang above a gap.
        for b in samples() {
            let left: Vec<_> = assemble(&b, 5).1;
            let left: Vec<_> = left
                .iter()
                .filter(|p| p.kind == Kind::Frame && p.start > 1.)
                .collect();
            for p in &left {
                let foot = p.from.y - p.half.y;
                let held = left.iter().any(|q| {
                    let gap = p.from - q.from;
                    (q.from.y + q.half.y - foot).abs() < 0.01
                        && gap.x.hypot(gap.z) <= p.half.x.max(q.half.x)
                });
                assert!(
                    foot < 0.01 || held,
                    "building {}: wall hangs at {foot}",
                    b.id
                );
            }
        }
        assert!(blocks(&b, f32::NAN, 0).is_empty());
    }

    #[test]
    fn pieces_move_smoothly_and_stay_above_the_modelled_plot() {
        for b in samples() {
            let (site, pieces) = assemble(&b, 7);
            assert!(pieces.len() < 1300, "building {}: {}", b.id, pieces.len());
            let step = 1. / 480.;
            for p in &pieces {
                let mut last: Option<Block> = None;
                for i in 1..=480 {
                    let Some(k) = site.place(p, i as f32 * step) else {
                        assert!(last.is_none(), "a visible piece vanished");
                        continue;
                    };
                    assert!(k.center.is_finite() && k.half.min_element() > 0.);
                    assert!(k.rotation.is_normalized() && k.rgb.min_element() > 0.);
                    let local = site.yaw.inverse() * (k.center - site.base);
                    let low = local.y - reach_y(k.rotation, k.half);
                    assert!(low > site.floor(local) - 0.02, "building {}: {low}", b.id);
                    if let Some(old) = last {
                        let jump = old.center.distance(k.center);
                        assert!(jump < 0.3 + 0.03 * site.half.y, "building {}: {jump}", b.id);
                    }
                    last = Some(k);
                }
            }
        }
    }
}
