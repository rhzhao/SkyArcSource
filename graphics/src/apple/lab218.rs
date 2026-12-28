//! Read once before renderer construction. No preferences, assets or session data are changed.
//! Trials run one arm per process. The normal application always uses A.
use crate::world::{Tile, Vertex};
use glam::{Mat4, Vec3, Vec4};
use std::sync::OnceLock;

#[derive(Debug, PartialEq, Eq, Clone, Copy, Default)]
pub(super) enum Arm {
    #[default]
    A,
    SEA,
    C,
}
impl Arm {
    // Build 218's baked terrain libraries read a different atlas format.
    // Keep the recorded trials in the archive, never select them in 236.
    pub(super) fn terrain(self) -> bool { false }
    pub(super) fn sea(self) -> bool { matches!(self, Self::SEA) }
    pub(super) fn city(self) -> bool { matches!(self, Self::C) }
    fn from_args(args: &[String], trial: bool) -> Self {
        let mut a=args.iter().enumerate().filter(|(_,v)| v.as_str()=="--experiment218");
        let Some((i,_))=a.next() else{return Self::A};
        if !trial || a.next().is_some(){return Self::A}
        #[cfg(feature="jitter-lab")]
        if args.iter().any(|s| s.starts_with("--j-") || (s.starts_with("--") && s.ends_with("305"))) {
            return Self::A;
        }
        match args.get(i+1).map(String::as_str) {
            Some("SEA") => Self::SEA,
            Some("C") => Self::C,
            _ => Self::A
        }
    }
}
static ACTIVE: OnceLock<Arm> = OnceLock::new();
pub(super) fn init(args:&[String], trial:bool) {
    let arm=*ACTIVE.get_or_init(||Arm::from_args(args,trial));
    if trial { eprintln!("Duo218 arm={arm:?} terrain={} sea={} city={}",arm.terrain(),arm.sea(),arm.city()); }
}
pub(super) fn arm()->Arm { ACTIVE.get().copied().unwrap_or_default() }

// One primary encoder. Bits 0/1 identify the indirect draws for owners
// 1/12. A masked owner used A3T. Indirect index counts remain GPU-private.
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
#[derive(Debug, Default, Clone, Copy)]
pub(super) struct Town {
    pub eligible: bool,
    pub library: u8,
    pub twin: bool,
    pub mixed: bool,
    pub owners: u8,
    pub masked: u8,
    pub pure: u32,
    pub al7: super::j_al7::Receipt,
}

#[cfg(skyarc_day_proof)]
#[derive(Debug, Default, Clone, Copy)]
pub(super) struct DayReceipt {
    pub job: u64,
    pub owners: u8,
    pub main: bool,
    pub mirror: bool,
    #[cfg(skyarc_day_townleaf)]
    pub pair: bool,
    #[cfg(skyarc_day_townleaf)]
    pub resolved: bool,
    #[cfg(skyarc_day_townleaf)]
    pub crowns: CrownDraws,
}

#[cfg(skyarc_day_townleaf)]
#[derive(Debug, Default, Clone, Copy)]
pub(super) struct CrownDraws {
    pub mixed: bool,
    pub pre: u64,
    pub shaded: u64,
    pub mask_tiles: usize,
    pub shade_tiles: usize,
}

#[cfg(skyarc_day_townleaf)]
#[derive(Default)]
pub(super) struct DayProgress {
    job: u64,
    first: bool,
    mixed: bool,
    fallback: bool,
    partial: bool,
    failed: bool,
}

#[cfg(skyarc_day_townleaf)]
impl DayReceipt {
    fn event(self, success: bool, last: &mut DayProgress) -> Option<&'static str> {
        if self.job == 0 || self.job < last.job { return None; }
        if self.job > last.job {
            *last = DayProgress { job: self.job, ..Default::default() };
        }
        let c = self.crowns;
        // Record early base frames even when this job publishes and succeeds
        // later. A late publication never upgrades the earlier command.
        if !success {
            return (!std::mem::replace(&mut last.failed, true)).then_some("gpu_failed");
        }
        if !self.pair {
            return (!std::mem::replace(&mut last.fallback, true)).then_some("fallback_complete");
        }
        if !self.resolved || self.owners != 3 || !self.main || !self.mirror
            || c.pre == 0 || c.pre != c.shaded || c.mask_tiles != c.shade_tiles
        {
            return (!std::mem::replace(&mut last.partial, true)).then_some("partial_complete");
        }
        if !last.first {
            last.first = true;
            last.mixed = c.mixed;
            return Some("first_complete");
        }
        if c.mixed && !last.mixed {
            last.mixed = true;
            return Some("mixed_complete");
        }
        None
    }

    pub(super) fn retire(self, success: bool, last: &mut DayProgress) {
        let Some(event) = self.event(success, last) else { return };
        let c = self.crowns;
        eprintln!("SkyArc A1 Day build={} job={} variant={} event={event} mixed_main={} mixed_mirror={} owners={} mixed_draw={} pre={} shade={} fine_pre={} fine_shade={}",
            env!("SKYARC_APPLE_BUILD"), self.job, env!("SKYARC_DAY_PROGRAM"),
            u8::from(self.main), u8::from(self.mirror), self.owners, u8::from(c.mixed),
            c.pre, c.shaded, c.mask_tiles, c.shade_tiles);
    }
}

