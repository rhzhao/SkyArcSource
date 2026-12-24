// Private fixture appended only to the CPU copy of mirror_parent.rs.
pub fn adversarial() {
    let epoch = Epoch {
        serial: 1,
        scene: 1,
        terrain: 1,
        water: 1,
        light: 1,
        material: 1,
    };
    let vp = Mat4::perspective_infinite_reverse_rh(std::f32::consts::FRAC_PI_2, 1., 0.55);
    let rev =
        vp * Mat4::from_translation(Vec3::Y * (-256.)) * Mat4::from_scale(Vec3::new(1., -1., 1.));
    let mask = |a: usize, b: usize| {
        [
            a as f32 / 32. - 1.,
            1. - 38. * (2. / 48.),
            b as f32 / 32. - 1.,
            1. - 10. * (2. / 48.),
        ]
    };
    let whole = [mask(16, 48)];
    let gap = [mask(16, 32), mask(33, 48)];
    let context = Covered {
        epoch,
        cover_inputs: [1, 1],
        rev: rev.to_cols_array(),
        origin: [0., 128., 0., 1.],
        local_eye: Vec3::ZERO,
        size: [768, 541],
        cutoff: f32::INFINITY,
        encoded: &whole,
        all_groups: true,
        mask_enabled: true,
    };
    let v = View::new(Covered { ..context }).unwrap();
    let slit = View::new(Covered {
        encoded: &gap,
        ..context
    })
    .unwrap();
    let p = |b| c04::MirrorParent {
        full: b,
        tight: Some(b),
        dry: true,
    };
    let b = p([-2., 125., -2050., 2., 131., -2046.]);
    assert_eq!(v.proof(&b), Some(Reason::Covered));
    assert_eq!(slit.proof(&b), None);
    assert_eq!(v.proof(&p([-1., 121., -10., 1., 124., -0.55])), None);
    assert_eq!(v.proof(&p([-1., 121., -10., 1., 124., 1.])), None);
    assert_eq!(
        v.proof(&p([1022., 121., -2048., 1024., 124., -2048.])),
        None
    );
    assert_eq!(
        v.proof(&c04::MirrorParent {
            tight: None,
            dry: false,
            ..b.clone()
        }),
        None
    );
    assert!(View::new(Covered {
        encoded: &[mask(16, 39), mask(31, 40)],
        ..context
    })
    .is_none());
    assert!(View::new(Covered {
        encoded: &[[0.1, -0.2, 0.2, 0.9]],
        ..context
    })
    .is_none());
    for cutoff in [0., -1., f32::NAN, f32::NEG_INFINITY] {
        assert!(View::new(Covered { cutoff, ..context }).is_none());
    }
    let vertices: Vec<Vertex> = (0..65537)
        .map(|i| Vertex {
            p: [if i < 3 { 0. } else { 1600. }, 128., -2048.],
            part: 3.5,
            paint: [0.; 4],
        })
        .collect();
    let tiles: Vec<Tile> = (0..2)
        .map(|i| Tile {
            center: Vec3::new(0., 128., -2048.),
            radius: 1800.,
            reach: f32::INFINITY,
            id: i as usize,
            far: (i * 3..i * 3 + 3),
        })
        .collect();
    let u = Upload {
        page: 1,
        generation: 100,
        vertices: 1,
        indices: 2,
        vertex_bytes: 24 * 65537,
        index_bytes: 24,
        width: 4,
    };
    let page = Page::build(u, &vertices, &[0, 1, 2, 3, 4, 5], &tiles, &[true; 2]).unwrap();
    let mut calls = Vec::new();
    visit(
        &page,
        u,
        &tiles,
        &[true; 2],
        &v,
        epoch,
        Key::WholeRuns,
        |d| calls.push(d),
    )
    .unwrap();
    assert_eq!(calls.len(), 1);
    assert_eq!(calls[0].ix, 0..6);
    assert!(calls[0].submit && !calls[0].proposal);
    let mut stale = tiles;
    stale[0].id += 1;
    assert!(visit(
        &page,
        u,
        &stale,
        &[true; 2],
        &v,
        epoch,
        Key::WholeRuns,
        |_| panic!()
    )
    .is_err());
    println!("gap, near tie, crossing, guard pixels, underwater, overlap, grid, invalid cutoff, mixed parent and stale ID PASS");
}
