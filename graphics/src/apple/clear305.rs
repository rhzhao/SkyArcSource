//! A clear-sky pair is derived from one immutable Programs snapshot. A
//! compilation error leaves both passes on their existing RT pipelines.
use super::*;

use super::super::render::Gate;
use crate::period::TimeOfDay;
use std::sync::{Arc, OnceLock};

type Pair = OnceLock<Box<Programs>>;

#[cfg(feature = "jitter-lab")]
#[derive(Clone, Copy, PartialEq)]
#[cfg_attr(test, derive(Debug))]
enum City {
    Base,
    Helper,
    Town,
    Glass,
    Leaf,
    LeafFirst,
    TownLeaf,
}

#[cfg(feature = "jitter-lab")]
impl City {
    const TRIALS: [(Self, &'static str); 6] = [
        (Self::Helper, "helper305"),
        (Self::Town, "town305"),
        (Self::Glass, "glass305"),
        (Self::Leaf, "leaf305"),
        (Self::LeafFirst, "leafpre305"),
        (Self::TownLeaf, "townleaf305"),
    ];
}

#[cfg(feature = "jitter-lab")]
static DAY_CITY: OnceLock<City> = OnceLock::new();
#[cfg(feature = "jitter-lab")]
static DAY_FOAM: OnceLock<Option<bool>> = OnceLock::new();

// GA4 accepts just the two known timed routes. Parse the entire argument
// list so a second arm, a malformed option value or a future experiment
// cannot silently turn this into a different comparison.
#[cfg(feature = "jitter-lab")]
fn townleaf_route(args: &[String]) -> bool {
    #[cfg(all(target_os = "ios", skyarc_t2))]
    if args.iter().any(|s| s == "--j-slot") {
        return args.iter().any(|s| s == "--townleaf305")
            && super::super::slot305::Arm::dedicated(args).is_some();
    }
    #[cfg(skyarc_t2)]
    if args.iter().any(|k| k == "--j-still") {
        use super::super::j_al7;
        return j_al7::route(args) == Some(j_al7::Arm::LS);
    }
    let count = |k: &str| args.iter().filter(|v| v.as_str() == k).count();
    let live = count("--j-live") == 1;
    let label = |s: &str| !s.is_empty() && s.len() <= 48 && !s.starts_with('-')
        && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || (live && b == b'_'));
    let mut it = args.iter().map(String::as_str).peekable();
    if it.peek().is_some_and(|arg| !arg.starts_with('-')) { it.next(); }
    while let Some(k) = it.next() {
        if count(k) != 1 { return false; }
        let ok = match k {
            "--townleaf305" | "--scene-display-link" => true,
            "--foam305" => {
                use super::super::j_al7;
                !args.iter().any(|s| s == "--j-slot") && j_al7::route(args) == Some(j_al7::Arm::L)
            }
            // Only the exact, labelled day Nora timing route may add Cone.
            "--j-leaf" => !live && it.next() == Some("cone") && count("--run") == 1
                && count("--quality") == 1 && count("--scene-display-link") == 1,
            "--quality" => it.next() == Some("1"),
            "--only-period" => it.next() == Some("0"),
            "--duo" => !live && it.next() == Some("nora"),
            "--run" => !live && it.next().is_some_and(label),
            "--fly" | "--j-stick" | "--j-track" => live,
            "--j-live" => live && it.next().is_some_and(label),
            "--j-clock" => live && it.next() == Some("conserved"),
            _ => false,
        };
        if !ok { return false; }
    }
    count("--only-period") == 1 && count("--townleaf305") == 1
        && count("--j-clock") == count("--j-track")
        && if live { count("--fly") == 1 && count("--j-stick") == 1 }
           else { count("--duo") == 1 }
}

