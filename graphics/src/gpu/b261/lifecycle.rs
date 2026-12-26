//! Validate a complete generation before replacing any original draw. An
//! explicit base-only comparison is the only mode without all 22 districts.
use super::super::Geometry;
use super::{base::Mode, Mesh, Page, Scene};
use wgpu as w;
const DISTRICTS: usize = 22;

fn complete(mode: Mode, slots: impl Iterator<Item = bool>) -> bool {
    let mut count = 0;
    for (id, present) in slots.enumerate() {
        let expected = if id == 0 {
            mode != Mode::Off
        } else {
            mode != Mode::Only
        };
        if expected != present {
            return false;
        }
        count += 1;
    }
    count == DISTRICTS + 1
}

impl Scene {
    pub(in super::super) fn preflight(&self, terrain: &Mesh) -> bool {
        super::timed(super::Phase::Terrain,||self.archive.verify(99,terrain))
            .map_err(|e| eprintln!("[B261] original city, terrain: {e}"))
            .is_ok()
    }
    pub(in super::super) fn add(&mut self, d: &w::Device, id: usize, mesh: &Mesh) -> bool {
        if id != self.pages.len() || id > DISTRICTS {
            eprintln!("[B261] original city, district order changed");
            return false;
        }
        if self.base_mode == Mode::Only {
            if let Err(e)=self.archive.verify_only(id,mesh){eprintln!("[B261] original city, {e}");return false}
            self.pages.push(None);
            return true;
        }
        if self.batches.is_some(){
            return self.add_batch(d,id,mesh).map_err(|e|eprintln!("[B261] original city, batch {id}: {e}")).is_ok()
        }
        match Page::load(&self.archive,d, self.compute.as_ref(), id, mesh, self.memory) {
            Ok(page) => {
                self.pages.push(Some(page));
                true
            }
            Err(e) => {
                eprintln!("[B261] original city, district {id:02}: {e}");
                false
            }
        }
    }
    pub(in super::super) fn finish(mut self, d: &w::Device, city: &Mesh) -> Option<Self> {
        if self.batches.is_some() {
            self.flush_batch(d).map_err(|e|eprintln!("[B261] original city, final batch: {e}")).ok()?;
        }
        if self.base_mode == Mode::Off {
            self.archive.verify_only(0,city).map_err(|e|eprintln!("[B261] original city, {e}")).ok()?;
        }
        if self.base_mode != Mode::Off {
            self.load_base(d, city)
                .map_err(|e| eprintln!("[B261] original city, mixed page: {e}"))
                .ok()?;
        }
        if !complete(self.base_mode, self.pages.iter().map(Option::is_some)) {
            eprintln!("[B261] original city, incomplete page set");
            return None;
        }
        Some(self)
    }
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))]
    pub(in super::super) fn r13_boundary(&self, completed: usize) {
        assert!(self.base_mode==Mode::Off && self.pages.len()==completed+1 && self.pages[0].is_none());
        assert!(completed==0 || completed==11);
        for (j,slot) in self.pages.iter().skip(1).enumerate() {
            let page=slot.as_ref().expect("an incomplete B261 batch");
            assert!(page.original.is_some() && page.vertices==self.pages[1].as_ref().unwrap().vertices);
            assert!((page.capacity>0)==(j==0));
        }
    }
    pub(in super::super) fn publish(mut self, places: &mut [Geometry]) -> Option<Self> {
        if places.len() != self.pages.len()
            || places[0].facade
            || self.base_span.as_ref().is_some_and(|s| {
                let p = &places[0];
                p.scenery.len() != p.pure35.len()
                    || s.end > p.pure35.len()
                    || !p.pure35[s.clone()].iter().all(|&v| v)
            })
            || self
                .pages
                .iter()
                .zip(&*places)
                .enumerate()
                .any(|(id, (page, source))| {
                    page.as_ref().is_some_and(|p| {
                        source.facade != (id != 0)
                            || p.original.is_some() != self.memory.share
                            || p.original
                                .as_ref()
                                .is_some_and(|i| i.size() != u64::from(source.len) * 4)
                    })
                })
        {
            eprintln!("[B261] original city, geometry layout changed");
            return None;
        }
        let mut delta = if self.compute.is_some() {
            size_of::<super::Cut>() as i64
        } else {
            0
        };
        let (mut source_indices, mut output, mut vertices) = (0u64, 0u64, 0u64);
        for (slot, source) in self.pages.iter_mut().zip(places) {
            let Some(page) = slot else { continue };
            if let Some(original) = page.original.take() {
                let replaced=if page.skipped.get()>0 {page.skipped.get()}else{source.v.size()+source.i.size()};
                delta+=original.size() as i64-replaced as i64;
                source.v = page.vertices.clone();
                source.i = original;
                source.index_format = w::IndexFormat::Uint32;
            }
            if page.capacity==0 {continue}
            delta += (page.vertices.size() + page.output.size() + page.auxiliary) as i64;
            output += page.output.size();
            vertices += page.vertices.size();
            source_indices += page.source_bytes;
        }
        let loaded = self.pages.iter().skip(1).flatten().count();
        eprintln!("[B261] R4 {:?}, {loaded}/22 districts, base {:?}, memory {:?}, vertices {vertices} B, source {source_indices} B, output {output} B, net B1 GPU {delta} B ({:.2} MiB)",self.config,self.base_mode,self.memory,delta as f64/1048576.);
        Some(self)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn b261_atomic_generation() {
        for mode in [Mode::Off, Mode::Only, Mode::Combined] {
            let mut pages = [mode != Mode::Only; 23];
            pages[0] = mode != Mode::Off;
            assert!(complete(mode, pages.into_iter()));
            assert!(!complete(mode, pages.into_iter().take(22)));
            assert!(!complete(mode, pages.into_iter().chain([false])));
            for id in 0..pages.len() {
                pages[id] = !pages[id];
                assert!(!complete(mode, pages.into_iter()));
                pages[id] = !pages[id];
            }
        }
    }
}
