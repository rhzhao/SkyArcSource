from patchlib import change
a='    #[test]\n    fn harbour_indexes_actual_hulls_and_both_ends_of_every_solar_projection()'
change("src/world/vessels.rs",a,'''    // Reordering buildings in cluster() used to invalidate the ranges of
    // all six lake rentals. A test against isolated hull meshes can't see it.
    #[test]
    fn settlement_preserves_vessel_ranges_and_separates_static_casters() {
        for atlas in [Some(127), None] {
            let m = super::super::map_settlements(true, Bake::Survey, atlas);
            let mut end = 0;
            let mut total = [0; 2];
            let mut stale = vec![];
            let mut duplicate = vec![];
            for (slot, boat) in m.vessels.iter().enumerate() {
                let r = &boat.indices;
                assert!(r.start >= end && !r.is_empty() && r.len() % 3 == 0);
                end = r.end;
                let lake = boat.waterline == 738.;
                total[usize::from(lake)] += 1;
                let center = Vec3::from_slice(&boat.sphere);
                let model = m.indices[r.start as usize..r.end as usize].iter().all(|&ix| {
                    let v = &m.vertices[ix as usize];
                    let belongs = if lake {
                        v.part == 87. && v.paint[3] == slot as f32
                    } else {
                        v.part == 5. || (70.0..84.0).contains(&v.part)
                    };
                    let p = Vec3::from_array(v.p);
                    belongs && p.cmpge(boat.low).all() && p.cmple(boat.high).all()
                        && center.distance(p) < boat.sphere[3]
                });
                let visible = m.scenery.iter().any(|t| t.far.start <= r.start && t.far.end >= r.end);
                if !model || !visible { stale.push(slot); }
                if m.casters.start < r.end && m.casters.end > r.start { duplicate.push(slot); }
            }
            eprintln!("atlas {atlas:?} sea/lake {total:?} misbound {stale:?} static {duplicate:?}");
            assert_eq!(total,[26,6]);
            assert!(stale.is_empty() && duplicate.is_empty());
        }
    }

'''+a)