#[cfg(feature = "jitter-lab")]
fn choose_day_city(args: &[String], timed_run: bool) -> City {
    let count = |flag: &str| args.iter().filter(|x| x.as_str() == flag).count();
    let value = |flag: &str| args.windows(2).find(|p| p[0] == flag).map(|p| p[1].as_str());
    // Exactly one arm. Two trial flags select neither.
    let mut asked = City::TRIALS.iter().flat_map(|&(arm, name)| {
        std::iter::repeat(arm).take(count(&format!("--{name}")))
    });
    let arm = match (asked.next(), asked.next()) {
        (Some(arm), None) => arm,
        _ => return City::Base,
    };
    if arm == City::TownLeaf {
        return if timed_run && townleaf_route(args) { arm } else { City::Base };
    }
    let nora = count("--duo") == 1 && value("--duo") == Some("nora")
        && count("--j-live") == 0 && count("--fly") == 0 && count("--j-stick") == 0
        && count("--j-stages") == 0;
    let live = count("--j-live") == 1 && count("--fly") == 1 && count("--duo") == 0
        && count("--j-stick") <= 1 && count("--j-stages") <= 1;
    // Compound confirmation: only T plus the tested clock/camera can be
    // compared with the same stick trace. Keep all isolated arms isolated.
    let combined = arm == City::Town && live && count("--j-stick") == 1
        && count("--j-clock") == 1 && value("--j-clock") == Some("conserved")
        && count("--j-track") == 1;
    let valid = timed_run && (live || nora)
        && (combined || (count("--j-clock") == 0 && count("--j-track") == 0))
        && count("--only-period") == 1
        && value("--only-period") == Some("0")
        && (count("--quality") == 0 || (count("--quality") == 1 && value("--quality") == Some("1")))
        && !args.iter().any(|v| matches!(v.as_str(),
            "--rt-off" | "--arc49" | "--drone" | "--experiment218" | "--full-mirror"
            | "--map" | "--map-only" | "--cold" | "--period" | "--only-shot" | "--mist-test"
            | "--photo-weather" | "--verify" | "--verify-tour" | "--check-reflight"
            | "--j-agl" | "--j-no-trace"
            | "--j-leaf" | "--j-leaf-snap" | "--j-still" | "--j-ga3" | "--j-aq" | "--j-aq-wall"));
    if valid { arm } else { City::Base }
}

// The 344 Night source returns before the transformed block. Preserve its
// lab dependency for package continuity. Never instantiate a PSO from it.
#[cfg(feature = "jitter-lab")]
#[used]
static PARKED_NIGHT_TOWN: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/nocturnal_town.metallib"));

// A and T share a timing contract. Nora only covers Dusk on iOS.
#[cfg(feature = "jitter-lab")]
static PERIOD_TOWN: OnceLock<Option<(TimeOfDay, bool)>> = OnceLock::new();

#[cfg(feature = "jitter-lab")]
fn town_trial(period: TimeOfDay) -> Option<bool> {
    PERIOD_TOWN.get().copied().flatten().filter(|p| p.0 == period).map(|p| p.1)
}

#[cfg(feature = "jitter-lab")]
fn choose_period_town(args: &[String], timing: bool) -> Option<(TimeOfDay, bool)> {
    if !timing || !cfg!(any(target_os = "ios", test)) { return None; }
    // std::env::args() includes the executable. Consume every other token.
    let (exe, args) = args.split_first()?;
    if exe.is_empty() || exe.starts_with('-') { return None; }
    let count = |flag: &str| args.iter().filter(|s| s.as_str() == flag).count();
    let value = |flag: &str| args.windows(2).find(|p| p[0] == flag).map(|p| p[1].as_str());
    let time = match value("--only-period")? {
        "1" => TimeOfDay::Dusk,
        "2" => TimeOfDay::Sunset,
        _ => return None,
    };
    let nora = time == TimeOfDay::Dusk && count("--duo") == 1 && value("--duo") == Some("nora");
    let mut expected = vec!["--only-period", "--quality", "--scene-display-link"];
    if nora {
        expected.extend(["--duo", "--run"]);
    } else {
        expected.extend(["--fly", "--j-live"]);
        for flag in ["--j-stick", "--j-stages"] {
            if count(flag) != 0 { expected.push(flag); }
        }
    }
    let label = value(if nora { "--run" } else { "--j-live" })?;
    let twin = count("--town305") == 1;
    if twin { expected.push("--town305"); }
    if value("--quality") != Some("1") || label.is_empty() || label.starts_with('-')
        || label.len() > 48 || !label.bytes().all(|b| b.is_ascii_alphanumeric()
            || b == b'-' || (!nora && b == b'_'))
    { return None; }
    let mut tokens = args.iter();
    while let Some(key) = tokens.next() {
        let i = expected.iter().position(|&flag| flag == key.as_str())?;
        match expected.swap_remove(i) {
            "--only-period" | "--quality" | "--duo" | "--run" | "--j-live" => {
                if tokens.next()?.starts_with('-') { return None; }
            }
            _ => {}
        }
    }
    expected.is_empty().then_some((time, twin))
}

