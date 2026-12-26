//! SKY261_C6: the clusters of one district page, between B1's checks of the page
//! and everything that keeps a vertex number: the budget of a batch, the packed
//! source, the upload and the shared original stream are made from our result.
use super::Data;
#[path = "c6_core.rs"]
mod core;
#[path = "c6_cluster_order.rs"]
mod order;

/// Written by `apply.py --fixed MODE`, for a tree that reads no variables.
const FIXED: Option<&str> = None;

/// Mac Dev only. Page 00 has vertices of 28 bytes and water between.
pub(super) fn wanted(id: usize) -> Option<String> {
    if !cfg!(all(target_os = "macos", feature = "dev", not(any(feature = "apple-native", feature = "survey143")))) || id == 0 {
        return None;
    }
    FIXED.map(str::to_string).or_else(|| order::asked("SKY261_C6"))
}
/// Somebody who keeps vertex numbers from before us. B6 has made one move for
/// each, `hold` makes none, and what B6 does not know it ignores.
fn held(tracked: bool) -> Option<&'static str> {
    if tracked {
        Some("A3T tells triangles by their vertex numbers")
    } else if FIXED.is_none() && matches!(std::env::var("SKY261_B6").as_deref(), Ok("1" | "snap2")) {
        Some("SKY261_B6 owns the vertex numbers")
    } else {
        None
    }
}
/// Call only with a page that B1 has accepted. `check` is all that B1 asks of
/// it, and is asked again of ours. None: off, or in doubt, and then nothing has
/// changed. Else what `check` said of the new page.
/// `original`: B1's index stream for the page as Dev draws it, if it reads from
/// the same vertices. `before`: vertices that may stand before it in the batch.
pub(super) fn page<B>(id: usize, data: &mut Data, mut original: Option<&mut Vec<u32>>, tracked: bool, before: usize, check: impl Fn(&mut Data) -> Result<B, String>) -> Option<B> {
    let name = wanted(id)?;
    let clock = std::time::Instant::now();
    let (own, theirs) = (data.indices.len(), original.as_ref().map_or(0, |o| o.len()));
    let made = (|| {
        let mode = core::Mode::parse(&name).ok_or("unknown mode")?;
        if let Some(who) = held(tracked) {
            return Err(who.to_string());
        }
        let ranges: Option<Vec<_>> = data.clusters.iter().map(|c| Some(c.first.checked_mul(3)?..c.first.checked_add(c.count)?.checked_mul(3)?)).collect();
        let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(4));
        let (mut new, report) = core::overlay_at(before, &data.vertices, &data.indices, original.as_deref().map(|o| &o[..]), &ranges.ok_or("cluster range")?, mode, threads)?;
        // `check` may write into the clusters, what it writes is B1's own.
        let mut swap = |data: &mut Data| {
            std::mem::swap(&mut data.vertices, &mut new.vertices);
            std::mem::swap(&mut data.indices, &mut new.indices);
        };
        swap(data);
        match check(data) {
            Ok(b) => {
                if let (Some(o), Some(n)) = (&mut original, new.original) {
                    **o = n;
                }
                Ok((b, report))
            }
            Err(e) => {
                swap(data);
                Err(format!("B1 does not accept the new page: {e}"))
            }
        }
    })();
    match made {
        Ok((b, r)) => {
            order::say(true, &name, || format!("C6 on page {id}: {name}, corners={own}+{theirs} {r:?}, {:?}", clock.elapsed()));
            Some(b)
        }
        Err(e) => {
            order::say(false, &format!("{name}, {e}"), || format!("C6 off page {id}: {name}, {e}"));
            None
        }
    }
}
