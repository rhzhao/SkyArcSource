from pathlib import Path
p = Path("graphics/src/gpu/wild_fx.rs")
s = p.read_text().replace("let (mut p, mut heat, mut count) = (Vec3::ZERO, 0., 0.);","let (mut p, mut heat, mut count) = (Vec3::ZERO, 0., 0_f32);")
s = s.replace("if f.size < 4. || !f.p.is_finite() || !(0.0..f.life).contains(&age) {","if !f.size.is_finite() || f.size < 4. || !f.p.is_finite() || !f.life.is_finite() || !(0.0..f.life).contains(&age) {")
s = s.replace("let y = sky_world::relief::surface(x.into(), z.into()) as f32;","if x.abs().max(z.abs()) >= crate::world::SPAN {\n            continue;\n        }\n        let y = sky_world::relief::surface(x.into(), z.into()) as f32;")
p.write_text(s)