#[cfg(all(test, feature = "jitter-lab"))]
#[test]
fn day_city_requires_a_single_explicit_timed_day_run() {
    let check = |line: &str, timed| {
        let args = line.split_whitespace().map(String::from).collect::<Vec<_>>();
        choose_day_city(&args, timed)
    };
    for (arm, name) in City::TRIALS {
        if arm == City::TownLeaf { continue; } // separate stricter grammar below
        let yes = format!("--duo nora --only-period 0 --quality 1 --{name}");
        let live = format!("--fly --j-live test --only-period 0 --{name}");
        assert_eq!(check(&live, true), arm);
        let combo = format!("{live} --j-stick --j-clock conserved --j-track");
        assert_eq!(check(&combo, true), if arm == City::Town { arm } else { City::Base });
        assert_eq!(check(&combo, false), City::Base);
        for bad in ["--j-track", "--j-clock conserved", "--j-agl", "--j-aq", "--j-aq-wall"] {
            assert_eq!(check(&format!("{combo} {bad}"), true), City::Base);
        }
        assert_eq!(check(&combo.replace("conserved", "locked"), true), City::Base);
        assert_eq!(check(&combo.replace("--j-stick", ""), true), City::Base);
        assert_eq!(check(&format!("{live} --j-stick --j-stages"), true), arm);
        assert_eq!(check(&format!("{live} --duo nora"), true), City::Base);
        assert_eq!(check(&format!("--only-period 0 --{name}"), true), City::Base);
        assert_eq!(check(&yes, true), arm);
        assert_eq!(check(&yes, false), City::Base);
        assert_eq!(check(&format!("--duo nora --only-period 1 --{name}"), true), City::Base);
        assert_eq!(check(&format!("--duo nora --only-period 0 --quality 2 --{name}"), true), City::Base);
        for bad in ["--rt-off", "--arc49", "--drone", "--experiment218 A", "--full-mirror",
                    "--only-period 0", "--quality 1", "--helper305", "--town305", "--glass305",
                    "--leaf305", "--leafpre305", "--j-leaf pages", "--j-leaf-snap 48", "--j-ga3",
                    "--cold", "--period 0", "--j-track", "--j-agl", "--j-clock conserved",
                    "--only-shot 0", "--map", "--j-no-trace", "--j-live x"] {
            assert_eq!(check(&format!("{yes} {bad}"), true), City::Base);
        }
    }
    assert_eq!(check("--duo nora --only-period 0 --quality 1", true), City::Base);
}

#[cfg(all(test, feature = "jitter-lab"))]
#[test]
fn townleaf_is_a_single_timed_day_arm() {
    let check = |line: &str, timed| {
        let args = line.split_whitespace().map(String::from).collect::<Vec<_>>();
        choose_day_city(&args, timed)
    };
    let base = "SkyArc --townleaf305 --only-period 0 --quality 1 --scene-display-link";
    let nora = format!("{base} --duo nora --run n-day");
    let live = format!("{base} --fly --j-live day_a --j-stick");
    let tracked = format!("{live} --j-clock conserved --j-track");
    let joint = format!("{nora} --j-leaf cone");
    assert_eq!(check(&joint, true), City::TownLeaf);
    assert_eq!(check(&joint, false), City::Base);
    for route in [&live, &tracked] {
        assert_eq!(check(&format!("{route} --j-leaf cone"), true), City::Base);
    }
    for bad in ["--j-aq-wall", "--j-leaf cone", "--j-stages", "--j-stick", "--j-still strips",
                "--j-leaf-snap 12", "--town305", "--leafpre305", "--j-clock conserved", "--unknown"] {
        assert_eq!(check(&format!("{joint} {bad}"), true), City::Base);
    }
    for route in [&nora, &live, &tracked] {
        assert_eq!(check(route, true), City::TownLeaf);
        assert_eq!(check(route, false), City::Base);
        #[cfg(skyarc_t2)]
        {
            let ls = format!("{route} --j-still strips");
            assert_eq!(check(&ls, true), City::TownLeaf);
            assert_eq!(check(&ls, false), City::Base);
            for extra in ["--j-still strips", "--j-leaf cone", "--j-stages", "--townleaf305",
                          "--j-slot both", "--j-aq", "--unknown", "strips"] {
                assert_eq!(check(&format!("{ls} {extra}"), true), City::Base);
            }
        }
        for bad in ["--j-leaf audit", "--j-leaf-snap 48", "--j-still invalid", "--j-ga3",
                    "--j-aq", "--j-aq-wall", "--j-stages", "--j-stages-sim", "--only-period 0",
                    "--j-clock conserved", "--j-clock locked", "--j-agl", "--j-track", "--rt-off",
                    "--quality 1", "--j-no-trace", "--no-cadence", "--no-frame-log", "--arc49",
                    "--full-mirror", "--experiment218 A", "--j-stick", "--j-live x", "--run x",
                    "--duo nora", "--fly", "--unknown", "extra"] {
            assert_eq!(check(&format!("{route} {bad}"), true), City::Base, "{bad}");
        }
        for (_, name) in City::TRIALS {
            assert_eq!(check(&format!("{route} --{name}"), true), City::Base, "{name}");
        }
        for (from, to) in [("--quality 1", "--quality 0"), ("period 0", "period 1")] {
            assert_eq!(check(&route.replace(from, to), true), City::Base);
        }
    }
    for bad in [tracked.replace("--j-stick", ""), live.replace("--j-stick", ""),
                tracked.replace("conserved", "locked"), live.replace("day_a", "--j-stick"),
                nora.replace("n-day", "n/day"), nora.replace("nora", "dusk")] {
        assert_eq!(check(&bad, true), City::Base);
    }
}

