// Compact alternative to segment splitting. Build once on the immutable upload.
// The keys below can only choose a guarded F entry, never force a pixel value.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u8)]
enum Choice {
    F = 0,
    Six = 1,
    Nine = 2,
}
#[derive(Clone, Copy)]
struct Context {
    generation: u64,
    main_flight: bool,
    period: u8,
    profiles_ready: bool,
    exact_f: bool,
    hardware: bool,
    alternative_geometry: bool,
}
#[derive(Clone)]
struct Whole {
    ids: [Identity; 22],
    classes: [Choice; 22],
}
impl Whole {
    fn new(pages: &[Page]) -> Option<Self> {
        let mut ids = [pages.first()?.id; 22];
        let mut classes = [Choice::F; 22];
        if pages.len() != 22 {
            return None;
        }
        for (j, p) in pages.iter().enumerate() {
            if p.id.page != j + 1
                || p.id.n == 0
                || p.id.serial == 0
                || p.id.serial != ids[0].serial
                || !matches!(p.id.w, 2 | 4)
                || p.id.n as usize != p.mats.len()
            {
                return None;
            }
            ids[j] = p.id;
            if p.tiles
                .iter()
                .any(|t| t.far.start as u64 * p.id.w as u64 % 4 != 0)
            {
                continue;
            }
            // Reject the entire class on any mixed triangle or unknown tag.
            classes[j] = if p
                .mats
                .iter()
                .all(|k| matches!(k, Some(0 | 32 | 33 | 37 | 46 | 48)))
            {
                Choice::Six
            } else if p
                .mats
                .iter()
                .all(|k| matches!(k, Some(0 | 32 | 33 | 37 | 40 | 43 | 44 | 47 | 48)))
            {
                Choice::Nine
            } else {
                Choice::F
            };
        }
        Some(Self { ids, classes })
    }
    // Complete preflight, including pages the current view cannot see.
    // Caller must use the unmodified baseline unless this returns Some.
    fn preflight(&self, live: &[Page], c: Context) -> Option<&[Choice; 22]> {
        if !c.main_flight
            || c.period > 1
            || !c.profiles_ready
            || !c.exact_f
            || !c.hardware
            || c.alternative_geometry
            || live.len() != 22
            || c.generation == 0
        {
            return None;
        }
        if live
            .iter()
            .zip(&self.ids)
            .any(|(p, id)| p.id != *id || id.serial != c.generation)
        {
            return None;
        }
        Some(&self.classes)
    }
}
fn eval_whole(pages: &[Page], views: &[View]) {
    let t = Instant::now();
    let whole = Whole::new(pages).unwrap();
    let dt = t.elapsed().as_nanos();
    println!(
        "whole class scan of decoded materials: {dt} ns, {} B including page identities",
        std::mem::size_of::<Whole>()
    );
    let c = Context {
        generation: 1,
        main_flight: true,
        period: 0,
        profiles_ready: true,
        exact_f: true,
        hardware: true,
        alternative_geometry: false,
    };
    let keys = whole.preflight(pages, c).unwrap();
    assert_eq!(
        keys,
        whole.preflight(pages, Context { period: 1, ..c }).unwrap()
    );
    let mut negative = out("whole-negative.log", "Whole preflight controls");
    for (what, ctx) in [
        ("wrong generation", Context { generation: 2, ..c }),
        ("zero generation", Context { generation: 0, ..c }),
        (
            "non-primary pass",
            Context {
                main_flight: false,
                ..c
            },
        ),
        ("other period", Context { period: 2, ..c }),
        (
            "missing profile",
            Context {
                profiles_ready: false,
                ..c
            },
        ),
        (
            "wrong shader",
            Context {
                exact_f: false,
                ..c
            },
        ),
        (
            "hardware path off",
            Context {
                hardware: false,
                ..c
            },
        ),
        (
            "alternate geometry",
            Context {
                alternative_geometry: true,
                ..c
            },
        ),
    ] {
        assert!(whole.preflight(pages, ctx).is_none());
        writeln!(negative, "ok {what}").unwrap()
    }
    let mut stale = whole.clone();
    stale.ids[21].serial += 1;
    assert!(stale.preflight(pages, c).is_none());
    assert!(whole.preflight(&pages[..21], c).is_none());
    writeln!(negative, "ok stale last page and missing page").unwrap();
    let mut f=out("whole.csv","serial,t,shot,triangles,six,nine,fallback,draws,extra_draws,extra_pso,changes_across_pages");
    let mut parents = vec![];
    for v in std::iter::once(None).chain(views.iter().map(Some)) {
        subset(pages, v, &mut parents);
        let mut commands = parents.clone();
        let mut count = [0u64; 3];
        for d in &mut commands {
            d.ix.k = keys[d.id.page - 1] as u8;
            count[d.ix.k as usize] += d.ix.count() as u64;
        }
        assert!(audit(&parents, &commands, pages, v));
        let m = metrics(&commands);
        assert_eq!(m.binds, m.base_binds);
        assert_eq!(m.tris, count.iter().sum::<u64>());
        let switches = keys.windows(2).filter(|q| q[0] != q[1]).count();
        writeln!(
            f,
            "{},{:.5},{},{},{},{},{},{},0,0,{}",
            v.map_or(0, |x| x.serial),
            v.map_or(-3., |x| x.t),
            v.is_some_and(|x| x.shot) as u8,
            m.tris,
            count[1],
            count[2],
            count[0],
            parents.len(),
            switches
        )
        .unwrap();
    }
    println!("all-page keys {:?}, 691 whole-interval proofs", keys);
    let town: Vec<_> = views
        .iter()
        .filter(|v| (7.37..9.60).contains(&v.t) && !v.shot)
        .collect();
    let mut cost = out(
        "whole-cpu.csv",
        "block,order,baseline_ns,candidate_ns,delta_ns",
    );
    let base = [Choice::F; 22];
    let mut lap = |on: bool| {
        let t = Instant::now();
        for &v in &town {
            let k = if on {
                black_box(&whole)
                    .preflight(black_box(pages), black_box(c))
                    .unwrap()
            } else {
                black_box(&base)
            };
            // One page binding in F even on invisible pages. Append exactly
            // the baseline subset commands. No per-draw change or new draw.
            for &key in k {
                black_box(key);
            }
            subset(pages, Some(black_box(v)), &mut parents);
            for d in &parents {
                black_box((
                    d.id.page,
                    d.id.w,
                    d.ix.count() * 3,
                    d.ix.lo as u64 * 3 * d.id.w as u64,
                ));
            }
        }
        t.elapsed().as_nanos() as f64 / town.len() as f64
    };
    lap(false);
    lap(true);
    for j in 0..80 {
        let (a, b) = if j % 2 == 0 {
            (lap(false), lap(true))
        } else {
            let b = lap(true);
            (lap(false), b)
        };
        writeln!(
            cost,
            "{j},{},{a:.3},{b:.3},{:.3}",
            if j % 2 == 0 { "AB" } else { "BA" },
            b - a
        )
        .unwrap()
    }
}