#[cfg(all(test, skyarc_day_townleaf))]
#[test]
fn day_crown_receipts_keep_early_fallback_and_require_a_single_command() {
    let mut last = DayProgress::default();
    let ok = DayReceipt {
        job: 4, owners: 3, main: true, mirror: true, pair: true, resolved: true,
        crowns: CrownDraws { mixed: true, pre: 9, shaded: 9, mask_tiles: 2, shade_tiles: 2 },
    };
    let pending = DayReceipt { pair: false, ..ok };
    assert_eq!(pending.event(true, &mut last), Some("fallback_complete"));
    assert_eq!(pending.event(true, &mut last), None);
    let missing = DayReceipt { crowns: CrownDraws { mixed: false, ..ok.crowns }, ..ok };
    assert_eq!(missing.event(true, &mut last), Some("first_complete"));
    assert_eq!(ok.event(true, &mut last), Some("mixed_complete"));
    assert_eq!(ok.event(true, &mut last), None);
    assert_eq!(ok.event(false, &mut last), Some("gpu_failed"));
    assert!(last.fallback && last.failed);
    for partial in [
        DayReceipt { main: false, ..ok }, DayReceipt { mirror: false, ..ok },
        DayReceipt { owners: 1, ..ok }, DayReceipt { resolved: false, ..ok },
        DayReceipt { crowns: CrownDraws { shaded: 8, ..ok.crowns }, ..ok },
        DayReceipt { crowns: CrownDraws { shade_tiles: 1, ..ok.crowns }, ..ok },
        DayReceipt { crowns: CrownDraws { pre: 0, shaded: 0, ..ok.crowns }, ..ok },
    ] {
        assert_eq!(partial.event(true, &mut DayProgress::default()), Some("partial_complete"));
    }
    assert_eq!(DayReceipt { job: 5, ..ok }.event(true, &mut last), Some("first_complete"));
    assert_eq!(ok.event(false, &mut last), None);
    assert!(!last.fallback && !last.partial && !last.failed);
}

#[cfg(all(skyarc_day_proof, not(skyarc_day_townleaf)))]
impl DayReceipt {
    pub(super) fn retire(self, success: bool, last: &mut u64) {
        if self.job == 0 || (success && self.job <= *last) { return; }
        let event = if !success {
            "gpu_failed"
        } else if self.owners != 3 || !self.main || !self.mirror {
            "partial_complete"
        } else { "first_complete" };
        if success { *last = self.job; }
        eprintln!("SkyArc A1 Day build={} job={} variant={} event={event} mixed_main={} mixed_mirror={} owners={}",
            env!("SKYARC_APPLE_BUILD"), self.job, env!("SKYARC_DAY_PROGRAM"),
            u8::from(self.main), u8::from(self.mirror), self.owners);
    }
}

#[derive(Debug,Default,Clone,Copy)]
pub(super) struct Stats {
    #[cfg(skyarc_day_proof)]
    pub day: DayReceipt,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub town: Town,
    pub library: u8,
    pub clear_pair: bool,
    pub hidden_sea: bool,
    pub batches: u32,
    pub rejected: u32,
    pub triangles: u64,
    pub selected: u64,
}

