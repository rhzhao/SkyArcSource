//! Dynamic-change scenarios for graphics/src/world/proxy.rs.
//! rustc --edition 2021 --test scenario.rs  (see run.sh)
#[path = "../../../graphics/src/world/proxy.rs"]
#[allow(dead_code)]
mod proxy;
use proxy::*;

fn bx(x: f32, z: f32, w: f32, h: f32) -> Aabb {
    Aabb { min: [x - w, 0., z - w], max: [x + w, h, z + w] }
}
fn obj(id: u64, b: Aabb) -> Object {
    Object { id, class: Class::Building, bounds: b, reflective: false, local_space: false, seam_group: None }
}
/// A subdivided flat-sided tower: 6 faces, each an n×n grid.
fn tower(n: usize, w: f32, h: f32) -> (Vec<[f32; 3]>, Vec<u32>) {
    let mut p = vec![];
    let mut i = vec![];
    let faces: [([f32; 3], [f32; 3], [f32; 3]); 6] = [
        ([-w, 0., -w], [2. * w, 0., 0.], [0., h, 0.]),
        ([w, 0., -w], [0., 0., 2. * w], [0., h, 0.]),
        ([w, 0., w], [-2. * w, 0., 0.], [0., h, 0.]),
        ([-w, 0., w], [0., 0., -2. * w], [0., h, 0.]),
        ([-w, h, -w], [2. * w, 0., 0.], [0., 0., 2. * w]),
        ([-w, 0., w], [2. * w, 0., 0.], [0., 0., -2. * w]),
    ];
    for (o, u, v) in faces {
        let base = p.len() as u32;
        for b in 0..=n {
            for a in 0..=n {
                let (s, t) = (a as f32 / n as f32, b as f32 / n as f32);
                p.push([o[0] + u[0] * s + v[0] * t, o[1] + u[1] * s + v[1] * t, o[2] + u[2] * s + v[2] * t]);
            }
        }
        for k in grid_indices(n + 1, n + 1) {
            i.push(base + k);
        }
    }
    (p, i)
}
fn ev(view: View) -> Evidence {
    Evidence {
        object: 0,
        view_id: 0,
        effect: Effect::Visual,
        frame: 0,
        view,
        projection: Projection::from_fov(0.9, 900., 1800., 0.4),
        receivers: Receivers { in_frustum_m: Some(4000.), out_frustum_m: Some(3500.) },
        footprint_px: 12.,
        sun_y: 0.5,
        projection_gain: Some(1.),
        uncovered: 1.,
        transmittance: 1.,
        contrast: 1.,
        protected: false,
        hidden_proof: None,
        attribute_error_m: Some(0.),
    }
}
fn built(reg: &mut Registry, id: u64, src: &Source) -> Landing {
    let t = reg.request(id).unwrap();
    reg.land(t, build(src, Mode::Exact))
}

#[test]
fn demolish_updates_shadow_reflection_and_refuses_old_job() {
    let mut reg = Registry::new([0.6, 0.5, 0.0], Reach::default());
    reg.apply(Change::Add(obj(1, bx(0., 0., 10., 100.)))); // tower A
    reg.apply(Change::Add(obj(2, bx(-150., 0., 10., 5.)))); // street B, in A's shadow (sun +x)
    reg.apply(Change::Add(obj(3, bx(500., 0., 10., 5.)))); // up-sun, not shadowed
    reg.apply(Change::Add(Object { reflective: true, ..obj(4, bx(0., 2000., 30., 40.)) })); // glass E, off-screen
    let ticket = reg.request(1).unwrap();
    let imp = reg.apply(Change::Remove(1));
    let has = |id, e: Effect| imp.affected.iter().any(|a| a.0 == id && a.1 == e);
    assert!(has(1, Effect::Shadow) && has(1, Effect::Ray) && has(1, Effect::Visual));
    assert!(has(2, Effect::Shadow) && has(2, Effect::Ray), "{:?}", imp.affected);
    assert!(!has(3, Effect::Shadow));
    assert!(has(4, Effect::Reflection), "off-screen glass must be listed");
    let (p, i) = tower(4, 10., 100.);
    let src = Source { positions: &p, indices: &i, materials: None, locked: &[] };
    assert_eq!(reg.land(ticket, build(&src, Mode::Exact)), Landing::Stale { current: None });
    let snap = reg.publish(1, 0, |_, _| Some(ev(View::UpscaledFlight)));
    assert!(snap.items.iter().all(|x| x.object != 1), "deleted object in snapshot");
}

