//! SKY261_C6: the clusters of one district page, right after B1 has read them.
//! At this moment nobody has kept a vertex number yet but the page itself: the
//! budget, the limits, the packed leaves, the batches and the shared original
//! stream of B1 are all made from what we return.
use super::Data;
#[path = "c6_core.rs"]
mod core;
#[path = "c6_cluster_order.rs"]
mod order;

/// B6 has made one move for each vertex number. `hold` makes none, and what B6
/// does not know it ignores. The words are those of `parse` in B6.
fn moves() -> bool {
    matches!(std::env::var("SKY261_B6").as_deref(), Ok("1" | "snap2"))
}
/// `original`: B1's index stream for the page as Dev draws it, if it reads from
/// the same vertices. In any doubt all three stay as they were read.
pub(super) fn page(id: usize, data: &mut Data, original: Option<&mut Vec<u32>>) {
    // Mac Dev only. Page 00 has vertices of 28 bytes and water between.
    if !cfg!(all(target_os = "macos", feature = "dev", not(any(feature = "apple-native", feature = "survey143")))) || id == 0 {
        return;
    }
    let Some(name) = order::asked("SKY261_C6") else { return };
    let clock = std::time::Instant::now();
    let (own, theirs) = (data.indices.len(), original.as_ref().map_or(0, |o| o.len()));
    let made = (|| {
        let mode = core::Mode::parse(&name).ok_or("unknown mode")?;
        if moves() {
            return Err("SKY261_B6 owns the vertex numbers".to_string());
        }
        let ranges: Option<Vec<_>> = data.clusters.iter().map(|c| Some(c.first.checked_mul(3)?..c.first.checked_add(c.count)?.checked_mul(3)?)).collect();
        let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(4));
        core::overlay(&mut data.vertices, &mut data.indices, original, &ranges.ok_or("cluster range")?, mode, threads)
    })();
    order::say(made.is_ok(), || match made {
        Ok(r) => format!("C6 on page {id}: {name}, corners={own}+{theirs} {r:?}, {:?}", clock.elapsed()),
        Err(e) => format!("C6 off page {id}: {name}, {e}"),
    });
}
