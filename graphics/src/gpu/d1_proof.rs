//! Mac Dev serialized test only. Nothing is written on successful candidate draws.
use std::cell::Cell;

pub(super) struct Proof {
    requested: &'static str,
    failed: Cell<bool>,
}

impl Proof {
    pub(super) fn new(requested: &'static str, available: bool, flight: bool) -> Self {
        let p = Self {
            requested: if flight { requested } else { "Base" },
            failed: Cell::new(false),
        };
        if flight && available != (requested != "Base") {
            p.reject("prepare", "unexpected_plan_presence");
        }
        p
    }

    #[cold]
    fn reject(&self, stage: &str, reason: &str) {
        if !self.failed.replace(true) {
            eprintln!("D1 fallback r11 mode={} stage={stage} reason={reason}", self.requested);
        }
    }

    // Called only from the pre-existing regular-draw branch. Base is the
    // original renderer and Audit intentionally observes then returns false.
    #[inline]
    pub(super) fn regular(&self, eligible: bool) {
        if matches!(self.requested, "Light" | "Index") {
            self.reject("draw", if eligible { "uniform_or_instance_contract" } else { "model_quality_or_map" });
        }
    }

    pub(super) fn finish(&self, actual: Option<(String, String, bool, bool)>,
                         route: &str, period: usize, id: usize, samples: u32, street: u32) {
        let (mode, lighting, indexed, ambient) = actual.unwrap_or_else(
            || ("Base".into(), "General".into(), false, false));
        let expected = if self.requested == "Light" {
            ["Direct", "Direct", "Sunset", "Night"][period]
        } else {
            "General"
        };
        if mode != self.requested || lighting != expected
            || indexed != matches!(self.requested, "Light" | "Index")
            || ambient != matches!(expected, "Sunset" | "Night")
        {
            self.reject("finish", "prepared_pipeline_or_period");
        }
        eprintln!("D1_PROOF r11 parent=r34trail route={route} period={period} id={id} samples={samples} mode={mode} lighting={lighting} indexed={indexed} ambient={ambient} street={street} fallback={}", u8::from(self.failed.get()));
        assert!(!self.failed.get(), "D1 r11 requested path unavailable");
    }
}
