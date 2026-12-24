    /// As `probe_slab`, but strong colours keep the cells apart in their plane.
    #[test]
    fn probe_checker() {
        let faces = [paint(0), Face { rgb: [0.9; 3], ..paint(9) }];
        for d in [0.15, 0.27, 0.4] { for (n, m) in [(4, 3), (8, 6)] { for flip in [false, true] { for part in [0, 1, 2] {
            let mut s = soup();
            let (w, h) = (n as f64 * 1.2, m as f64 * 1.5);
            let front = |s: &mut Soup| for i in 0..n { for j in 0..m { sheet(s, i as f64 * 1.2, j as f64 * 1.5, 1.2, 1.5, 0., (i + j) as u32 % 2); } };
            let back = |s: &mut Soup| for i in 0..n { for j in 0..m { let (x, y) = (i as f64 * 1.2, j as f64 * 1.5); s.quad([V3(x, y, -d), V3(x, y + 1.5, -d), V3(x + 1.2, y + 1.5, -d), V3(x + 1.2, y, -d)], (i + j) as u32 % 2); } };
            if flip { back(&mut s); front(&mut s); } else { front(&mut s); back(&mut s); }
            for i in 0..n { let x = i as f64 * 1.2; for y in [0., h] { s.quad([V3(x, y, 0.), V3(x + 1.2, y, 0.), V3(x + 1.2, y, -d), V3(x, y, -d)], i as u32 % 2); } }
            for j in 0..m { let y = j as f64 * 1.5; for x in [0., w] { s.quad([V3(x, y, 0.), V3(x, y + 1.5, 0.), V3(x, y + 1.5, -d), V3(x, y, -d)], j as u32 % 2); } }
            let target = n * m * [4, 3, 2][part];
            let r = run(&s, &faces, target);
            // Lines of sight from the front and from the back over the slab:
            // where the first sheet lies at the far plane, the near source shades it.
            let tree = Tree::new(r.tris.iter().map(|t| t.v.map(|v| s.p[v as usize])));
            let (mut f, mut b, mut all) = (0., 0., 0.);
            for i in 0..n * 8 { for j in 0..m * 8 {
                let (x, y) = ((i as f64 + 0.47) * w / (n as f64 * 8.), (j as f64 + 0.41) * h / (m as f64 * 8.));
                all += 1.;
                if let Some((t, _)) = tree.hit(V3(x, y, 1.), V3(0., 0., -1.), 9.) { if t > 1. + 0.95 * d { f += 1.; } }
                if let Some((t, _)) = tree.hit(V3(x, y, -d - 1.), V3(0., 0., 1.), 9.) { if t > 1. + 0.95 * d { b += 1.; } }
            } }
            let area = f64::max(f, b) / all * w * h;
            let due = sunk(d, area);
            println!("CHK {d} {n}x{m} back first {flip} target {target}: {} -> {}, error {:.3}, dark {area:.1} of {:.1} m2, due {due:.3}{}", s.t.len(), r.tris.len(), r.error, w * h, if r.error < due * 0.9 { "  UNDER" } else { "" });
        } } } }
    }
    /// The pane of `a_pane_does_not_sink_into_its_wall`, wall in one or many pieces.
    #[test]
    fn probe_sink() {
        let faces = [paint(0), Face { rgb: [0.; 3], material: 9, ..paint(0) }];
        for n in [1, 2, 4, 8] { for (f, b) in [(0.04, -0.02), (0.05, -0.05), (0.02, -0.04)] {
            let mut s = soup();
            grid(&mut s, 0., 0., 9., 9., 0., 0, n, n);
            s.block(V3(4.1, 4.2, b), V3(1., 1., f - b), 1);
            let p = &s.p;
            s.t.retain(|t| t.face == 0 || !t.v.iter().all(|&v| p[v as usize].2 == b));
            let r = run(&s, &faces, 4);
            let z: Vec<f64> = r.tris.iter().filter(|t| t.face == 1).flat_map(|t| t.v).map(|v| s.p[v as usize].2).collect();
            println!("SINK wall {n}x{n}, front {f} back {b}: error {:.3}, pane corners at {z:?}", r.error);
        } }
    }
