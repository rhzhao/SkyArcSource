//! B2 ability gate prototype. Material facts belong to one upload generation.
//! Deployment default is closed: a missing proof yields F, a missing F yields A.
//! Std only. No Metal, no host edit. `gate <materials.bin>` runs all controls.
use std::{collections::BTreeMap, num::NonZeroU64, ops::Range, time::Instant};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Route { A, F, N01 }

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Facts { gen: NonZeroU64, key: [u64; 4], tris: u32, mask: u128, sound: bool }

/// Ids the frozen F gives a meaning to and the packs use. Anything else is unknown.
const KNOWN: u128 = (1 << 68) - 1;

/// One pass over the encoded material bytes and indices at upload time.
pub fn scan(gen: NonZeroU64, key: [u64; 4], bytes: &[i8], ix: &[u32]) -> Facts {
    let mut mask = 0u128;
    let mut sound = !ix.is_empty() && ix.len() % 3 == 0 && ix.len() <= u32::MAX as usize;
    for t in ix.chunks_exact(3) {
        let Some(&m) = bytes.get(t[0] as usize) else { sound = false; break };
        // Mixed corners would sweep through ids that no corner carries.
        sound &= bytes.get(t[1] as usize) == Some(&m) && bytes.get(t[2] as usize) == Some(&m);
        if m < 0 { sound = false } else { mask |= 1u128 << m }
    }
    sound &= mask & !KNOWN == 0;
    Facts { gen, key, tris: (ix.len() / 3) as u32, mask, sound }
}

#[derive(Clone, Copy, Default)]
pub struct Proof { pub interpolation: bool, pub reference: bool, pub positive31: bool, pub binary_changed: bool }
#[derive(Clone, Copy)]
pub struct Live { pub trial: bool, pub main_view: bool, pub lib: u8, pub f: bool, pub p2: bool, pub proof: Proof }

#[derive(Default)]
pub struct Table { next: u64, live: BTreeMap<u16, (NonZeroU64, [u64; 4], Option<Facts>)> }
impl Table {
    /// Any edit, undo or reload takes a fresh number first, so old facts die at once.
    pub fn begin(&mut self, page: u16, key: [u64; 4]) -> Option<NonZeroU64> {
        self.next = self.next.checked_add(1)?;
        let g = NonZeroU64::new(self.next)?;
        self.live.insert(page, (g, key, None));
        Some(g)
    }
    pub fn publish(&mut self, page: u16, f: Facts) -> bool {
        match self.live.get_mut(&page) {
            Some((g, k, slot)) if *g == f.gen && *k == f.key && slot.is_none() => { *slot = Some(f); true }
            _ => false,
        }
    }
    /// Theoretical label. Never enough to bind anything.
    pub fn hint(&self, page: u16, key: [u64; 4], ix: &Range<u32>) -> Route {
        match self.live.get(&page) {
            Some((g, k, Some(f))) if *g == f.gen && *k == key && f.key == key && f.sound
                && ix.start < ix.end && ix.start % 3 == 0 && ix.end % 3 == 0 && ix.end <= f.tris * 3
                && f.mask >> 31 & 1 == 0 => Route::N01,
            _ => Route::F,
        }
    }
    pub fn route(&self, page: u16, key: [u64; 4], ix: &Range<u32>, l: &Live) -> Route {
        if !l.f { return Route::A }
        let p = l.proof;
        if l.trial && l.main_view && matches!(l.lib, 2 | 3) && l.p2
            && p.interpolation && p.reference && p.positive31 && p.binary_changed { self.hint(page, key, ix) } else { Route::F }
    }
}

fn expand(m: &[i8]) -> (Vec<i8>, Vec<u32>) {
    (m.iter().flat_map(|&k| [k; 3]).collect(), (0..m.len() as u32 * 3).collect())
}

