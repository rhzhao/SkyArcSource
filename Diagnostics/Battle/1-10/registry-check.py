p='crates/sky-world/src/battle/rubble.rs'; s=open(p).read()
s+='''
#[cfg(test)]
mod full_tmp {
    use super::*;
    fn load() -> Vec<Building> {
        let csv = std::fs::read_to_string("/Volumes/SkyArcStorage/Workspace/SkyArcBattle/1-8/crates/sky-world/src/battle/registry/registry.csv").unwrap();
        csv.lines().skip(1).filter_map(|l| {
            let c: Vec<&str> = l.split(',').collect();
            if c[8].is_empty() { return None; }
            let f = |i: usize| c[i].parse::<f32>().unwrap();
            Some(Building { id: c[0].parse().unwrap(), key: "csv", district: 6, material: c[4].parse().unwrap(),
                center: Vec3::new(f(5), f(6) + f(9) / 2., f(7)), half: Vec3::new(f(8), f(9) / 2., f(10)), axis: Vec2::new(f(11), f(12)) })
        }).collect()
    }
    fn stages(part: usize) {
        let mut bad = 0;
        for b in load().iter().skip(part).step_by(4) {
            let h = 2. * b.half.y;
            for seed in 0..4 {
                let (site, ps) = assemble(b, seed);
                let at = |c: f32| -> Vec<Option<Block>> { ps.iter().map(|p| site.place(p, c)).collect() };
                let top = |v: &[Option<Block>]| v.iter().flatten().map(|k| k.center.y + reach_y(k.rotation, k.half) - site.base.y).fold(0., f32::max);
                let (a, held, still, ruin) = (at(0.001), at(HELD), at(FAILS), at(1.));
                let same = held.iter().zip(&still).all(|(x, y)| match (x, y) { (Some(x), Some(y)) => x.center == y.center, (None, None) => true, _ => false });
                let moved = a.iter().zip(&held).filter(|(x, y)| matches!((x, y), (Some(x), Some(y)) if x.center.distance(y.center) > 0.3)).count();
                let (t, r) = (top(&held), top(&ruin));
                if !same || moved == 0 || t < 0.95 * h || r > 0.62 * h || r < 0.3 || ps.len() >= 1300 {
                    bad += 1;
                    if bad < 6 { println!("BAD {} seed {seed} h {h} same {same} moved {moved} held {t} ruin {r} n {}", b.id, ps.len()); }
                }
            }
        }
        println!("part {part} bad {bad}");
        assert_eq!(bad, 0);
    }
    fn motion(part: usize) {
        let (mut bad, mut most) = (0, 0f32);
        for b in load().iter().skip(part).step_by(4) {
            let (site, ps) = assemble(b, 7);
            for p in &ps {
                let mut last: Option<Block> = None;
                for i in 1..=480 {
                    let Some(k) = site.place(p, i as f32 / 480.) else { continue };
                    if let Some(o) = last {
                        let j = o.center.distance(k.center) / (0.3 + 0.03 * site.half.y);
                        most = most.max(j);
                        if j > 1. { bad += 1; }
                    }
                    last = Some(k);
                }
            }
        }
        println!("motion {part} worst share of limit {most} bad {bad}");
        assert_eq!(bad, 0);
    }
    #[test] fn m0() { motion(0) }
    #[test] fn m1() { motion(1) }
    #[test] fn m2() { motion(2) }
    #[test] fn m3() { motion(3) }
    #[test] fn s0() { stages(0) }
    #[test] fn s1() { stages(1) }
    #[test] fn s2() { stages(2) }
    #[test] fn s3() { stages(3) }
    #[test]
    fn terrain() {
        let real = |p: Vec3| crate::relief::surface(p.x as f64, p.z as f64) as f32;
        let (mut base, mut low, mut gone, mut worst) = (vec![], vec![], vec![], vec![]);
        for b in load() {
            let site = assemble(&b, 0).0;
            base.push(real(b.center) - site.base.y);
            let (mut n, mut m) = (0, 0);
            for k in blocks(&b, 1., 0) {
                let p = site.yaw.inverse() * (k.center - site.base);
                if p.x.abs() <= b.half.x && p.z.abs() <= b.half.z { continue; }
                m += 1;
                let e = reach_y(k.rotation, k.half);
                n += (k.center.y + e < real(k.center)) as u32;
                low.push(k.center.y - e - real(k.center));
            }
            gone.push(n as f32 / m.max(1) as f32);
            worst.push((n, m, b.id, real(b.center) - site.base.y));
        }
        let q = |v: &mut Vec<f32>| { v.sort_by(f32::total_cmp); let n = v.len(); [v[0], v[n / 100], v[n / 20], v[n / 2], v[n * 19 / 20], v[n * 99 / 100], v[n - 1]] };
        println!("min p1 p5 p50 p95 p99 max");
        println!("terrain minus base {:?}", q(&mut base));
        println!("buried share outside {:?}", q(&mut gone));
        println!("block low minus terrain {:?}", q(&mut low));
        worst.sort_by(|a, b| b.0.cmp(&a.0));
        println!("{:?}", &worst[..6]);
    }
}
'''
open(p,'w').write(s)
