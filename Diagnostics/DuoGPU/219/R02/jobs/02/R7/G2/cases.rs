// Standalone CPU self-test. No Metal, no elapsed-time harness.
#[path = "gb219.rs"]
mod gb219;
type Face = [[f32; 3]; 3];

fn face(x: f32, z: f32) -> Face {
    [[x, 0., z], [x + 8., 0., z], [x, 8., z]]
}

fn table(faces: &[Face]) -> Vec<u32> {
    let points: Vec<_> = faces.iter().flatten().copied().collect();
    gb219::build(&points, faces.len(), 37).unwrap()
}

// Match the shader trailer, including the 64-ID boundary and padded last row.
fn class(t: &[u32], id: usize) -> u32 {
    let off = t.len() - 8;
    let h = &t[off..];
    assert_eq!(h[0], 0x47423232);
    assert_eq!(h[3], !h[0]);
    assert_eq!(&h[4..], &[37, !37, 0, 0]);
    assert!(id < h[1] as usize);
    assert_eq!(h[2], h[1].div_ceil(64));
    assert_eq!(h[2] as usize * 4, off);
    let word = t[(id >> 6) * 4 + ((id >> 4) & 3)];
    (word >> (2 * (id & 15))) & 3
}

fn proposes(code: u32, u: f32, v: f32) -> bool {
    code == 1 || (code == 2 && u >= 0.125 && v >= 0.125 && u + v <= 0.875)
}

fn winner(first: (f32, u32), candidates: &[(f32, u32)], bound: f32) -> (f32, u32) {
    let mut h = first;
    let lo = (h.0 - 0.002).max(0.11);
    let hi = (h.0 + 0.002).min(bound.max(0.111));
    for &(t, id) in candidates {
        if lo <= t && t <= hi && (t < h.0 || (t == h.0 && id < h.1)) {
            h = (t, id);
        }
    }
    h
}

fn core_cases() {
    let a = face(0., 6.);
    let neighbor = [[8., 8., 6.], [0., 8., 6.], [8., 0., 6.]];
    let shared = table(&[a, neighbor]);
    assert_eq!((class(&shared, 0), class(&shared, 1)), (2, 2));
    assert!(proposes(class(&shared, 0), 0.25, 0.25));
    assert!(!proposes(class(&shared, 0), 0.5, 0.5));
    assert!(!proposes(class(&shared, 0), 0.124, 0.30));
    // Non-adjacent smaller wall, all three vertices distinct, no shared edge.
    for z in [6., 6.001, 6. + 0.002, 6. - 0.002, 6. + 0.03125] {
        let thin = [[1., 1., z], [5., 1., z], [1., 5., z]];
        let t = table(&[a, neighbor, thin]);
        assert_eq!(class(&t, 0), 0);
        assert_eq!(class(&t, 2), 0);
    }
    assert_eq!(class(&table(&[a, face(0., 6.032)]), 0), 1);
    let collinear = [[2., 2., 6.], [2., 2., 6.], [2., 2., 6.]];
    assert_eq!(class(&table(&[a, collinear]), 0), 0);
    let pair = table(&[a, a]);
    assert_eq!((class(&pair, 0), class(&pair, 1)), (0, 0));
    for order in [[(6., 3), (6., 0), (6., 1)], [(6., 1), (6., 0), (6., 3)]] {
        assert_eq!(winner((6., 3), &order, 100.), (6., 0));
    }
    assert_eq!(winner((6., 3), &[(6.001, 0)], 100.), (6., 3));
    assert_eq!(winner((6.001, 3), &[(6., 9)], 100.), (6., 9));
    assert_eq!(winner((6., 3), &[(6. - 0.002, 5)], 100.), (6. - 0.002, 5));
    assert_eq!(winner((6., 3), &[(6. - 0.0021, 5)], 100.), (6., 3));
    let one_ulp = f32::from_bits(6f32.to_bits() - 1);
    assert_eq!(winner((6., 1), &[(one_ulp, 1)], 100.), (one_ulp, 1));
    assert_eq!(winner((0.11, 2), &[(0.109, 1)], 100.), (0.11, 2));
    println!("PASS shared edge / inset / nonincident +/-2 mm / 6.001 / closed pad / coplanar ties / same ID ULP");
}

