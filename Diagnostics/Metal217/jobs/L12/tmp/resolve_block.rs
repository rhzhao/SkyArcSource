impl Revision {
    pub(crate) fn resolve(&self, city: &Mesh) -> Result<Plan, String> {
        self.resolve_with(city, &[])
    }
    /// L12: `pages` are the decoded district pages (read only). Only
    /// `Target::Lit` reads them; every other target behaves as before.
    pub(crate) fn resolve_with(&self, city: &Mesh, pages: &[Mesh]) -> Result<Plan, String> {
        let mut plan = Plan { id: self.id, ..Default::default() };
        let mut taken: Vec<OBox> = vec![];
        let views = &self.views[..];
        for op in self.ops.iter().cloned() {
            match op {
                Op::Tower { label, near, along, size } => {
                    if size.min_element() < 3. || size.max_element() > 600. {
                        return Err(format!("{label}: tower size {size:?} outside shell limits"));
                    }
                    let b0 = OBox {
                        c: Vec3::new(near.x, 0., near.z),
                        e: size * 0.5,
                        a: Vec2::X,
                    };
                    let step = size.x.max(size.z) + 24.;
                    let (b, lo) = search(city, &taken, b0, along, step, None, false)
                        .ok_or_else(|| format!("{label}: no dry free site near {near:?}"))?;
                    let base = lo - 2.;
                    let b = OBox { c: Vec3::new(b.c.x, base + size.y * 0.5, b.c.z), ..b };
                    taken.push(b);
                    plan.towers.push(Placed { label, b, base, height: size.y, lit: false });
                }
                Op::LitTower { label, near, along, size } => {
                    if size.min_element() < 3. || size.max_element() > 600. {
                        return Err(format!("{label}: tower size {size:?} outside shell limits"));
                    }
                    let b0 = OBox { c: Vec3::new(near.x, 0., near.z), e: size * 0.5, a: Vec2::X };
                    // Room for the two foot lamps outside the walls.
                    let step = size.x.max(size.z) + 24.;
                    let (b, lo) = search(city, &taken, b0, along, step, None, false)
                        .ok_or_else(|| format!("{label}: no dry free site near {near:?}"))?;
                    let base = lo - 2.;
                    let b = OBox { c: Vec3::new(b.c.x, base + size.y * 0.5, b.c.z), ..b };
                    taken.push(b);
                    plan.towers.push(Placed { label, b, base, height: size.y, lit: true });
                }
                Op::Swap { label, a, radius } => {
                    plan.swap(city, pages, views, &mut taken, label, a, radius, None)?;
                }
                Op::SwapOr { label, a, radius, fallback } => {
                    plan.swap(city, pages, views, &mut taken, label, a, radius, Some(fallback))?;
                }
                Op::BeaconsOnly { label, target } | Op::LampsOnly { label, target } | Op::Relight { label, target } => {
                    let index = plan.take(city, pages, views, label, target)?;
                    if plan.lights_only.iter().any(|e| e.index == index) {
                        return Err(format!("{label}: shell {index} already has a light edit"));
                    }
                    let beacons = matches!(op, Op::BeaconsOnly { .. });
                    let relight = matches!(op, Op::Relight { .. });
                    let lit = matches!(target, Target::Lit { .. });
                    if relight && !lit {
                        return Err(format!("{label}: relight needs a Lit target"));
                    }
                    plan.picks.push((label, index));
                    let b = OBox::of(&city.shells[index]);
                    let owned = (lit && !beacons).then(|| plan.lit.as_ref().map(|p| p.lamps.clone()).unwrap_or_default());
                    let relight = if relight { plan.relight_lamps(&b) } else { vec![] };
                    plan.lights_only.push(LightEdit { label, index, b, beacons, hits: 0, owned, relight });
                }
                Op::Remove { label, target } => {
                    let index = plan.take(city, pages, views, label, target)?;
                    let b = OBox::of(&city.shells[index]);
                    taken.push(b);
                    let mut cut = Cut::new(label, index, b, None);
                    plan.mark(&mut cut, target);
                    plan.cuts.push(cut);
                }
                Op::Move { label, target, along } => {
                    let index = plan.take(city, pages, views, label, target)?;
                    let b = OBox::of(&city.shells[index]);
                    let mut avoid = taken.clone();
                    avoid.push(b);
                    let step = 2. * b.radius() + 16.;
                    let (dest, lo) = search(city, &avoid, b, along, step, Some(index), true)
                        .ok_or_else(|| format!("{label}: no dry free destination for shell {index}"))?;
                    let src = b.corners().map(ground).into_iter().fold(f32::INFINITY, f32::min);
                    let by = Vec3::new(dest.c.x - b.c.x, lo - src, dest.c.z - b.c.z);
                    taken.push(b);
                    taken.push(b.shifted(by));
                    let mut cut = Cut::new(label, index, b, Some(by));
                    plan.mark(&mut cut, target);
                    plan.cuts.push(cut);
                }
            }
        }
        Ok(plan)
    }
}
impl Cut {
    fn new(label: &'static str, index: usize, b: OBox, by: Option<Vec3>) -> Self {
        Self {
            label,
            index,
            b,
            by,
            removed: 0,
            lo: Vec3::splat(f32::INFINITY),
            hi: Vec3::splat(f32::NEG_INFINITY),
            lit: false,
            need_beacon: false,
            beacons: 0,
            own_lamps: None,
        }
    }
}
impl Plan {
    fn claim(&self, city: &Mesh, label: &str, target: Target) -> Result<usize, String> {
        let index = pick(city, target).ok_or_else(|| format!("{label}: no building matches {target:?}"))?;
        if self.cuts.iter().any(|c| c.index == index) {
            return Err(format!("{label}: shell {index} is already edited in this revision"));
        }
        Ok(index)
    }
    /// L12: `claim`, with `Target::Lit` resolved once per revision.
    fn take(&mut self, city: &Mesh, pages: &[Mesh], views: &[LitView], label: &str, target: Target) -> Result<usize, String> {
        let Target::Lit { radius } = target else {
            return self.claim(city, label, target);
        };
        if self.lit.is_none() {
            if self.owner.is_empty() {
                self.owner = frontage_owners(city);
            }
            let (pick, lines) = survey_lit(city, pages, views, radius, &self.owner).map_err(|e| format!("{label}: {e}"))?;
            for line in lines {
                self.lit_lines.push(format!("{},lit-survey,{label},{},-,-,-,-,-,-,-", self.id, line.replace(',', ";")));
            }
            self.lit_lines.push(format!(
                "{},lit-pick,{label},shell#{} view={} shot={},{},{},-,-,{},px={:.0} sole={},lamps={} seen={} walls={} classes={:?}",
                self.id,
                pick.shell,
                pick.view,
                pick.shot,
                v3(pick.lo),
                v3(pick.hi),
                pick.tris,
                pick.px,
                pick.sole,
                pick.lamps.iter().map(|k| k.to_string()).collect::<Vec<_>>().join("+"),
                pick.seen.iter().map(|k| k.to_string()).collect::<Vec<_>>().join("+"),
                pick.walls,
                pick.blas_classes
            ));
            self.lit = Some(pick);
        }
        let index = self.lit.as_ref().map_or(usize::MAX, |p| p.shell);
        if self.cuts.iter().any(|c| c.index == index) {
            return Err(format!("{label}: shell {index} is already edited in this revision"));
        }
        Ok(index)
    }
    /// LIGHT09 beacon cuts keep their rule; L12 lit cuts own frontage lamps.
    fn mark(&mut self, cut: &mut Cut, target: Target) {
        match target {
            Target::Beacon { .. } => {
                cut.lit = true;
                cut.need_beacon = true;
            }
            Target::Lit { .. } => {
                cut.lit = true;
                cut.own_lamps = Some(self.owned_by(cut.index));
            }
            _ => return,
        }
        self.picks.push((cut.label, cut.index));
    }
    /// L12: frontage lamps of shell `i` (empty before any `Lit` survey).
    fn owned_by(&self, i: usize) -> Vec<usize> {
        (0..self.owner.len()).filter(|&k| self.owner[k] == Some(i)).collect()
    }
    /// L12: two new 6 m lamps, 5 m in front of the lit wall, ±10 m from its
    /// centre (one centred lamp on a short wall), at the old street level.
    fn relight_lamps(&self, b: &OBox) -> Vec<Vec4> {
        let Some(p) = &self.lit else { return vec![] };
        let along = Vec2::new(-p.face.y, p.face.x);
        let depth = if p.face.dot(b.a).abs() > 0.5 { b.e.x } else { b.e.z };
        let centre = Vec2::new(b.c.x, b.c.z) + p.face * (depth + 5.);
        let off = (b.half_wall(p.face) - 3.).min(10.);
        let spots: Vec<f32> = if off < 2. { vec![0.] } else { vec![-off, off] };
        spots
            .into_iter()
            .map(|s| {
                let q = centre + along * s;
                Vec4::new(q.x, p.street + 6., q.y, p.street)
            })
            .collect()
    }
    /// LIGHT09 `Swap` (no proof, same error) and L12 `SwapOr` (proof lines,
    /// optional chain substitute). Lit cuts carry their frontage lamps.
    #[allow(clippy::too_many_arguments)]
    fn swap(
        &mut self,
        city: &Mesh,
        pages: &[Mesh],
        views: &[LitView],
        taken: &mut Vec<OBox>,
        label: &'static str,
        a: Target,
        radius: f32,
        proof: Option<bool>,
    ) -> Result<(), String> {
        let ia = self.take(city, pages, views, label, a)?;
        let ba = OBox::of(&city.shells[ia]);
        let beacon_rule = matches!(a, Target::Beacon { .. });
        let lit = beacon_rule || matches!(a, Target::Lit { .. });
        let flat = |o: &OBox| Vec2::new(o.c.x - ba.c.x, o.c.z - ba.c.z).length();
        // shells, not edited, footprint ratio, distance band, beacon-free,
        // sites untaken, `a` fits at the partner, partner fits at `a`.
        let mut n = [0usize; 8];
        let mut why: Vec<(f32, usize, String)> = vec![];
        let mut order: Vec<usize> = vec![];
        for j in 0..city.shells.len() {
            n[0] += 1;
            if j == ia || self.cuts.iter().any(|c| c.index == j) {
                continue;
            }
            n[1] += 1;
            let o = OBox::of(&city.shells[j]);
            let (r, d) = (o.radius() / ba.radius(), flat(&o));
            if !(0.75..=1.33).contains(&r) {
                if d <= radius.min(250.) {
                    why.push((d, j, format!("footprint-ratio {r:.2}")));
                }
                continue;
            }
            n[2] += 1;
            if d < ba.radius() + o.radius() + 10. || d > radius {
                if d <= radius {
                    why.push((d, j, format!("too-close {d:.0}m")));
                }
                continue;
            }
            n[3] += 1;
            order.push(j);
        }
        order.sort_by(|&x, &y| {
            flat(&OBox::of(&city.shells[x]))
                .total_cmp(&flat(&OBox::of(&city.shells[y])))
                .then(x.cmp(&y))
        });
        let mut found: Option<(usize, OBox, Vec3, Vec3)> = None;
        let mut chain: Option<(usize, OBox, Vec3)> = None;
        for &j in &order {
            let bb = OBox::of(&city.shells[j]);
            let d = flat(&bb);
            // A beacon partner must not carry a beacon of its own (LIGHT09).
            if beacon_rule && city.lights.iter().any(|l| bb.owns_light(beacon_at(l))) {
                why.push((d, j, "owns-beacon".into()));
                continue;
            }
            n[4] += 1;
            let dv = Vec3::new(bb.c.x - ba.c.x, 0., bb.c.z - ba.c.z);
            let (to_b, to_a) = (ba.shifted(dv), bb.shifted(-dv));
            if taken.iter().any(|t| t.overlaps(&to_b, 1.) || t.overlaps(&to_a, 1.)) {
                why.push((d, j, "site-taken".into()));
                continue;
            }
            n[5] += 1;
            let there = fits_why(city, &to_b, &[ia, j]);
            let here = fits_why(city, &to_a, &[ia, j]);
            n[6] += usize::from(there.is_ok());
            n[7] += usize::from(here.is_ok());
            if let (Ok(lo_b), Ok(lo_a)) = (&there, &here) {
                found = Some((j, bb, Vec3::new(dv.x, lo_b - lowest(&ba), dv.z), Vec3::new(-dv.x, lo_a - lowest(&bb), -dv.z)));
                break;
            }
            if let (None, Ok(lo_a)) = (&chain, &here) {
                chain = Some((j, bb, Vec3::new(-dv.x, lo_a - lowest(&bb), -dv.z)));
            }
            let text = |r: &Result<f32, String>| r.as_ref().map_or_else(|e| e.clone(), |_| "ok".to_string());
            why.push((d, j, format!("a-at-partner:{} partner-at-a:{}", text(&there), text(&here))));
        }
        why.sort_by(|x, y| x.0.total_cmp(&y.0).then(x.1.cmp(&y.1)));
        let summary = format!(
            "shells={} other={} ratio={} band={} beacon-free={} untaken={} a-fits-there={} partner-fits-here={}",
            n[0], n[1], n[2], n[3], n[4], n[5], n[6], n[7]
        );
        if proof.is_some() {
            self.lit_lines.push(format!("{},swap-proof,{label},shell#{ia},-,-,-,-,-,{summary},radius={radius}", self.id));
            for (d, j, w) in why.iter().take(10) {
                self.lit_lines.push(format!("{},swap-reject,{label},shell#{j},-,-,-,-,{d:.0}m,{},-", self.id, w.replace(',', ";")));
            }
        }
        let own = |plan: &Plan, i: usize| if matches!(a, Target::Lit { .. }) { Some(plan.owned_by(i)) } else { None };
        let (j, bb, by_a, by_b) = match (found, chain, proof) {
            (Some(f), _, _) => f,
            (None, Some((j, bb, by_b)), Some(true)) => {
                // Chain substitute: `a` to the first free dry site (searched
                // towards the partner), the partner onto `a`'s old site.
                let mut avoid = taken.clone();
                avoid.extend([ba, bb, bb.shifted(by_b)]);
                let along = Vec3::new(bb.c.x - ba.c.x, 0., bb.c.z - ba.c.z);
                let step = 2. * ba.radius() + 16.;
                let (dest, lo) = search(city, &avoid, ba, along, step, Some(ia), true).ok_or_else(|| {
                    format!("{label}: no exchange partner and no free site for shell {ia} within the search: {summary}")
                })?;
                self.substitute = Some("chain");
                self.lit_lines.push(format!(
                    "{},swap-substitute,{label},chain shell#{ia}->free site; shell#{j}->site of #{ia},-,-,-,-,-,{summary},-",
                    self.id
                ));
                (j, bb, Vec3::new(dest.c.x - ba.c.x, lo - lowest(&ba), dest.c.z - ba.c.z), by_b)
            }
            _ => {
                let extra = if proof.is_some() { format!(": {summary}") } else { String::new() };
                return Err(format!("{label}: no exchange partner within {radius} m of shell {ia}{extra}"));
            }
        };
        for b in [ba, bb, ba.shifted(by_a), bb.shifted(by_b)] {
            taken.push(b);
        }
        let mut first = Cut::new(label, ia, ba, Some(by_a));
        first.lit = lit;
        first.need_beacon = beacon_rule;
        first.own_lamps = own(self, ia);
        let mut second = Cut::new(label, j, bb, Some(by_b));
        second.lit = lit;
        second.own_lamps = own(self, j);
        self.picks.push((label, ia));
        self.picks.push((label, j));
        self.cuts.push(first);
        self.cuts.push(second);
        Ok(())
    }
