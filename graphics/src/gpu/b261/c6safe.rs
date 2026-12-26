//! 24-byte district DAG only, before append. Keep every old vertex ID.
//! The original passes may keep references outside the district DAG.
use super::w;
use super::{c6 as core, c6_cluster_order as order, capacity, loader, Data, FACADE_STRIDE};

const C6_SWITCH: &str = "SKY261_C6";
const fn host_has(marker: &[u8]) -> bool {
    let host = include_bytes!("../b261.rs");
    let mut i = 0;
    let mut found = false;
    while i + marker.len() <= host.len() {
        let mut k = 0;
        while k < marker.len() && host[i + k] == marker[k] {
            k += 1;
        }
        if k == marker.len() {
            found = true;
            break;
        }
        i += 1;
    }
    found
}
const DAILY: bool = host_has(b"mod daily;");
// If A3T is spliced into an older B4 host after this adapter, that call
// site cannot see the live tracker. Keep the source IDs for the whole batch
// until the adapter is installed again with the field in scope.
#[allow(dead_code)]
pub(super) const LATE_A3T: bool = host_has(b"a3t");

fn trace(text: impl FnOnce() -> String) {
    #[cfg(all(test, target_os = "macos"))]
    if std::env::var("SKY261_C6_TRACE").as_deref() == Ok("1") {
        eprintln!("{}", text());
    }
    let _ = text;
}

#[derive(Default, Debug)]
pub(super) struct ResultStats {
    pub(super) redirected: usize,
    pub(super) moved: u64,
    pub(super) protected: usize,
    pub(super) recovered: usize,
}

fn selected(id: usize) -> Option<core::Mode> {
    if !cfg!(all(
        target_os = "macos",
        feature = "dev",
        not(any(feature = "apple-native", feature = "survey143"))
    )) || id == 0
    {
        return None;
    }
    let name = std::env::var(C6_SWITCH).ok()?;
    if ["", "0", "off", "base", "false", "none"]
        .iter()
        .any(|s| name.trim().eq_ignore_ascii_case(s))
    {
        return None;
    }
    let reject = |why: &'static str| {
        refused(&name, why);
        trace(|| format!("C6A off page={id} {name} {why}"));
    };
    if DAILY {
        reject("B1 daily owns the page");
        return None;
    }
    let Some(m) = core::Mode::parse(&name) else {
        reject("unknown mode");
        return None;
    };
    // B4's own request gate already refuses nonempty B6, including hold.
    // Do not treat a spelling here as a live legacy motion table.
    if !matches!(
        std::env::var("SKY261_B6").as_deref(),
        Ok("" | "0") | Err(std::env::VarError::NotPresent)
    ) {
        reject("incompatible B6");
        return None;
    }
    Some(m)
}

// The tag is the cluster's first triangle. These tags are unique after
// the span checks below. No cluster has more than 384 different classes.
type Local = [(u32, u32, u32); 512];
fn slot(local: &Local, tag: u32, class: u32) -> usize {
    let mut i = ((class.wrapping_mul(0x9e3779b9)) >> 23) as usize;
    while local[i].0 == tag && local[i].1 != class {
        i = (i + 1) & 511;
    }
    i
}

fn transform(d: &Data, mode: core::Mode) -> Result<(Vec<u32>, ResultStats), String> {
    let mut stats = ResultStats::default();
    let mut next = core::share(&d.vertices, &d.indices, mode.share)?;
    let mut ranges = Vec::with_capacity(d.clusters.len());
    let mut at = 0usize;
    let word = |i: u32| d.vertices.get(i as usize * 24..(i as usize + 1) * 24);
    // One page-wide class may not fit a later cluster. Split this class
    // by cluster, never fuse two classes (not even identical bytes across
    // folds). Each cluster has at most 384 source IDs. The table below has
    // 512 slots and a generation tag, so no heap or per-cluster reset.
    let mut local = [(u32::MAX, 0u32, 0u32); 512];
    for c in &d.clusters {
        let end = at
            .checked_add(c.count as usize * 3)
            .ok_or("cluster overflow")?;
        if at != c.first as usize * 3
            || !(1..=128).contains(&c.count)
            || end > next.len()
            || end > u32::MAX as usize
        {
            return Err("unvalidated cluster span".into());
        }
        let prior = &d.indices[at..end];
        if mode.share != core::Share::None {
            // First pass. Remember the class of the minimum even when that
            // corner appears last. Any class whose page representative is
            // outside this span necessarily has old != class at every corner.
            let mut lo = u32::MAX;
            let mut hi = 0;
            let mut pinned = u32::MAX;
            for (&old, &class) in prior.iter().zip(&next[at..end]) {
                if old < lo {
                    lo = old;
                    pinned = class;
                }
                hi = hi.max(old);
                if old != class {
                    let entry = slot(&local, c.first, class);
                    if local[entry].0 != c.first {
                        local[entry] = (c.first, class, old);
                    } else {
                        local[entry].2 = local[entry].2.min(old);
                    }
                }
            }
            // One representative per (cluster, class). The entire class
            // containing lo must map to it, even if its page representative
            // is an in-range ID and is itself referenced by this cluster.
            for (&old, new) in prior.iter().zip(&mut next[at..end]) {
                let class = *new;
                let outside = class < lo || class > hi;
                if class == pinned {
                    *new = lo;
                } else if outside {
                    *new = local[slot(&local, c.first, class)].2;
                }
                if old == *new {
                    stats.protected += usize::from(old != class);
                    continue;
                }
                if outside {
                    stats.recovered += 1;
                }
                if word(old) != word(*new) {
                    return Err("different facade record".into());
                }
                stats.redirected += 1;
            }
        }
        ranges.push(at as u32..end as u32);
        at = end;
    }
    if at != next.len() {
        return Err("incomplete cluster cover".into());
    }
    if mode.order {
        let old = next.clone();
        let p = |i: u32| -> Option<[[f32; 3]; 2]> {
            let b = word(i)?;
            let xyz = std::array::from_fn(|k| {
                f32::from_le_bytes(b[4 * k..4 * k + 4].try_into().unwrap())
            });
            Some([xyz, xyz])
        };
        let opt = order::Opt {
            cache: 16,
            window: 512,
            gap: 0.05,
            free: false,
            tries: 8,
        };
        stats.moved = order::reorder(&p, &mut next, &ranges, opt, 1)?.moved;
        order::verify(&p, &old, &next, &ranges, opt.gap)?;
    }
    Ok((next, stats))
}

