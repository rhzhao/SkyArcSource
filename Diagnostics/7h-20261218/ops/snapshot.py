from pathlib import Path
p=Path('graphics/src/world/proxy.rs')
s=p.read_text()
def sub(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
sub('    Material(u64),','''    /// Opaque albedo only. Coverage and per-face boundaries are unchanged.
    Tint(u64),
    /// General material edits can change opacity, cutouts and surface groups.
    Material(u64),''')
sub('    sun: [f32; 3],\n    reach:', '    sun: [f32; 3],\n    sun_revision: u64,\n    reach:')
sub('    pub change: u64,\n    pub items:', '''    pub change: u64,
    pub sun: [f32; 3],
    pub sun_revision: u64,
    pub items:''')
sub('removed: HashSet::new(), sun, reach', 'removed: HashSet::new(), sun, sun_revision: 0, reach')
sub('            Change::Material(id) => {', '''            Change::Material(id) => {
                // A changed cutout can alter silhouettes and the underlying
                // acceleration geometry, even when bounds themselves are fixed.
                let Some(e) = self.objects.get_mut(&id) else { return imp };
                imp.old_revision.insert(id, e.revision);
                e.revision += 1;
                e.proxy = None;
                e.states.clear();
                imp.invalidated.push(id);
                (Some(id), Some(e.obj.bounds), Some(e.obj.bounds))
            }
            Change::Tint(id) => {''')
sub('                self.sun = d;', '                self.sun = d;\n                self.sun_revision = self.change;')
sub('            let traced_full = tiers.iter().any(|(eff, t)| eff.traced() && *t != Tier::Proxy);\n            if traced_full {\n                for (eff, t) in tiers.iter_mut() {\n                    if eff.traced() {\n                        *t = Tier::Full;\n                    }\n                }\n            }','''            // A below-horizon sun does not launch shadow rays. An inactive
            // channel must not force the two remaining consumers back to Full.
            let direction_ok = self.sun.iter().all(|x| x.is_finite())
                && self.sun.iter().any(|v| *v != 0.) && self.sun[1].abs() <= 1.;
            let traced_full = !direction_ok || tiers.iter().any(|(eff, t)| {
                eff.traced() && (*eff != Effect::Shadow || self.sun[1] > 0.) && *t != Tier::Proxy
            });
            for (eff, t) in tiers.iter_mut() {
                if eff.traced() {
                    *t = if traced_full { Tier::Full } else { Tier::Proxy };
                }
            }''')
sub('Snapshot { id: self.snapshot, change: self.change, items }','''Snapshot { id: self.snapshot, change: self.change,
            sun: self.sun, sun_revision: self.sun_revision, items }''')
p.write_text(s)
for name in ['scenario.rs','metal/probe.rs','oracle/oracle.rs']:
    p=Path('bench/render020/proxy')/name
    s=p.read_text().replace('Change::Material(', 'Change::Tint(')
    if name != 'scenario.rs':
        sub('            Change::Tint(id) => self.authored','            Change::Tint(id) | Change::Material(id) => self.authored')
    if 'probe' in name:
        sub('            assert_eq!(snap.change, self.reg.change_id());','''            assert_eq!(snap.change, self.reg.change_id());
            assert_eq!(snap.sun, self.sun);
            assert!(snap.sun_revision <= snap.change);
            let variant_sun = unit(snap.sun.map(f64::from));''')
        sub('let dynamic = evaluate(&mut self.gpu, &self.variants[&bits].0, &soup, sun);','let dynamic = evaluate(&mut self.gpu, &self.variants[&bits].0, &soup, variant_sun);')
        sub('    fn replay(&mut self, name: &str, snap: &Snapshot) {\n        let sun = unit(self.sun.map(f64::from));','''    fn replay(&mut self, name: &str, snap: &Snapshot, recorded: &[Obs; 9]) {
        let sun = unit(snap.sun.map(f64::from));''')
        sub('        assert_eq!((raster.raster().id, e.obs[0].id), (TOWER, TOWER));','''        assert_eq!((raster.raster().id, e.obs[0].id), (TOWER, TOWER));
        for (k,(actual,expected)) in e.obs.iter().zip(recorded.iter()).enumerate() {
            assert!(actual.agrees(*expected),"{name}: {:?} relit with a different snapshot",KEYS[k]);
        }
        println!("REPLAY {name} old_sun_rev={} now={:?} snapshot_sun={:?} probes={}", snap.sun_revision, self.sun,snap.sun,recorded.len());''')
        sub('        w.change("pending-before-delete", height(101.));','''        let recorded = w.last.as_ref().unwrap().0.obs;
        w.change("pending-before-delete", height(101.));''')
        sub('w.replay("held-before-delete", &held);','w.replay("held-before-delete", &held, &recorded);')
        sub('        w.change("rotate-low", Change::Sun(direction(DUSK)));','''        let low = w.change("rotate-low", Change::Sun(direction(DUSK)));
        assert_ne!(held.sun_revision, low.sun_revision);
        assert_ne!(held.sun, low.sun);
        w.replay("held-after-rotation", &held, &recorded);''')
        sub('        w.change("restore-sun", Change::Sun(direction(DAY)));','''        w.replay("held-after-twilight", &held, &recorded);
        w.change("restore-sun", Change::Sun(direction(DAY)));''')
    p.write_text(s)