pub(super) fn reject(b:&[f32;6], origin:Vec3, planes:&[Vec4;6])->bool {
    let lo=Vec3::new(b[0],b[1],b[2]);
    let hi=Vec3::new(b[3],b[4],b[5]);
    // The range restriction also bounds loss of precision in the world -> view subtraction.
    lo.is_finite() && hi.is_finite() && origin.is_finite() && !lo.cmpgt(hi).any()
        && lo.abs().max(hi.abs()).max(origin.abs()).max_element() < 65536.
        && outside(planes,lo-origin,hi-origin,PLANE_MARGIN).is_some()
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn normal_launch_cannot_override() {
        let args = |name:&str| vec!["--experiment218".into(),name.into()];
        for (name,t,s,c) in [("A",false,false,false),("M03",false,false,false),
            ("SEA",false,true,false),("B",false,false,false),("C",false,false,true),
            ("BC",false,false,false),("??",false,false,false)] {
            let a=args(name);
            assert_eq!(Arm::from_args(&a,false),Arm::A);
            let x=Arm::from_args(&a,true);
            assert_eq!((x.terrain(),x.sea(),x.city()),(t,s,c));
            assert_eq!(Arm::from_args(&[a.clone(),a].concat(),true),Arm::A);
        }
        assert_eq!(Arm::from_args(&["--experiment218".into()],true),Arm::A);
    }
    #[test]
    fn reject_only_the_separated_static_box() {
        let p=[Vec4::new(1.,0.,0.,0.);6];
        assert!(reject(&[-11.,0.,0.,-1.,1.,1.],Vec3::ZERO,&p));
        assert!(!reject(&[-11.,0.,0.,-0.3,1.,1.],Vec3::ZERO,&p));
        assert!(!reject(&[-11.,0.,0.,-1.,1.,1.],Vec3::new(-5.,0.,0.),&p));
        assert!(!reject(&UNKNOWN,Vec3::ZERO,&p));
        assert!(!reject(&[-600000.,0.,0.,-592000.,1.,1.],Vec3::ZERO,&p));
    }
}

pub(super) const UNKNOWN: [f32; 6] = [f32::NAN; 6];

/// The part value `place()` sees after SurveyVertex or FacadeVertex packing
/// (class byte 127 unpacks to 3.5; facade_vs always passes 127).
fn shader_part(v: &Vertex, facade: bool) -> f32 {
    if facade || v.part == 3.5 {
        return 3.5;
    }
    let class = v.part as i8;
    if class == 127 {
        3.5
    } else {
        f32::from(class)
    }
}

/// Parts whose position place() leaves at the stored vertex. Same list as
/// world::survey::static_dry. place() moves 4 (lamps), 6, 10..57 (parks),
/// 70..83 (boats), 87 and 88; patch.py verifies those branches in the WGSL
/// and check_msl() in every loaded MSL library.
fn static_part(p: f32) -> bool {
    matches!(p, 0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.)
}

pub(crate) fn tile_boxes(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    facade: bool,
) -> Vec<[f32; 6]> {
    if !arm().city() || tiles.is_empty() {
        return Vec::new();
    }
    boxes_for(vertices, indices, tiles, facade)
}

pub(super) fn boxes_for(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    facade: bool,
) -> Vec<[f32; 6]> {
    tiles
        .iter()
        .map(|t| {
            let (a, b) = (t.far.start as usize, t.far.end as usize);
            if a >= b || b > indices.len() {
                return UNKNOWN;
            }
            let mut lo = Vec3::splat(f32::INFINITY);
            let mut hi = Vec3::splat(f32::NEG_INFINITY);
            for &i in &indices[a..b] {
                let Some(v) = vertices.get(i as usize) else {
                    return UNKNOWN;
                };
                let p = Vec3::from_array(v.p);
                if !p.is_finite() || !static_part(shader_part(v, facade)) {
                    return UNKNOWN;
                }
                lo = lo.min(p);
                hi = hi.max(p);
            }
            [lo.x, lo.y, lo.z, hi.x, hi.y, hi.z]
        })
        .collect()
}

// ---------------------------------------------------------------------------
// Tier 1 · frustum. Metal clips to -w<=x<=w, -w<=y<=w, 0<=z<=w. The four
// side planes are Scene's `planes(vp)`; near and far are added here. A box
// entirely outside one plane has every vertex outside it, so no triangle of
// the tile can produce a fragment.

/// Metres. Covers f32 rounding of positions tens of kilometres from origin.
pub(super) const PLANE_MARGIN: f32 = 0.5;

/// Near (z <= w) and far (z >= 0) planes of `vp`, normalised like Scene's.
pub(super) fn depth_planes(vp: Mat4) -> [Vec4; 2] {
    let m = vp.transpose();
    [m.w_axis - m.z_axis, m.z_axis].map(|p| p / p.truncate().length().max(1e-5))
}

/// Index of a plane that has the whole box strictly outside, if any. `lo`
/// and `hi` are in the planes' frame (world minus pose origin).
pub(super) fn outside(planes: &[Vec4], lo: Vec3, hi: Vec3, margin: f32) -> Option<usize> {
    for (k, p) in planes.iter().enumerate() {
        if !p.is_finite() {
            continue;
        }
        let n = p.truncate();
        let far = Vec3::select(n.cmpge(Vec3::ZERO), hi, lo);
        if n.dot(far) + p.w < -margin {
            return Some(k);
        }
    }
    None
}

// ---------------------------------------------------------------------------
