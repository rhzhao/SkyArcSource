fn tests(real: &[Arc<Page>]) {
    let mut f = File::create("controls.log").unwrap();
    let mut checks = 0;
    let mut ok = |name: &str, b: bool| {
        assert!(b, "{name}");
        checks += 1;
        writeln!(f, "ok {name}").unwrap()
    };
    let first = tiny(1, &[0, 33, 37]);
    let second = tiny(2, &[47, 40]);
    let generic = tiny(3, &[33, -1]);
    let pair = vec![first.clone(), second.clone()];
    let triple = vec![first.clone(), second.clone(), generic.clone()];
    let mut a = Issuer::default();
    let rejects = |a: &Issuer, s: &Scene, ctx: Frame| {
        let mut calls = 0;
        let mut fallback = 0;
        let no = a
            .dispatch(s, ctx, |_| calls += 1, || fallback += 1)
            .is_none();
        no && calls == 0 && fallback == 1
    };
    let publish = |a: &mut Issuer, pages: &[Arc<Page>]| {
        let ticket = a.begin(pages).unwrap();
        let live = (*ticket.0).clone();
        assert!(a.commit(ticket.build().unwrap(), &live));
        live
    };
    let live = publish(&mut a, &pair);
    ok(
        "odd UInt16 tile remains eligible; no new offset",
        first.tiles[1].far.start == 3 && first.id.w == 2 && first.classify() == Key::Six,
    );
    ok(
        "mixed or unsupported material retains F",
        generic.classify() == Key::F,
    );
    let mut keys = vec![];
    let hold = a
        .issue(&live, active(), |k| keys.extend_from_slice(k))
        .unwrap();
    ok("two-page dynamic length", keys == [Key::Six, Key::Nine]);
    let retired = Arc::downgrade(&hold);
    let old = a.begin(&pair).unwrap();
    let stale = old.build().unwrap();
    ok(
        "pending edit disables previous specialization",
        rejects(&a, &live, active()),
    );
    let t = a.begin(&triple).unwrap();
    let newest = (*t.0).clone();
    ok(
        "reserved IDs strictly increase",
        0 < live.epoch.get()
            && live.epoch < stale.ticket.0.epoch
            && stale.ticket.0.epoch < newest.epoch,
    );
    ok(
        "late completion while newer work pending",
        !a.commit(stale.clone(), &live),
    );
    let good = t.build().unwrap();
    let mut wrong = good.clone();
    wrong.keys[2] = Key::Nine;
    ok(
        "wrong last classification blocks entire commit",
        !a.commit(wrong, &newest) && rejects(&a, &newest, active()),
    );
    let mut last = newest.clone();
    last.pages[2] = live.pages[1].clone();
    ok(
        "unseen stale final page blocks commit",
        !a.commit(good.clone(), &last),
    );
    ok(
        "newest complete scene publishes",
        a.commit(good.clone(), &newest),
    );
    ok(
        "late completion after newer publication",
        !a.commit(stale, &live),
    );
    ok("duplicate commit refused", !a.commit(good, &newest));
    ok(
        "old frame still owns complete immutable data",
        retired.upgrade().is_some() && hold.epoch == live.epoch,
    );
    drop(hold);
    ok(
        "old publication released after last lease",
        retired.upgrade().is_none(),
    );
    ok("old scene never admitted", rejects(&a, &live, active()));
    let mut owner = Issuer::default();
    let sibling = owner.begin(&triple).unwrap();
    ok(
        "fresh owner cannot reuse earlier serial",
        sibling.0.epoch > newest.epoch,
    );
    let external = (*sibling.0).clone();
    ok(
        "unrelated worker cannot publish",
        !a.commit(sibling.build().unwrap(), &external),
    );
    let mut equal_serial = (*newest.pages.last().unwrap().as_ref()).clone();
    equal_serial.material = Arc::new(());
    let mut forged = newest.clone();
    forged.pages[2] = Arc::new(equal_serial);
    ok(
        "new buffer with old count and serial",
        rejects(&a, &forged, active()),
    );
    for j in 0..newest.pages.len() {
        for (kind, edit) in [
            ("v", 0),
            ("i", 1),
            ("mat", 2),
            ("tiles", 3),
            ("mesh", 4),
            ("serial", 5),
        ] {
            let mut live = newest.clone();
            let mut page = (*live.pages[j]).clone();
            match edit {
                0 => page.vertex = Arc::new(()),
                1 => page.index = Arc::new(()),
                2 => page.material = Arc::new(()),
                3 => page.tiles = Arc::new(()),
                4 => page.geometry = tiny(j + 1, &[33, 33]),
                _ => page.generation = external.epoch,
            }
            live.pages[j] = Arc::new(page);
            ok(
                &format!("page {} {kind} mismatch with zero emission", j + 1),
                rejects(&a, &live, active()),
            );
        }
    }
    for j in 0..newest.domains.len() {
        let mut live = newest.clone();
        live.domains[j] = Arc::new(live.epoch);
        ok(
            &format!("domain {j} rebound, same epoch"),
            rejects(&a, &live, active()),
        );
        live.domains[j] = Arc::new(external.epoch);
        ok(
            &format!("domain {j} changed epoch"),
            rejects(&a, &live, active()),
        );
    }
    for period in 0..2 {
        for defect in 0..5 {
            let mut live = newest.clone();
            let lib = Arc::make_mut(&mut live.pipes[period]);
            match defect {
                0 => lib.entry[1] = None,
                1 => lib.entry[2] = None,
                2 => lib.frozen = "other F",
                3 => lib.candidate = "other build",
                _ => lib.period = (1 - period) as u8,
            }
            ok(
                &format!("PSO set {period} defect {defect}, no partial emission"),
                rejects(&a, &live, active()),
            );
        }
    }
    let mut short = newest.clone();
    short.pages.pop();
    ok("missing terminal page", rejects(&a, &short, active()));
    let mut reordered = newest.clone();
    reordered.pages.swap(1, 2);
    ok("page reorder", rejects(&a, &reordered, active()));
    let mut extra = newest.clone();
    extra.pages.push(extra.pages[0].clone());
    ok("extra page", rejects(&a, &extra, active()));
    for (name, ctx) in [
        ("default off", Frame::default()),
        (
            "map",
            Frame {
                pass: Pass::Map,
                ..active()
            },
        ),
        (
            "preview",
            Frame {
                pass: Pass::Preview,
                ..active()
            },
        ),
        (
            "reflection",
            Frame {
                pass: Pass::Reflection,
                ..active()
            },
        ),
        (
            "shadow",
            Frame {
                pass: Pass::Shadow,
                ..active()
            },
        ),
        (
            "init",
            Frame {
                pass: Pass::Init,
                ..active()
            },
        ),
        (
            "GP",
            Frame {
                pass: Pass::GP,
                ..active()
            },
        ),
        (
            "other quality",
            Frame {
                quality: 0,
                ..active()
            },
        ),
        (
            "non-key weather",
            Frame {
                weather: 1,
                ..active()
            },
        ),
        (
            "unknown aircraft",
            Frame {
                arc07: false,
                ..active()
            },
        ),
        (
            "RT off",
            Frame {
                hardware_rt: false,
                ..active()
            },
        ),
        (
            "FX off",
            Frame {
                spatial: false,
                ..active()
            },
        ),
        (
            "other period",
            Frame {
                period: 2,
                ..active()
            },
        ),
        (
            "alternate geometry",
            Frame {
                alternate_geometry: true,
                ..active()
            },
        ),
        (
            "edit pending",
            Frame {
                edit_pending: true,
                ..active()
            },
        ),
    ] {
        ok(name, rejects(&a, &newest, ctx))
    }
    let mut batch = vec![];
    a.issue(&newest, active(), |k| batch.extend_from_slice(k))
        .unwrap();
    ok(
        "three-page addition recomputes F fallback",
        batch == [Key::Six, Key::Nine, Key::F],
    );
    let single = publish(&mut a, &[first]);
    ok(
        "one-page deletion publishes under fresh generation",
        single.epoch > newest.epoch
            && a.issue(&single, active(), |k| assert_eq!(k, [Key::Six]))
                .is_some(),
    );
    ok(
        "empty upload fails closed",
        a.begin(&[]).unwrap().build().is_none() && rejects(&a, &single, active()),
    );
    ok(
        "duplicate slot rejected",
        a.begin(&[second.clone(), second])
            .unwrap()
            .build()
            .is_none(),
    );
    let retry = publish(&mut a, &pair);
    ok(
        "recovery consumes new generation",
        retry.epoch > single.epoch,
    );
    let ceiling = AtomicU64::new(u64::MAX - 1);
    let last = a.start(&pair, reserve(&ceiling)).unwrap();
    let max = (*last.0).clone();
    ok(
        "last nonzero generation usable",
        max.epoch.get() == u64::MAX && a.commit(last.build().unwrap(), &max),
    );
    ok(
        "overflow never wraps",
        a.start(&pair, reserve(&ceiling)).is_none()
            && a.poisoned
            && rejects(&a, &max, active())
            && ceiling.load(Ordering::Relaxed) == u64::MAX,
    );
    let mut lower = Issuer::default();
    let fresh = publish(&mut lower, &pair);
    ok(
        "non-increasing request poisons owner",
        lower.start(&pair, Some(fresh.epoch)).is_none() && rejects(&lower, &fresh, active()),
    );
    let mut arb = Issuer::default();
    for n in [real.len() - 1, real.len(), real.len() + 1] {
        let mut p = real.to_vec();
        p.push(tiny(real.len() + 1, &[33, 33]));
        p.truncate(n);
        let live = publish(&mut arb, &p);
        let mut visible = 0;
        arb.issue(&live, active(), |k| visible = k.len()).unwrap();
        ok(&format!("real atlas span size {n}"), visible == n);
        let mut hidden = live.clone();
        Arc::make_mut(hidden.pages.last_mut().unwrap()).index = Arc::new(());
        ok(
            &format!("real atlas stale last buffer {n}"),
            rejects(&arb, &hidden, active()),
        );
    }
    let mut mixed = Issuer::default();
    let mut pending = vec![];
    for _ in 0..128 {
        pending.push(mixed.begin(&pair).unwrap().build().unwrap())
    }
    let last = pending.pop().unwrap();
    let live = (*last.ticket.0).clone();
    let stale_rejected = pending.into_iter().rev().all(|x| !mixed.commit(x, &live));
    ok(
        "127 stale workers rejected before latest commit",
        stale_rejected && mixed.commit(last, &live),
    );
    let mut same_clock = vec![];
    let fixture = AtomicU64::new(0);
    for _ in 0..4096 {
        same_clock.push(reserve(&fixture).unwrap().get());
    }
    ok(
        "4096 nonzero contiguous reservations",
        same_clock.iter().copied().eq(1..=4096),
    );
    // Force all keys to bypass the candidate on a real last-page mismatch
    // even for a view where no draw on that page would have been emitted.
    let mut all = Issuer::default();
    let live = publish(&mut all, real);
    let mut stale = live.clone();
    Arc::make_mut(stale.pages.last_mut().unwrap()).material = Arc::new(());
    let mut stream = vec![];
    let mut touched = 0;
    let lease = all.dispatch(
        &stale,
        active(),
        |_| touched += 1,
        || stream.resize(real.len(), Key::F),
    );
    ok(
        "real late-page mismatch emits one unchanged F batch",
        lease.is_none() && touched == 0 && stream == vec![Key::F; real.len()],
    );
    let mut sel = vec![];
    let mut fallback = 0;
    let lease = all.dispatch(
        &live,
        active(),
        |keys| sel.extend_from_slice(keys),
        || fallback += 1,
    );
    ok(
        "admitted real batch cannot also fall back",
        lease.is_some() && sel.len() == real.len() && fallback == 0,
    );
    println!("{checks} upload / frame / lifecycle checks passed");
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Path {
    Water51,
    Water52,
    Light,
    Soft,
    Metal,
    Other34,
    Other35,
    Wall,
    Kovik,
    Glass,
    Glass37,
    Pavement { street: bool, complete: bool },
}
fn original(w: f32, ny: f32) -> Path {
    if w >= 47. && w <= 53. {
        if w == 51. {
            return Path::Water51;
        }
        if w == 52. {
            return Path::Water52;
        }
        if w == 47. || w == 53. {
            return Path::Light;
        }
        if w == 49. {
            return Path::Soft;
        }
    }
    let m = w.round_ties_even();
    if m >= 32. {
        if w == 33. || w == 34. || w == 35. {
            if w == 33. {
                return Path::Metal;
            }
            return if w == 35. {
                Path::Other35
            } else {
                Path::Other34
            };
        }
        if (w >= 38. && w <= 45.) || m == 64. {
            return Path::Wall;
        }
        if m >= 54. && m <= 60. {
            return Path::Kovik;
        }
        if m == 32. || m == 37. || m == 63. {
            return if m == 37. { Path::Glass37 } else { Path::Glass };
        }
    }
    Path::Pavement {
        street: (w >= 24. && w <= 28.) || w == 46. || w == 48.,
        complete: (m >= 1. && m <= 5. && ny.abs() < 0.58) || w == 31.,
    }
}
fn guarded(k: Key, w: f32, ny: f32) -> Path {
    if k == Key::Six && w == 33. {
        return Path::Metal;
    }
    if k == Key::Nine && w == 0. {
        return Path::Pavement {
            street: false,
            complete: false,
        };
    }
    original(w, ny)
}
fn check_branches() {
    let mut probes = std::collections::BTreeSet::new();
    for k in -256i32..=256 {
        let w = k as f32 * 0.5;
        probes.extend([w.next_down().to_bits(), w.to_bits(), w.next_up().to_bits()]);
    }
    for x in [
        0.,
        -0.,
        f32::MIN_POSITIVE,
        -f32::MIN_POSITIVE,
        f32::MIN,
        f32::MAX,
        53.9,
        60.1,
    ] {
        probes.extend([x.to_bits(), x.next_up().to_bits(), x.next_down().to_bits()]);
    }
    let mut count = 0;
    for bits in probes {
        let v = f32::from_bits(bits);
        if !v.is_finite() {
            continue;
        }
        for n in [
            0.,
            0.58f32.next_down(),
            0.58,
            0.58f32.next_up(),
            -0.58,
            -1.,
            1.,
        ] {
            for k in [Key::Six, Key::Nine] {
                assert_eq!(original(v, n), guarded(k, v, n));
                count += 1
            }
        }
    }
    let mut csv = File::create("ulp.csv").unwrap();
    writeln!(
        csv,
        "nominal,offset,actual,bits,original,six,nine,unsafe_rounded,changed_by_unsafe"
    )
    .unwrap();
    for nominal in [
        0f32, 32., 33., 37., 38., 40., 43., 44., 46., 47., 48., 54., 60.,
    ] {
        for (offset, v) in [
            (-1, nominal.next_down()),
            (0, nominal),
            (1, nominal.next_up()),
        ] {
            let describe = |p: Path| format!("{p:?}").replace(',', "+");
            writeln!(
                csv,
                "{nominal},{offset},{v},{:08x},{},{},{},{},{}",
                v.to_bits(),
                describe(original(v, 0.)),
                describe(guarded(Key::Six, v, 0.)),
                describe(guarded(Key::Nine, v, 0.)),
                describe(original(v.round_ties_even(), 0.)),
                u8::from(original(v, 0.) != original(v.round_ties_even(), 0.))
            )
            .unwrap();
        }
    }
    assert_ne!(original(33f32.next_down(), 0.), Path::Metal);
    assert_ne!(original(48f32.next_up(), 0.), original(48., 0.));
    assert_eq!(original(37f32.next_down(), 0.), Path::Glass37);
    println!("{count} guarded leaf and continuation comparisons passed; 39 ULP cases exported");
}
