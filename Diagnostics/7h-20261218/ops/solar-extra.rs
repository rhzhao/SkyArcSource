// A binary coverage edit removes the front panel of one tower. Check a
// probe through that panel and one through a side that remains opaque.
// This models geometry cutouts, not alpha-tested or translucent textures.
fn coverage_case(w: &mut World) {
    let mut reg = Registry::new(direction(DAY), Reach::default());
    let tower = blocks()[0];
    let id = tower.id;
    reg.apply(Change::Add(tower.object()));
    let mut solid = Soup::default();
    solid.append(tower, None);
    let probes = [
        Probe { origin: EYE, direction: [0., 0., -1.], limit: 100. },
        Probe { origin: [25., 41.5, -2.5], direction: [-1., 0., 0.], limit: 100. },
    ];
    let (original, _) = w.variant(&solid, "coverage-solid", 1, false);
    let delayed = reg.request(id).unwrap();
    let edit = reg.apply(Change::Material { id, reflective: true });
    assert_eq!(edit.invalidated, vec![id]);
    assert_eq!(reg.land(delayed, Ok(tower.build())), Landing::Stale { current: reg.revision(id) });
    let mut open = Soup::default();
    for (i, tri) in solid.tris.iter().enumerate() {
        if tri.face != 6 {
            open.tris.push(*tri);
            open.points.extend_from_slice(&solid.points[3*i..3*i+3]);
        }
    }
    assert_eq!(open.tris.len(), 20);
    let (cutout, source) = w.variant(&open, "coverage-open", 1, false);
    assert_eq!(source, "build");
    assert_ne!(original, cutout);
    let mut complete = Soup::default();
    complete.append(tower, None);
    // The original mesh orders faces by axis then sign. The final four
    // triangles are the +Z face. Rebuild independently of the hit table.
    complete.points.truncate(60);
    complete.tris.truncate(20);
    let oracle = w.gpu.build(&complete);
    let actual = w.gpu.trace(&w.variants[&cutout].0, &probes);
    assert_eq!(actual, w.gpu.trace(&oracle, &probes));
    let old = w.gpu.trace(&w.variants[&original].0, &probes);
    assert_eq!(old[0].unwrap().1, 25.);
    assert_eq!(actual[0].unwrap().1, 35.);
    assert_eq!(old[1].unwrap().1, 20.);
    assert_eq!(actual[1].unwrap().1, 20.);
    reg.apply(Change::Material { id, reflective: false });
    let (restored, source) = w.variant(&solid, "coverage-restored", 1, false);
    assert_eq!(restored, original);
    assert!(source.starts_with("reuse:"));
    assert_eq!(w.gpu.trace(&w.variants[&restored].0, &probes), old);
    println!("COVERAGE hardware 24->20 triangles, 25->35->25 m, control=20 m, stale=1");

    // An unknown sun may not authorize a smaller AS. Read the hardware hit
    // from the selected mesh without ever tracing in an invalid direction.
    let ticket = reg.request(id).unwrap();
    assert_eq!(reg.land(ticket, Ok(tower.build())), Landing::Accepted);
    let mut frame = 0;
    for sun in [[0., 0., 0.], [10., 0.5, 0.], [20., -0.5, 0.]] {
        reg.apply(Change::Sun(sun));
        for _ in 0..9 {
            frame += 1;
            let snap = reg.publish(frame, 1, |key| {
                assert!(!key.effect.traced());
                None
            });
            let it = &snap.items[0];
            assert_eq!(it.tier(Effect::Ray), Tier::Full);
            assert!(it.proxy.is_none());
            let mut selected = Soup::default();
            selected.append(tower, it.proxy.as_deref());
            let (key, _) = w.variant(&selected, "invalid-direction", frame as u32, true);
            assert_eq!(key, original);
            assert_eq!(w.gpu.trace(&w.variants[&key].0, &probes), old);
        }
    }
    println!("DIRECTION 27 invalid frames, 54 hardware hits, full AS");
}