#[derive(Clone)]
pub(in crate::apple) struct Slot {
    time: TimeOfDay,
    ready: Arc<Pair>,
    #[cfg(skyarc_day_proof)]
    day_job: u64,
}

impl Programs {
    #[cfg(feature = "jitter-lab")]
    pub(in crate::apple) fn townleaf_cone_request(args: &[String]) -> bool {
        args.iter().any(|a| a == "--j-leaf") && townleaf_route(args)
    }

    // Set once, before Renderer::new can spawn the loader. No frame-time
    // argument parsing or switch inside an existing temporal history.
    #[cfg(feature = "jitter-lab")]
    pub(in crate::apple) fn select_day_city(args: &[String], timed_run: bool) {
        let combo = args.iter().any(|s| s == "--townleaf305");
        let requested = *DAY_CITY.get_or_init(|| {
            use super::super::t2;
            // j_leaf::init has already checked the actual Trial and T2 mode.
            let eligible = !combo || (t2::configured() && t2::mode() == t2::Mode::T2
                && (!args.iter().any(|s| s == "--j-leaf") || super::super::j_leaf::enabled()));
            #[cfg(skyarc_t2)]
            let eligible = eligible && (!combo || !args.iter().any(|s| s == "--j-still")
                || super::super::j_still::enabled());
            choose_day_city(args, timed_run && eligible)
        });
        let want_sea = args.iter().any(|s| s == "--foam305");
        let sea = *DAY_FOAM.get_or_init(|| {
            use super::super::j_al7;
            let has = |name: &str| args.iter().any(|k| k == name);
            (cfg!(all(target_os = "ios", target_arch = "aarch64", not(target_abi = "sim")))
                && j_al7::PLAIN_LAB.get().is_some()
                && requested == City::TownLeaf && has("--j-live") && !has("--j-slot")
                && has("--j-clock") && has("--j-track") && j_al7::route(args) == Some(j_al7::Arm::L))
                .then_some(want_sea)
        });
        if let Some(on) = sea { eprintln!("Arc07 foam305 requested={}", u8::from(on)); }
        if let Some((period, want)) = PERIOD_TOWN.get_or_init(|| {
            use super::super::t2;
            choose_period_town(args, timed_run && t2::configured() && t2::mode() == t2::Mode::T2)
        }) {
            eprintln!("Arc07 town305 {period:?} requested={}", u8::from(*want));
        } else if args.iter().any(|s| s == "--town305") && requested == City::Base {
            eprintln!("Arc07 town305 SKIP reason=unsupported_period_or_launch");
        }
        for (arm, name) in City::TRIALS {
            if arm == City::TownLeaf && !combo { continue; }
            eprintln!("Arc07 {name} requested={}", u8::from(requested == arm));
        }
    }

    // None is not a city arm. Some(false) is a refused city request.
    #[cfg(feature = "jitter-lab")]
    pub(in crate::apple) fn city_selected(flag: &str) -> Option<bool> {
        if flag == "--foam305" { return Some(Self::foam_requested()); }
        let key = flag.strip_prefix("--")?;
        let &(arm, _) = City::TRIALS.iter().find(|(_, name)| *name == key)?;
        Some(DAY_CITY.get() == Some(&arm)
            || (arm == City::Town && matches!(PERIOD_TOWN.get(), Some(Some((_, true))))))
    }

    #[cfg(feature = "jitter-lab")]
    pub(in crate::apple) fn townleaf_requested() -> bool {
        DAY_CITY.get() == Some(&City::TownLeaf)
    }

    #[cfg(feature = "jitter-lab")]
    pub(in crate::apple) fn foam_requested() -> bool {
        Self::foam_trial() == Some(true)
    }

    #[cfg(feature = "jitter-lab")]
    pub(in crate::apple) fn foam_trial() -> Option<bool> {
        DAY_FOAM.get().copied().flatten()
    }

    #[cfg(feature = "jitter-lab")]
    pub(in crate::apple) fn town_columns() -> bool {
        PERIOD_TOWN.get().is_some_and(Option::is_some)
    }

    // Process-local build jobs only. Do not expose addresses or device identifiers.
    #[cfg(skyarc_day_proof)]
    pub(in crate::apple) fn day_log(job: u64, event: &str, main: bool, mirror: bool) {
        eprintln!("SkyArc A1 Day build={} job={job} variant={} event={event} mixed_main={} mixed_mirror={}",
            env!("SKYARC_APPLE_BUILD"), env!("SKYARC_DAY_PROGRAM"), u8::from(main), u8::from(mirror));
    }

