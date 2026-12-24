//! Advisory LOD selector. Each entry belongs to one (object, view, effect).
//! The renderer remains on its full reference until representation approval.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum Mode {
    Native,
    UpscaledFlight,
    Map,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum Effect {
    Visual,
    Texture,
    Ray,
    Reflection,
    Shadow,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum Tier {
    Full,
    Proxy,
    Hidden,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub struct Key {
    pub object: u64,
    pub effect: Effect,
    pub view: u64,
    // Combined version of geometry, neighbours, material, receiver set,
    // lighting/weather model, pass, FOV, resolution and camera discontinuities.
    pub revision: u64,
}
#[derive(Clone, Copy)]
pub struct Evidence {
    pub key: Key,
    pub frame: u64,
    // Maximum discrepancy in world metres including changed normals/UVs
    // converted by the asset audit. None if an error bound is unavailable.
    pub error_m: Option<f32>,
    // Distance to closest possible *receiver*, never the caster centre.
    pub near_m: f32,
    pub focal_in: f32,
    pub focal_out: f32,
    // Bound on transverse motion divided by depth over the receiver.
    pub off_axis: f32,
    pub footprint_px: f32,
    pub sun_y: f32,
    // Upper bound of the receiver-plane displacement / vertical error
    // for non-flat receivers, supplied by the shadow audit if applicable.
    pub projection_gain: Option<f32>,
    // Per-effect visibility bounds over the filter footprint. A screen-space
    // tree or cloud cannot hide an offscreen caster in another pass.
    pub uncovered: f32,
    pub transmittance: f32,
    pub contrast: f32,
    pub protected: bool,
    // A fully occluded region requires proof for this exact view and effect
    // including all temporal, reflection and texture filter taps.
    pub hidden_proof: Option<(Key, u64)>,
    pub seam_locked: bool,
    pub rt_revision: u64,
    pub checked: bool,
    pub ready: bool,
    pub mode: Mode,
}
#[derive(Default)]
pub struct State {
    stamp: Option<(Key, u64)>,
    safe_frames: u8,
    lowered: bool,
    covered_frames: u8,
}
#[derive(Debug, Clone, Copy)]
pub struct Decision {
    pub tier: Tier,
    pub error_px: f32,
    pub score: f32,
    pub eligible: bool,
}
impl State {
    pub fn decide(&mut self, e: Evidence) -> Decision {
        let full = Decision {
            tier: Tier::Full,
            error_px: f32::INFINITY,
            score: f32::INFINITY,
            eligible: false,
        };
        if let Some((_, last)) = self.stamp {
            // A late job must never advance hysteresis or overwrite a newer key.
            if e.frame <= last {
                return full;
            }
        }
        let continuous = self.stamp == e.frame.checked_sub(1).map(|f| (e.key, f));
        self.stamp = Some((e.key, e.frame));
        if !continuous {
            self.safe_frames = 0;
            self.covered_frames = 0;
            self.lowered = false;
        }
        let reset = |this: &mut Self| {
            this.safe_frames = 0;
            this.covered_frames = 0;
            this.lowered = false;
            full
        };
        if e.mode != Mode::UpscaledFlight
            || e.protected
            || e.seam_locked
            || e.key.revision != e.rt_revision
            || !e.checked
        {
            return reset(self);
        }
        if !(0.0..=1.0).contains(&e.uncovered)
            || !(0.0..=1.0).contains(&e.transmittance)
            || !e.contrast.is_finite()
            || e.contrast < 0.
        {
            return reset(self);
        }
        if e.hidden_proof == Some((e.key, e.frame)) && (e.transmittance == 0. || e.uncovered == 0.)
        {
            self.lowered = false;
            self.safe_frames = 0;
            self.covered_frames = self.covered_frames.saturating_add(1);
            if self.covered_frames < 8 {
                return full;
            }
            return Decision {
                tier: Tier::Hidden,
                error_px: 0.,
                score: 0.,
                eligible: false,
            };
        }
        // Losing occlusion restores the object on the very next frame.
        self.covered_frames = 0;
        let Some(err) = e.error_m.filter(|x| x.is_finite() && *x >= 0.) else {
            return reset(self);
        };
        if ![e.focal_in, e.focal_out, e.near_m, e.footprint_px]
            .iter()
            .all(|x| x.is_finite() && *x > 0.)
            || !e.off_axis.is_finite()
            || e.off_axis < 0.
        {
            return reset(self);
        }
        let gain = match e.key.effect {
            Effect::Visual | Effect::Texture => 1.,
            Effect::Shadow | Effect::Reflection | Effect::Ray => {
                let Some(g) = e.projection_gain.filter(|x| x.is_finite() && *x >= 1.) else {
                    return reset(self);
                };
                if e.key.effect == Effect::Shadow {
                    if !(e.sun_y > 0. && e.sun_y <= 1.) {
                        return reset(self);
                    }
                    g.max(1. / e.sun_y)
                } else {
                    g
                }
            }
        };
        let delta = err * gain;
        if delta >= e.near_m - 0.55 {
            return reset(self);
        }
        let px = delta * e.focal_in.max(e.focal_out) * (1. + e.off_axis) / (e.near_m - delta);
        // Coverage affects ranking only. Even certified partial coverage does
        // not override the peak error ceiling on any one exposed pixel.
        let importance = (e.footprint_px / 32.).clamp(0.25, 1.).sqrt();
        let score = px * (1. + importance * e.uncovered * e.transmittance * e.contrast.max(1.));
        if !score.is_finite() {
            return reset(self);
        }
        if score >= 1. {
            self.lowered = false
        }
        self.safe_frames = if score < 0.5 {
            self.safe_frames.saturating_add(1)
        } else {
            0
        };
        let eligible = self.safe_frames >= 8;
        if !e.ready {
            self.lowered = false
        } else if eligible {
            self.lowered = true
        }
        Decision {
            tier: if self.lowered {
                Tier::Proxy
            } else {
                Tier::Full
            },
            score,
            error_px: px,
            eligible,
        }
    }
}
/// Schedule only optional work. Required visibility upgrades always draw the
/// full fallback immediately. Offsets are cost estimates, not a FPS prediction.
#[derive(Clone, Copy)]
pub struct Job {
    pub key: Key,
    pub frame: u64,
    pub save_us: f32,
    pub cost: Budget,
    pub decision: Decision,
}
impl Job {
    // The result may arrive several frames later. Require the exact same
    // asset/receiver generation and a fresh decision on the render thread.
    pub fn current(&self, state: &State, frame: u64) -> bool {
        self.frame <= frame
            && self.decision.eligible
            && state.stamp == Some((self.key, frame))
            && state.safe_frames >= 8
            && !state.lowered
    }
}
/// Estimated budgets reserved until the batch has finished. Peak includes
/// staging, in-flight builds and the old resource retained across the swap.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Budget {
    pub cpu_us: u32,
    pub gpu_us: u32,
    pub upload_bytes: u64,
    pub peak_bytes: u64,
}

pub fn plan(jobs: &mut [Job], mut remaining: Budget, mut emit: impl FnMut(Job)) -> Budget {
    let rank = |job: &Job| {
        let cost = job.cost;
        job.save_us
            / ((1. + job.decision.score)
                * (1.
                    + cost.cpu_us as f32
                    + cost.gpu_us as f32
                    + cost.upload_bytes as f32 / 4096.
                    + cost.peak_bytes as f32 / 65536.))
    };
    jobs.sort_by(|a, b| {
        rank(b)
            .total_cmp(&rank(a))
            .then(a.key.object.cmp(&b.key.object))
    });
    let mut scheduled = std::collections::HashSet::new();
    for j in jobs {
        let cost = j.cost;
        if j.decision.eligible
            && j.decision.tier == Tier::Full
            && j.decision.score.is_finite()
            && (0.0..0.5).contains(&j.decision.score)
            && j.save_us.is_finite()
            && j.save_us > 0.
            && cost.cpu_us <= remaining.cpu_us
            && cost.gpu_us <= remaining.gpu_us
            && cost.upload_bytes <= remaining.upload_bytes
            && cost.peak_bytes <= remaining.peak_bytes
            && scheduled.insert(j.key)
        {
            remaining.cpu_us -= cost.cpu_us;
            remaining.gpu_us -= cost.gpu_us;
            remaining.upload_bytes -= cost.upload_bytes;
            remaining.peak_bytes -= cost.peak_bytes;
            emit(*j)
        }
    }
    remaining
}
#[cfg(test)]
mod tests {
    use super::*;
    fn frame(n: u64) -> Evidence {
        Evidence {
            key: Key {
                object: 7,
                view: 1,
                effect: Effect::Visual,
                revision: 1,
            },
            frame: n,
            near_m: 3000.,
            focal_in: 1300.,
            focal_out: 2500.,
            off_axis: 0.4,
            footprint_px: 9.,
            error_m: Some(0.15),
            mode: Mode::UpscaledFlight,
            protected: false,
            checked: true,
            ready: true,
            sun_y: 0.1,
            projection_gain: None,
            contrast: 1.,
            uncovered: 1.,
            transmittance: 1.,
            hidden_proof: None,
            seam_locked: false,
            rt_revision: 1,
        }
    }
    fn eight(f: Evidence) -> Decision {
        let mut s = State::default();
        (1..=8)
            .map(|frame| s.decide(Evidence { frame, ..f }))
            .last()
            .unwrap()
    }
    #[test]
    fn snapshot_and_seams() {
        let e = frame(1);
        for f in [
            Evidence {
                seam_locked: true,
                ..e
            },
            Evidence {
                rt_revision: 2,
                ..e
            },
        ] {
            assert!(!eight(f).eligible);
        }
        let d = eight(e);
        assert!(d.error_px >= e.error_m.unwrap() * e.focal_out / e.near_m);
        assert_eq!(
            eight(Evidence {
                focal_out: 5000.,
                ..e
            })
            .tier,
            Tier::Full
        );
    }
    #[test]
    fn modes_and_unknowns() {
        for mode in [Mode::Native, Mode::Map] {
            assert_eq!(eight(Evidence { mode, ..frame(1) }).tier, Tier::Full)
        }
        for f in [
            Evidence {
                checked: false,
                ..frame(1)
            },
            Evidence {
                near_m: 0.,
                ..frame(1)
            },
            Evidence {
                protected: true,
                ..frame(1)
            },
            Evidence {
                error_m: None,
                ..frame(1)
            },
            Evidence {
                transmittance: f32::NAN,
                ..frame(1)
            },
        ] {
            assert_eq!(eight(f).tier, Tier::Full)
        }
    }
    #[test]
    fn no_inference_across_rays() {
        for effect in [Effect::Shadow, Effect::Reflection, Effect::Ray] {
            let f = frame(1);
            let r = Evidence {
                key: Key { effect, ..f.key },
                ..f
            };
            assert_eq!(eight(r).tier, Tier::Full);
            assert_eq!(
                eight(Evidence {
                    projection_gain: Some(1.),
                    sun_y: 0.08,
                    ..r
                })
                .tier,
                if effect == Effect::Shadow {
                    Tier::Full
                } else {
                    Tier::Proxy
                }
            );
            assert_eq!(
                eight(Evidence {
                    projection_gain: Some(1.),
                    near_m: 100.,
                    ..r
                })
                .tier,
                Tier::Full
            );
        }
    }
    #[test]
    fn full_cover_requires_proof() {
        let f = Evidence {
            transmittance: 0.,
            ..frame(1)
        };
        assert_ne!(eight(f).tier, Tier::Hidden);
        let mut state = State::default();
        for i in 1..=8 {
            let frame = Evidence {
                frame: i,
                hidden_proof: Some((f.key, i)),
                ..f
            };
            assert_eq!(
                state.decide(frame).tier,
                if i < 8 { Tier::Full } else { Tier::Hidden }
            );
        }
        for i in 9..=17 {
            let foreign = Key {
                effect: Effect::Shadow,
                ..f.key
            };
            let d = state.decide(Evidence {
                frame: i,
                ready: false,
                hidden_proof: Some((foreign, i)),
                ..f
            });
            assert_eq!(d.tier, Tier::Full);
        }
        assert_eq!(eight(Evidence { near_m: 50., ..f }).tier, Tier::Full);
    }
    #[test]
    fn hysteresis_and_changes() {
        let mut s = State::default();
        for i in 1..8 {
            assert_eq!(s.decide(frame(i)).tier, Tier::Full)
        }
        assert_eq!(s.decide(frame(8)).tier, Tier::Proxy);
        let mut f = frame(9);
        f.error_m = Some(0.36);
        assert_eq!(s.decide(f).tier, Tier::Proxy);
        f = frame(10);
        f.key.revision += 1;
        f.rt_revision = f.key.revision;
        assert_eq!(s.decide(f).tier, Tier::Full);
        assert_eq!(s.decide(frame(9)).tier, Tier::Full);
        for i in 11..18 {
            f.frame = i;
            s.decide(f);
        }
        f.frame = 18;
        f.near_m = 80.;
        assert_eq!(s.decide(f).tier, Tier::Full);
    }
    #[test]
    fn budget_and_stale_jobs() {
        let e = Evidence {
            ready: false,
            ..frame(1)
        };
        let j = Job {
            key: e.key,
            frame: 8,
            save_us: 1.,
            cost: Budget {
                cpu_us: 2,
                gpu_us: 5,
                upload_bytes: 3,
                peak_bytes: 20,
            },
            decision: eight(e),
        };
        let mut pending = State::default();
        for i in 1..=9 {
            pending.decide(Evidence { frame: i, ..e });
        }
        assert!(j.current(&pending, 9));
        assert!(!j.current(&pending, 10));
        pending.decide(Evidence {
            frame: 10,
            key: Key {
                revision: 2,
                ..e.key
            },
            rt_revision: 2,
            ..e
        });
        assert!(!j.current(&pending, 10));
        let mut v = vec![];
        plan(&mut [j, Job { save_us: 3., ..j }], j.cost, |x| {
            v.push(x.save_us)
        });
        assert_eq!(v, [3.]);
        // GPU/peak bounds apply even if the other budgets can fund the job.
        for budget in [
            Budget {
                gpu_us: 4,
                ..j.cost
            },
            Budget {
                peak_bytes: 19,
                ..j.cost
            },
            Budget {
                cpu_us: 1,
                ..j.cost
            },
            Budget {
                upload_bytes: 2,
                ..j.cost
            },
        ] {
            assert_eq!(plan(&mut [j], budget, |_| panic!("over budget")), budget);
        }
        let budget = Budget {
            cpu_us: 10,
            gpu_us: 10,
            upload_bytes: 10,
            peak_bytes: 40,
        };
        let left = plan(&mut [j, j], budget, |_| {});
        assert_eq!(
            left,
            Budget {
                cpu_us: 8,
                gpu_us: 5,
                upload_bytes: 7,
                peak_bytes: 20
            }
        );
        assert_eq!(
            eight(Evidence {
                key: Key {
                    effect: Effect::Texture,
                    ..e.key
                },
                ..e
            })
            .tier,
            Tier::Full
        )
    }

    #[test]
    fn weather_and_vegetation_do_not_erase_a_silhouette() {
        let e = Evidence {
            error_m: Some(0.31),
            footprint_px: 64.,
            ..frame(1)
        };
        let open = eight(e);
        let veiled = eight(Evidence {
            uncovered: 0.05,
            transmittance: 0.1,
            ..e
        });
        assert!(veiled.score < open.score);
        assert_eq!(open.tier, Tier::Full);
        assert_eq!(veiled.tier, Tier::Proxy);
        assert_eq!(
            eight(Evidence {
                error_m: Some(1.),
                transmittance: 0.,
                ..e
            })
            .tier,
            Tier::Full
        );
        assert_eq!(
            eight(Evidence {
                protected: true,
                transmittance: 0.,
                ..e
            })
            .tier,
            Tier::Full
        );
        assert_eq!(eight(Evidence { contrast: 3., ..e }).tier, Tier::Full);
    }
}
