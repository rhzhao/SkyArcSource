pub fn fuel(_:i32,_:i32)->f32{0.}
#[cfg(test)]
mod tests {
use std::io::Write;
fn protected(x:f32,z:f32)->bool {
    crate::airfield_reserve(x,z) || crate::relief::reserved(x,z) || crate::plan::on_plot(x,z) || crate::plan::on_lane(x,z) ||
    ((1904. ..2400.).contains(&x) && (3216. ..3904.).contains(&z))
}
fn ramp(a: f32) -> f32 {
    let u = a.clamp(0., 1.);
    u * u * (3. - 2. * u)
}
struct Dice(u32);
impl Dice {
    fn next(&mut self) -> f32 {
        self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
        (self.0 >> 8) as f32 / 16777216.
    }
}

fn patch(a: f32, b: f32) -> Dice {
    let ix = (a / 32.) as i32 as u32;
    let iz = (b / 32.) as i32 as u32;
    let seed = ix.wrapping_mul(0x9e3779b1) ^ iz.wrapping_mul(0x85ebca6b);
    Dice((seed ^ (seed >> 16)).wrapping_mul(0x7feb352d))
}


#[test]
fn scout_demo_forest(){
let mut out=std::io::BufWriter::new(std::fs::File::create(std::env::temp_dir().join("forest-sites.csv")).unwrap());
for j in 0..165 {
for i in -8..68 {
let (ox,oz) = ((i*32) as f32,(j*32) as f32);
let [a,b,c,d]=[(ox,oz),(ox+32.,oz),(ox,oz+32.),(ox+32.,oz+32.)].map(|(x,z)|crate::relief::coarse(x.into(),z.into()));
                let h = 0.5 * (b + c);
                if !(2.0..=1420.).contains(&h) {
                    continue;
                }
                let dx = (b + d - a - c) / 64.;
                let dz = (c + d - a - b) / 64.;
                let grade = dx * dx + dz * dz;
                if grade > 1.2 {
                    continue;
                }
                let lake = crate::water((ox + 16.).into(), (oz + 16.).into()) as f32;
                if h < lake - 14. || (h > 1190. && lake < 1000.) {
                    continue;
                }
                let mut dice = patch(ox, oz);
                let wind = (0.013 * ox - 0.0108 * oz + (oz * 0.009).sin() * 1.6).sin();
                let copse = (0.005 * ox + 0.023 * oz).cos() * 0.18 + wind * 0.29;
                let moisture = (0.51 + copse + 0.13 * dx + 0.14 * dz).clamp(0., 1.);
                // Blend the treeline into gullies beside the high lake.
                // A binary altitude cutoff made a straight strip at the old water mask.
                let upland = ramp((lake - 980.) / 284.);
                let line = (992. + 178. * moisture) * (1. - upland)
                    + (1360. + wind * 21. + copse * 29.) * upland;
                let growth = ramp((line - h) / 141.) * (1. - 0.84 * ramp((grade - 0.41) * 1.27));
                let richness = ramp((moisture - 0.17) * 1.75);
                // Branching gullies collect a darker, tighter canopy. Keep
                // clearings at convex brows and shift the tree line by aspect.
                let valley = ((a + d - b - c).abs() * 0.061).min(1.);
                let lee = ramp((0.5 + 0.67 * dx - 0.38 * dz).clamp(0., 1.));
                // Link open meadows through the foothills. Retain sheltered
                // copses and leave high protected forests at full density.
                let clearing = if h < 590. && crate::regions::alpine(ox, oz) < 0.1 {
                    let curl = (oz * 0.0031 + (ox * 0.006).cos()).sin();
                    let bands = (ox * 0.0049 + 1.4 * curl).sin() + (oz * 0.007 + wind * 0.23).sin();
                    ramp((bands + 0.42) * 0.91)
                        * ramp((h - 38.) / 52.)
                        * ramp((515. - h) / 170.)
                        * (1. - ramp(grade * 12.))
                } else {
                    0.
                };
                let density = (1. - 0.992 * clearing)
                    * ((0.35 + 0.57 * richness + 0.12 * lee + 0.076 * valley) * growth).min(0.99);
                if density < 0.005 {
                    continue;
                }
                let family = dice.next();
                let tint = 0.54 * dice.next() + 0.46 * moisture;
                let cold = h > 590. || lake > 1000.;
                for site in 0..16 {
                    if dice.next() > density {
                        continue;
                    }
                    let u = ((site % 4) as f32 + 0.10 + dice.next() * 0.8) * 0.25;
                    let v = ((site / 4) as f32 + 0.10 + dice.next() * 0.8) * 0.25;
                    let px = ox + u * 32.;
                    let pz = oz + v * 32.;
                    let py=crate::relief::surface(px.into(),pz.into()) as f32;
                    let bank = py - crate::water(px.into(), pz.into()) as f32;
                    if bank < 3.8 || py > line || protected(px,pz) {
                        continue;
                    }
                    let cohort = if dice.next() < 0.63 {
                        family
                    } else {
                        dice.next()
                    };
                    let age = dice.next();
                    let roll = dice.next();
                    let pick = (cohort * 12.) as usize;
                    let (k, height) = if bank < 8. || roll < 0.16 {
                        let k = if bank < 25. {
                            [27, 30, 32, 28][pick % 4]
                        } else {
                            24 + pick
                        };
                        (k, 0.75 + age * 2.6)
                    } else if roll < 0.35 || bank < 14. {
                        (12 + pick, 4.6 + 7.3 * age)
                    } else {
                        // Fir, larch, cedar and hemlock dominate the high
                        // valleys. Willow and birch loosely follow the water.
                        let k = if cold {
                            [0, 4, 5, 6, 8, 1, 4, 0, 0, 8, 1, 5][pick]
                        } else if bank < 48. && roll < 0.53 {
                            [7, 11, 2][pick % 3]
                        } else {
                            pick
                        };
                        (k, 12. + (7. + 9. * growth + 4. * moisture) * age)
                    };
                    for _ in 0..4 { dice.next(); }
                    writeln!(out, "{px},{py},{pz},{height},{density}").unwrap();
                }

}
}
}
}