fn main() {
    let raw = std::fs::read(std::env::args().nth(1).expect("materials.bin")).unwrap();
    let (mut at, mut pages) = (0, vec![]);
    while at < raw.len() {
        let n = u32::from_le_bytes(raw[at..at + 4].try_into().unwrap()) as usize;
        pages.push(expand(&raw[at + 4..at + 4 + n].iter().map(|&b| b as i8).collect::<Vec<_>>()));
        at += 4 + n;
    }
    assert_eq!(pages.len(), 22);
    let all = Proof { interpolation: true, reference: true, positive31: true, binary_changed: true };
    let open = Live { trial: true, main_view: true, lib: 2, f: true, p2: true, proof: all };
    let now = Live { proof: Proof::default(), ..open };
    let key = |p: u16, v: u64| [p as u64, v, 24, 4];
    let mut t = Table::default();
    let clock = Instant::now();
    for (i, (b, ix)) in pages.iter().enumerate() {
        let p = i as u16 + 1; let g = t.begin(p, key(p, 1)).unwrap();
        assert!(t.publish(p, scan(g, key(p, 1), b, ix)));
    }
    let build = clock.elapsed();
    let full = |p: u16| 0..pages[p as usize - 1].1.len() as u32;
    let mut n = 0u32;
    let mut check = |name: &str, ok: bool| { assert!(ok, "{name}"); n += 1; println!("PASS {name}") };
    let theory: Vec<_> = (1..=22).filter(|&p| t.route(p, key(p, 1), &full(p), &open) == Route::N01).collect();
    check("only page 19 keeps F in theory", theory.len() == 21 && !theory.contains(&19));
    check("today every page is F", (1..=22).all(|p| t.route(p, key(p, 1), &full(p), &now) == Route::F));
    for i in 0..4 {
        let mut p = all; match i { 0 => p.interpolation = false, 1 => p.reference = false, 2 => p.positive31 = false, _ => p.binary_changed = false }
        check(&format!("one missing proof {i} is F"), t.route(5, key(5, 1), &full(5), &Live { proof: p, ..open }) == Route::F);
    }
    for (name, l) in [("off", Live { trial: false, ..open }), ("mirror/map/preview", Live { main_view: false, ..open }), ("hardware lib", Live { lib: 1, ..open }),
                      ("nocturnal lib", Live { lib: 4, ..open }), ("P2 not ready", Live { p2: false, ..open })] {
        check(&format!("{name} is F"), t.route(5, key(5, 1), &full(5), &l) == Route::F);
    }
    check("F missing is A", t.route(5, key(5, 1), &full(5), &Live { f: false, ..open }) == Route::A);
    check("page 0 and unknown page are F", [0, 23].iter().all(|&p| t.route(p, key(p, 1), &(0..3), &open) == Route::F));
    for ix in [0..0, 1..4, 0..4, 3..0, 0..full(5).end + 3] { check(&format!("bad range {ix:?} is F"), t.route(5, key(5, 1), &ix, &open) == Route::F); }
    // Add a 31 to page 5, keep the page number. Then race a late clean table, then undo.
    let (clean, ix) = &pages[4]; let old = t.live[&5].2.clone().unwrap();
    let mut dirty = clean.clone(); dirty[300..303].fill(31);
    let g2 = t.begin(5, key(5, 2)).unwrap();
    check("edit closes page before its scan", t.route(5, key(5, 2), &full(5), &open) == Route::F);
    check("late old table rejected", !t.publish(5, old.clone()) && t.route(5, key(5, 2), &full(5), &open) == Route::F);
    check("old table with new number but old key rejected", !t.publish(5, Facts { gen: g2, ..old.clone() }));
    check("scan of added 31 published", t.publish(5, scan(g2, key(5, 2), &dirty, ix)));
    check("added 31 is F on the same page number", t.route(5, key(5, 2), &full(5), &open) == Route::F);
    check("stale key at draw is F", t.route(5, key(5, 1), &full(5), &open) == Route::F);
    let g3 = t.begin(5, key(5, 3)).unwrap();
    check("undo does not revive old facts", !t.publish(5, old) && t.route(5, key(5, 3), &full(5), &open) == Route::F);
    check("undo needs a fresh scan", t.publish(5, scan(g3, key(5, 3), clean, ix)) && t.route(5, key(5, 3), &full(5), &open) == Route::N01);
    check("double publish rejected", !t.publish(5, scan(g3, key(5, 3), clean, ix)));
    let one = |m: &[i8], ix: &[u32]| scan(NonZeroU64::new(9).unwrap(), key(9, 9), m, ix);
    check("mixed 30/32/32 triangle unsound", !one(&[30, 32, 32], &[0, 1, 2]).sound);
    check("negative or unassigned id unsound", !one(&[-1; 3], &[0, 1, 2]).sound && !one(&[68; 3], &[0, 1, 2]).sound);
    check("index past vertices unsound", !one(&[0; 3], &[0, 1, 3]).sound && !one(&[0; 3], &[0, 1]).sound);
    check("unreferenced 31 vertex does not count", { let f = one(&[0, 0, 0, 31], &[0, 1, 2]); f.sound && f.mask == 1 });
    check("ids sharing a callee stay separate", { let f = one(&[32, 32, 32, 37, 37, 37, 63, 63, 63], &[0, 1, 2, 3, 4, 5, 6, 7, 8]); f.sound && f.mask == 1 << 32 | 1 << 37 | 1 << 63 });
    t.next = u64::MAX; check("generation overflow closes", t.begin(5, key(5, 4)).is_none());
    let one_page = { let s = Instant::now(); let f = std::hint::black_box(one(std::hint::black_box(&pages[4].0), &pages[4].1)); (s.elapsed(), f.tris) };
    println!("{n} controls. host CPU scan 22 pages {build:?}, one page {:?} for {} triangles", one_page.0, one_page.1);
}
