//! A clear-sky pair is derived from one immutable Programs snapshot. A
//! compilation error leaves both passes on their existing RT pipelines.
use super::*;

use super::super::render::Gate;
use crate::period::TimeOfDay;
use std::sync::{Arc, OnceLock};

type Pair = OnceLock<Box<Programs>>;

#[derive(Clone)]
pub(in crate::apple) struct Slot {
    time: TimeOfDay,
    ready: Arc<Pair>,
}

impl Programs {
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
                    match base.clear_pair(&device, period, permit) {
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
        let mut pair = Box::new(self.clone());
        let p = pair.t2b.as_deref_mut().ok_or("no temporal primary")?;
        let opaque = |vs: &str, fs: &str| {
            permit()?;
            make_variant(d, &main, vs, fs, false, true)
        };
        p.town = opaque("settlement_vs", "land_fs")?;
        p.k14 = opaque("k14_vs", "k14_fs")?;
        p.grove = opaque("grove_vs", "tree_fs")?;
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
