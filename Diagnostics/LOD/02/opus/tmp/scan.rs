
    #[test]
    fn look() {
        let faces = [paint(0), Face { rgb: [0.9; 3], ..paint(0) }];
        for open in ["bottom", "back"] { for gap in [0.02, 0., -0.03] { for (h, d) in [(0.2, 0.2), (0.3, 0.1), (0.4, 0.2), (0.5, 0.1), (0.5, 0.2)] { for left in [4, 2] {
            let mut s = soup();
            s.block(V3(0., 0., -0.15), V3(20., 12., 0.15), 0);
            let wall = s.t.len();
            s.block(V3(4., 6., gap), V3(9., h, d - gap), 1);
            let p = s.p.clone();
            s.t.retain(|t| t.face == 0 || t.v.iter().any(|&v| if open == "bottom" { p[v as usize].1 > 6. } else { p[v as usize].2 > gap }));
            let r = reduce(&s.t, &|i| s.p[i as usize], &|_| false, &faces, wall + left, &[], Options::default());
            println!("SCAN {open} gap {gap} h {h} d {d} left {left}: front {:.2} price {:.3}", towards(&s, &r, 1, V3(0., 0., 1.)) / (9. * h), r.error);
        }}}}
    }
}