#[test]
fn continuous_edits_drop_stale_then_switch_back() {
    let (p, i) = tower(8, 10., 60.);
    let src = Source { positions: &p, indices: &i, materials: None, locked: &[] };
    let mut reg = Registry::new([0., 1., 0.], Reach::default());
    reg.apply(Change::Add(obj(7, bx(0., 0., 10., 60.))));
    let t1 = reg.request(7).unwrap();
    reg.apply(Change::Deform { id: 7, bounds: bx(0., 0., 10., 61.) });
    let t2 = reg.request(7).unwrap();
    reg.apply(Change::Deform { id: 7, bounds: bx(0., 0., 10., 60.) });
    assert_eq!(reg.land(t1, build(&src, Mode::Exact)), Landing::Stale { current: Some(3) });
    assert_eq!(reg.land(t2, build(&src, Mode::Exact)), Landing::Stale { current: Some(3) });
    let mut f = 0;
    let mut tiers = vec![];
    let mut run = |reg: &mut Registry, n: usize, tiers: &mut Vec<Tier>| {
        for _ in 0..n {
            f += 1;
            let s = reg.publish(f, 0, |_, _| Some(ev(View::UpscaledFlight)));
            tiers.push(s.items[0].tier(Effect::Visual));
            assert_eq!(s.items[0].revision, reg.revision(7).unwrap());
        }
    };
    run(&mut reg, 10, &mut tiers);
    assert!(tiers.iter().all(|t| *t == Tier::Full), "no proxy before a current build");
    assert_eq!(built(&mut reg, 7, &src), Landing::Accepted);
    tiers.clear();
    run(&mut reg, 8, &mut tiers);
    assert_eq!(tiers[..7], [Tier::Full; 7]);
    assert_eq!(tiers[7], Tier::Proxy, "switch back after 8 stable frames");
    // Edit while on proxy: very next frame is Full.
    reg.apply(Change::Deform { id: 7, bounds: bx(0., 0., 10., 62.) });
    tiers.clear();
    run(&mut reg, 1, &mut tiers);
    assert_eq!(tiers[0], Tier::Full);
}

#[test]
fn traced_effects_share_one_snapshot_and_need_offscreen_receivers() {
    let (p, i) = tower(8, 10., 60.);
    let src = Source { positions: &p, indices: &i, materials: None, locked: &[] };
    let mut reg = Registry::new([0., 1., 0.], Reach::default());
    reg.apply(Change::Add(obj(9, bx(0., 0., 10., 60.))));
    built(&mut reg, 9, &src);
    let mut last = None;
    for f in 1..=10 {
        last = Some(reg.publish(f, 0, |_, e| {
            let mut x = ev(View::UpscaledFlight);
            if e == Effect::Shadow {
                x.receivers.out_frustum_m = None; // unknown off-screen receivers
            }
            Some(x)
        }));
    }
    let it = &last.unwrap().items[0];
    assert_eq!(it.tier(Effect::Visual), Tier::Proxy);
    for e in [Effect::Shadow, Effect::Ray, Effect::Reflection] {
        assert_eq!(it.tier(e), Tier::Full, "{e:?} must follow shadow");
    }
    // With both receiver sets the three switch together.
    let mut last = None;
    for f in 11..=20 {
        last = Some(reg.publish(f, 0, |_, _| Some(ev(View::UpscaledFlight))));
    }
    let it = &last.unwrap().items[0];
    for e in [Effect::Shadow, Effect::Ray, Effect::Reflection] {
        assert_eq!(it.tier(e), Tier::Proxy);
    }
    assert!(it.proxy.is_some());
}

#[test]
fn screen_occlusion_never_culls_rays_and_native_map_stay_full() {
    let (p, i) = tower(8, 10., 60.);
    let src = Source { positions: &p, indices: &i, materials: None, locked: &[] };
    let mut reg = Registry::new([0., 1., 0.], Reach::default());
    reg.apply(Change::Add(obj(5, bx(0., 0., 10., 60.))));
    built(&mut reg, 5, &src);
    let mut s = None;
    for f in 1..=12 {
        s = Some(reg.publish(f, 0, |_, _| Some(Evidence { transmittance: 0., hidden_proof: Some(f), ..ev(View::UpscaledFlight) })));
    }
    let it = &s.unwrap().items[0];
    assert_eq!(it.tier(Effect::Visual), Tier::Hidden);
    for e in [Effect::Shadow, Effect::Ray, Effect::Reflection] {
        assert_ne!(it.tier(e), Tier::Hidden);
    }
    for view in [View::Native, View::Map] {
        let mut s = None;
        for f in 100..=120 {
            s = Some(reg.publish(f, 1, |_, _| Some(ev(view))));
        }
        assert!(s.unwrap().items[0].tiers.iter().all(|t| t.1 == Tier::Full));
    }
}

