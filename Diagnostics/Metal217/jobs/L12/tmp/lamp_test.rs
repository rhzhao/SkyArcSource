
        // ------------------------------------------------------------ L12 --
        /// L12 shots: the LIGHT09 list plus cache-free references for the
        /// lake and east cameras, so every candidate view has a fresh pair.
        const L12_SHOTS: [ShotSpec; 23] = [
            SHOTS[0], SHOTS[1], SHOTS[2], SHOTS[3], SHOTS[4], SHOTS[5], SHOTS[6], SHOTS[7], SHOTS[8], SHOTS[9],
            SHOTS[10], SHOTS[11], SHOTS[12], SHOTS[13], SHOTS[14], SHOTS[15], SHOTS[16], SHOTS[17], SHOTS[18],
            ("lake-night-fresh", LAKE_T, 3, false),
            ("lake-dusk-fresh", LAKE_T, 1, false),
            ("east-night-fresh", EAST_T, 3, false),
            ("east-dusk-fresh", EAST_T, 1, false),
        ];
        const L12_FRESH: [usize; 6] = [17, 18, 19, 20, 21, 22];
        const L12_SAME: [(usize, usize); 9] = [(0, 3), (0, 7), (12, 16), (2, 17), (0, 18), (9, 19), (8, 20), (12, 21), (10, 22)];
        /// Candidate night views: (name, night shot, dusk shot, fresh night, fresh dusk).
        const L12_VIEWS: [(&str, usize, usize, usize, usize); 3] =
            [("dome-night", 2, 0, 17, 18), ("lake-night", 9, 8, 19, 20), ("east-night", 12, 10, 21, 22)];

        /// The night shot cameras exactly as `LRun::shoot` builds them.
        fn lit_views(size: [u32; 2]) -> Vec<LitView> {
            L12_VIEWS
                .iter()
                .map(|&(name, shot, ..)| {
                    let (_, time, _, flip) = L12_SHOTS[shot];
                    let mut session = Session::new(10, true);
                    session.set_weather(0);
                    session.visibility = 0;
                    let mut pose = nora::fly(&mut session, time);
                    if flip {
                        pose.yaw += 180.;
                    }
                    let (eye, vp) = nora::camera(pose, size[0] as f32 / size[1] as f32);
                    LitView { name, shot, eye: pose.p + eye, origin: pose.p, vp, size: Vec2::new(size[0] as f32, size[1] as f32) }
                })
                .collect()
        }

        impl LRun {
            /// L12: changed pixels of `x` against `base` inside a world box.
            fn inside(&self, base: &Shot, x: &Shot, lo: Vec3, hi: Vec3) -> usize {
                let (w, h) = (self.t.size[0] as f32, self.t.size[1] as f32);
                let r = project(base, lo, hi, w, h, 2., false);
                let width = self.t.size[0] as usize;
                base.f
                    .color
                    .chunks_exact(4)
                    .zip(x.f.color.chunks_exact(4))
                    .enumerate()
                    .filter(|(i, (p, q))| p != q && r.holds((i % width) as f32 + 0.5, (i / width) as f32 + 0.5))
                    .count()
            }
            /// L12: raster, lamp and snapshot identity per case. The RT
            /// count is checked exactly by `lamp_blas`, not here.
            fn lamp_identity(&mut self, label: &str, case: LampCase, a: &Done, done: &Done, l: &Ledger, pick: &LitPick) {
                let dp = done.pages as i64 - a.pages as i64;
                let dr = done.rt as i64 - a.rt as i64;
                let want = l.added as i64 - l.removed as i64;
                let owned = pick.lamps.len();
                let c = l.lights;
                let shape = match case {
                    LampCase::Off => want == 0 && l.removed == 0 && c.lamps_removed == owned && c.lamps_added == 0 && c.lamps_moved == 0,
                    LampCase::Relight => want == 0 && l.removed == 0 && c.lamps_removed == owned && c.lamps_added >= 1 && c.lamps_moved == 0,
                    LampCase::Remove => l.removed > 0 && l.added == 0 && c.lamps_removed == owned,
                    LampCase::Move => l.moved > 0 && want == 0 && c.lamps_moved == owned,
                    LampCase::Swap => l.moved > 0 && want == 0 && l.picks.len() == 2 && c.lamps_moved >= owned,
                };
                let pass = shape && dp == want && done.stamp != a.stamp && !pick.seen.is_empty();
                writeln!(
                    self.pairs,
                    "identity:{},raster={dp} rt={dr} ledger={want} removed={} added={} moved={} lamps -{} m{} +{} owned={owned} seen={} substitute={},snapshot,{:016x}>{:016x},-,-,-,{pass}",
                    case.name(),
                    l.removed,
                    l.added,
                    l.moved,
                    c.lamps_removed,
                    c.lamps_moved,
                    c.lamps_added,
                    pick.seen.len(),
                    l.substitute.unwrap_or("-"),
                    a.stamp,
                    done.stamp
                )
                .unwrap();
                if !pass {
                    self.failures.push(format!(
                        "{label} identity {}: raster {dp} ledger {want} lamps -{} m{} +{} owned {owned} stamp changed {}",
                        case.name(),
                        c.lamps_removed,
                        c.lamps_moved,
                        c.lamps_added,
                        done.stamp != a.stamp
                    ));
                }
            }
            /// L12: the real trace set against the ledger, cell by cell.
            /// Selection = the building's faces that the budget keeps;
            /// retirement = those faces leave their old cells; coverage =
            /// moved or new faces arrive in their new cells; nothing else
            /// may change (a budget tier flip would show up everywhere).
            #[allow(clippy::too_many_arguments)]
            fn lamp_blas(&mut self, out: &mut fs::File, label: &str, case: LampCase, a: &Done, x: &Done, l: &Ledger, pick: &LitPick) -> bool {
                let (Some((ca, oa, capa)), Some((cx, ox, capx))) = (&a.census, &x.census) else {
                    self.failures.push(format!("{label} blas {}: census unavailable", case.name()));
                    return false;
                };
                let low = *capx < 7_500_000;
                let mut want = vec![0i64; ca.len()];
                let (mut retired, mut covered) = (0i64, 0i64);
                for &(cell, hi, lo, d) in &l.blas {
                    let tier = usize::from(if low { lo } else { hi });
                    if tier < *ox && (cell as usize) < want.len() {
                        want[cell as usize] += d;
                        if d < 0 {
                            retired -= d;
                        } else {
                            covered += d;
                        }
                    }
                }
                let (mut changed, mut bad, mut seen_total, mut want_total) = (0usize, 0usize, 0i64, 0i64);
                let mut first = String::from("-");
                for i in 0..ca.len().min(cx.len()) {
                    let obs = i64::from(cx[i]) - i64::from(ca[i]);
                    seen_total += obs;
                    want_total += want[i];
                    changed += usize::from(obs != 0);
                    if obs != want[i] {
                        bad += 1;
                        if bad == 1 {
                            first = format!("cell {}:{} observed {obs} expected {}", i % CENSUS_SIDE, i / CENSUS_SIDE, want[i]);
                        }
                    }
                }
                let dr = x.rt as i64 - a.rt as i64;
                // Desktop tiers equal classes; the mobile split is not modelled here.
                let selected: usize = if low { usize::MAX } else { pick.blas_classes.iter().take(*ox).sum() };
                let budget = (oa, capa) == (ox, capx);
                let select_ok = match case {
                    LampCase::Remove if !low => retired as usize == selected,
                    LampCase::Move | LampCase::Swap if !low => retired as usize >= selected && retired == covered,
                    LampCase::Off | LampCase::Relight => retired == 0 && covered == 0,
                    _ => true,
                };
                let pass = budget && bad == 0 && seen_total == dr && want_total == dr && select_ok;
                writeln!(
                    out,
                    "{label},{},{oa}>{ox},{capa}>{capx},{},{retired},{covered},{want_total},{seen_total},{dr},{changed},{bad},{first},{pass}",
                    case.name(),
                    if selected == usize::MAX { "-".to_string() } else { selected.to_string() }
                )
                .unwrap();
                if !pass {
                    self.failures.push(format!(
                        "{label} blas {}: budget same {budget}, mismatched cells {bad} ({first}), expected {want_total}, census {seen_total}, rt {dr}, selected {selected}, retired {retired}, covered {covered}",
                        case.name()
                    ));
                }
                pass
            }
        }

        #[test]
        #[ignore = "Mac Metal L12: owned street lamps on a real building, same-snapshot comparison"]
        fn dyn_lamp_rebuild() {
            let out = PathBuf::from(env::var_os("SKYARC_LAMP_OUT").expect("SKYARC_LAMP_OUT"));
            fs::create_dir(&out).unwrap();
            let size = match env::var("SKYARC_LAMP_SIZE").as_deref() {
                Ok("q2") => [2853, 2007],
                _ => [1536, 1081],
            };
            let list = |var: &str| -> Vec<LampCase> {
                match env::var(var).as_deref() {
                    Ok("none") => vec![],
                    Ok(s) => s.split(',').map(|x| LampCase::parse(x.trim()).unwrap_or_else(|| panic!("unknown L12 case {x:?}"))).collect(),
                    Err(_) => LampCase::ALL.to_vec(),
                }
            };
            let (cases, twice) = (list("SKYARC_LAMP_CASES"), list("SKYARC_LAMP_TWICE"));
            let require_blas = env::var_os("SKYARC_LAMP_REQUIRE_BLAS").is_some();
            let file = |name: &str| fs::File::create_new(out.join(name)).unwrap();
            let mut failures = vec![];
            objc::rc::autoreleasepool(|| {
                let d = Device::system_default().unwrap();
                let q = d.new_command_queue();
                let t = Targets::new(&d, size).unwrap();
                fs::write(
                    out.join("dims.csv"),
                    format!("kind,w,h\ncolor,{},{}\nmirror,{},{}\n", size[0], size[1], t.mirror.width(), t.mirror.height()),
                )
                .unwrap();
                let mut run = LRun {
                    d,
                    q,
                    t,
                    save: env::var_os("SKYARC_LAMP_NOSAVE").is_none(),
                    out: out.clone(),
                    frames: file("frames.csv"),
                    pairs: file("pairs.csv"),
                    scenes: file("scenes.csv"),
                    ledger: file("ledger.csv"),
                    regions: file("regions.csv"),
                    summary: file("summary.csv"),
                    failures: vec![],
                };
                let mut blas = file("blas.csv");
                let mut gates = file("gates.csv");
                let mut notes = file("notes.txt");
                writeln!(run.frames, "scene,revision,stamp,shot,t,period,flip,planar,color,mirror,file").unwrap();
                writeln!(run.pairs, "check,shot,expect,diff_px,bbox,mirror_px,district_px,pass").unwrap();
                writeln!(run.scenes, "scene,revision,case,stamp,summary,build_s,mib").unwrap();
                writeln!(run.ledger, "scene,{HEADER}").unwrap();
                writeln!(run.regions, "scene,case,shot,period,flip,diff_px,object_px,sprite_px,lamp_px,shade_px,other_px,mirror_px,object_view").unwrap();
                writeln!(run.summary, "scene,case,revision,shell,view,owned,seen,sole,px,walls,blas_classes,lamps_removed,lamps_moved,lamps_added,raster_delta,rt_delta,shots_changed,view_px,wall_px,dusk_px,mirror_changed_shots,substitute").unwrap();
                writeln!(blas, "scene,case,open,cap,selected,retired,covered,expected,census,rt_delta,cells_changed,cells_mismatched,first_mismatch,pass").unwrap();
                writeln!(gates, "scene,case,gate,value,pass").unwrap();
                let views = lit_views(size);
                for v in &views {
                    writeln!(notes, "view {} shot {} eye {:.1},{:.1},{:.1} pose {:.1},{:.1},{:.1}", v.name, v.shot, v.eye.x, v.eye.y, v.eye.z, v.origin.x, v.origin.y, v.origin.z).unwrap();
                }

                // A: empty revision through the same plumbing.
                let Some(a) = run.scene_with("A", "baseline", &revision(Case::Baseline, 1), &L12_SHOTS, &L12_FRESH, &L12_SAME) else {
                    failures = std::mem::take(&mut run.failures);
                    return;
                };
                // Negative controls, both must fail and leave A: the LIGHT09
                // invalid beacon revision unchanged, and a Lit revision
                // without any night view.
                {
                    let bad = Revision {
                        id: 2,
                        views: vec![],
                        ops: vec![Op::Remove {
                            label: "LIGHT-X1 invalid",
                            target: Target::Beacon { near: Vec3::new(-20000., 0., -20000.), radius: 1. },
                        }],
                    };
                    match Scene::build_world(&run.d, &run.q, Default::default(), Some(&bad)) {
                        Ok(_) => run.failures.push("invalid lit revision built".into()),
                        Err(e) => writeln!(run.scenes, "rollback,2,invalid-lit,-,{},-,-", e.replace(',', ";")).unwrap(),
                    }
                    match Scene::build_world(&run.d, &run.q, Default::default(), Some(&lamp_revision(LampCase::Off, 3, vec![]))) {
                        Ok(_) => run.failures.push("lamp revision without views built".into()),
                        Err(e) => writeln!(run.scenes, "rollback,3,invalid-lamp,-,{},-,-", e.replace(',', ";")).unwrap(),
                    }
                }
                let mut gate = |run: &mut LRun, label: &str, case: &str, name: &str, value: String, pass: bool| {
                    writeln!(gates, "{label},{case},{name},{value},{pass}").unwrap();
                    if !pass {
                        run.failures.push(format!("{label} {case}: gate {name} failed ({value})"));
                    }
                };
                let mut kept: Vec<(LampCase, Done)> = vec![];
                for (k, &case) in cases.iter().enumerate() {
                    let label = format!("P{}", k + 1);
                    let rev = lamp_revision(case, 70 + k as u64, views.clone());
                    let Some(done) = run.scene_with(&label, case.name(), &rev, &L12_SHOTS, &L12_FRESH, &L12_SAME) else { continue };
                    let l = done.ledger.clone().unwrap_or_default();
                    let Some(pick) = l.lit.clone() else {
                        run.failures.push(format!("{label} {}: no lit pick in the ledger", case.name()));
                        continue;
                    };
                    run.lamp_identity(&label, case, &a, &done, &l, &pick);
                    run.lamp_blas(&mut blas, &label, case, &a, &done, &l, &pick);
                    let in_blas: usize = pick.blas_classes.iter().take(3).sum();
                    if in_blas == 0 {
                        writeln!(notes, "{label} {}: shell#{} has no face in trace classes 0-2; RT retirement and coverage are vacuous for it", case.name(), pick.shell).unwrap();
                        if require_blas {
                            run.failures.push(format!("{label} {}: chosen building is not in the BLAS", case.name()));
                        }
                    }
                    let (_, night, dusk, ..) = L12_VIEWS.iter().copied().find(|v| v.1 == pick.shot).unwrap_or(L12_VIEWS[0]);
                    let light_only = matches!(case, LampCase::Off | LampCase::Relight);
                    let (mut changed, mut mirrored, mut view_px, mut wall_px, mut dusk_px) = (0, 0, 0, 0, 0);
                    for (i, &(name, _, period, flip)) in L12_SHOTS.iter().enumerate() {
                        // Lamps light nothing before night: light-only edits
                        // must leave every day, dusk and sunset shot equal.
                        let expect_equal = light_only && period < 3;
                        let (n, m) = run.compare(&format!("{label}:{}-vs-A", case.name()), name, &a.shots[i].f, &done.shots[i].f, expect_equal);
                        let sp = run.split(&a.shots[i], &done.shots[i], &l, period);
                        writeln!(
                            run.regions,
                            "{label},{},{name},{period},{flip},{},{},{},{},{},{},{},{}",
                            case.name(),
                            sp.total,
                            sp.object,
                            sp.sprite,
                            sp.lamp,
                            sp.shade,
                            sp.other,
                            m.map_or("-".into(), |m| m.to_string()),
                            sp.view
                        )
                        .unwrap();
                        changed += usize::from(n > 0);
                        mirrored += usize::from(m.unwrap_or(0) > 0);
                        if i == night {
                            view_px = n;
                            wall_px = run.inside(&a.shots[i], &done.shots[i], pick.lo, pick.hi);
                        }
                        if i == dusk {
                            dusk_px = n;
                        }
                    }
                    let name = case.name();
                    gate(&mut run, &label, name, "chosen-view-changed", format!("{}={view_px}", pick.view), view_px > 0);
                    if case == LampCase::Off {
                        // The owned lamp really lights the building's own wall.
                        gate(&mut run, &label, name, "owned-lamp-lights-own-wall", format!("{wall_px}px in shell#{}", pick.shell), wall_px > 0);
                    }
                    if !light_only {
                        // Geometry edits are also visible under low sun.
                        gate(&mut run, &label, name, "chosen-view-dusk-changed", format!("{dusk_px}"), dusk_px > 0);
                    }
                    let c = l.lights;
                    writeln!(
                        run.summary,
                        "{label},{name},{},{},{},{},{},{},{:.0},{},{:?},{},{},{},{},{},{changed},{view_px},{wall_px},{dusk_px},{mirrored},{}",
                        rev.id,
                        pick.shell,
                        pick.view,
                        pick.lamps.len(),
                        pick.seen.len(),
                        pick.sole,
                        pick.px,
                        pick.walls,
                        pick.blas_classes,
                        c.lamps_removed,
                        c.lamps_moved,
                        c.lamps_added,
                        done.pages as i64 - a.pages as i64,
                        done.rt as i64 - a.rt as i64,
                        l.substitute.unwrap_or("-")
                    )
                    .unwrap();
                    kept.push((case, done));
                }
                // The same building, lamps and view in every case.
                let picks: Vec<(usize, Vec<usize>, &str)> = kept
                    .iter()
                    .filter_map(|(_, d)| d.ledger.as_ref()?.lit.as_ref().map(|p| (p.shell, p.lamps.clone(), p.view)))
                    .collect();
                writeln!(notes, "picks {picks:?}").unwrap();
                if picks.windows(2).any(|w| w[0] != w[1]) {
                    run.failures.push(format!("L12 pick unstable across cases: {picks:?}"));
                }
                // Relight installs light that lamp-off does not have.
                if let (Some((_, off)), Some((_, re))) =
                    (kept.iter().find(|(c, _)| *c == LampCase::Off), kept.iter().find(|(c, _)| *c == LampCase::Relight))
                {
                    if let Some(p) = off.ledger.as_ref().and_then(|l| l.lit.clone()) {
                        let (n, _) = run.compare("relight-vs-off", L12_SHOTS[p.shot].0, &off.shots[p.shot].f, &re.shots[p.shot].f, false);
                        gate(&mut run, "P*", "lamp-relight", "new-lamps-visible", format!("{n}"), n > 0);
                    }
                }
                // Same revision rebuilt from scratch: identical snapshot,
                // ledger (object and lamp ids included) and every image.
                for (k, &case) in twice.iter().enumerate() {
                    let Some((_, first)) = kept.iter().find(|(c, _)| *c == case) else { continue };
                    let label = format!("R{}", k + 1);
                    let Some(again) =
                        run.scene_with(&label, case.name(), &lamp_revision(case, 90 + k as u64, views.clone()), &L12_SHOTS, &L12_FRESH, &L12_SAME)
                    else {
                        continue;
                    };
                    for (i, &(name, ..)) in L12_SHOTS.iter().enumerate() {
                        run.compare(&format!("{label}={}", case.name()), name, &first.shots[i].f, &again.shots[i].f, true);
                    }
                    let lines = |d: &Done| {
                        d.ledger.as_ref().map(|l| l.lines.iter().map(|x| x.split_once(',').map_or(x.clone(), |y| y.1.to_string())).collect::<Vec<_>>())
                    };
                    let census = |d: &Done| d.census.as_ref().map(|c| hash(bytemuck::cast_slice(&c.0)));
                    if first.stamp != again.stamp || lines(first) != lines(&again) || census(first) != census(&again) {
                        run.failures.push(format!("{}: rebuild differs (stamp, ledger or census)", case.name()));
                    }
                }
                // Switch back: the empty revision again reproduces A exactly.
                if let Some(a2) = run.scene_with("A2", "baseline", &revision(Case::Baseline, 99), &L12_SHOTS, &L12_FRESH, &L12_SAME) {
                    for (i, &(name, ..)) in L12_SHOTS.iter().enumerate() {
                        run.compare("A2=A", name, &a.shots[i].f, &a2.shots[i].f, true);
                    }
                    let census = |d: &Done| d.census.as_ref().map(|c| c.0.clone());
                    if a2.stamp != a.stamp || census(&a2) != census(&a) {
                        run.failures.push("A2 stamp or census differs from A".into());
                    }
                }
                failures = std::mem::take(&mut run.failures);
            });
            fs::write(out.join("failures.txt"), failures.join("\n") + "\n").unwrap();
            assert!(failures.is_empty(), "{failures:#?}");
        }
