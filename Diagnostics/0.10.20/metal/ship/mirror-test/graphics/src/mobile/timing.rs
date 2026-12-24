//! Sample every eighth flight frame and each on-demand map frame.
//! Clear the target when the HUD
//! is hidden so a delayed completion cannot contaminate the next reading.
use std::sync::{
    atomic::{AtomicU32, Ordering},
    Arc,
};
use wgpu::hal::metal::flight_time::sample_next;

#[derive(Default)]
pub(super) struct Timing<const INTERVAL: u32 = 8> {
    result: Option<Arc<AtomicU32>>,
    seq: u32,
}

impl<const INTERVAL: u32> Timing<INTERVAL> {
    pub fn start(&mut self, enabled: bool) {
        if !enabled {
            self.result = None;
            self.seq = 0;
        } else {
            if self.seq % INTERVAL == 0 {
                sample_next(Some(
                    self.result.get_or_insert_with(Default::default).clone(),
                ));
            }
            self.seq = self.seq.wrapping_add(1);
        }
    }
    pub fn finish(&self) {
        if self.result.is_some() {
            sample_next(None);
        }
    }
    pub fn micros(&self) -> u32 {
        self.result
            .as_ref()
            .map_or(0, |value| value.swap(0, Ordering::AcqRel))
    }
}