#[test]
fn low_sun_reaches_far_receiver_and_reuses_geometry() {
    let mut reg = Registry::new([0.7, 0.7, 0.], Reach { shadow_margin_m: 4., ..Reach::default() });
    reg.apply(Change::Add(obj(1, bx(0., 0., 10., 100.))));
    reg.apply(Change::Add(obj(2, bx(-1000., 0., 10., 2.))));
    let near = reg.apply(Change::Deform { id: 1, bounds: bx(0., 0., 10., 101.) });
    assert!(!near.affected.iter().any(|a| a.0 == 2 && a.1 == Effect::Shadow));
    let sun = reg.apply(Change::Sun([0.996, 0.087, 0.]));
    assert!(sun.affected.iter().any(|a| a.0 == 2 && a.1 == Effect::Shadow));
    assert!(sun.reused.iter().any(|r| r.0 == 1));
    let low = reg.apply(Change::Deform { id: 1, bounds: bx(0., 0., 10., 100.) });
    assert!(low.affected.iter().any(|a| a.0 == 2 && a.1 == Effect::Shadow), "5° sun: ~1.1 km shadow");
}

#[test]
fn material_change_and_rigid_move_reuse_proxy() {
    let (p, i) = tower(8, 10., 60.);
    let src = Source { positions: &p, indices: &i, materials: None, locked: &[] };
    let mut reg = Registry::new([0., 1., 0.], Reach::default());
    reg.apply(Change::Add(Object { local_space: true, ..obj(3, bx(0., 0., 10., 60.)) }));
    built(&mut reg, 3, &src);
    let m = reg.apply(Change::Material(3));
    assert!(m.invalidated.is_empty() && !m.reused.is_empty());
    assert!(reg.request(3).is_none(), "material-only change needs no rebuild");
    let mv = reg.apply(Change::Move { id: 3, bounds: bx(50., 0., 10., 60.) });
    assert!(mv.invalidated.is_empty() && mv.affected.iter().any(|a| a.1 == Effect::Ray));
    let d = reg.apply(Change::Deform { id: 3, bounds: bx(50., 0., 10., 70.) });
    assert_eq!(d.invalidated, vec![3]);
    assert!(reg.request(3).is_some());
}

#[test]
fn terrain_seams_hold_across_tiles_and_revisions() {
    // Two adjoining 33×33 tiles share the x = 128 column.
    let h = |x: f32, z: f32| ((x * 0.03).sin() * 6. + (z * 0.05).cos() * 4.).round() * 0.5;
    let tile = |x0: f32| {
        let mut p = vec![];
        for z in 0..33 {
            for x in 0..33 {
                let (fx, fz) = (x0 + x as f32 * 4., z as f32 * 4.);
                p.push([fx, h(fx, fz), fz]);
            }
        }
        p
    };
    let idx = grid_indices(33, 33);
    let (a, b) = (tile(0.), tile(128.));
    let pa = build(&Source { positions: &a, indices: &idx, materials: None, locked: &[] }, Mode::Bounded { max_error_m: 0.5, target_ratio: 0.2 }).unwrap();
    let pb = build(&Source { positions: &b, indices: &idx, materials: None, locked: &[] }, Mode::Bounded { max_error_m: 0.5, target_ratio: 0.2 }).unwrap();
    let edge = |p: &Vec<[f32; 3]>| {
        let mut e: Vec<[u32; 3]> = p.iter().filter(|q| q[0] == 128.).map(|q| q.map(f32::to_bits)).collect();
        e.sort();
        e
    };
    assert_eq!(edge(&pa.positions), edge(&pb.positions), "shared edge identical");
    assert_eq!(edge(&pa.positions).len(), 33);
    // Seam group: editing one tile keeps the other Full until both are current.
    let mut reg = Registry::new([0., 1., 0.], Reach::default());
    let t = |id, x0: f32| Object { class: Class::Terrain, seam_group: Some(1), ..obj(id, Aabb { min: [x0, -10., 0.], max: [x0 + 128., 10., 128.] }) };
    reg.apply(Change::Add(t(10, 0.)));
    reg.apply(Change::Add(t(11, 128.)));
    let sa = Source { positions: &a, indices: &idx, materials: None, locked: &[] };
    let sb = Source { positions: &b, indices: &idx, materials: None, locked: &[] };
    built(&mut reg, 10, &sa);
    let tb = reg.request(11).unwrap();
    let imp = reg.apply(Change::Deform { id: 10, bounds: t(10, 0.).bounds });
    assert!(imp.affected.iter().any(|x| x.0 == 11 && x.2 == Reason::SeamNeighbour(10)));
    reg.land(tb, build(&sb, Mode::Exact));
    let mut s = None;
    for f in 1..=10 {
        s = Some(reg.publish(f, 0, |_, _| Some(ev(View::UpscaledFlight))));
    }
    assert!(s.unwrap().items.iter().all(|x| x.tier(Effect::Visual) == Tier::Full));
    built(&mut reg, 10, &sa);
    let mut s = None;
    for f in 11..=20 {
        s = Some(reg.publish(f, 0, |_, _| Some(ev(View::UpscaledFlight))));
    }
    assert!(s.unwrap().items.iter().all(|x| x.tier(Effect::Visual) == Tier::Proxy));
}
