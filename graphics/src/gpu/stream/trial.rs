//! Experiment only, never ship. One way to pack the streamed tiles per process.
//! Every way draws the same triangles and trees in the same order, bit for bit.
//!   SKYARC_TILE   off    survey mesh as Dev235 draws it
//!                 order  first-use order, nothing merged, nothing dropped
//!                 drop   unused vertices dropped, survey order, nothing merged
//!                 merge  equal vertices merged, unused ones stay in place
//!                 tidy   dropped and merged, survey order
//!                 full   stream3 (default)
//!                 any of them with "+32" uses 32-bit tile indices
//!   SKYARC_DERIV=0  terrain footprint from distance instead of fwidth
//!   SKYARC_AA=0     final pass without edge antialiasing
use super::{bits, compact, Mesh};
use std::{cell::Cell, collections::HashMap, sync::OnceLock};

const PACKS: [&str; 6] = ["off", "order", "drop", "merge", "tidy", "full"];
fn choice() -> (&'static str, bool) {
    static CHOICE: OnceLock<(&str, bool)> = OnceLock::new();
    *CHOICE.get_or_init(|| {
        let text = std::env::var("SKYARC_TILE").unwrap_or_else(|_| "full".into());
        let (name, wide) = text.strip_suffix("+32").map_or((text.as_str(), false), |t| (t, true));
        let pack = PACKS.into_iter().find(|p| *p == name);
        (pack.unwrap_or_else(|| panic!("SKYARC_TILE={text}")), wide)
    })
}
pub(super) fn pack() -> &'static str {
    choice().0
}
fn zero(key: &str) -> bool {
    std::env::var(key).is_ok_and(|v| v == "0")
}
pub(super) fn announce() {
    let (deriv, aa) = (!zero("SKYARC_DERIV"), !zero("SKYARC_AA"));
    eprintln!("TRIAL tile={} index32={} deriv={deriv} aa={aa}", pack(), choice().1);
}

thread_local!(static TILE: Cell<bool> = const { Cell::new(false) });
/// Marks the geometry built by `make` as a streamed tile.
pub(super) fn tile<T>(make: impl FnOnce() -> T) -> T {
    TILE.set(true);
    let made = make();
    TILE.set(false);
    made
}
pub(in crate::gpu) fn wide() -> bool {
    TILE.get() && choice().1
}
pub(in crate::gpu) fn shader(text: std::borrow::Cow<'static, str>) -> std::borrow::Cow<'static, str> {
    if !zero("SKYARC_DERIV") {
        return text;
    }
    let old = "length(fwidth(s.local))";
    assert!(text.contains(old));
    text.replace(old, "(length(s.p-g.eye.xyz)*.0012)").into()
}

pub(super) fn arrange(m: &mut Mesh, origin: [f32; 2], cells: &mut Vec<u32>, pack: &str) {
    if pack == "full" {
        return compact(m, origin, cells);
    }
    let ground = m.glass_start as usize;
    if pack == "off"
        || m.indices.is_empty()
        || ground > m.vertices.len()
        || m.indices.iter().any(|&i| i as usize >= ground)
    {
        return;
    }
    // The old vertex that stands for each used one, and those in first-use order.
    let merge = matches!(pack, "merge" | "tidy");
    let mut first = HashMap::new();
    let mut keeper = vec![u32::MAX; ground];
    let mut order = Vec::new();
    for &i in &m.indices {
        if keeper[i as usize] == u32::MAX {
            let k = if merge { *first.entry(bits(&m.vertices[i as usize])).or_insert(i) } else { i };
            keeper[i as usize] = k;
            if k == i {
                order.push(i);
            }
        }
    }
    match pack {
        "order" => order.extend((0..ground as u32).filter(|&i| keeper[i as usize] == u32::MAX)),
        "merge" => order = (0..ground as u32).collect(),
        _ => order.sort_unstable(),
    }
    let mut place = vec![u32::MAX; ground];
    for (new, &old) in order.iter().enumerate() {
        place[old as usize] = new as u32;
    }
    for i in &mut m.indices {
        *i = place[keeper[*i as usize] as usize];
    }
    let mut packed: Vec<_> = order.iter().map(|&k| m.vertices[k as usize]).collect();
    packed.extend_from_slice(&m.vertices[ground..]);
    m.vertices = packed;
    m.glass_start = order.len() as u32;
}

// CPU only, reads no environment.
#[cfg(test)]
#[test]
fn every_pack_draws_the_same_triangles_and_trees() {
    use super::world;
    let bake = crate::period::TimeOfDay::Day.bake();
    for id in [840usize, 889, 890, 1083] {
        let old = world::detailed_map(id, bake, Some(127));
        let base = old.glass_start as usize;
        let corner = |k: usize| k as f32 * 1024. - world::SPAN;
        let origin = [corner(id % world::SIDE), corner(id / world::SIDE)];
        let count = PACKS.map(|pack| {
            let mut m = world::detailed_map(id, bake, Some(127));
            arrange(&mut m, origin, &mut Vec::new(), pack);
            let ground = m.glass_start as usize;
            assert_eq!((m.cut, &m.casters, m.indices.len()), (old.cut, &old.casters, old.indices.len()));
            for (&a, &b) in old.indices.iter().zip(&m.indices) {
                assert!((b as usize) < ground);
                assert_eq!(bits(&old.vertices[a as usize]), bits(&m.vertices[b as usize]), "{id} {pack}");
            }
            assert!(old.vertices[base..].iter().map(bits).eq(m.vertices[ground..].iter().map(bits)));
            ground
        });
        eprintln!("tile {id}: {PACKS:?} {count:?}");
        let [off, order, drop, merge, tidy, full] = count;
        assert_eq!([off, order, merge, tidy], [base, base, base, full]);
        assert!(full < drop && drop < base);
    }
}
