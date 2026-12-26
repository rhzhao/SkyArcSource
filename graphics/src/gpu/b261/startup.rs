//! A direct binding remains private until the entire generation is certified.
use super::{Mesh,Scene};
use wgpu as w;
#[derive(Clone, Copy)]
pub(in super::super) enum Phase {
    Compute,
    Terrain,
    Districts,
    Source,
    Base,
    Transitions,
    Upload,
    Shared,
    Original,
    Publication,
}
#[inline(always)]
pub(in super::super) fn timed<T>(_:Phase, work:impl FnOnce()->T)->T{work()}

// The renderer under construction is private. If a later page or publication
// fails, release every provisional binding before the embedded districts are
// replayed. A previously ordinary base is preserved, including live lake data.
pub(in super::super) fn settle<T>(
    places: &mut Vec<T>,
    district_direct: bool,
    base_direct: bool,
    accepted: bool,
    replay: impl FnOnce(Option<T>, &mut Vec<T>),
) {
    if accepted || !(district_direct || base_direct) {
        return;
    }
    let original_base = (!base_direct).then(|| places.swap_remove(0));
    places.clear();
    eprintln!("[B261] discarded staged direct buffers, replaying Dev259 city bindings");
    timed(Phase::Original, || replay(original_base, places));
}
#[cfg(test)]
mod direct_checks {
    use super::*;
    #[test]
    fn b261_r4_rollback_every_late_failure() {
        // An id with the high bit set models a direct binding. Fail every
        // district in order, then the mixed page and finally publication.
        let source = (0u32..=22).collect::<Vec<_>>();
        for prefix in 0..=22 {
            for base in [false, true] {
                let mut places = source.clone();
                if base {
                    places[0] |= 1 << 31;
                }
                for slot in places.iter_mut().skip(1).take(prefix) {
                    *slot |= 1 << 31;
                }
                let accepted = places.clone();
                settle(&mut places, prefix > 0, base, true, |_, _| {
                    panic!("published twice")
                });
                assert_eq!(places, accepted);
                let mut replayed = false;
                settle(&mut places, prefix > 0, base, false, |old, out| {
                    assert!(out.is_empty());
                    assert_eq!(old, (!base).then_some(0));
                    replayed = true;
                    out.extend_from_slice(&source);
                });
                assert_eq!(replayed, prefix > 0 || base);
                assert_eq!(places, source);
            }
        }
    }
}

impl Scene {
    // Prepared handles are private to the pending generation until settle.
    pub(in super::super) fn stream(
        &self,
        id: usize,
        mesh: &Mesh,
    ) -> Option<(w::Buffer, w::Buffer)> {
        if !self.direct {
            return None;
        }
        self.shared_binding(id, super::staged::bytes(id, mesh))
    }
    pub(in super::super) fn shared_binding(
        &self, id: usize, bytes: u64,
    ) -> Option<(w::Buffer, w::Buffer)> {
        let page = self.pages.get(id)?.as_ref()?;
        let original = page.original.as_ref()?;
        page.skipped.set(bytes);
        Some((page.vertices.clone(), original.clone()))
    }
}


// E2_SEALED_R11. Read-only ownership proof before publish takes the original indices.
// The compacted main-pass output must never stand in for the original indices.
#[cfg(all(feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native"))))]
impl Scene {
    pub(in super::super) fn e2_owner(&self, land: &super::super::Geometry, places: &[super::super::Geometry]) -> Option<super::super::upload261::Owners> {
        if !self.stage || self.direct || !self.memory.share || self.batches.is_none()
            || self.pages.len() != 23 || places.len() != self.pages.len() {
            return None;
        }
        let mixed = self.base_span.is_some();
        for (id, (bound, g)) in self.pages.iter().zip(places).enumerate() {
            if g.facade != (id != 0) { return None; }
            if id == 0 && !mixed {
                if bound.is_some() { return None; }
                continue;
            }
            let page = bound.as_ref()?;
            if page.vertices != g.v || page.original.as_ref()? != &g.i
                || page.output == g.i || g.index_format != w::IndexFormat::Uint32 {
                return None;
            }
        }
        Some((mixed, std::iter::once(land).chain(places.iter())
            .map(|g| (g.v.clone(), g.i.clone())).collect()))
    }
}
