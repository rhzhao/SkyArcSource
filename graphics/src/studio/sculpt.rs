// Brushes edit survey posts. A lake stores its surface independently of its bed.
use super::*;
impl Layer {
    pub(super) fn level(&self, p: Vec2) -> f32 {
        if !self.lakes.is_empty() {
            let a = (p / 16.).floor().as_ivec2();
            if let Some(&h) = self.lakes.get(&key(a.x, a.y)) {
                return h;
            }
        }
        stage(p)
    }
    pub(super) fn surface_level(&self, p: Vec2) -> f32 {
        if self.lakes.is_empty() {
            return stage(p);
        }
        [
            Vec2::ONE,
            Vec2::NEG_ONE,
            Vec2::new(1., -1.),
            Vec2::new(-1., 1.),
        ]
        .into_iter()
        .map(|u| self.level(p + u))
        .fold(stage(p), f32::max)
    }
    // [radius, strength, fixed height, reserved, x0,z0,...]. A stroke uses
    // the maximum dab weight at a post so pressure does not depend on event rate.
    pub(super) fn sculpt(&mut self, op: i32, args: &[f32]) -> bool {
        let (r, power, h) = (args[0], args[1], args[2]);
        if !(16.0..=900.).contains(&r)
            || !(0.01..=150.).contains(&power)
            || !(-500.0..=5000.).contains(&h)
            || (op == 8 && h < 1.)
        {
            return false;
        }
        let wet = op == 8 || op == 9;
        let mut weights = HashMap::<usize, f32>::new();
        let span = (r / 16.).ceil() as i32 + 1;
        let mut dab = |p: Vec2| {
            let c = (p / 16.).round().as_ivec2();
            for z in (c.y - span).max(-1536)..=(c.y + span).min(1536 - i32::from(wet)) {
                for x in (c.x - span).max(-1536)..=(c.x + span).min(1536 - i32::from(wet)) {
                    let k = key(x, z);
                    let q = coord(k) + if wet { Vec2::splat(8.) } else { Vec2::ZERO };
                    let f = (1. - q.distance(p) / r).clamp(0., 1.);
                    if f > 0. {
                        let t = f * f * (3. - 2. * f);
                        let v = weights.entry(k).or_default();
                        *v = v.max(t);
                    }
                }
            }
        };
        let mut prev = point(&args[4..]);
        let mut work = 0;
        for xy in args[4..].chunks_exact(2) {
            let p = point(xy);
            let n = (prev.distance(p) / (0.35 * r)).ceil().max(1.) as usize;
            work += n * (span as usize * 2 + 1).pow(2);
            if work > 8000000 {
                return false;
            }
            for j in 1..=n {
                dab(prev.lerp(p, j as f32 / n as f32));
            }
            prev = p;
        }
        let safe = |p: Vec2| {
            layout::clear(p)
                && self.road_distance(p) > 12.
                && !self
                    .lots
                    .iter()
                    .any(|&(c, _, id)| p.distance(c) < layout::radius(id) + 10.)
        };
        let mut changes = Vec::new();
        let mut cells = Vec::new();
        for (k, t) in weights {
            let p = coord(k);
            if op == 9 {
                if self.lakes.contains_key(&k) {
                    cells.push(k)
                }
                continue;
            }
            if !safe(p) {
                continue;
            }
            if op == 8 {
                if [k, k + 1, k + N, k + N + 1]
                    .iter()
                    .any(|&i| !safe(coord(i)) || stage(coord(i)) >= h)
                {
                    continue;
                }
                cells.push(k);
                continue;
            }
            let y = self.post(k);
            let v = match op {
                2 => y + power * t,
                3 => y - power * t,
                6 => {
                    let a = (p / 16.).round().as_ivec2();
                    let mut sum = 0.;
                    for j in -1..=1 {
                        for i in -1..=1 {
                            sum += self.post(key(a.x + i, a.y + j));
                        }
                    }
                    y + (sum / 9. - y) * t * (power / 10.).min(1.)
                }
                7 => y + (h - y) * (t * 2.).min(1.) * (power / 10.).min(1.),
                _ => return false,
            };
            if (y - v).abs() > 0.0001 {
                changes.push((k, v.clamp(-500., 5900.)));
            }
        }
        if cells.is_empty() && changes.is_empty() {
            return false;
        }
        self.nodes.extend(changes);
        if op == 8 {
            // Shared shore posts form a closed rim; inner posts form the basin.
            for &k in &cells {
                self.lakes.insert(k, h);
            }
            let mut near = HashSet::new();
            for k in cells {
                near.extend([k, k + 1, k + N, k + N + 1]);
            }
            for k in near {
                let inner = k > N
                    && k % N != 0
                    && [k, k - 1, k - N, k - N - 1]
                        .iter()
                        .all(|i| self.lakes.get(i) == Some(&h));
                let y = if inner { h - power.max(1.) } else { h + 0.8 };
                self.nodes.insert(k, y);
            }
        } else if op == 9 {
            for k in cells {
                self.lakes.remove(&k);
            }
        }
        self.focus = prev;
        true
    }
}
#[cfg(test)]
#[test]
fn stroke() {
    let mut l = Layer::default();
    let p = Vec2::new(-1200., 3104.);
    let prev = l.bed(p);
    let a = [100., 12., prev - 2., 0., p.x, p.y];
    assert!(l.sculpt(2, &a) && l.bed(p) > prev);
    let before = l.bed(p);
    let average = (-1..=1)
        .flat_map(|i| (-1..=1).map(move |j| p + Vec2::new(i as f32, j as f32) * 16.))
        .map(|q| l.bed(q))
        .sum::<f32>()
        / 9.;
    assert!(
        l.sculpt(6, &a) && (l.bed(p) - average).abs() < 0.01 && (before - average).abs() > 0.001
    );
    let before = l.bed(p);
    assert!(l.sculpt(3, &a) && l.bed(p) < before);
    assert!(l.sculpt(7, &a) && (l.bed(p) - a[2]).abs() < 0.01);
    assert!(l.sculpt(8, &a) && l.level(p) == a[2] && l.bed(p) < l.level(p));
    assert_eq!(Layer::decode(&l.encode()).unwrap().lakes, l.lakes);
    assert!(l.sculpt(9, &a) && l.lakes.is_empty());
}