    // The optional diagnostic switch is fixed per process. Both arms build
    // and retain the same PSOs. Shipping code has no runtime override.
    #[cfg(skyarc_dusk_leaf)]
    pub(in crate::apple) fn dusk_leaf_enabled() -> bool {
        #[cfg(skyarc_dusk_leaf_ab)]
        {
            static ENABLED: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
            *ENABLED.get_or_init(|| match std::env::var("SKYARC_DUSK_LEAF_OFF").as_deref() {
                Ok("1") => false,
                Ok("0") | Err(std::env::VarError::NotPresent) => true,
                _ => panic!("SKYARC_DUSK_LEAF_OFF must be 0 or 1"),
            })
        }
        #[cfg(not(skyarc_dusk_leaf_ab))]
        { true }
    }

    #[cfg(skyarc_dusk_study)]
    pub(in crate::apple) fn dusk_late() -> bool {
        static LATE: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
        *LATE.get_or_init(|| std::env::var("SKYARC_DUSK_LATE").as_deref() == Ok("1"))
    }
    // Queue once on the scene loader, after all base programs are valid.
    // One worker bounds transient library memory. It owns no scene and only
    // weak destinations, so a late job can never replace a newer scene's pair.
    pub(in crate::apple) fn prepare_clear<'a>(
        d: &DeviceRef,
        gate: Gate,
        sets: impl IntoIterator<Item = (TimeOfDay, Option<&'a mut Self>)>,
    ) {
        #[cfg(any(test, all(feature = "moire-dev", target_os = "macos")))]
        if super::super::reference_304() || std::env::var("SKYARC_BASE_PIPES").as_deref() == Ok("1")
        {
            return;
        }
        #[cfg(skyarc_day_proof)]
        let day_job = {
            use std::sync::atomic::{AtomicU64, Ordering};
            static NEXT: AtomicU64 = AtomicU64::new(1);
            NEXT.fetch_add(1, Ordering::Relaxed)
        };
        #[cfg(skyarc_day_proof)]
        let mut day_queued = false;
        #[cfg(skyarc_dusk_leaf)]
        eprintln!("SkyArc A1 DuskLeaf build={} ab={} enabled={}", env!("SKYARC_APPLE_BUILD"),
            u8::from(cfg!(skyarc_dusk_leaf_ab)), u8::from(Self::dusk_leaf_enabled()));
        let mut jobs = Vec::new();
        for (time, base) in sets {
            let Some(base) = base.filter(|p| p.t2b.is_some() && p.clear.is_none()) else {
                #[cfg(skyarc_day_proof)]
                if time == TimeOfDay::Day { Self::day_log(day_job, "unavailable", false, false); }
                continue;
            };
            #[cfg(skyarc_day_proof)]
            if time == TimeOfDay::Day {
                day_queued = true;
                Self::day_log(day_job, "queued", false, false);
            }
            let ready = Arc::new(Pair::new());
            jobs.push((time, base.clone(), Arc::downgrade(&ready)));
            base.clear = Some(Slot {
                time, ready,
                #[cfg(skyarc_day_proof)]
                day_job: if time == TimeOfDay::Day { day_job } else { 0 },
            });
        }
        if jobs.is_empty() {
            return;
        }
        // Give both sides of this trial the same priority. Never wait on a
        // frame. A submission without its pair still invalidates the run.
        #[cfg(feature = "jitter-lab")]
        if let Some(i) = jobs.iter().position(|j| town_trial(j.0).is_some()) {
            jobs[..=i].rotate_right(1);
        }
        let device = d.to_owned();
        let work = move || {
            for (period, base, target) in jobs {
                let alive = || target.strong_count() != 0;
                let permit = || {
                    gate.while_active(alive, || ())
                        .ok_or_else(|| "scene retired".to_string())
                };
                if permit().is_err() {
                    #[cfg(skyarc_day_proof)]
                    if period == TimeOfDay::Day { Self::day_log(day_job, "retired", false, false); }
                    continue;
                }
                objc::rc::autoreleasepool(|| {
                    let start = std::time::Instant::now();
                    #[cfg(not(feature = "jitter-lab"))]
                    let result = base.clear_pair(&device, period, permit);
                    #[cfg(feature = "jitter-lab")]
                    let (result, city) = {
                        let build = |arm| base.clear_pair(&device, period, &permit, arm);
                        let arm = if period == TimeOfDay::Day {
                            DAY_CITY.get().copied().unwrap_or(City::Base)
                        } else if town_trial(period) == Some(true) {
                            City::Town
                        } else { City::Base };
                        if arm != City::Base {
                            match objc::rc::autoreleasepool(|| build(arm)) {
                                Ok(pair) => (Ok(pair), arm),
                                Err(err) => (permit().and_then(|_| {
                                    let name = City::TRIALS.iter().find(|t| t.0 == arm).unwrap().1;
                                    eprintln!("Arc07 {name} fallback: {err}");
                                    build(City::Base)
                                }), City::Base),
                            }
                        } else {
                            (build(City::Base), City::Base)
                        }
                    };
                    match result {
                        Ok(pair) => {
                            // Keep ownership outside the lock until a slot is
                            // reachable. Even a rejected pair owns Metal objects.
                            #[cfg(skyarc_day_proof)]
                            let mixed = (pair.t2b.as_ref().is_some_and(|p| p.pure35.is_some()), pair.pure35.is_some());
                            #[cfg(feature = "jitter-lab")]
                            let sea = pair.t2b.as_ref().is_some_and(|p| p.foam305.is_some());
                            let mut candidate = Some(pair);
                            let published = gate.while_active(alive, || {
                                target.upgrade().map(|cell| {
                                    let result = cell.set(candidate.take().unwrap());
                                    (cell, result)
                                })
                            });
                            #[cfg(skyarc_day_proof)]
                            if period == TimeOfDay::Day {
                                let event = match &published {
                                    Some(Some((_, Ok(())))) if mixed == (true, true) => "published",
                                    Some(Some((_, Ok(())))) => "partial",
                                    Some(Some(_)) => "duplicate",
                                    _ => "retired",
                                };
                                Self::day_log(day_job, event, mixed.0, mixed.1);
                            }
                            if matches!(published, Some(Some((_, Ok(()))))) {
                                eprintln!(
                                    "Arc07 clear {period:?} RT pair ready {:?}",
                                    start.elapsed()
                                );
                                #[cfg(skyarc_dusk_town)]
                                if period == TimeOfDay::Dusk {
                                    eprintln!(concat!("Arc07 Dusk T2 published program=", env!("SKYARC_DUSK_PROGRAM")));
                                }
                                #[cfg(feature = "jitter-lab")]
                                if town_trial(period).is_some() {
                                    eprintln!("Arc07 town305 {period:?} published={}", u8::from(city == City::Town));
                                }
                                #[cfg(feature = "jitter-lab")]
                                if period == TimeOfDay::Day {
                                    if Self::foam_trial().is_some() {
                                        eprintln!("Arc07 foam305 day_published={}", u8::from(sea));
                                    }
                                    for (arm, name) in City::TRIALS {
                                        if arm == City::TownLeaf && !Self::townleaf_requested() { continue; }
                                        eprintln!("Arc07 {name} day_published={}", u8::from(city == arm));
                                    }
                                }
                            }
                        }
                        Err(e) => {
                            #[cfg(skyarc_day_proof)]
                            if period == TimeOfDay::Day {
                                let event = if e == "scene retired" { "retired" } else { "failed" };
                                Self::day_log(day_job, event, false, false);
                            }
                            eprintln!("Arc07 clear {period:?} using base RT pair: {e}");
                        }
                    }
                });
            }
        };
        // Replays measure a fully prepared frame. The application and the
        // explicit asynchronous lifecycle test never block on this worker.
        #[cfg(test)]
        if std::env::var_os("SKYARC_ASYNC_PIPES").is_none() {
            work();
            return;
        }
        if let Err(e) = std::thread::Builder::new()
            .name("SkyArc clear PSOs".into())
            .spawn(work)
        {
            #[cfg(skyarc_day_proof)]
            if day_queued { Self::day_log(day_job, "worker_failed", false, false); }
            eprintln!("Arc07 using base RT pipelines: {e}");
        }
    }

