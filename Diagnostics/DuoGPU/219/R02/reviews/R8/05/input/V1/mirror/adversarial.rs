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
        Key::Observe,
        |d| calls.push(d),
    )
    .unwrap();
    assert_eq!(calls.len(), 1);
    assert_eq!(calls[0].ix, 0..6);
    assert!(calls[0].submit && !calls[0].proposal);
    // R5 observer retains both dry and clipped original parents, including
    // a page-3 u16 start that is not aligned as an isolated Metal draw.
    let short=Upload{page:3,width:2,index_bytes:12,vertex_bytes:24*6,..u};
    let indices=[0,1,2,3,4,5];
    let small=Page::build(short,&vertices[..6],&indices,&tiles,&[true,true]).unwrap();
    let mut retained=Vec::new();
    visit(&small,short,&tiles,&[true,true],&v,epoch,Key::Observe,|d| retained.push(d)).unwrap();
    assert_eq!(retained.len(),1);
    assert!(retained[0].submit && !retained[0].proposal && retained[0].ix==(0..6));
    assert!(visit(&small,short,&tiles,&[true,true],&v,epoch,Key::WholeRuns,|_|panic!()).is_err());
    for invalid in [Upload{indices:3,..short},Upload{generation:101,..short}] {
        assert!(visit(&small,invalid,&tiles,&[true,true],&v,epoch,Key::Observe,|_|panic!()).is_err());
    }
    assert!(visit(&small,short,&tiles,&[true,true],&v,Epoch{water:2,..epoch},Key::Observe,|_|panic!()).is_err());
    // Exercise both real odd offsets as synthetic clip boundaries. These
    // are ranges in the unchanged parent ledger, not isolated witness draws.
    let far=[0..44313,44313..48639,48639..48642];
    let odd: Vec<Tile>=far.iter().enumerate().map(|(id,ix)| Tile {
        center: Vec3::new(0.,128.,-2048.),radius:1800.,reach:f32::INFINITY,id,far:ix.clone()
    }).collect();
    let dry=[true,false,true];
    let index=vec![0u32;48642];
    let source=Upload{index_bytes:2*48642,..short};
    let page3=Page::build(source,&vertices[..6],&index,&odd,&dry).unwrap();
    for key in [Key::Full,Key::Observe] {
        let mut n=0;
        visit(&page3,source,&odd,&dry,&v,epoch,key,|d|{
            assert!(d.submit && !d.proposal && d.ix==far[n] && d.dry==dry[n]);
            n+=1;
        }).unwrap();
        assert_eq!(n,3);
    }
    assert!(visit(&page3,source,&odd,&[true;3],&v,epoch,Key::Observe,|_|panic!()).is_err());
    println!("synthetic u16 page 3 starts 44313/48639 and clip switches retained, stale clip rejected");
    let mut singular=context.rev;
    for j in 0..4 {singular[4*j]=singular[4*j+1];}
    assert!(View::new(Covered { rev:singular,..context }).is_none());
    assert!(v.proof(&p([1.,0.,0.,-1.,0.,0.])).is_none());
    assert!(v.proof(&p([0.,0.,0.,1.,f32::NAN,0.])).is_none());
    println!("page 3 retained, stale source/epoch and invalid matrix/box rejected, observation only");
    let mut stale = tiles;
    stale[0].id += 1;
    assert!(visit(
        &page,
        u,
        &stale,
        &[true; 2],
        &v,
        epoch,
        Key::Observe,
        |_| panic!()
    )
    .is_err());
    println!("gap, near tie, crossing, guard pixels, underwater, overlap, grid, invalid cutoff, mixed parent and stale ID PASS");
}
