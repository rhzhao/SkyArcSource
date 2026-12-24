//! Contour tracing with a soft shoreline offset, followed by street-facing parcels.
use super::*;
pub(super) fn distance(p: Vec2, a: Vec2, b: Vec2) -> f32 {
    let d = b - a;
    p.distance(a + d * ((p - a).dot(d) / d.length_squared().max(0.000001)).clamp(0., 1.))
}
fn inside(p: Vec2, poly: &[Vec2]) -> bool {
    let mut cross = false;
    let mut a = poly[poly.len() - 1];
    for &b in poly {
        if (a.y > p.y) != (b.y > p.y) && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x {
            cross = !cross;
        }
        a = b;
    }
    cross
}
pub(super) fn clear(p: Vec2) -> bool {
    permit(p) && !relief::reserved(p.x, p.y) && !plan::on_lane(p.x, p.y)
}
fn permit(p: Vec2) -> bool {
    let (x, z) = (p.x, p.y);
    p.abs().max_element() < EDGE - 6.
        && !plan::on_plot(x, z)
        && !sky_world::airfield_reserve(x,z)
        && !((x - 3690.).abs() < 795. && (z - 20480.).abs() < 1030.)
        && !((x + 8172.).abs() < 475. && (z - 5650.).abs() < 820.)
}
pub(super) fn radius(id: usize) -> f32 {
    let m = &models()[id];
    m.w.hypot(m.d) * 0.5 + 3.
}
fn choose(p: Vec2, style: usize) -> usize {
    let s = (p.x.round() as i32 as u32).wrapping_mul(2654435761)
        ^ (p.y.round() as i32 as u32).wrapping_mul(2246822519);
    let k = (s ^ (s >> 16)) as usize;
    match style {
        0 => k % 8,
        1 => k % 40,
        _ => 40 + k % (models().len() - 40),
    }
}
impl Layer {
    pub(super) fn road_distance(&self, p: Vec2) -> f32 {
        self.roads
            .iter()
            .flat_map(|r| r.windows(2))
            .map(|b| distance(p, b[0], b[1]))
            .fold(f32::INFINITY, f32::min)
    }
    fn land(&self, p: Vec2) -> bool {
        if !clear(p) {
            return false;
        }
        let y = self.bed(p);
        let water = self.level(p);
        y > water + 3.
            && (y - water > 15. || relief::surface(p.x.into(), p.y.into()) as f32 > water + 1.)
    }
    pub(super) fn grade(&self, p: Vec2, r: f32) -> Vec2 {
        let f = |u: Vec2| self.bed(p + r * u) - self.bed(p - r * u);
        Vec2::new(f(Vec2::X), f(Vec2::Y)) / (2. * r)
    }
    fn tangent(&self, p: Vec2, prev: Vec2) -> Vec2 {
        // At the water's edge the wet/dry boundary has priority over the local grade.
        let mut normal = Vec2::ZERO;
        for i in 0..12 {
            let u = Vec2::from_angle(i as f32 * std::f32::consts::TAU / 12.);
            for r in [40., 90., 155.] {
                let q = p + u * r;
                if self.bed(q) <= self.level(q) {
                    normal -= u * (45. / r);
                    break;
                }
            }
        }
        let grade = self.grade(p, 32.);
        let n = if normal.length() > 0.6 {
            normal.normalize() + grade.normalize_or_zero() * 0.48
        } else {
            grade
        };
        let mut dir = if n.length() > 0.009 {
            n.perp().normalize()
        } else {
            Vec2::from_angle(0.54 * (p.x / 220. + p.y / 430.).sin() + 0.28 * (p.y / 107.).cos())
        };
        if dir.dot(prev) < 0. {
            dir = -dir;
        }
        dir
    }
    fn street_ok(&self, a: Vec2, b: Vec2, poly: &[Vec2]) -> bool {
        let delta = b - a;
        let n = (delta.length() / 4.).ceil().max(1.) as usize;
        let normal = delta.normalize_or_zero().perp();
        let mut y = self.bed(a);
        for i in 0..=n {
            let p = a.lerp(b, i as f32 / n as f32);
            let h = self.bed(p);
            if (h - y).abs() > 0.24 * delta.length() / n as f32 + 0.015 {
                return false;
            }
            for q in [p, p + normal * 5., p - normal * 5.] {
                if (!poly.is_empty() && !inside(q, poly))
                    || !self.land(q)
                    || (self.bed(q) - h).abs() > 2.4
                {
                    return false;
                }
            }
            if self
                .lots
                .iter()
                .any(|&(q, _, id)| p.distance(q) < radius(id) + 6.)
            {
                return false;
            }
            y = h;
        }
        true
    }
    fn trace(&self, origin: Vec2, mut prev: Vec2, gap: f32, poly: &[Vec2]) -> Vec<Vec2> {
        let mut p = origin;
        let mut out = vec![p];
        for _ in 0..150 {
            let wish = self.tangent(p, prev);
            let mut best = None;
            for a in [0., 0.12, -0.12, 0.235, -0.235, 0.36, -0.36] {
                let dir = Vec2::from_angle(a).rotate(prev);
                let q = p + dir * 16.;
                let cost = (self.bed(q) - self.bed(p)).abs() * 0.43
                    + (1. - dir.dot(wish)) * 6.
                    + a.abs() * 0.46;
                if best.is_some_and(|(v, _, _)| v <= cost)
                    || self.road_distance(q) < gap * 0.76
                    || out
                        .iter()
                        .rev()
                        .skip(5)
                        .any(|x| q.distance(*x) < gap * 0.74)
                    || !self.street_ok(p, q, poly)
                {
                    continue;
                }
                best = Some((cost, q, dir));
            }
            let Some((_, q, dir)) = best else { break };
            prev = dir;
            p = q;
            out.push(p);
        }
        out
    }
    fn lot(&mut self, p: Vec2, yaw: f32, id: usize, poly: &[Vec2]) -> bool {
        let m = &models()[id];
        let r = radius(id);
        if self.lots.len() >= 1500
            || self.road_distance(p) < m.d * 0.5 + 6.
            || self
                .lots
                .iter()
                .any(|&(q, _, k)| q.distance(p) < r + radius(k))
        {
            return false;
        }
        let axis = Vec2::from_angle(yaw);
        let y = self.bed(p);
        let mut pad = vec![];
        for a in -2..=2 {
            for b in -2..=2 {
                let q = p
                    + axis * (a as f32 * (m.w + 5.) * 0.25)
                    + axis.perp() * (b as f32 * (m.d + 5.) * 0.25);
                if !self.land(q)
                    || (!poly.is_empty() && !inside(q, poly))
                    || (self.bed(q) - y).abs() > 3.6
                    || self.road_distance(q) < 4.6
                {
                    return false;
                }
            }
        }
        let center = (p / 16.).round().as_ivec2();
        let span = (r / 16.).ceil() as i32 + 1;
        for i in -span..=span {
            for j in -span..=span {
                let k = key(center.x + i, center.y + j);
                let q = coord(k);
                let dx = (q - p).dot(axis).abs() - m.w * 0.5;
                let dz = (q - p).dot(axis.perp()).abs() - m.d * 0.5;
                let margin = dx.max(dz);
                if margin > 15.
                    || !self.land(q)
                    || self.road_distance(q) < 9.
                    || (!poly.is_empty() && !inside(q, poly))
                {
                    continue;
                }
                let h = self.post(k);
                if (h - y).abs() > 4.8 {
                    return false;
                }
                pad.push((k, h + (y - h) * ((15. - margin) / 10.).clamp(0., 1.)));
            }
        }
        for (k, h) in pad {
            self.nodes.insert(k, h);
        }
        self.lots.push((p, yaw, id));
        true
    }
    pub(super) fn edit(&mut self, p: Vec2, mode: usize, style: usize) -> bool {
        if !valid(p) {
            return false;
        }
        if mode == 4 {
            let near = self
                .roads
                .iter()
                .flat_map(|r| r.windows(2))
                .min_by(|a, b| distance(p, a[0], a[1]).total_cmp(&distance(p, b[0], b[1])));
            let mut axis = near
                .map(|a| (a[1] - a[0]).normalize())
                .unwrap_or_else(|| self.tangent(p, Vec2::X));
            if near.is_some_and(|a| (a[0] - p).dot(axis.perp()) < 0.) {
                axis = -axis;
            }
            if !self.lot(p, axis.to_angle(), if style>=3 {style-3} else {choose(p, style)}, &[]) {
                return false;
            }
        } else {
            let c = (p / 16.).round().as_ivec2();
            for i in -3..=3 {
                for j in -3..=3 {
                    let k = key(c.x + i, c.y + j);
                    let t = (1. - p.distance(coord(k)) / 48.).max(0.);
                    if t > 0. {
                        self.nodes.insert(
                            k,
                            (self.post(k) + if mode == 2 { 3. * t } else { -3. * t })
                                .clamp(-500., 5900.),
                        );
                    }
                }
            }
        }
        self.focus = p;
        true
    }
    // Multi-source least-cost walk from an entire street to its neighbour.
    // The 16 m lattice is a search graph only. Endpoints snap to survey
    // stations and every smoothed segment is checked again before use.
    fn connect(&self, from: &[Vec2], to: &[Vec2], poly: &[Vec2]) -> Option<Vec<Vec2>> {
        use std::cmp::Reverse;
        use std::collections::BinaryHeap;
        let idx = |p: Vec2| key((p.x / 16.).round() as i32, (p.y / 16.).round() as i32);
        let mut dist = HashMap::<usize, (i32, usize, Vec2)>::new();
        let mut open = BinaryHeap::new();
        let heuristic = |p: Vec2| to.iter().map(|q| p.distance(*q) as i32).min().unwrap();
        for &p in from {
            let center = coord(idx(p));
            for a in -1..=1 {
                for b in -1..=1 {
                    let k = idx(center + Vec2::new(a as f32, b as f32) * 16.);
                    let cost = p.distance(coord(k)) as i32;
                    if cost <= 24
                        && dist.get(&k).map_or(true, |old| cost < old.0)
                        && self.street_ok(p, coord(k), poly)
                    {
                        dist.insert(k, (cost, k, p));
                        open.push(Reverse((cost + heuristic(coord(k)), cost, k)));
                    }
                }
            }
        }
        let mut checks = 0;
        while let Some(Reverse((_, cost, k))) = open.pop() {
            if dist[&k].0 < cost {
                continue;
            }
            checks += 1;
            if checks > 1100 {
                break;
            }
            let p = coord(k);
            let incoming = p - if dist[&k].1 == k {
                dist[&k].2
            } else {
                coord(dist[&k].1)
            };
            let joinable = |q: Vec2| {
                let leg = q - p;
                leg.length() < 29.
                    && (leg.length() < 0.05 || incoming.dot(leg) > 0.)
                    && self.street_ok(p, q, poly)
            };
            if let Some(&goal) = to
                .iter()
                .filter(|&&q| joinable(q))
                .min_by(|a, b| a.distance_squared(p).total_cmp(&b.distance_squared(p)))
            {
                let mut out = vec![goal];
                let mut node = k;
                loop {
                    if coord(node).distance(*out.last().unwrap()) > 0.05 {
                        out.push(coord(node));
                    }
                    let (_, prev, src) = dist[&node];
                    if prev == node {
                        if src.distance(*out.last().unwrap()) > 0.05 {
                            out.push(src);
                        }
                        break;
                    }
                    node = prev;
                }
                // Remove spur segments near the snapped endpoints before rounding corners.
                let mut j = 1;
                while j + 1 < out.len() {
                    if out[j - 1].distance(out[j + 1]) < 36.
                        && self.street_ok(out[j - 1], out[j + 1], poly)
                    {
                        out.remove(j);
                    } else {
                        j += 1;
                    }
                }
                for _ in 0..4 {
                    for i in 1..out.len() - 1 {
                        let v = out[i] * 0.5 + (out[i - 1] + out[i + 1]) * 0.25;
                        if v.distance(out[i - 1]) > 1.
                            && v.distance(out[i + 1]) > 1.
                            && self.street_ok(out[i - 1], v, poly)
                            && self.street_ok(v, out[i + 1], poly)
                        {
                            out[i] = v;
                        }
                    }
                }
                for _ in 0..2 {
                    let mut rounded = vec![out[0]];
                    for j in 1..out.len() - 1 {
                        let a = out[j].lerp(out[j - 1], 0.24);
                        let b = out[j].lerp(out[j + 1], 0.24);
                        if a.distance(b) > 0.15 && self.street_ok(a, b, poly) {
                            rounded.extend([a, b]);
                        } else {
                            rounded.push(out[j]);
                        }
                    }
                    rounded.push(*out.last().unwrap());
                    out = rounded;
                }
                if out.windows(3).all(|s| (s[1] - s[0]).dot(s[2] - s[1]) >= 0.) {
                    return (out.len() > 1).then_some(out);
                }
            }
            for j in [-1, 0, 1] {
                for i in [-1, 0, 1] {
                    if i == 0 && j == 0 {
                        continue;
                    }
                    let q = p + Vec2::new(i as f32, j as f32) * 16.;
                    let next = idx(q);
                    let prev = coord(dist[&k].1);
                    let grade = (self.bed(q) - self.bed(p)).abs();
                    let bend = 1. - (p - prev).normalize_or_zero().dot((q - p).normalize());

                    let w = cost + (p.distance(q) + grade * 3. + bend * 14.) as i32;
                    if dist.get(&next).is_some_and(|x| x.0 <= w) || !self.street_ok(p, q, poly) {
                        continue;
                    }
                    dist.insert(next, (w, k, p));
                    open.push(Reverse((w + heuristic(q), w, next)));
                }
            }
        }
        None
    }
    // Terminal segment alone may enter the destination road's protected strip.
    fn link(&mut self, start: usize) -> bool {
        let from: Vec<_> = self.roads[start..].iter().flatten().copied().collect();
        if from.is_empty() {
            return false;
        }
        let lo = from.iter().copied().reduce(Vec2::min).unwrap() - Vec2::splat(520.);
        let hi = from.iter().copied().reduce(Vec2::max).unwrap() + Vec2::splat(520.);
        let mut candidates = Vec::new();
        let mut add = |a: Vec2, b: Vec2, base: bool| {
            if a.min(b).cmpgt(hi).any() || a.max(b).cmplt(lo).any() {
                return;
            }
            let d = b - a;
            if d.length() < 0.1 {
                return;
            }
            let n = (d.length() / 16.).ceil() as usize;
            for i in 0..=n {
                let q = a.lerp(b, i as f32 / n as f32);
                let dist = from
                    .iter()
                    .map(|p| p.distance(q))
                    .fold(f32::INFINITY, f32::min);
                if dist > 12. && dist < 510. {
                    candidates.push((dist, q, d.normalize().perp(), base))
                }
            }
        };
        for r in &self.roads[..start] {
            for s in r.windows(2) {
                add(s[0], s[1], false);
            }
        }
        for r in plan::lanes() {
            for s in r.windows(2) {
                add(Vec2::from_array(s[0]), Vec2::from_array(s[1]), true);
            }
        }
        for r in &crate::traffic::fleet().roads {
            for s in r.windows(2) {
                let xz = |p: glam::Vec3| Vec2::new(p.x, p.z);
                if (s[0].y - self.bed(xz(s[0]))).abs() < 3. {
                    add(xz(s[0]), xz(s[1]), true);
                }
            }
        }
        candidates.sort_by(|a, b| a.0.total_cmp(&b.0));
        let mut tried = Vec::<Vec2>::new();
        let mut goals = Vec::new();
        let mut tails = Vec::new();
        for (_, q, normal, base) in candidates {
            if tried.len() >= 100 {
                break;
            }
            if tried.iter().any(|p| p.distance(q) < 9.) {
                continue;
            }
            tried.push(q);
            if !base {
                goals.push(q);
                tails.push(q);
                continue;
            }
            for sign in [-1., 1.] {
                let dir = normal * sign;
                for n in [12., 20., 28.] {
                    let p = q + dir * n;
                    if !self.street_ok(p, p, &[]) {
                        continue;
                    }
                    let allowed = (0..=n as i32).all(|i| {
                        let u = q + dir * i as f32;
                        let h = self.bed(u);
                        (h - self.bed(u + dir)).abs() < 0.25
                            && [-4., 0., 4.].iter().all(|&w| {
                                let v = u + dir.perp() * w;
                                permit(v)
                                    && self.bed(v) > self.level(v) + 0.6
                                    && (h - self.bed(v)).abs() < 1.8
                                    && (i < 17 || clear(v))
                                    && self.lots.iter().all(|&(x, _, k)| x.distance(v) > radius(k))
                            })
                    });
                    if allowed {
                        goals.push(p);
                        tails.push(q);
                    }
                    break;
                }
            }
        }
        for (g, t) in goals.chunks(24).zip(tails.chunks(24)).take(5) {
            if let Some(mut r) = self.connect(&from, g, &[]) {
                let Some(j) = g.iter().position(|p| *p == r[0]) else {
                    continue;
                };
                if t[j] != r[0] {
                    if (r[1] - r[0]).dot(r[0] - t[j]) < 0. {
                        continue;
                    }
                    r.insert(0, t[j]);
                }
                if r.windows(2).map(|b| b[0].distance(b[1])).sum::<f32>() > 680. {
                    continue;
                }
                self.links.push(self.roads.len());
                self.roads.push(r);
                return true;
            }
        }
        false
    }
    pub(super) fn reconnect(&mut self) -> bool {
        if self.roads.is_empty() {
            return false;
        }
        let start = self.roads.len();
        let ok = self.link(0);
        if ok
            && self
                .links
                .iter()
                .any(|&i| i < start && self.roads[i][0].distance(self.roads[start][0]) < 16.)
        {
            self.links.pop();
            self.roads.pop();
            return false;
        }
        ok
    }

