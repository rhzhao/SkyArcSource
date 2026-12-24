
    // ---- R3: publisher (C06-R2-01/02/04/06, JC-R2-01/02/03) ----

    const ALLP: &[Part] = &ALL_PARTS;

    fn deliver_all(p: &mut Publisher) -> Snapshot {
        let (g, vv) = p.building().unwrap();
        for part in p.needed() {
            p.deliver(g, part, vv).unwrap();
        }
        p.commit().unwrap()
    }
    fn published(p: &mut Publisher, d: Delta, rev: u64) -> Snapshot {
        p.target(d, rev, &[]).unwrap();
        let s = deliver_all(p);
        p.confirm(s.gen).unwrap();
        s
    }

    #[test]
    fn superseded_build_keeps_its_dirty_domains() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        p.target(Delta::RESIDENT, 3, &[]).unwrap();
        assert_eq!(p.pending(), Delta(Delta::GEOM.0 | Delta::RESIDENT.0));
        assert_eq!(p.needed().len(), 7, "the superseded removal still rebuilds every geometry part");
        // Retry keeps it; Revert clears it and names the revision to restore.
        let (g, _) = p.building().unwrap();
        let fb = p.fail(g, Fail::Retry).unwrap();
        assert_eq!(fb.revert_world_to, None);
        p.target(Delta::LIGHT, 4, &[]).unwrap();
        assert_eq!(p.needed().len(), 7);
        let (g, _) = p.building().unwrap();
        let fb = p.fail(g, Fail::Revert).unwrap();
        assert_eq!(fb.revert_world_to, Some(1));
        assert_eq!(p.pending(), Delta::NONE);
        assert!(p.take_retired().is_empty(), "nothing was delivered");
    }

    #[test]
    fn empty_or_unknown_delta_is_a_full_build() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        published(&mut p, Delta::ALL, 1);
        for d in [Delta::NONE, Delta(8), Delta(0x81)] {
            p.target(d, 2, &[]).unwrap();
            assert_eq!(p.needed().len(), 7, "{d:?}");
        }
    }

    #[test]
    fn probation_confirm_and_zero_rebuild_rollback() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        p.target(Delta::ALL, 1, &[]).unwrap();
        let s0 = deliver_all(&mut p);
        assert_eq!(p.in_probation(), Some(s0.gen));
        assert!(p.fail(s0.gen, Fail::Revert).is_err(), "first commit: no LKG to return to");
        p.confirm(s0.gen).unwrap();
        assert_eq!(p.lkg(), Some(&s0));
        let g2 = p.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        assert_eq!(s2.gen, g2);
        assert!(p.take_retired().is_empty(), "replaced versions are held during probation");
        assert!(p.target(Delta::LIGHT, 3, &[]).is_err(), "no new edit during probation");
        assert!(p.drop_parts(&[Part::Rt]).is_err());
        let fb = p.fail(s2.gen, Fail::Revert).unwrap();
        let s3 = fb.snapshot.clone();
        assert_eq!(fb.revert_world_to, Some(1));
        assert_eq!(s3.parts, s0.parts, "LKG parts reused, zero rebuild");
        assert!(s3.gen > s2.gen);
        assert!(s3.vv.geom > s2.vv.geom && s3.vv.light > s2.vv.light && s3.vv.resident > s2.vv.resident);
        assert_eq!(p.snapshot(), Some(&s3));
        let mut r = p.take_retired();
        r.sort();
        assert_eq!(r.len(), 7);
        assert!(r.iter().all(|x| x.gen == s2.gen), "only the failed commit's fresh parts");
        assert!(p.confirm(s2.gen).is_err());
        assert!(p.deliver(s2.gen, Part::Rt, s2.vv).is_err());
        // Confirm path retires the replaced versions.
        p.target(Delta::LIGHT, 5, &[]).unwrap();
        let s4 = deliver_all(&mut p);
        p.confirm(s4.gen).unwrap();
        let mut r = p.take_retired();
        r.sort();
        assert_eq!(r, vec![Retired { part: Part::Shadow, gen: s0.gen }, Retired { part: Part::Lighting, gen: s0.gen }]);
        assert_eq!(s4.version(Part::Rt), Some(s0.gen), "inherited from the published snapshot");
    }

    #[test]
    fn pressure_never_retires_the_published_snapshot() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        let g = p.target(Delta::GEOM, 2, &[]).unwrap();
        let (_, vv) = p.building().unwrap();
        p.deliver(g, Part::Rt, vv).unwrap();
        p.pressure(Pressure::L1);
        assert!(p.take_retired().is_empty(), "L1 keeps the build");
        p.pressure(Pressure::L2);
        assert_eq!(p.take_retired(), vec![Retired { part: Part::Rt, gen: g }]);
        assert_eq!(p.snapshot(), Some(&s1));
        assert_eq!(p.pending(), Delta::GEOM, "edit stays pending after L2");
        p.target(Delta::NONE, 3, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        p.pressure(Pressure::L1);
        let r = p.take_retired();
        assert_eq!(r.len(), 7, "standby released early");
        assert!(r.iter().all(|x| x.gen == s1.gen));
        assert_eq!(p.snapshot(), Some(&s2), "published snapshot untouched");
        assert!(p.fail(s2.gen, Fail::Revert).is_err(), "LKG no longer intact");
        p.confirm(s2.gen).unwrap();
    }

    #[test]
    fn drop_parts_is_atomic_and_reversible() {
        let mut a = Publisher::new(ALLP, false).unwrap();
        assert_eq!(a.drop_parts(&[Part::Rt]).unwrap(), None, "before the first commit");
        assert!(!a.required().contains(&Part::Rt) && !a.required().contains(&Part::GlassMask));
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        let d = p.drop_parts(&[Part::Rt]).unwrap().unwrap();
        assert!(d.gen > s1.gen && d.vv == s1.vv);
        assert!(d.version(Part::Rt).is_none() && d.version(Part::GlassMask).is_none());
        let mut r = p.take_retired();
        r.sort();
        assert_eq!(r, vec![Retired { part: Part::Rt, gen: s1.gen }, Retired { part: Part::GlassMask, gen: s1.gen }]);
        check_frame(&d, &d.parts, &[]).unwrap();
        p.enable_parts(&[Part::Rt, Part::GlassMask]);
        p.target(Delta::LIGHT, 2, &[]).unwrap();
        let n = p.needed();
        assert!(n.contains(&Part::Rt) && n.contains(&Part::GlassMask));
        // Arm A (no GlassMask): dropping Rt is fine.
        let arm_a = [Part::Geometry, Part::Rt, Part::Material, Part::Shadow, Part::Lighting];
        let mut q = Publisher::new(&arm_a, false).unwrap();
        published(&mut q, Delta::ALL, 1);
        assert!(q.drop_parts(&[Part::Rt]).unwrap().is_some());
        assert!(q.drop_parts(&[Part::GlassMask]).is_err(), "not required");
    }

    #[test]
    fn check_frame_with_user_rt_off() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s = published(&mut p, Delta::ALL, 1);
        let bound: Vec<(Part, Gen)> = s.parts.iter().copied().filter(|(q, _)| !matches!(q, Part::Rt | Part::GlassMask)).collect();
        check_frame(&s, &bound, &[Part::Rt, Part::GlassMask]).unwrap();
        assert!(check_frame(&s, &bound, &[]).is_err());
        assert!(check_frame(&s, &s.parts, &[Part::Rt]).is_err(), "bound and skipped");
        assert!(check_frame(&s, &[], &[]).is_err());
        let mut twice = s.parts.clone();
        twice.push(s.parts[0]);
        assert!(check_frame(&s, &twice, &[]).is_err());
    }

    #[test]
    fn fingerprints_inherit_only_unchanged_inputs() {
        let a = synth(vec![tri(0, 0, -10.0, 1), tri(1, 2, 0.0, 5), tri(1, 3, 0.5, 5)]);
        let mut w = World::new(a.clone());
        let r = w.edit(Edit::Paint { from: [5, 0, 0, 1], to: [9, 0, 0] }).unwrap();
        assert_eq!(r.delta, Delta::GEOM);
        assert!(r.impact.iter().any(|i| i.owner == 1 && i.effect == Effect::Material));
        let all: BTreeSet<Part> = ALL_PARTS.into_iter().collect();
        for on in [false, true] {
            let mut p = Publisher::new(ALLP, on).unwrap();
            p.target(Delta::ALL, a.rev, &a.part_fps(&all)).unwrap();
            let s = deliver_all(&mut p);
            p.confirm(s.gen).unwrap();
            p.target(r.delta, r.next.rev, &r.next.part_fps(&all)).unwrap();
            let n = p.needed();
            if on {
                assert_eq!(n, vec![Part::Geometry, Part::Rt, Part::Material, Part::Lighting]);
            } else {
                assert_eq!(n.len(), 7);
            }
        }
        // Different inputs never share a fingerprint here; length is part of it.
        assert_ne!(fp(b"abc"), fp(b"abd"));
        assert_ne!(fp(&[0u8; 8]), fp(&[0u8; 16]));
        assert_ne!(a.part_fp(Part::Material), r.next.part_fp(Part::Material));
        assert_eq!(a.part_fp(Part::Rt).len, r.next.part_fp(Part::Rt).len);
    }

    #[test]
    fn segments_follow_the_part_version() {
        let s = synth(vec![tri(0, 0, -10.0, 1), tri(1, 2, 0.0, 5), tri(1, 3, 0.5, 5), tri(0, 4, 9.0, 1)]);
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        let v1 = s1.version(Part::Segments).unwrap();
        let t = [Seg { first: 0, count: 1, part: v1 }, Seg { first: 1, count: 2, part: v1 }, Seg { first: 3, count: 1, part: v1 }];
        segments_cover(&s, v1, &t).unwrap();
        assert!(segments_cover(&s, v1, &t[..2]).is_err(), "missing tail");
        assert!(segments_cover(&s, v1, &[t[1], t[0], t[2]]).is_err(), "reorder");
        assert!(segments_cover(&s, v1, &[Seg { first: 0, count: 2, part: v1 }, Seg { first: 2, count: 2, part: v1 }]).is_err(), "straddles");
        // Residency-only change: Segments rebuilds, the old table is refused.
        p.target(Delta::RESIDENT, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        let v2 = s2.version(Part::Segments).unwrap();
        assert_ne!(v1, v2);
        assert!(segments_cover(&s, v2, &t).is_err());
        visible_subset(&t, &[t[0], t[2]]).unwrap();
        assert!(visible_subset(&t, &[t[2], t[0]]).is_err());
    }

    #[test]
    fn huge_finite_sun_does_not_overflow() {
        assert!(unit([1e30, 1e30, 0.0]).is_some());
        let r = shadow_reach(100.0, [1e30, 1e30, 0.0]).unwrap();
        assert!((r - 100.0).abs() < 0.01, "45° stays 100 m, not 0");
        assert!(unit([0.0; 3]).is_none() && unit([f32::INFINITY, 0.0, 0.0]).is_none());
        let mut w = World::new(synth(vec![tri(1, 0, 0.0, 1)]));
        let r = w.edit(Edit::Relight { sun: [1e30, 1e30, 0.0], lights_changed: false }).unwrap();
        assert!((r.next.sun[1] - std::f32::consts::FRAC_1_SQRT_2).abs() < 1e-6);
    }

    #[test]
    fn world_reverts_to_a_published_revision() {
        let mut w = World::new(synth(vec![tri(0, 0, -10.0, 1), tri(1, 2, 0.0, 5)]));
        let base = w.cur.clone();
        w.edit(Edit::Remove { id: 1 }).unwrap();
        w.edit(Edit::Relight { sun: [0.0, 1.0, 0.0], lights_changed: true }).unwrap();
        let r = w.revert_to(base.rev).unwrap();
        assert_eq!(r.next.hit_digest(), base.hit_digest());
        assert!(r.next.rev > base.rev && r.delta == Delta(Delta::GEOM.0 | Delta::LIGHT.0));
        assert!(w.revert_to(999).is_err());
    }

    #[test]
    #[ignore = "needs C05_FIXTURE"]
    fn real_shared_material_paint() {
        let s = fixture();
        let mut hist: BTreeMap<[u32; 4], usize> = BTreeMap::new();
        for t in s.tris.iter().filter(|t| t.owner == 1) {
            *hist.entry(t.surf).or_default() += 1;
        }
        let (&from, _) = hist.iter().max_by_key(|(k, v)| (**v, std::cmp::Reverse(**k))).unwrap();
        let users = s.tris.iter().filter(|t| t.surf == from).count();
        let outside = s.tris.iter().filter(|t| t.surf == from && t.owner != 1).count();
        let mut w = World::new(s.clone());
        let r = w.edit(Edit::Paint { from, to: [1.0f32.to_bits(), 0, 1.0f32.to_bits()] }).unwrap();
        let changed = s.tris.iter().zip(&r.next.tris).filter(|(a, b)| a != b).count();
        assert_eq!(changed, users, "every user of the shared word, inside and outside K06-340");
        assert!(r.remap.iter().enumerate().all(|(i, &j)| j == i as u32));
        assert!(s.tris.iter().zip(&r.next.tris).all(|(a, b)| a.p == b.p && a.surf[3] == b.surf[3]));
        assert!(r.impact.iter().any(|i| i.owner == 1 && i.effect == Effect::Main));
        assert_eq!(r.impact.iter().any(|i| i.owner == 0), outside > 0);
        assert_eq!(s.part_fp(Part::Shadow), r.next.part_fp(Part::Shadow));
        assert_ne!(s.part_fp(Part::Rt), r.next.part_fp(Part::Rt));
        println!("C05 paint: word {from:x?} users {users} outside K06-340 {outside}");
    }
}