    // Use only with the pair already sampled for this frame. Never poll
    // readiness a second time after the worker could have filled the slot.
    #[cfg(skyarc_day_proof)]
    pub(in crate::apple) fn day_job(&self) -> u64 {
        self.clear.as_ref().map_or(0, |s| s.day_job)
    }

    pub(in crate::apple) fn optimized(&self, time: TimeOfDay) -> Option<&Self> {
        let slot = self.clear.as_ref().filter(|s| s.time == time)?;
        slot.ready.get().map(Box::as_ref)
    }

    fn clear_pair(
        &self,
        d: &DeviceRef,
        period: TimeOfDay,
        permit: impl Fn() -> Result<(), String>,
        #[cfg(feature = "jitter-lab")] arm: City,
    ) -> Result<Box<Self>, String> {
        #[cfg(skyarc_dusk_study)]
        let mut shade_id=0u8;
        #[cfg(skyarc_dusk_study)]
        let mut uses_index=false;
        let (main, reflection) = match period {
            TimeOfDay::Day => (library!(d, "day_primary")?, {
                permit()?;
                library!(d, "day_reflection")?
            }),
            TimeOfDay::Dusk => ({
                #[cfg(skyarc_dusk_study)]
                {
                    let key = std::env::var("SKYARC_DUSK_STUDY").unwrap_or_else(|_| "sun".into());
                    let required=matches!(key.as_str(),"grid"|"glive"|"gsun"|"gslive");
                    if required != (std::env::var("SKYARC_DUSK_GRID").as_deref()==Ok("1")) {
                        return Err("diagnostic shadow index selection disagrees with program".into());
                    }
                    let key=if required && !self.dusk_index {
                        eprintln!("SkyArc DuskGrid disabled: no accepted index for {key}");
                        String::from(match key.as_str() {
                            "glive"=>"live", "gsun"=>"sun", "gslive"=>"slive", _=>"default",
                        })
                    } else {
                        uses_index=required;
                        key
                    };
                    let library = match key.as_str() {
                        "default" => library!(d, "dusk_primary")?,
                        "tree" => library!(d, "ds_tree")?,
                        "hills" => library!(d, "ds_hills")?,
                        "dapple" => library!(d, "ds_dapple")?,
                        "back" => library!(d, "ds_back")?,
                        "town" => library!(d, "ds_town")?,
                        "sun" => library!(d, "ds_sun")?,
                        "scalar" => library!(d, "ds_scalar")?,
                        "tri" => library!(d, "ds_tri")?,
                        "fixed" => library!(d, "ds_fixed")?,
                        "merged" => library!(d, "ds_merged")?,
                        "fused" => library!(d, "ds_fused")?,
                        "joint" => library!(d, "ds_joint")?,
                        "detail" => library!(d, "ds_detail")?,
                        "tail" => library!(d, "ds_tail")?,
                        "both" => library!(d, "ds_both")?,
                        "closest" => library!(d, "ds_closest")?,
                        "early" => { shade_id=1; library!(d, "ds_early")? },
                        "lod" => { shade_id=2; library!(d, "ds_lod")? },
                        "cut" => { shade_id=3; library!(d, "ds_cut")? },
                        "live" => { shade_id=4; library!(d, "ds_live")? },
                        "grid" => { library!(d, "ds_grid")? },
                        "glive" => { shade_id=4; library!(d, "ds_glive")? },
                        "gsun" => { library!(d, "ds_gsun")? },
                        "slive" => { shade_id=4; library!(d, "ds_slive")? },
                        "gslive" => { shade_id=4; library!(d, "ds_gslive")? },
                        "townprobe" => { library!(d, "ds_townprobe")? },
                        "detailprobe" => { library!(d, "ds_detailprobe")? },
                        "probe" => library!(d, "ds_probe")?,
                        _ => return Err("unknown dusk study arm".into()),
                    };
                    eprintln!("SkyArc DuskStudy library={} late={}",key,Self::dusk_late() as u8);
                    library
                }
                #[cfg(not(skyarc_dusk_study))]
                { library!(d, "dusk_primary")? }
            }, {
                permit()?;
                library!(d, "dusk_reflection")?
            }),
            TimeOfDay::Night => return Err("night uses the base RT program".into()),
            TimeOfDay::Sunset => (library!(d, "sunset_primary")?, {
                permit()?;
                library!(d, "sunset_reflection")?
            }),
        };
        // The chosen twin only supplies its named primary PSOs. All other
        // draws and the entire mirror use the original programs for this period.
        // Reject the entire pair if even one new pipeline fails.
        #[cfg(feature = "jitter-lab")]
        let city = if arm == City::Base {
            None
        } else {
            assert!(period == TimeOfDay::Day || arm == City::Town);
            permit()?;
            Some(match arm {
                City::Helper => library!(d, "day_primary_helper")?,
                City::Town | City::TownLeaf => match period {
                    TimeOfDay::Day => library!(d, "day_primary_town")?,
                    TimeOfDay::Dusk => library!(d, "dusk_primary_town")?,
                    TimeOfDay::Sunset => library!(d, "sunset_primary_town")?,
                    TimeOfDay::Night => unreachable!(),
                },
                City::Glass => library!(d, "day_primary_glass")?,
                City::Leaf | City::LeafFirst => library!(d, "day_primary_leaf")?,
                City::Base => unreachable!(),
            })
        };
        // GA4 reuses the two tested Day libraries. Everything else,
        // including the complete reflection, still comes from the base pair.
        #[cfg(feature = "jitter-lab")]
        let leaf = if arm == City::TownLeaf {
            permit()?;
            Some(library!(d, "day_primary_leaf")?)
        } else { None };
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
        let crowns = (cfg!(skyarc_day_townleaf) && period == TimeOfDay::Day)
            || (cfg!(skyarc_dusk_leaf) && period == TimeOfDay::Dusk);
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
        if crowns && self.pure35.is_none() {
            return Err("Primary crowns require a complete mirror".into());
        }
        let mut pair = Box::new(self.clone());
        let p = pair.t2b.as_deref_mut().ok_or("no temporal primary")?;
        #[cfg(skyarc_dusk_study)]
        {p.dusk_index=uses_index;}
        let opaque = |vs: &str, fs: &str| {
            permit()?;
            #[cfg(feature = "jitter-lab")]
            if let Some(lib) = leaf.as_ref().filter(|_| matches!(fs, "tree_fs" | "leaf_mask_fs")) {
                return make_variant(d, lib, vs, fs, false, true);
            }
            #[cfg(feature = "jitter-lab")]
            if let Some(lib) = &city {
                let selected = match arm {
                    City::Leaf | City::LeafFirst => matches!(fs, "tree_fs" | "leaf_mask_fs"),
                    _ => matches!(fs, "k14_fs" | "mixed_facade_fs")
                        || (arm == City::Helper && fs == "land_fs"),
                };
                if selected {
                    return make_variant(d, lib, vs, fs, false, true);
                }
            }
            make_variant(d, &main, vs, fs, false, true)
        };
        p.town = opaque("settlement_vs", "land_fs")?;
        p.k14 = opaque("k14_vs", "k14_fs")?;
        p.grove = opaque("grove_vs", "tree_fs")?;
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
        if crowns {
            if p.pure35.is_none() { return Err("Primary crowns require both city entries".into()); }
            let mask = opaque("grove_pre_vs", "leaf_mask_fs")?;
            #[cfg(skyarc_dusk_study)]
            let fs = if shade_id == 0 { "tree_fs" } else { "settled_tree_fs" };
            #[cfg(not(skyarc_dusk_study))]
            let fs = "tree_fs";
            let shade = opaque("grove_pre_vs", fs)?;
            #[cfg(skyarc_dusk_study)]
            if period == TimeOfDay::Dusk {
                eprintln!("SkyArc DuskStudy shade_id={shade_id} entry={fs}");
            }
            permit()?;
            p.primary_crowns = Some(PrimaryCrowns { mask, shade, settled: settled_crowns(d)?,
                #[cfg(skyarc_dusk_study)] shade_id });
        }
        #[cfg(feature = "jitter-lab")]
        if matches!(arm, City::Leaf | City::LeafFirst | City::TownLeaf) {
            p.leaf305 = Some((opaque("grove_vs", "leaf_mask_fs")?, arm != City::Leaf));
        }
        #[cfg(feature = "jitter-lab")]
        if arm == City::TownLeaf {
            if p.pure35.is_none() {
                return Err("townleaf305: missing primary mixed facade".into());
            }
            p.town_twin = true;
        }
        p.land = opaque("land_vs", "terrain_fs")?;
        p.ridge = opaque("ridge_vs", "ridge_fs")?;
        p.sea = opaque("sea_vs", "sea_fs")?;
        #[cfg(feature = "jitter-lab")]
        if period == TimeOfDay::Day && arm == City::TownLeaf && Self::foam_requested() {
            permit()?;
            let foam = library!(d, "day_primary_foam")?;
            permit()?;
            p.foam305 = Some(make_variant(d, &foam, "sea_vs", "ag8_foam_fs", false, true)?);
        }
        p.sky = opaque("sky_vs", "sky_fs")?;
        p.air = opaque("air_vs", "air_fs")?;
        p.skin = opaque("air_vs", "skin_fs")?;
        p.traffic = opaque("traffic_vs", "traffic_fs")?;
        if matches!(period, TimeOfDay::Dusk | TimeOfDay::Sunset) {
            p.a3t = super::super::glass294::Pipes::new(opaque)?;
        }
        if let Some(pure) = &mut p.pure35 {
            pure.main = opaque("settlement_vs", "mixed_facade_fs")?;
        }
        #[cfg(feature = "jitter-lab")]
        if arm == City::Town && period != TimeOfDay::Day {
            if p.pure35.is_some() != (period == TimeOfDay::Dusk) {
                return Err("period town: missing or unexpected mixed facade".into());
            }
            p.town_twin = true;
        }
        let water = |vs: &str, fs: &str| {
            permit()?;
            make(d, &reflection, vs, fs, false)
        };
        pair.town = water("settlement_vs", "land_fs")?;
        pair.mirror_land = water("settlement_vs", "mirror_land_fs")?;
        pair.k14 = water("k14_vs", "k14_fs")?;
        pair.k14_clip = water("k14_vs", "k14_clip_fs")?;
        pair.ridge = water("ridge_vs", "ridge_fs")?;
        pair.mirror_ridge = water("water_ridge_vs", "ridge_fs")?;
        pair.sky = water("sky_vs", "sky_fs")?;
        if pair.pure35.is_some() {
            pair.pure35 = Some(Pure35 {
                main: water("settlement_vs", "mixed_facade_fs")?,
                mirror: water("settlement_vs", "mixed_facade_clip_fs")?,
            });
        }
        Ok(pair)
    }
}