    fn prepare(&mut self, min: Vec2, max: Vec2, poly: &[Vec2]) {
        // A bounded cut/fill pass relieves high frequency ripples without moving
        // the waterline. Existing parcels, roads and polygon edges stay fixed.
        let low = (min / 16.).ceil().as_ivec2();
        let high = (max / 16.).floor().as_ivec2();
        let mut posts = vec![];
        if (max.x - min.x) * (max.y - min.y) > 9000000. {
            return;
        }
        for j in low.y..=high.y {
            for i in low.x..=high.x {
                let k = key(i, j);
                let p = coord(k);
                if clear(p)
                    && inside(p, poly)
                    && self.post(k) > self.level(p) + 9.
                    && self.grade(p, 16.).length() < 0.64
                    && self.road_distance(p) > 15.
                    && !self
                        .lots
                        .iter()
                        .any(|&(q, _, id)| q.distance(p) < radius(id) + 13.)
                    && [Vec2::X, -Vec2::X, Vec2::Y, -Vec2::Y]
                        .iter()
                        .all(|&v| inside(p + v * 17., poly) && self.land(p + v * 17.))
                {
                    posts.push((k, self.post(k)));
                }
            }
        }
        for _ in 0..5 {
            let mut change = Vec::new();
            for &(k, old) in &posts {
                let h = (self.post(k) * 4.
                    + self.post(k - 1)
                    + self.post(k + 1)
                    + self.post(k - N)
                    + self.post(k + N))
                    * 0.125;
                change.push((k, h.clamp(old - 4., old + 4.)));
            }
            self.nodes.extend(change);
        }
    }
    pub(super) fn plan(&mut self, poly: &[Vec2], density: usize, style: usize) -> bool {
        self.district(poly, density, style, false)
    }
    pub(super) fn district(
        &mut self,
        poly: &[Vec2],
        density: usize,
        style: usize,
        link: bool,
    ) -> bool {
        if poly.len() < 3 || poly.len() > 4096 || !poly.iter().copied().all(valid) {
            return false;
        }
        let min = poly.iter().copied().reduce(Vec2::min).unwrap();
        let max = poly.iter().copied().reduce(Vec2::max).unwrap();
        let gap = [138., 100., 77.][density] + if style == 2 { 42. } else { 0. };
        let existing = self.nodes.clone();
        self.prepare(min, max, poly);
        let mut seeds = Vec::new();
        // Adaptive scouting, then continuous contour tracing. Scouts are not parcels.
        let step = ((max - min).max_element() / 62.).max(32.);
        let center = (min + max) * 0.5;
        for i in 0..=((max.x - min.x) / step) as usize {
            for j in 0..=((max.y - min.y) / step) as usize {
                let p = min + step * Vec2::new(i as f32 + 0.37, j as f32 + 0.53);
                if inside(p, poly) && self.land(p) {
                    let h = self.bed(p) - self.level(p);
                    let score = self.grade(p, 18.).length() * 250.
                        + (h - 17.).abs().min(90.) * 0.45
                        + p.distance(center) * 0.035;
                    seeds.push((score, p));
                }
            }
        }
        seeds.sort_by(|a, b| a.0.total_cmp(&b.0));
        let start = self.roads.len();
        let first = self.lots.len();
        let mut length = 0.;
        for (_, p) in seeds {
            if self.road_distance(p) < gap {
                continue;
            }
            let dir = self.tangent(p, Vec2::X);
            let mut r = self.trace(p, -dir, gap, poly);
            r.reverse();
            r.pop();
            let f = self.trace(p, dir, gap, poly);
            if f.iter()
                .skip(1)
                .any(|q| r.iter().rev().skip(5).any(|v| q.distance(*v) < gap * 0.7))
            {
                continue;
            }
            r.extend(f);
            if r.len() < 6 {
                continue;
            }
            length += 16. * (r.len() - 1) as f32;
            self.roads.push(r);
            if length > 10500. {
                break;
            }
        }
        // Build a connected district. A steep isolated bench is left untouched.
        let mut roads = self.roads.split_off(start);
        roads.sort_by_key(|r| std::cmp::Reverse(r.len()));
        if roads.is_empty() {
            return false;
        }
        let mut linked = vec![roads.remove(0)];
        let mut joins = Vec::new();
        let mut failed = HashSet::new();
        let mut tries = 0;
        while !roads.is_empty() && tries < 54 {
            let mut best = None;
            for (idx, a) in roads.iter().enumerate() {
                for (j, b) in linked.iter().enumerate() {
                    if failed.contains(&(a[0].x.to_bits(), a[0].y.to_bits(), j)) {
                        continue;
                    }
                    let d = a
                        .iter()
                        .flat_map(|p| b.iter().map(move |q| p.distance(*q)))
                        .fold(f32::INFINITY, f32::min);
                    if d < 430. && best.map_or(true, |(v, _, _)| d < v) {
                        best = Some((d, idx, j));
                    }
                }
            }
            let Some((_, idx, j)) = best else { break };
            tries += 1;
            if let Some(path) = self
                .connect(&roads[idx], &linked[j], poly)
                .or_else(|| self.connect(&linked[j], &roads[idx], poly))
            {
                joins.push(path);
                linked.push(roads.remove(idx));
            } else {
                failed.insert((roads[idx][0].x.to_bits(), roads[idx][0].y.to_bits(), j));
            }
        }
        self.roads.extend(linked);
        let end = self.roads.len();
        self.roads.extend(joins);
        if link {
            self.link(start);
        }
        'streets: for i in start..end {
            let road = self.roads[i].clone();
            for sign in [-1., 1.] {
                let mut next = if sign > 0. { 12. } else { 22. };
                for (j, b) in road.windows(2).enumerate() {
                    let dist = j as f32 * 16.;
                    if dist + 16. < next {
                        continue;
                    }
                    let t = ((next - dist) / 16.).clamp(0., 1.);
                    let q = b[0].lerp(b[1], t);
                    let axis = (b[1] - b[0]).normalize() * sign;
                    let id = choose(q + axis * 3., style);
                    let m = &models()[id];
                    let p = q - axis.perp() * (m.d * 0.5 + 10.);
                    if self.lot(p, axis.to_angle(), id, poly) {
                        next = dist + 16. * t + 2. * radius(id) + [36., 16., 3.][density];
                    } else {
                        next = dist + 21.;
                    }
                    if self.lots.len() - first >= if style == 2 { 64 } else { 420 } {
                        break 'streets;
                    }
                }
            }
        }
        if self.lots.len() == first {
            return false;
        }
        // Keep smoothing local to actual construction corridors.
        let changed: Vec<_> = self
            .nodes
            .keys()
            .copied()
            .filter(|k| {
                !existing.contains_key(k)
                    && self.road_distance(coord(*k)) > 32.
                    && !self.lots[first..]
                        .iter()
                        .any(|&(p, _, id)| p.distance(coord(*k)) < radius(id) + 20.)
            })
            .collect();
        for k in changed {
            self.nodes.remove(&k);
        }
        // Don't leak smoothing into a previous brush stroke outside the corridor.
        for (k, y) in existing {
            if self.road_distance(coord(k)) > 32.
                && !self.lots[first..]
                    .iter()
                    .any(|&(p, _, id)| p.distance(coord(k)) < radius(id) + 20.)
            {
                self.nodes.insert(k, y);
            }
        }
        self.focus = self.lots[first..]
            .iter()
            .min_by(|a, b| a.0.distance(center).total_cmp(&b.0.distance(center)))
            .unwrap()
            .0;
        true
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn west_bay() {
        let center = Vec2::new(-1200., 3100.);
        let poly = [
            (-620., -255.),
            (-310., -409.),
            (150., -402.),
            (511., -246.),
            (660., 102.),
            (375., 478.),
            (-180., 566.),
            (-575., 365.),
        ]
        .map(|(x, z)| center + Vec2::new(x, z));
        for style in 0..=2 {
            let mut l = Layer::default();
            let ok = l.plan(&poly, 2, style);
            eprintln!(
                "WestBay style {style} roads {} parcels {} posts {} focus {:?}",
                l.roads.len(),
                l.lots.len(),
                l.nodes.len(),
                l.focus
            );
            assert!(ok && !l.roads.is_empty());
            let v = l.encode();
            assert_eq!(Layer::decode(&v).unwrap().encode(), v);
            assert!(Layer::decode(&v[..v.len() - 1]).is_none());
            for &(p, _, _) in &l.lots {
                assert!(inside(p, &poly) && l.land(p));
            }
            let mut seen = vec![false; l.roads.len()];
            seen[0] = true;
            for _ in 0..seen.len() {
                for (i, a) in l.roads.iter().enumerate() {
                    if seen[i] {
                        for (j, b) in l.roads.iter().enumerate() {
                            if b.iter().any(|p| a.contains(p)) {
                                seen[j] = true;
                            }
                        }
                    }
                }
            }
            assert!(seen.iter().all(|&t| t));
            for path in &l.roads {
                assert!(path
                    .windows(3)
                    .all(|q| (q[1] - q[0]).dot(q[2] - q[1]) >= 0.));
                for b in path.windows(2) {
                    for i in 0..=16 {
                        let p = b[0].lerp(b[1], i as f32 / 16.);
                        assert!(inside(p, &poly) && l.land(p));
                    }
                }
            }
        }
    }
}

