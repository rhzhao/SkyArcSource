mod sky_world {
pub const FIELD: [[f32; 4]; 3] = [
    [1160., 6200., 47., 1620.], // center and half extents
    [116., 17., 174., 1640.],   // taxi centerline, half-width and shoulder extents
    [1190., 370., 0., 0.],      // crossways
];
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Pavement {
    Strip,
    Taxi,
    Outside,
}
// Shared with runway() in scene.wgsl: runway separation, end crossover,
// intermediate crossover and radius for the taxiway fillets (metres).
pub const PARALLEL: [f32; 4] = [300., 1538., 780., 32.];

/// West hangar centres in draw order (x,z). Ground contact uses the
/// same placements as the buildings and their attached plant rooms.
pub const MAINTENANCE_HANGARS: [[f32; 2]; 6] = [
    [574., 5020.],
    [548., 5180.],
    [548., 6640.],
    [548., 6800.],
    [548., 6960.],
    [548., 7120.],
];

pub fn pavement(x: f32, z: f32) -> Pavement {
    let [cx, cz, w, d] = FIELD[0];
    let [t, r, ..] = FIELD[1];
    let [c, e, ..] = FIELD[2];
    let [span, end, mid, turn] = PARALLEL;
    let v = (z - cz).abs();
    let u = (x - cx).abs().min((x - cx + span).abs());
    if u < w && v < d {
        return Pavement::Strip;
    }
    let mut dz = (v - c).abs().min((v - e).abs());
    let dx = (u - t).abs();
    if u > span * 0.5 || v > end + r {
        return Pavement::Outside;
    }
    dz = dz.min((v - end).abs()).min((v - mid).abs()).min(v);
    let inner = (x - cx + 0.5 * span).abs() < 0.5 * span;
    // The outside lanes lead to the aprons. Keep the grass safety bays at both ends.
    let link = inner
        || (v - c).abs() < turn
        || (v - e).abs() < turn
        || (x < cx - span && (v - mid).abs() < turn);
    let side = dx.min((u - w + r).max(0.));
    let corner = (turn - side).max(0.).hypot((turn - dz).max(0.));
    let exit = ((v - 920.) - 1.75 * (u - w)).abs() * 0.49614;
    let end_cap = (u - t).max(0.).hypot((v - end).max(0.)) < r;
    if (dx < r && end_cap) || (u <= t || link) && corner > turn - r || u < t && exit < r {
        Pavement::Taxi
    } else {
        Pavement::Outside
    }
}

}
use sky_world::FIELD;
fn main() {
const AMBER:u8=1; const WHITE:u8=2; const BLUE:u8=3;
        let [cx, cz, half, extent] = FIELD[0];
        let [taxi, radius, ..] = FIELD[1];
        for center in [cx, cx - sky_world::PARALLEL[0]] {
            for side in [-1., 1.] {
                for i in -53..=53 {
                    let t = i as f32 * 30.;
                    if sky_world::pavement(center + side * (taxi - radius - 1.), cz + t)
                        != sky_world::Pavement::Outside
                    {
                        continue;
                    }
                    for (dx, tint) in [
                        (
                            half - 2.,
                            if extent - t.abs() < 600. {
                                AMBER
                            } else {
                                WHITE
                            },
                        ),
                        (taxi - radius - 0.5, BLUE),
                    ] {
                        if dx > half && t.abs() > sky_world::PARALLEL[1] {
                            continue;
                        }
println!("{} {} {} {} {} {}", center,side,i,tint,center+side*dx,cz+t);
                    }
                }
            }
        }
}