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
}

#[cfg(feature = "jitter-lab")]
impl City {
    const TRIALS: [(Self, &'static str); 5] = [
        (Self::Helper, "helper305"),
        (Self::Town, "town305"),
        (Self::Glass, "glass305"),
        (Self::Leaf, "leaf305"),
        (Self::LeafFirst, "leafpre305"),
    ];
}

#[cfg(feature = "jitter-lab")]
static DAY_CITY: OnceLock<City> = OnceLock::new();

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

// AG5. A and T use the same exact timed launch. The five Day arms, scripts
// and their publication vector are unchanged. On iOS Nora only reaches Dusk.
#[cfg(feature = "jitter-lab")]
static PERIOD_TOWN: OnceLock<Option<(TimeOfDay, bool)>> = OnceLock::new();

#[cfg(feature = "jitter-lab")]
fn town_trial(period: TimeOfDay) -> Option<bool> {
    PERIOD_TOWN.get().copied().flatten().filter(|p| p.0 == period).map(|p| p.1)
}

#[cfg(feature = "jitter-lab")]
fn choose_period_town(args: &[String], timing: bool) -> Option<(TimeOfDay, bool)> {
    if !timing { return None; }
    let count = |flag: &str| args.iter().filter(|s| s.as_str() == flag).count();
    let value = |flag: &str| args.windows(2).find(|p| p[0] == flag).map(|p| p[1].as_str());
    let time = match value("--only-period")? {
        "1" => TimeOfDay::Dusk,
        "2" => TimeOfDay::Sunset,
        "3" => TimeOfDay::Night,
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
        || !expected.iter().all(|f| count(f) == 1)
        || args.iter().any(|s| s.starts_with("--") && !expected.contains(&s.as_str()))
    { return None; }
    Some((time, twin))
}

#[cfg(all(test, feature = "jitter-lab"))]
#[test]
fn day_city_requires_a_single_explicit_timed_day_run() {
    let check = |line: &str, timed| {
        let args = line.split_whitespace().map(String::from).collect::<Vec<_>>();
        choose_day_city(&args, timed)
    };
    for (arm, name) in City::TRIALS {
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

#[derive(Clone)]
pub(in crate::apple) struct Slot {
    time: TimeOfDay,
    ready: Arc<Pair>,
}

impl Programs {
    // Set once, before Renderer::new can spawn the loader. No frame-time
    // argument parsing or switch inside an existing temporal history.
    #[cfg(feature = "jitter-lab")]
    pub(in crate::apple) fn select_day_city(args: &[String], timed_run: bool) {
        let requested = *DAY_CITY.get_or_init(|| choose_day_city(args, timed_run));
        if let Some((period, want)) = PERIOD_TOWN.get_or_init(|| {
            choose_period_town(args, timed_run && super::super::t2::configured())
        }) {
            eprintln!("Arc07 town305 {period:?} requested={}", u8::from(*want));
        }
        for (arm, name) in City::TRIALS {
            eprintln!("Arc07 {name} requested={}", u8::from(requested == arm));
        }
    }

    // Night has no clear slot. The optional K14 replacement is synchronous
    // on the scene loader and committed only after the whole PSO succeeds.
    #[cfg(all(feature = "jitter-lab", any(target_os = "ios", test)))]
    pub(in crate::apple) fn night_town_trial(mut self, d: &DeviceRef) -> Self {
        if let Some(want) = town_trial(TimeOfDay::Night) {
            if let Some(p) = self.t2b.as_deref_mut() {
                if want {
                    let make_town = || {
                        let lib = library!(d, "nocturnal_town")?;
                        make_variant(d, &lib, "k14_vs", "k14_fs", false, true)
                    };
                    match make_town() {
                        Ok(k14) => { p.k14 = k14; p.town_twin = true; }
                        Err(err) => eprintln!("Arc07 town305 fallback: {err}"),
                    }
                }
                eprintln!("Arc07 town305 Night prepared={}", u8::from(p.town_twin));
            }
        }
        self
    }

    // Observe the bound primary after the owner draws. An ineligible frame
    // or a late clear pair permanently disqualifies the whole trial.
    #[cfg(feature = "jitter-lab")]
    pub(in crate::apple) fn audit_town(&self, time: TimeOfDay, library: u8, pair: bool, active: bool) {
        let Some(&(target, want)) = PERIOD_TOWN.get().and_then(Option::as_ref) else { return };
        let expected = match target {
            TimeOfDay::Dusk => 3,
            TimeOfDay::Sunset => 1,
            TimeOfDay::Night => 4,
            _ => unreachable!(),
        };
        let ok = active && time == target && library == expected && self.town_twin == want
            && pair == (target != TimeOfDay::Night) && self.pure35.is_some() == (target == TimeOfDay::Dusk);
        static ENCODED: OnceLock<()> = OnceLock::new();
        static INVALID: OnceLock<()> = OnceLock::new();
        if ok {
            ENCODED.get_or_init(|| eprintln!("Arc07 town305 {time:?} encoded={} library={library}", u8::from(self.town_twin)));
        } else {
            INVALID.get_or_init(|| eprintln!("Arc07 town305 {target:?} invalid=1"));
        }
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
        let mut jobs = Vec::new();
        for (time, base) in sets {
            let Some(base) = base.filter(|p| p.t2b.is_some() && p.clear.is_none()) else {
                continue;
            };
            let ready = Arc::new(Pair::new());
            jobs.push((time, base.clone(), Arc::downgrade(&ready)));
            base.clear = Some(Slot { time, ready });
        }
        if jobs.is_empty() {
            return;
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
                            let mut candidate = Some(pair);
                            let published = gate.while_active(alive, || {
                                target.upgrade().map(|cell| {
                                    let result = cell.set(candidate.take().unwrap());
                                    (cell, result)
                                })
                            });
                            if matches!(published, Some(Some((_, Ok(()))))) {
                                eprintln!(
                                    "Arc07 clear {period:?} RT pair ready {:?}",
                                    start.elapsed()
                                );
                                #[cfg(feature = "jitter-lab")]
                                if town_trial(period).is_some() {
                                    eprintln!("Arc07 town305 {period:?} published={}", u8::from(city == City::Town));
                                }
                                #[cfg(feature = "jitter-lab")]
                                if period == TimeOfDay::Day {
                                    for (arm, name) in City::TRIALS {
                                        eprintln!("Arc07 {name} day_published={}", u8::from(city == arm));
                                    }
                                }
                            }
                        }
                        Err(e) => eprintln!("Arc07 clear {period:?} using base RT pair: {e}"),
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
            eprintln!("Arc07 using base RT pipelines: {e}");
        }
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
        let (main, reflection) = match period {
            TimeOfDay::Day => (library!(d, "day_primary")?, {
                permit()?;
                library!(d, "day_reflection")?
            }),
            TimeOfDay::Dusk => (library!(d, "dusk_primary")?, {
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
                City::Town => match period {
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
        let mut pair = Box::new(self.clone());
        let p = pair.t2b.as_deref_mut().ok_or("no temporal primary")?;
        let opaque = |vs: &str, fs: &str| {
            permit()?;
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
        #[cfg(feature = "jitter-lab")]
        if matches!(arm, City::Leaf | City::LeafFirst) {
            p.leaf305 = Some((opaque("grove_vs", "leaf_mask_fs")?, arm == City::LeafFirst));
        }
        p.land = opaque("land_vs", "terrain_fs")?;
        p.ridge = opaque("ridge_vs", "ridge_fs")?;
        p.sea = opaque("sea_vs", "sea_fs")?;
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