fn dynamic_cases() {
    let wall = face(0., 6.);
    let remote = face(4100., 6.);
    let moved = face(0., 6.001);
    let near = table(&[wall, moved, remote]);
    let far = table(&[wall, face(200., 6.001), remote]);
    assert_eq!(
        (class(&near, 0), class(&near, 1), class(&near, 2)),
        (0, 0, 1)
    );
    assert_eq!((class(&far, 0), class(&far, 1), class(&far, 2)), (1, 1, 1));
    assert_ne!(near, far);
    assert_eq!(near, table(&[wall, moved, remote]));
    let removed = table(&[moved, remote]);
    assert_eq!(class(&removed, 0), 1);
    let reordered = table(&[remote, moved, wall]);
    assert_eq!((class(&reordered, 0), class(&reordered, 2)), (1, 0));
    assert_eq!(class(&near, 0), 0); // retained old generation unchanged
    for n in [1, 15, 16, 17, 63, 64, 65, 127, 128, 129, 257] {
        let mut faces: Vec<_> = (0..n).map(|i| face(16. * i as f32, 6.)).collect();
        if n > 1 {
            faces[n - 1] = wall;
        }
        let marks = table(&faces);
        for id in 0..n {
            assert_eq!(
                class(&marks, id),
                u32::from(n == 1 || (id != 0 && id != n - 1))
            );
        }
    }
    for bad in [f32::NAN, f32::INFINITY, -600000., 65537.] {
        assert!(gb219::build(&face(bad, 6.), 1, 37).is_none());
    }
    assert!(gb219::build(&[], 0, 37).is_none());
    assert!(gb219::build(&wall, 2, 37).is_none());
    // R1 exhausted its node cap. Spatial separation now proves the lone center clear.
    let mut scatter: Vec<_> = (0..2057)
        .map(|i| face(if i % 2 == 0 { -100. } else { 100. }, 6.))
        .collect();
    scatter[0] = wall;
    assert_eq!(class(&table(&scatter), 0), 1);
    // Every successive pair straddles zero, but unlike the duplicate-wall
    // case all 2057 faces have positive separation from every other face.
    let split: Vec<_> = (0..2057)
        .map(|i| {
            let x = 16.0 * (i / 2 + 1) as f32;
            face(if i % 2 == 0 { x } else { -x }, 6.)
        })
        .collect();
    let t = table(&split);
    assert!((0..split.len()).all(|id| class(&t, id) == 1));
    assert!(gb219::build(&wall, 1, 0).is_none());
    println!("PASS move / undo / delete / reorder / 11 mask boundaries / late foreign leaf / invalid domain / spatial partition");
}

fn sweep() {
    // Independent oracle: sample real 3-D points belonging to arbitrary rotated
    // triangles. Place a second face through a known point within the interval.
    let mut seed = 42u32;
    let mut random = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (seed >> 8) as f32 / 16777216.
    };
    let mut faces = Vec::new();
    let mut expected = Vec::new();
    for i in 0..180 {
        let scale = 0.01 + random() * 7.;
        let x = (i % 15) as f32 * 32. - 225.;
        let y = (i / 15) as f32 * 32. - 190.;
        let z = random() * 8. - 4.;
        let a: Face = std::array::from_fn(|_| {
            [
                x + random() * scale,
                y + random() * scale,
                z + random() * scale,
            ]
        });
        let (u, v) = if i % 3 == 0 {
            (0.0, 0.5)
        } else {
            (0.125 + random() * 0.25, 0.125 + random() * 0.25)
        };
        let p: [f32; 3] = std::array::from_fn(|k| {
            a[0][k] * (1. - u - v) + a[1][k] * u + a[2][k] * v + (random() - 0.5) * 0.004
        });
        let b = [
            p,
            [p[0] + 0.1, p[1] + 0.2, p[2]],
            [p[0] - 0.1, p[1], p[2] - 0.1],
        ];
        faces.push(a);
        faces.push(b);
        expected.push((u, v));
    }
    // Deliberately separate paired IDs across leaves.
    let reordered: Vec<_> = faces
        .iter()
        .step_by(2)
        .chain(faces.iter().skip(1).step_by(2))
        .copied()
        .collect();
    let marks = table(&reordered);
    for (i, (u, v)) in expected.into_iter().enumerate() {
        assert!(
            !proposes(class(&marks, i), u, v),
            "case {i} had a nearby nonincident face"
        );
        assert!(!proposes(class(&marks, i + 180), 0., 0.));
    }
    println!("PASS 180 paired nonincident contacts / 360 directed checks across leaves (seed 42)");
}

fn main() {
    gb219::tests::exact_ranges();
    gb219::tests::budget_forces_unknown();
    println!("PASS preorder 5800000 faces (181250 leaves, 362499 nodes, children 90625 each) / 2^24 cap / exhausted budget unknown");
    core_cases();
    dynamic_cases();
    sweep();
}
