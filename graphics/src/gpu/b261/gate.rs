//! Installed Mac Dev flight policy. The ordinary renderer remains the fallback.
pub(super) const FACADE:Option<usize>=Some(0);
#[allow(dead_code)] const R7_POLICY:()=();
pub(super) const TAU:f32=10.0;
pub(super) const BATCH:usize=11;
pub(super) const DIRECT:bool=false;
pub(super) const MEND:Option<bool>=Some(false);
pub(super) const BASE:super::base::Mode=super::base::Mode::Combined;
const _:()=assert!(TAU>=0.001 && TAU<=10000. && BATCH>=1 && BATCH<=22
    && (BATCH==1 || (!DIRECT && !matches!(BASE,super::base::Mode::Only))));
