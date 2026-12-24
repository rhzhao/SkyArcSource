// Appended inside `mod tests` of the private copy of simplify.rs.
    const LIT: Face = Face { rgb: [0.2; 3], material: 16, normal: [0; 3], gloss: true, glow: Glow::None, fixed: false };
    fn sheet(s: &mut Soup, x: f64, y: f64, w: f64, h: f64, z: f64, f: u32) {
        s.quad([V3(x, y, z), V3(x + w, y, z), V3(x + w, y + h, z), V3(x, y + h, z)], f);
    }
    fn grid(s: &mut Soup, x: f64, y: f64, w: f64, h: f64, z: f64, f: u32, n: usize, m: usize) {
        for i in 0..n { for j in 0..m {
            sheet(s, x + w * i as f64 / n as f64, y + h * j as f64 / m as f64, w / n as f64, h / m as f64, z, f);
        } }
    }
    #[test]
    fn probe_revealed() {
        let faces = [LIT, paint(160)];
        // The wall of glass in one piece, or as the city has it: in many.
        for (n, m) in [(1, 1), (2, 2), (4, 2), (8, 4), (16, 8), (32, 16)] {
            let mut s = soup();
            sheet(&mut s, 18.5, 5., 3., 8., 0.05, 1); // patch of brick
            grid(&mut s, 0., 0., 40., 20., 0., 0, n, m);
            sheet(&mut s, 12., 8., 16., 0.6, 0.16, 1); // band
            let r = run(&s, &faces, 4);
            println!("REV glass wall {n}x{m}: band goes at {:.3}, left {:?}", r.error, r.tris.iter().map(|t| t.face).collect::<Vec<_>>());
        }
        // The window plane lies deeper than twice the width of the band.
        for (high, deep) in [(0.6, 0.16), (0.6, 1.0), (0.6, 1.1), (0.6, 1.5), (0.1, 0.1), (0.1, 0.25), (0.2, 0.3), (0.2, 0.45)] {
            let mut s = soup();
            sheet(&mut s, 18.5, 5., 3., 8., deep - 0.05, 1);
            sheet(&mut s, 0., 0., 40., 20., 0., 0);
            sheet(&mut s, 12., 8., 16., high, deep, 1);
            println!("REV band {high} high, windows {deep} behind: {:.3} = {:.2} x width", run(&s, &faces, 4).error, run(&s, &faces, 4).error / high);
        }
        // The same band, brick behind the middle and nothing at all elsewhere.
        let mut s = soup();
        sheet(&mut s, 18.5, 5., 3., 8., 0.05, 1);
        sheet(&mut s, 12., 8., 16., 0.6, 0.16, 1);
        println!("REV open air beside the patch: {:.3} (bare would be {:.3})", run(&s, &faces, 2).error, 0.6 * 3.);
        // A closed box on brick, its top 5 cm below a pane, and a band between two posts.
        for lid in [false, true] {
            let mut s = soup();
            sheet(&mut s, 0., 0., 40., 20., 0., 1);
            s.block(V3(12., 8., 0.02), V3(8., 0.3, 0.6), 1);
            let n = s.t.len();
            if lid { s.block(V3(11., 8.35, 0.01), V3(10., 0.1, 0.8), 0); }
            let all = s.t.len();
            let w = |id: usize| s.t[id];
            let _ = w;
            let r = run(&s, &faces, all - 12);
            println!("REV ledge on brick, glass over it {lid}: {:.3} left {} of {all} ({n})", r.error, r.tris.len());
        }
        // The wall behind belongs to the neighbouring group.
        for own in [true, false] {
            let mut s = soup();
            sheet(&mut s, 18.5, 5., 3., 8., 0., 1);
            if own { sheet(&mut s, 0., 0., 18.5, 20., 0., 1); sheet(&mut s, 21.5, 0., 18.5, 20., 0., 1); }
            sheet(&mut s, 12., 8., 16., 0.3, 0.1, 1);
            let rest: Vec<[V3; 3]> = if own { vec![] } else {
                [[V3(0., 0., 0.), V3(18.5, 0., 0.), V3(18.5, 20., 0.)], [V3(0., 0., 0.), V3(18.5, 20., 0.), V3(0., 20., 0.)], [V3(21.5, 0., 0.), V3(40., 0., 0.), V3(40., 20., 0.)], [V3(21.5, 0., 0.), V3(40., 20., 0.), V3(21.5, 20., 0.)]].to_vec()
            };
            let r = reduce(&s.t, &|i| s.p[i as usize], &|_| false, &faces, s.t.len() - 2, &rest, Options::default()).0;
            println!("REV same brick behind, in this group {own}: {:.3}", r.error);
        }
    }
    /// A slab whose front and back are cut into cells: folding one side onto
    /// the other leaves one sheet, dark from the side that went back.
    #[test]
    fn probe_slab() {
        for d in [0.1, 0.27, 0.5] { for (n, m) in [(1, 1), (4, 3), (8, 6), (12, 8)] { for flip in [false, true] {
            let mut s = soup();
            let (w, h) = (n as f64 * 1.2, m as f64 * 1.5);
            let front = |s: &mut Soup| for i in 0..n { for j in 0..m { sheet(s, i as f64 * 1.2, j as f64 * 1.5, 1.2, 1.5, 0., 0); } };
            let back = |s: &mut Soup| for i in 0..n { for j in 0..m { let (x, y) = (i as f64 * 1.2, j as f64 * 1.5); s.quad([V3(x, y, -d), V3(x, y + 1.5, -d), V3(x + 1.2, y + 1.5, -d), V3(x + 1.2, y, -d)], 0); } };
            if flip { back(&mut s); front(&mut s); } else { front(&mut s); back(&mut s); }
            for i in 0..n { let x = i as f64 * 1.2; for y in [0., h] { s.quad([V3(x, y, 0.), V3(x + 1.2, y, 0.), V3(x + 1.2, y, -d), V3(x, y, -d)], 0); } }
            for j in 0..m { let y = j as f64 * 1.5; for x in [0., w] { s.quad([V3(x, y, 0.), V3(x, y + 1.5, 0.), V3(x, y + 1.5, -d), V3(x, y, -d)], 0); } }
            // Every corner may only move straight across: lock nothing, stop when flat.
            let r = run(&s, &[paint(0)], n * m * 2);
            // What a viewer in front sees, and how much of it lies back, and the reverse.
            let (mut f, mut b) = (0., 0.);
            for t in &r.tris {
                let [p, q, o] = t.v.map(|v| s.p[v as usize]);
                let c = (q - p).cross(o - p);
                if c.2.abs() < 0.8 * c.len() { continue; }
                if p.2.max(q.2).max(o.2) < -0.99 * d { f += c.len() * 0.5; }
                if p.2.min(q.2).min(o.2) > -0.01 * d { b += c.len() * 0.5; }
            }
            // A sheet at the back plane is dark from the front only if no front is left there.
            let flat = r.tris.iter().all(|t| { let z = t.v.map(|v| s.p[v as usize].2); z[0] == z[1] && z[1] == z[2] });
            let due = sunk(d, f.max(b));
            println!("SLAB {d} {n}x{m} back first {flip}: {} -> {}, error {:.3}, flat {flat}, back {f:.1} m2 front {b:.1} m2, whole wall due {:.3}{}", s.t.len(), r.tris.len(), r.error, due, if flat && r.error < due * 0.9 { "  UNDER" } else { "" });
        } } }
    }