#[cfg(test)]
#[test]
fn shoreline_and_edges() {
    let mut l = Layer::default();
    let p = Vec2::new(-23700., -23700.);
    let poly = [
        p,
        p + Vec2::X * 512.,
        p + Vec2::splat(512.),
        p + Vec2::Y * 512.,
    ];
    assert!(!l.plan(&poly, 1, 1));
    assert!(l.lots.is_empty());
    for p in [
        Vec2::splat(EDGE),
        Vec2::splat(-EDGE),
        Vec2::new(7800., -8200.),
        Vec2::new(0., 22000.),
    ] {
        assert!(l.bed(p).is_finite());
    }
    assert!(l.edit(Vec2::new(9000., -7024.), 2, 0));
    let saved = l.encode();
    assert_eq!(Layer::decode(&saved).unwrap().encode(), saved);
    assert!(!l.edit(Vec2::new(1160., 6200.), 4, 2));
}
#[cfg(test)]
#[test]
fn coast_survey() {
    let mut l = Layer::default();
    let poly = [(-500., -450.), (450., -450.), (450., 450.), (-500., 450.)]
        .map(|(x, z)| Vec2::new(3456. + x, 19500. + z));
    assert!(l.plan(&poly, 2, 1));
    let mut n = 0;
    let mut k = 0;
    for p in l.roads.iter().flatten() {
        n += 1;
        if (0..16).any(|i| {
            let q = *p + Vec2::from_angle(i as f32 * std::f32::consts::TAU / 16.) * 122.;
            l.bed(q) <= l.level(q)
        }) {
            k += 1;
        }
    }
    assert!(k * 2 > n && n > 35 && l.lots.len() >= 25);
    for &(p, yaw, id) in &l.lots {
        let front = p + Vec2::from_angle(yaw).perp() * (models()[id].d * 0.5 + 10.);
        assert!(l.land(p) && inside(p, &poly) && l.road_distance(front) < 0.05);
    }
    for r in &l.roads {
        for pair in r.windows(2) {
            let normal = (pair[1] - pair[0]).normalize().perp();
            for j in 0..=16 {
                let p = pair[0].lerp(pair[1], j as f32 / 16.);
                for side in [-4., 0., 4.] {
                    let q = p + normal * side;
                    assert!(inside(q, &poly) && l.land(q));
                }
            }
        }
    }
}
#[cfg(test)]
#[test]
fn links_survey() {
    let mut found = 0;
    for (x, z) in [
        (2300., -4900.),
        (2150., -1500.),
        (1250., -5000.),
        (3456., 19500.),
    ] {
        let mut l = Layer::default();
        let poly = [(-500., -450.), (450., -450.), (450., 450.), (-500., 450.)]
            .map(|(a, b)| Vec2::new(x + a, z + b));
        if l.district(&poly, 2, 1, true) {
            eprintln!("link {x} {z} {} {}", l.links.len(), l.lots.len());
            if !l.links.is_empty() {
                found += 1;
                let id = l.links[0];
                let path = &l.roads[id];
                assert!(l.roads[..id]
                    .iter()
                    .any(|r| r.contains(path.last().unwrap())));
                for &p in path {
                    assert!(l.bed(p) > l.level(p));
                }
                assert_eq!(Layer::decode(&l.encode()).unwrap().links, l.links);
            }
        }
    }
    assert!(found > 0);
}
