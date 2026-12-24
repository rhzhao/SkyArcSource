import sys
root='/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus3/kit/'
def edit(path,pairs):
    s=open(path).read()
    for a,b in pairs:
        assert s.count(a)==1,(a,s.count(a)); s=s.replace(a,b)
    open(path,'w').write(s)
c=root+'candidate/src/'
edit(c+'simplify.rs',[
("    /// By part: index into `small`, or u32::MAX.\n    slot: Vec<u32>,","    /// By part: living triangles. A ray that meets a dead one of a living\n    /// part has met the part: its neighbours took over that place.\n    left: Vec<u32>,\n    /// By part: index into `small`, or u32::MAX.\n    slot: Vec<u32>,"),
("    fn live(&self, v: u32)","    /// Does triangle `t` belong to another part that is still there?\n    fn stands(&self, t: u32, id: u32) -> bool {\n        let p = self.part[self.tris[t as usize].v[0] as usize];\n        p != id && self.left[p as usize] > 0\n    }\n    fn live(&self, v: u32)"),
("            let take = |i: u32| self.alive[i as usize] && self.part[self.tris[i as usize].v[0] as usize] != id;\n            let own = self.scene.hit_if(q, d, h.abs(), take);","            let own = self.scene.hit_if(q, d, h.abs(), |i| self.stands(i, id));"),
("                    (self.size[i as usize] * 0.5, k)","                    (if self.alive[i as usize] { self.size[i as usize] * 0.5 } else { area }, k)"),
("        let (mut sum, mut all) = (0., 0.);\n        for &t in list {\n            let tri = self.tris[t as usize];\n            let n = self.normal(tri);","        let (mut sum, mut all) = (0., 0.);\n        let main = list.iter().map(|&t| self.normal(self.tris[t as usize])).fold(V3::default(), |m, n| if n.len2() > m.len2() { n } else { m });\n        for &t in list {\n            let tri = self.tris[t as usize];\n            let n = self.normal(tri);"),
("            let other = |i: u32| self.tris.get(i as usize).is_none_or(|t| self.alive[i as usize] && self.part[t.v[0] as usize] != id);","            let other = |i: u32| i as usize >= self.tris.len() || self.stands(i, id);\n            // Nothing within reach behind a main face: it shows whatever is far.\n            let open = n.dot(main).abs() > 0.7 * main.len();"),
("                let Some((_, i)) = hit else { continue };\n                let k = self.tris","                let Some((_, i)) = hit else {\n                    if open {\n                        sum += l;\n                        all += l;\n                    }\n                    continue;\n                };\n                let k = self.tris"),
("        self.alive[t as usize] = false;\n        self.size[t as usize] = 0.;","        self.alive[t as usize] = false;\n        self.left[self.part[self.tris[t as usize].v[0] as usize] as usize] -= 1;\n        self.size[t as usize] = 0.;"),
("    let mut w = Work {\n","    let mut left = vec![0; ids.len()];\n    for (t, _) in local.iter().zip(&alive).filter(|x| *x.1) {\n        left[part[t.v[0] as usize] as usize] += 1;\n    }\n    let mut w = Work {\n        left,\n"),
])
edit(c+'footprint.rs',[
("        if off.abs() > 0.03 && (off > 0.) != self.above {\n            self.above = off > 0.;\n            self.ease *= 0.5;","        // At rest only `held` and the clock count, and it rests below the target.\n        if self.ease >= REST && off.abs() > 0.03 && (off > 0.) != self.above {\n            self.above = off > 0.;\n            self.ease *= 0.5;\n            if self.above {\n                self.ease = self.ease.max(REST);\n            }"),
])
T1='''    /// The wall behind is cut into pieces, which merge first and for free.
    #[test]
    fn a_wall_in_pieces_is_still_a_wall() {
        let faces = [Face { gloss: true, ..paint(16) }, paint(160), Face { rgb: [0.; 3], ..paint(9) }];
        let sheet = |s: &mut Soup, x: f64, y: f64, w: f64, h: f64, z: f64, f: u32| s.quad([V3(x, y, z), V3(x + w, y, z), V3(x + w, y + h, z), V3(x, y + h, z)], f);
        let wall = |s: &mut Soup, w: f64, h: f64, n: usize, f: u32| {
            for (i, j) in (0..n * n).map(|k| ((k / n) as f64, (k % n) as f64)) {
                sheet(s, w * i / n as f64, h * j / n as f64, w / n as f64, h / n as f64, 0., f);
            }
        };
        for n in [1, 2, 8] {
            let mut s = soup();
            sheet(&mut s, 18.5, 5., 3., 8., 0.05, 1);
            wall(&mut s, 40., 20., n, 0);
            sheet(&mut s, 12., 8., 16., 0.6, 0.16, 1);
            let e = run(&s, &faces, 4).error;
            assert!(e > 0.35, "band on {n}x{n}: {e}");
            let mut s = soup();
            wall(&mut s, 9., 9., n, 1);
            s.block(V3(4.1, 4.2, -0.05), V3(1., 1., 0.1), 2);
            let p = &s.p;
            s.t.retain(|t| t.face == 1 || !t.v.iter().all(|&v| p[v as usize].2 == -0.05));
            let r = run(&s, &faces, 4);
            assert!(r.tris.iter().filter(|t| t.face == 2).flat_map(|t| t.v).all(|v| s.p[v as usize].2 > 0.), "pane sank into {n}x{n}");
        }
    }
'''
T2='''    /// At rest, then a world that jumps to the other side of the target.
    #[test]
    fn the_governor_does_not_sleep_through_a_cut() {
        for half in [30usize, 60, 120, 240, 290] {
            let mut g = Governor::new(1e6, [0.5, 2.]);
            for k in 0..101 { g.update(if k % 2 == 0 { 1_080_000 } else { 930_000 }); }
            let mut late = [g.tolerance; 3];
            let (mut still, mut most, mut last) = (0, 0, g.tolerance);
            for k in 0..6000 {
                let load = if k / half % 2 == 0 { 1.5e6 } else { 0.67e6 } * late[0].powf(-0.85);
                let t = g.update(load as u64);
                assert!((t / last).ln().abs() <= 0.02 + 1e-6);
                still = if t == last && (load / 1e6f32).ln().abs() > 0.1 { still + 1 } else { 0 };
                most = most.max(still);
                last = t;
                late = [late[1], late[2], t];
            }
            println!("STILL cut every {half}: {most} frames");
            assert!(most <= 310, "cut every {half}: stood still for {most} frames, far off");
        }
    }
'''
for k in ('candidate','basetest'):
    f=root+k+'/src/simplify.rs'; s=open(f).read().rstrip(); open(f,'w').write(s[:-1]+T1+'}\n')
    edit(root+k+'/src/footprint.rs',[("    fn duo() -> Lens {",T2.lstrip()and T2+"\n    fn duo() -> Lens {")])
