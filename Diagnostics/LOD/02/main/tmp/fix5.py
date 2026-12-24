import re
def sub(path, pairs):
    s=open(path).read()
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:70])
        s=s.replace(a,b)
    open(path,'w').write(s)
K='kit/sky-lod/src/'; E='engine/graphics/src/apple/'
sub(K+'footprint.rs',[
('''    /// 1 on the way to the target, smaller each time it was overshot.
    ease: f32,
    above: bool,
}
impl Governor {''','''    /// 1 on the way to the target, half as much each time it was overshot.
    /// Below `REST` it stands still.
    ease: f32,
    above: bool,
    /// Frames since the target was last crossed, or since standing still.
    calm: u32,
    /// How far off it was when it came to rest.
    held: f32,
}
const REST: f32 = 0.05;
impl Governor {'''),
('ease: 1., above: false }','ease: 1., above: false, calm: 0, held: 0. }'),
('''            self.ease *= 0.5;
        }
        // Far off means that the world has changed: go again. A little off
        // for long: try again, slowly.
        self.ease = (self.ease * match off.abs() { 0.25.. => 1.1, 0.1.. => 1.01, _ => 1. }).min(1.);
''','''            self.ease *= 0.5;
            self.calm = 0;
        }
        self.calm = self.calm.saturating_add(1);
        if self.ease >= REST {
            // No turn for a second: the way is clear.
            if self.calm > 60 {
                self.ease = 1.;
            }
        } else if self.calm <= 4 {
            self.held = off; // the last steps are still on their way
        } else if (off - self.held).abs() > 0.05 {
            (self.ease, self.calm) = (1., 0); // the world has changed
        } else if off.abs() > 0.1 && self.calm > 300 {
            (self.ease, self.calm) = (0.25, 0); // perhaps there is a way now
        }
'''),
('off.abs() < 0.03 || self.ease < 0.05 {','off.abs() < 0.03 || self.ease < REST {'),
('''        for (low, high) in [(0.93, 1.08), (0.85, 1.2)] {''','''        for (low, high) in [(0.93, 1.08), (0.85, 1.2), (0.7, 1.4)] {'''),
('''            for _ in 0..900 {
                let load = 1e6 * if''','''            for _ in 0..3600 {
                let load = 1e6 * if'''),
('''            let turns = seen[600..].windows(2).filter(|t| (t[0] > 1.1) != (t[1] > 1.1)).count();
            assert!(turns <= if high < 1.1 { 0 } else { 6 }, "{low} {high}: {turns} turns");''','''            // Close enough stays for good. Otherwise a short try now and then.
            let turns = seen[600..].windows(2).filter(|t| (t[0] > 1.1) != (t[1] > 1.1)).count();
            assert!(turns <= if high < 1.1 { 0 } else { 40 }, "{low} {high}: {turns} turns");'''),
('''        for bad in [0., -1., f32::NAN] {''','''        // Shaken for a long time, then a load that can be met. (Found by the
        // closing review: it never moved again.)
        for shake in [1, 2, 3, 5, 100, 1001] {
            for load in [1.8e6, 1.4e6, 0.7e6] {
                let mut g = Governor::new(1e6, [0.5, 2.]);
                for k in 0..shake { g.update(if k % 2 == 0 { 1_080_000 } else { 930_000 }); }
                let mut late = [g.tolerance; 3];
                for _ in 0..900 { late = [late[1], late[2], g.update((load / late[0]) as u64)]; }
                assert!((load / late[2] / 1e6).ln().abs() < 0.04, "{shake} {load}: {}", late[2]);
            }
        }
        for bad in [0., -1., f32::NAN] {'''),
])
sub(K+'simplify.rs',[
('''                    far = far.max(d.fold(f64::INFINITY, f64::min));
                }
                if old.len2() > 1e-20 {
                    let depth = (pa - pb).dot(old) / old.len();
                    // A wall cut up by its windows goes dark as a whole.
                    let beside = self.lost[self.wall[t as usize] as usize] - self.dark[t as usize];
                    e_cross = e_cross.max(sunk(depth, new.len() * 0.5 + beside) * self.o.retreat);
                }
            }
        }
''','''                    far = far.max(d.fold(f64::INFINITY, f64::min));
                }
            }
        }
        if full {
            e_cross = e_cross.max(self.darkened(a, b) * self.o.retreat);
        }
'''),
('''    /// Signed distance along unit `n` from `q` to the present surface around
    /// `a`.
''','''    /// Triangle `t` after `a` has moved onto `b`: how far that is behind the
    /// surface, and its area. Nothing is left of one that has both corners.
    fn moved(&self, t: u32, a: u32, b: u32) -> (f64, f64) {
        if self.has(t, b) {
            return (0., 0.);
        }
        let tri = self.tris[t as usize];
        let old = self.normal(tri);
        let next = Tri { v: tri.v.map(|v| if v == a { b } else { v }), ..tri };
        ((self.p[a as usize] - self.p[b as usize]).dot(old) / old.len().max(1e-30), self.normal(next).len() * 0.5)
    }
    /// The largest false shadow when `a` moves onto `b`. A wall cut up by its
    /// windows goes dark as a whole: what went back before counts, and so do
    /// all pieces that go back in this very step. Copies that `collapse` then
    /// throws away are counted too, so this is never less than what follows.
    fn darkened(&self, a: u32, b: u32) -> f64 {
        let mut most = 0f64;
        for t in self.live(a) {
            let (depth, _) = self.moved(t, a, b);
            if depth <= SHALLOW {
                continue;
            }
            let wall = self.wall[t as usize];
            let mut area = self.lost[wall as usize];
            for u in self.live(a).filter(|&u| self.wall[u as usize] == wall) {
                let (d, new) = self.moved(u, a, b);
                let was = self.dark[u as usize];
                area += if d > SHALLOW || was > 0. { new - was } else { 0. };
            }
            most = most.max(sunk(depth, area));
        }
        most
    }
    /// Signed distance along unit `n` from `q` to the present surface around
    /// `a`.
'''),
('''        let expected = if cfg!(test) { self.outline_after(a, b) } else { None };
''','''        let expected = if cfg!(test) { self.outline_after(a, b) } else { None };
        let shadow = if cfg!(test) { self.darkened(a, b) } else { 0. };
        let mut back = vec![];
'''),
('''            let old = self.normal(self.tris[t as usize]);
            let depth = (self.p[a as usize] - self.p[b as usize]).dot(old) / old.len().max(1e-30);
            for v in &mut''','''            let (depth, area) = self.moved(t, a, b);
            for v in &mut'''),
('''            self.size[t as usize] = self.normal(self.tris[t as usize]).len();
            if depth > SHALLOW || self.dark[t as usize] > 0. {
                self.shaded(t, self.size[t as usize] * 0.5);
            }
''','''            self.size[t as usize] = area * 2.;
            if depth > SHALLOW || self.dark[t as usize] > 0. {
                self.shaded(t, area);
            }
            if cfg!(test) {
                back.push((depth, self.wall[t as usize]));
            }
'''),
('''        self.spent[b as usize] = self.spent[b as usize].max(cost);
''','''        for (depth, wall) in back {
            let due = sunk(depth, self.lost[wall as usize].max(0.));
            assert!(due <= shadow + 1e-6, "went dark for {shadow}, not {due}");
        }
        self.spent[b as usize] = self.spent[b as usize].max(cost);
'''),
('''    (area.sqrt() * (depth / BIAS)''','''    (area.max(0.).sqrt() * (depth / BIAS)'''),
])
sub(K+'dag.rs',[
('''/// Steps are stored as half floats. Largest error per metre of the step.
const HALF: f64 = 1. / 2048.;
''','''/// Steps are stored as half floats. Largest error per metre of the step, and
/// of a step so small that it is stored as zero.
const HALF: f64 = 1. / 2048.;
const TINY: f64 = 1.1e-4;
'''),
('step * HALF) as f32)','step * HALF + TINY) as f32)'),
])
sub(E+'lod01.rs',[
('''    fn new(d: &DeviceRef, id: usize, s: &Source, store: &gpu::Store) -> Option<Self> {
        let first = store.groups(s.groups.len())?;
''','''    fn new(d: &DeviceRef, id: usize, s: &Source, store: &gpu::Store) -> Option<Self> {
        let first = store.groups(s.groups.len())?;
        let page = Self::at(d, id, s, store, first);
        if page.is_none() {
            store.ungroup(first, s.groups.len());
        }
        page
    }
    fn at(d: &DeviceRef, id: usize, s: &Source, store: &gpu::Store, first: u32) -> Option<Self> {
'''),
('''        Some(Self { id, base: store.put(&ix)?,''','''        // Last, so that nothing has to be given back after it.
        Some(Self { id, base: store.put(&ix)?,'''),
])
sub(E+'lod01_gpu.rs',[
('''    pub fn take(&self, n: u64) -> Option<u64> {
''','''    pub fn take(&self, n: u64) -> Option<u64> {
        if n == 0 {
            return Some(0); // a page may have lost everything
        }
'''),
('''        self.group.give(p.slot.into(), p.groups.len() as u64);
    }
''','''        self.ungroup(p.slot, p.groups.len());
    }
    pub fn ungroup(&self, first: u32, n: usize) {
        self.group.give(first.into(), n as u64);
    }
'''),
('''    assert_eq!(*r.0.lock().unwrap(), vec![[1, 101]]);
''','''    assert_eq!(*r.0.lock().unwrap(), vec![[1, 101]]);
    r.take(100);
    assert_eq!((r.take(1), r.take(0)), (None, Some(0)));
'''),
])
sub(E+'lod01_live.rs',[
('''struct Done {
    page: Send1<Page>,
''','''struct Done {
    id: usize,
    /// None when there was no room: the page stays as it ships.
    page: Option<Send1<Page>>,
'''),
('''                    // Without room the page stays as it ships.
                    let Some(page) = Page::new(&d.0, raw.id, &s, &store).map(Send1) else { continue };
''','''                    let page = Page::new(&d.0, raw.id, &s, &store).map(Send1);
'''),
('tx.send(Done { page,','tx.send(Done { id: raw.id, page,'),
('''        let d = self.rx.try_recv().ok()?;
        let now = Instant::now();
        self.left -= 1;
        let (id, tris) = (d.page.0.id, d.page.0.ix.len() / 3);
''','''        let d = match self.rx.try_recv() {
            Ok(d) => d,
            Err(mpsc::TryRecvError::Empty) => return None,
            Err(_) => { assert_eq!(self.left, 0, "a builder died"); return None }
        };
        let now = Instant::now();
        self.left -= 1;
        let id = d.id;
        let Some(Send1(page)) = d.page else { eprintln!("no room for page {id}"); return None };
        let tris = page.ix.len() / 3;
'''),
('publish(&d.page.0);','publish(&page);'),
('push(Rc::new(d.page.0));','push(Rc::new(page));'),
])
sub(E+'lod01_runs.rs',[
('''every condition. All arms draw every frame, in alternating order.''','''every condition. All arms draw every frame. Every arm comes equally often in
/// every place, and after every other arm.'''),
('''                let a = if f / step % 2 == 0 { k } else { arms.len() - 1 - k };
''','''                let (n, turn) = (arms.len(), f / step);
                let a = (if turn / n % 2 == 0 { k } else { n - 1 - k } + turn) % n;
'''),
])