// Source validation errors propagate to B4. A failed optional candidate keeps
// the unchanged, verified input. The final upload checks still run separately.
pub(super) fn before(
    d: &mut Data,
    id: usize,
    original: Option<&[u32]>,
    shared: bool,
    limits: &w::Limits,
    gpu: bool,
    packed_leaf: bool,
) -> Result<Option<ResultStats>, String> {
    let Some(mode) = selected(id) else {
        return Ok(None);
    };
    d.checked_upload(limits, gpu, packed_leaf, FACADE_STRIDE)?;
    loader::strict_spheres(&d.clusters)?;
    capacity::capacity(&d.clusters)?;
    apply_verified(d, id, original, shared, limits, mode)
}

// The batch caller already ran checked_upload, strict_spheres and capacity.
// The final upload of the merged group remains a separate admission point.
pub(super) fn before_batch(
    d: &mut Data,
    id: usize,
    original: Option<&[u32]>,
    shared: bool,
    limits: &w::Limits,
    tracked: bool,
) -> Result<Option<ResultStats>, String> {
    let Some(mode) = selected(id) else {
        return Ok(None);
    };
    // capture_dag consumes exact oriented leaf IDs from the original
    // remap. Matching vertex bytes alone cannot preserve its source map.
    // A live tracker can outlast the environment used to create the plan.
    if tracked {
        let name = std::env::var(C6_SWITCH).unwrap_or_default();
        refused(&name, "A3T tracker requires original IDs");
        trace(|| format!("C6A off page={id} {name} A3T tracker requires original IDs"));
        return Ok(None);
    }
    apply_verified(d, id, original, shared, limits, mode)
}

fn apply_verified(
    d: &mut Data,
    id: usize,
    original: Option<&[u32]>,
    shared: bool,
    limits: &w::Limits,
    mode: core::Mode,
) -> Result<Option<ResultStats>, String> {
    if shared != original.is_some()
        || original.is_some_and(|r| {
            r.is_empty()
                || r.len() % 3 != 0
                || r.len() as u64 * 4 > limits.max_buffer_size
                || r.iter().any(|&i| i as usize >= d.vertices.len() / 24)
        })
    {
        return Err("invalid verified original stream".into());
    }
    let (new, stats) = match transform(d, mode) {
        Ok(v) => v,
        Err(e) => {
            refused(
                &std::env::var(C6_SWITCH).unwrap_or_default(),
                "ineligible input",
            );
            trace(|| format!("C6A off page={id} {e}"));
            return Ok(None);
        }
    };
    // Extents, spheres, leaf counts, original IDs and per-cluster lo are
    // invariant. A smaller hi cannot increase packed storage at any offset.
    d.indices = new;
    trace(|| format!("C6A on page={id} {mode:?} {stats:?}"));
    Ok(Some(stats))
}

// Configuration refusals are distinct from per-page test diagnostics.
// Keep only the last configuration and category, never a geometry reference.
fn refused(request: &str, reason: &'static str) {
    #[cfg(all(
        target_os = "macos",
        feature = "dev",
        not(test),
        not(any(feature = "apple-native", feature = "survey143"))
    ))]
    {
        static LAST: std::sync::Mutex<Option<(String, &'static str)>> = std::sync::Mutex::new(None);
        if let Ok(mut last) = LAST.lock() {
            if last
                .as_ref()
                .is_some_and(|(name, why)| name == request && *why == reason)
            {
                return;
            }
            eprintln!("C6A rejected {C6_SWITCH}={request:?} ({reason})");
            *last = Some((request.to_owned(), reason));
        }
    }
    let _ = (request, reason);
}
