//! 07 C02 · one entry for the pre-ticket check and the actual binding (R02 R6-R14; R10: Selector07; R11: Decision07::NoCommit, scene_decision, same_source; R12: init_decision, publish_gate; R14: prebuild, impact; R15: arbitrate, prebuild_dir, on_revoke, ImpactAcc07; R16: canon, prebuild_canon, bind_canon, ImpactAcc07::bind_base; R17: ImpactAcc07::record, record_relight; R18: frame_scene; R19: frame_state; R20: World07, frame_state_world; R20b: pub use BlocksDirs; R21: fast-path blocks, blocks_dirs_valid, WorldOk07/frame_gate/decide_world, ImpactAcc07::merge; R22: init_world, publish_world, record_material; R23: SceneStamps07::single, World07::from_snapshot, Outcome07, frame_outcome, Backoff07, publish_backoff; R24: WorldFreeze07/world_freeze, PublishIn07/Publish07/publish_frozen, FrameFacts07/Exit07/frame_exit; R25: world_host, WorldFreeze07::{init,publish,exit,no_table,may_rebuild}, Backoff07::on_revoke_all; R26: FrameCred07/frame_cred, Refuse07, BackoffOut07, Backoff07::step, frame_exit_cred, Batch07/batch_open; R27: BudgetArg07/parse_budget_mib/budget_arg, Backoff07::{want,wants,step_intent}, lib_period_ok; R28: Fail07/RETRY_LIMIT, Backoff07::{on_rebuild_failed,exhausted,withdraw,withdrawn,apply_mask}, FaultSet07, Host07/admits_on; R29: may_request hard cap, Backoff07::observe, WorldFreeze07::rebuild_gate, issue_gate, FaultFrame07, pre_encode, stagger_pick; R30: Receipt07/Intake07/intake, FaultFrame07::pre_encode, BUDGET_FLAG/budget_from_args, Backoff07::on_memory_warning).
//! R7: a missing blocks record is refused at issue (BlocksUnknown) and at bind
//! (Original); `M2_CONTRACT` hands M2 the gate, the formula lines and the multi-light rules.
//! Host-side pure functions. std + sibling `light07` + `shadow07` only.
//! NOT compiled or run (static rounds R5/R6); tests are written, not executed.
//!
//! `issue` (= R5 `preflight` + period record) runs ONCE before S6 issues a ticket.
//! `bind` runs once per frame before M2 sets any period flag; its Route is frozen for
//! every pass of that frame. Failing either means the original city_query (A), or
//! HoldPrevious for scene-level incoherence. Correctness never depends on an admit:
//! the Metal bit gates still apply. Independent switch: the host may skip admit07.
#![allow(dead_code)]

use super::light07::{self, PassBind, PassKind, Reject, Route};
use super::shadow07;
// R20b (N07-R7-01, P0): re-export the ONE BlocksDirs type so `admit07::BlocksDirs`
// (used by M2 and S6) names shadow07::BlocksDirs itself; no duplicated struct.
pub use super::shadow07::BlocksDirs;

/// = 218 `TimeOfDay` order (period.rs).
#[repr(u32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Period {
    Day = 0,
    Dusk = 1,
    Sunset = 2,
    Night = 3,
}
impl Period {
    pub fn from_u32(p: u32) -> Option<Period> {
        match p {
            0 => Some(Period::Day),
            1 => Some(Period::Dusk),
            2 => Some(Period::Sunset),
            3 => Some(Period::Night),
            _ => None,
        }
    }
}

/// Uploaded sun bits must have been identical for at least this many frames.
pub const MIN_STABLE: u32 = 2;
/// Below this sin(elevation) (~3 deg) no ticket is issued (same value as C05/shadow07).
pub const ADMIT_MIN_SIN: f32 = shadow07::LOW_SUN_SIN;
/// Up to this sin(elevation) the direction counts as "low sun" (reviewed dusk preset
/// LOW_SUN has y = 0.1456): S1/S2 may pick their anisotropic grids. Semantics unchanged.
pub const LOW_SUN_HI: f32 = 0.17;
/// `g.sun.w` above this reads the blocks day field (town_sun), = shadow07::BLOCK_DAY_W.
pub const DAY_W: f32 = shadow07::BLOCK_DAY_W;

#[derive(Clone, Copy, Debug)]
pub struct Preflight<'a> {
    /// Exactly the vector that will be uploaded to g.sun.xyz.
    pub sun: [f32; 3],
    /// Exactly g.sun.w.
    pub sun_w: f32,
    /// 218 TimeOfDay as u32.
    pub period: u32,
    /// Consecutive frames the uploaded sun bits have not changed (this one included).
    pub stable_frames: u32,
    /// Table view (s, u, v) the builder will use; s must equal `sun` bit for bit.
    pub view: Option<([f32; 3], [f32; 3], [f32; 3])>,
    /// Directions the live blocks buffer was projected with.
    pub blocks: Option<&'a BlocksDirs>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Admit {
    /// bits for LightKey.sun (S6 adds snapshot/epoch).
    pub key_sun: [u32; 3],
    /// table profile: ray.y > 0.5 (equal to the blocks field by step 3).
    pub day: bool,
    pub low_sun: bool,
}

/// Fixed order; first failure returns. See api.md §1.
pub fn preflight(p: &Preflight) -> Result<Admit, Reject> {
    // 1. R4 precision contract on the direction
    light07::guard_build(p.sun)?;
    // 2. direct intensity
    if !light07::sun_gate(p.sun_w) {
        return Err(Reject::NoDirectSun);
    }
    // 3. period, table profile and blocks field agree
    let day = light07::day_of(p.sun).ok_or(Reject::SunBelowHorizon)?;
    let w_day = shadow07::blocks_field_day(p.sun_w).ok_or(Reject::NoDirectSun)?;
    let want = match Period::from_u32(p.period) {
        Some(Period::Day) => true,
        Some(Period::Dusk) => false,
        _ => return Err(Reject::PeriodMismatch),
    };
    if day != want || w_day != want {
        return Err(Reject::PeriodMismatch);
    }
    // 4. low sun (sun.y already positive normal by step 1, so the compare is finite)
    if p.sun[1] < ADMIT_MIN_SIN {
        return Err(Reject::LowSun);
    }
    let low_sun = p.sun[1] < LOW_SUN_HI;
    // 5. continuous light change: do not build for a direction that is still moving
    if p.stable_frames < MIN_STABLE {
        return Err(Reject::SunChanging);
    }
    // 6. builder view
    if let Some((s, u, v)) = p.view {
        light07::view_ok(s, u, v)?;
        if s.map(f32::to_bits) != p.sun.map(f32::to_bits) {
            return Err(Reject::KeyMismatch);
        }
    }
    // 7. blocks projected for this direction (else the early-out leaks before 07).
    //    R7: a missing record is never assumed same-generation -> no ticket.
    match p.blocks {
        None => return Err(Reject::BlocksUnknown),
        Some(b) => {
            if !shadow07::blocks_dir_ok(b, p.sun, p.sun_w) {
                return Err(Reject::BlocksStale);
            }
        }
    }
    Ok(Admit { key_sun: p.sun.map(f32::to_bits), day, low_sun })
}

// ---------------------------------------------------------------------------
// R6: one entry, two checkpoints

/// Host constructor for the blocks directions (M2 R6 §2): pass exactly the two vectors
/// handed to 218 `sun_bounds` (`TimeOfDay::Day.sun()`, `TimeOfDay::Dusk.sun()`, already
/// normalised by glam). Bits are copied, nothing is re-normalised. None if either is
/// not a valid admitted direction: then do not build (A). R7: `blocks: None` is refused
/// by preflight/issue/bind. Directions are never hard-coded here: the host passes the
/// values of its own period table.
pub fn blocks_dirs(day_sun: [f32; 3], dusk_sun: [f32; 3]) -> Option<BlocksDirs> {
    if light07::guard_build(day_sun).is_err() || light07::guard_build(dusk_sun).is_err() {
        return None;
    }
    Some(BlocksDirs { day: day_sun.map(f32::to_bits), dusk: dusk_sun.map(f32::to_bits) })
}

/// What the pre-ticket check admitted. S6 adds its own snapshot/epoch to `admit.key_sun`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Ticketed {
    pub admit: Admit,
    pub period: u32,
    /// R8: the builder view passed `view_ok` (4e-6) and equals the sun bit for bit.
    pub view_checked: bool,
}

/// Pre-ticket checkpoint: `preflight` plus the period it was admitted for. R8 records
/// whether the builder view was proven orthonormal; `freeze` refuses without it.
pub fn issue(p: &Preflight) -> Result<Ticketed, Reject> {
    let admit = preflight(p)?;
    Ok(Ticketed { admit, period: p.period, view_checked: p.view.is_some() })
}

/// Facts recorded by M2 at the actual binding of one frame (never read back from GPU,
/// never derived from the table header).
#[derive(Clone, Copy, Debug)]
pub struct BindFacts<'a> {
    /// Actual uploads and stamps: sun, sun_w, optics, publisher/accel/blocks, DIR, ticket,
    /// binding_ok (S6 checked_binding).
    pub frame: light07::FrameGen,
    /// Actual 218 TimeOfDay of this frame.
    pub period: u32,
    /// Generation of moving lights / fire / explosions / lightning bound this frame.
    pub lights: u32,
    /// Directions the bound blocks buffer was projected with.
    pub blocks: Option<&'a BlocksDirs>,
    /// Every pass that samples town_sun this frame (main, mirror, probes, off-screen).
    pub passes: &'a [(PassKind, PassBind)],
}

/// Binding checkpoint. Order: scene (HoldPrevious) -> agreement with the ticket
/// (Original) -> main/mirror/pass coherence (Original) -> table and ticket (Original).
pub fn bind_why(t: &Ticketed, b: &BindFacts) -> Result<(), (Route, Reject)> {
    let hold = Route::HoldPrevious;
    let orig = Route::Original;
    let f = &b.frame;
    // 1. scene layer first: publisher/accel/blocks generation, lights generation.
    //    Passes are checked below (an empty list is coherent for route_scene_why).
    let rest = light07::route_scene_why(f, &light07::SceneExtra { lights: b.lights, passes: &[] });
    if let Err((Route::HoldPrevious, why)) = rest {
        return Err((hold, why));
    }
    match b.blocks {
        // R7: unknown blocks directions are not same-generation; keep the original query
        None => return Err((orig, Reject::BlocksUnknown)),
        Some(dirs) => {
            if !shadow07::blocks_dir_ok(dirs, f.sun, f.sun_w) {
                // R10: same blocks as 218 renders A with -> the consistent frame is A.
                // Holding here could freeze the display on a 1-ulp uniform difference.
                return Err((orig, Reject::BlocksStale));
            }
        }
    }
    // 2. agreement with what was admitted before the ticket
    if f.sun.map(f32::to_bits) != t.admit.key_sun {
        return Err((orig, Reject::KeyMismatch)); // direction moved since the ticket
    }
    if !light07::sun_ok(f.sun) {
        return Err((orig, Reject::SunBelowHorizon));
    }
    if !light07::sun_gate(f.sun_w) {
        return Err((orig, Reject::NoDirectSun));
    }
    if shadow07::blocks_field_day(f.sun_w) != Some(t.admit.day)
        || light07::day_of(f.sun) != Some(t.admit.day)
        || b.period != t.period
    {
        return Err((orig, Reject::PeriodMismatch));
    }
    // 3. main + mirror + every other pass on one non-zero binding equal to the DIR
    if !b.passes.iter().any(|(k, _)| *k == PassKind::Main) {
        return Err((orig, Reject::PassSplit));
    }
    let want = PassBind { snapshot: f.dir_snapshot, epoch: f.dir_epoch };
    if want.snapshot == 0 || want.epoch == 0 || !b.passes.iter().all(|(_, p)| *p == want) {
        return Err((orig, Reject::PassSplit));
    }
    // 4. remaining route_scene checks (sun/RT gates, zero codes, DIR, ticket, binding)
    rest
}

pub fn bind(t: &Ticketed, b: &BindFacts) -> Route {
    match bind_why(t, b) {
        Ok(()) => Route::Table,
        Err((r, _)) => r,
    }
}

// ---------------------------------------------------------------------------
// R7: one lighting formula and the multi-light constraints, handed to M2 as data

/// Host-side contract for M2. The same strings are returned by patch.py `m2_embed()`
/// (Python side), so M2 never re-derives them from a C02 output text.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct M2Contract07 {
    /// Fragment gate expression at the town_sun site (inside town_sun scope).
    pub gate: &'static str,
    /// A's own return line; the default trunk keeps it untouched.
    pub direct_a_line: &'static str,
    /// Optional fast_ret replacement of that line (after S5, before the zero-weight gate).
    pub fast_ret_line: &'static str,
    pub fast_ret_default: bool,
    /// Hit distances substituted for LIT / DARK (fed to the unchanged return).
    pub lit_d: f32,
    pub dark_d: f32,
    /// NEAR_ONLY query: nativeHit(o07, _e57.xyz, 1150.0, 0.58, nativeScene).
    pub near_only_call: &'static str,
    /// Only header component 2 of blocks depends on the two preset directions.
    pub blocks_component: usize,
    /// bind() requires BindFacts.lights == publisher (moving lights, fire, explosions,
    /// lightning); local lights are summed outside town_sun and never multiplied by it.
    pub lights_must_equal_publisher: bool,
    /// bind() requires a Main pass; mirror, probes, off-screen and aircraft passes share
    /// its (snapshot, epoch).
    pub main_pass_required: bool,
}

pub const M2_CONTRACT: M2Contract07 = M2Contract07 {
    // R9: the one site entry (folded l07_gate_o); o07 = l07_origin(p_24), lifted once
    gate: "l07_site_open(o07, _e57, g.optics.x, dist_5)",
    direct_a_line: "    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));\n",
    fast_ret_line: "    return l07_direct_fast(c07, _e60.d, dist_5);\n",
    fast_ret_default: false,
    lit_d: light07::LIMIT,
    dark_d: light07::DARK_D,
    near_only_call: "nativeHit(o07, _e57.xyz, 1150.0, 0.58, nativeScene)",
    blocks_component: shadow07::BLOCK_DIR_COMPONENT,
    lights_must_equal_publisher: true,
    main_pass_required: true,
};

pub fn m2_contract() -> M2Contract07 {
    M2_CONTRACT
}

// ---------------------------------------------------------------------------
// R8: type gates for every light direction, frozen ticket, cheap per-frame check

/// The g.sun actually uploaded this frame (xyz + w). The only direction source for
/// freeze/frame_check: it can only be built from the real uniform value.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct UniformSun {
    bits: [u32; 4],
}
impl UniformSun {
    pub fn from_uniform(g_sun: [f32; 4]) -> UniformSun {
        UniformSun { bits: g_sun.map(f32::to_bits) }
    }
    pub fn dir(&self) -> [f32; 3] {
        [f32::from_bits(self.bits[0]), f32::from_bits(self.bits[1]), f32::from_bits(self.bits[2])]
    }
    pub fn w(&self) -> f32 {
        f32::from_bits(self.bits[3])
    }
    pub fn bits(&self) -> [u32; 4] {
        self.bits
    }
}

/// Exception 1 of 2: the day direction 218 `sun_bounds` projected blocks with
/// (TimeOfDay::Day.sun() as passed there). Not taken from the frame uniform.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct BlocksDayDir {
    bits: [u32; 3],
}
impl BlocksDayDir {
    pub fn from_sun_bounds_input(v: [f32; 3]) -> Option<BlocksDayDir> {
        light07::guard_build(v).ok()?;
        Some(BlocksDayDir { bits: v.map(f32::to_bits) })
    }
}
/// Exception 2 of 2: the dusk direction 218 `sun_bounds` projected blocks with
/// (TimeOfDay::Dusk.sun() as passed there). A distinct type: day/dusk cannot be swapped.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct BlocksDuskDir {
    bits: [u32; 3],
}
impl BlocksDuskDir {
    pub fn from_sun_bounds_input(v: [f32; 3]) -> Option<BlocksDuskDir> {
        light07::guard_build(v).ok()?;
        Some(BlocksDuskDir { bits: v.map(f32::to_bits) })
    }
}
pub fn blocks_dirs_typed(day: BlocksDayDir, dusk: BlocksDuskDir) -> BlocksDirs {
    BlocksDirs { day: day.bits, dusk: dusk.bits }
}

/// Integer stamps M2 records from the actual binding of one frame.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Stamps07 {
    pub publisher: u32,
    pub accel: u32,
    pub blocks: u32,
    pub lights: u32,
    pub dir_snapshot: u32,
    pub dir_epoch: u32,
    pub ticket_snapshot: u32,
    pub ticket_epoch: u32,
    pub binding_ok: bool,
    /// The one binding M2 freezes for every pass of the frame.
    pub pass: PassBind,
}

/// Lightweight ticket produced once per scene configuration / light-key change.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Frozen07 {
    sun: [u32; 4],
    period: u32,
    day: bool,
    publisher: u32,
    accel: u32,
    blocks: u32,
    lights: u32,
    snapshot: u32,
    epoch: u32,
    /// R21 (N07-R10-03): the blocks directions this ticket was frozen with; the fast
    /// path re-checks them every frame.
    dirs: BlocksDirs,
}
impl Frozen07 {
    pub fn day(&self) -> bool {
        self.day
    }
    pub fn period(&self) -> u32 {
        self.period
    }
    pub fn binding(&self) -> PassBind {
        PassBind { snapshot: self.snapshot, epoch: self.epoch }
    }
    /// R11: the frozen uniform direction bits (xyz), for the same-source check.
    pub fn key_sun(&self) -> [u32; 3] {
        [self.sun[0], self.sun[1], self.sun[2]]
    }
}

/// Full check (R7 `bind_why`) at scene configuration or light-key change; the result is
/// valid only while every frozen bit stays equal (checked by `frame_check`).
pub fn freeze(
    t: &Ticketed,
    sun: UniformSun,
    optics_x: f32,
    period: u32,
    blocks: &BlocksDirs,
    s: &Stamps07,
    passes: &[(PassKind, PassBind)],
) -> Result<Frozen07, (Route, Reject)> {
    if !t.view_checked {
        // builder precision unproven: never certify (nothing may be classified lit)
        return Err((Route::Original, Reject::ViewNotOrthonormal));
    }
    let d = sun.dir();
    let frame = light07::FrameGen {
        sun: d,
        sun_w: sun.w(),
        optics_x,
        publisher: s.publisher,
        accel: s.accel,
        blocks: s.blocks,
        dir_snapshot: s.dir_snapshot,
        dir_epoch: s.dir_epoch,
        ticket_snapshot: s.ticket_snapshot,
        ticket_epoch: s.ticket_epoch,
        binding_ok: s.binding_ok,
    };
    let facts = BindFacts { frame, period, lights: s.lights, blocks: Some(blocks), passes };
    bind_why(t, &facts)?;
    if s.pass != (PassBind { snapshot: s.dir_snapshot, epoch: s.dir_epoch }) {
        return Err((Route::Original, Reject::PassSplit));
    }
    Ok(Frozen07 {
        sun: sun.bits(),
        period,
        day: t.admit.day,
        publisher: s.publisher,
        accel: s.accel,
        blocks: s.blocks,
        lights: s.lights,
        snapshot: s.dir_snapshot,
        epoch: s.dir_epoch,
        dirs: *blocks,
    })
}

/// R21 (N07-R10-03): both preset directions valid and of the right profile, checked
/// before any route is chosen.
pub fn blocks_dirs_valid(b: &BlocksDirs) -> bool {
    let f = |k: [u32; 3]| [f32::from_bits(k[0]), f32::from_bits(k[1]), f32::from_bits(k[2])];
    let (day, dusk) = (f(b.day), f(b.dusk));
    light07::guard_build(day).is_ok()
        && light07::guard_build(dusk).is_ok()
        && light07::day_of(day) == Some(true)
        && light07::day_of(dusk) == Some(false)
}

/// Per-frame check: integer compares only (frozen ticket vs actual uniform and stamps).
pub fn frame_check_why(f: &Frozen07, sun: UniformSun, optics_x: f32, s: &Stamps07) -> Result<(), (Route, Reject)> {
    let orig = Route::Original;
    // 1. scene layer: incoherent -> keep the previous complete frame; coherent but
    //    different from the frozen scene -> original query (re-freeze; no old-table reuse)
    if s.publisher == 0 || s.accel == 0 || s.publisher != s.accel {
        return Err((Route::HoldPrevious, Reject::SceneStale));
    }
    if s.blocks == 0 || s.blocks != s.accel {
        return Err((Route::HoldPrevious, Reject::BlocksStale));
    }
    if s.lights == 0 || s.lights != s.publisher {
        return Err((Route::HoldPrevious, Reject::LightsStale));
    }
    if s.publisher != f.publisher || s.accel != f.accel || s.blocks != f.blocks || s.lights != f.lights {
        return Err((orig, Reject::GenMismatch));
    }
    // 2. light key: every uploaded bit, w included (continuous relight -> original)
    if sun.bits() != f.sun {
        return Err((orig, Reject::KeyMismatch));
    }
    // 3. RT bit gate (positive finite > 0.5)
    let ob = optics_x.to_bits();
    if !(ob > light07::HALF_BITS && ob < light07::EXP_MASK) {
        return Err((orig, Reject::RtOff));
    }
    // 4. table and ticket exactly the frozen pair, one binding for every pass
    let pair = f.binding();
    if s.dir_snapshot != pair.snapshot
        || s.dir_epoch != pair.epoch
        || s.ticket_snapshot != pair.snapshot
        || s.ticket_epoch != pair.epoch
        || s.pass != pair
    {
        return Err((orig, Reject::GenMismatch));
    }
    if !s.binding_ok {
        return Err((orig, Reject::BindingUnchecked));
    }
    Ok(())
}

// ---------------------------------------------------------------------------
// R10: one consistent-frame selector, chosen once per frame

/// World / actual AS / blocks / lights snapshots agree (integers only). If not, even A
/// would mix versions in one frame: the host keeps the previous complete frame.
pub fn scene_consistent(s: &Stamps07) -> Result<(), Reject> {
    if s.publisher == 0 || s.accel == 0 || s.publisher != s.accel {
        return Err(Reject::SceneStale);
    }
    if s.blocks == 0 || s.blocks != s.accel {
        return Err(Reject::BlocksStale);
    }
    if s.lights == 0 || s.lights != s.publisher {
        return Err(Reject::LightsStale);
    }
    Ok(())
}

/// Everything a refused freeze depended on; a refusal is reused only for an equal key.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Probe07 {
    t: Ticketed,
    sun: UniformSun,
    optics: u32,
    period: u32,
    blocks: BlocksDirs,
    s: Stamps07,
    passes_ok: bool,
}

/// Frame-start selector: HoldPrevious only for mixed snapshots, Original for every
/// "07 unusable" case, Table otherwise. The refusal cache keeps the refusal's own route
/// (never turns a hold into an original or vice versa); holds are never cached.
#[derive(Clone, Copy, Debug, Default)]
pub struct Selector07 {
    ticket: Option<Ticketed>,
    frozen: Option<Frozen07>,
    refused: Option<(Probe07, Route)>,
}

impl Selector07 {
    pub fn new() -> Selector07 {
        Selector07::default()
    }
    /// Withdrawal, new scene, re-activation: forget the frozen ticket and refusals.
    pub fn revoke(&mut self) {
        *self = Selector07::default();
    }
    pub fn frozen(&self) -> Option<&Frozen07> {
        self.frozen.as_ref()
    }
    /// The one selection of a frame; its result is bound for every pass.
    pub fn select(
        &mut self,
        t: &Ticketed,
        sun: UniformSun,
        optics_x: f32,
        period: u32,
        blocks: &BlocksDirs,
        s: &Stamps07,
        passes: &[(PassKind, PassBind)],
    ) -> Route {
        self.select_inner(false, t, sun, optics_x, period, blocks, s, passes)
    }

    /// `skip_scene` is true only from `decide_world`, whose WorldOk07 already proved the
    /// same scene stamps (the same-source equality is checked there).
    fn select_inner(
        &mut self,
        skip_scene: bool,
        t: &Ticketed,
        sun: UniformSun,
        optics_x: f32,
        period: u32,
        blocks: &BlocksDirs,
        s: &Stamps07,
        passes: &[(PassKind, PassBind)],
    ) -> Route {
        // 1. mixed snapshots: keep the previous complete frame (not cached)
        if !skip_scene && scene_consistent(s).is_err() {
            return Route::HoldPrevious;
        }
        // 1b. R21: both blocks directions valid before any route is chosen
        if !blocks_dirs_valid(blocks) {
            return Route::Original;
        }
        // 2. passes of this frame on the one frozen binding, main present
        let passes_ok = passes.iter().any(|(k, _)| *k == PassKind::Main) && passes.iter().all(|(_, p)| *p == s.pass);
        if !passes_ok {
            return Route::Original;
        }
        // 3. a new admission invalidates everything derived from the old one
        if self.ticket != Some(*t) {
            self.frozen = None;
            self.refused = None;
            self.ticket = Some(*t);
        }
        // 4. cheap path: frozen ticket vs actual uniform and stamps; R21 (N07-R10-03):
        //    the blocks directions must be the frozen ones and match the active field
        if let Some(fz) = self.frozen {
            if fz.period() == period && fz.dirs == *blocks && shadow07::blocks_dir_ok(blocks, sun.dir(), sun.w()) {
                match frame_check_why(&fz, sun, optics_x, s) {
                    Ok(()) => return Route::Table,
                    Err((Route::HoldPrevious, _)) => return Route::HoldPrevious,
                    Err(_) => {}
                }
            }
            self.frozen = None; // uniform, period, scene or ticket changed: re-freeze, never reuse
        }
        // 5. refused before with exactly these inputs: same route again
        let probe = Probe07 { t: *t, sun, optics: optics_x.to_bits(), period, blocks: *blocks, s: *s, passes_ok };
        if let Some((p, r)) = self.refused {
            if p == probe {
                return r;
            }
        }
        // 6. full check once for this key
        match freeze(t, sun, optics_x, period, blocks, s, passes) {
            Ok(fz) => {
                self.frozen = Some(fz);
                self.refused = None;
                Route::Table
            }
            Err((r, _)) => {
                if r != Route::HoldPrevious {
                    self.refused = Some((probe, r));
                }
                r
            }
        }
    }
}

// ---------------------------------------------------------------------------
// R11: explicit non-committable decision, scene check without a ticket, same source

/// Frame decision for M2. NoCommit = this frame must not be encoded / committed /
/// presented; the host keeps its previous complete scene. Never replace it by a
/// flags-0 A frame (that would mix world versions).
#[must_use = "NoCommit means this frame must not be committed / presented"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision07 {
    Table,
    Original,
    NoCommit(Reject),
}
impl Decision07 {
    pub fn committable(&self) -> bool {
        !matches!(self, Decision07::NoCommit(_))
    }
    pub fn flags_allowed(&self) -> bool {
        matches!(self, Decision07::Table)
    }
    /// R10-compatible view: NoCommit -> HoldPrevious.
    pub fn route(&self) -> Route {
        match self {
            Decision07::Table => Route::Table,
            Decision07::Original => Route::Original,
            Decision07::NoCommit(_) => Route::HoldPrevious,
        }
    }
    fn from_route(r: Route, why: Reject) -> Decision07 {
        match r {
            Route::Table => Decision07::Table,
            Route::Original => Decision07::Original,
            Route::HoldPrevious => Decision07::NoCommit(why),
        }
    }
}

/// The four scene stamps, available every frame with or without a table/ticket.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct SceneStamps07 {
    pub publisher: u32,
    pub accel: u32,
    pub blocks: u32,
    pub lights: u32,
}

/// Must run once per frame BEFORE any binding decision, even when no table exists:
/// an incomplete world (mixed world / AS / blocks / lights versions) is NoCommit.
pub fn scene_decision(s: &SceneStamps07) -> Decision07 {
    let probe = Stamps07 {
        publisher: s.publisher,
        accel: s.accel,
        blocks: s.blocks,
        lights: s.lights,
        dir_snapshot: 0,
        dir_epoch: 0,
        ticket_snapshot: 0,
        ticket_epoch: 0,
        binding_ok: false,
        pass: PassBind { snapshot: 0, epoch: 0 },
    };
    match scene_consistent(&probe) {
        Ok(()) => Decision07::Original,
        Err(why) => Decision07::NoCommit(why),
    }
}

impl Selector07 {
    /// `select` with an explicit non-committable result (same arguments, same order).
    pub fn decide(
        &mut self,
        t: &Ticketed,
        sun: UniformSun,
        optics_x: f32,
        period: u32,
        blocks: &BlocksDirs,
        s: &Stamps07,
        passes: &[(PassKind, PassBind)],
    ) -> Decision07 {
        let why = scene_consistent(s).err().unwrap_or(Reject::SceneStale);
        Decision07::from_route(self.select(t, sun, optics_x, period, blocks, s, passes), why)
    }
}

/// R12: initialisation (including the synchronous before/settle commit) uses exactly
/// the frame-start scene rule. NoCommit -> that frame is not committed either.
pub fn init_decision(s: &SceneStamps07) -> Decision07 {
    scene_decision(s)
}

/// R12: decision before a new ticket/table replaces the live pair.
#[must_use = "only Publish may swap the live pair; NoCommit also blocks the frame"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PublishGate07 {
    /// Built for exactly the current, consistent scene: the swap may happen.
    Publish,
    /// The world moved while building: drop the candidate, keep the old pair and its
    /// in-flight pages; the frame is decided at frame start as usual.
    KeepOld(Reject),
    /// The current scene itself is incomplete: do not publish and do not commit.
    NoCommit(Reject),
}

pub fn publish_gate(built_for: &SceneStamps07, now: &SceneStamps07) -> PublishGate07 {
    if let Decision07::NoCommit(why) = scene_decision(now) {
        return PublishGate07::NoCommit(why);
    }
    if let Decision07::NoCommit(why) = scene_decision(built_for) {
        return PublishGate07::KeepOld(why);
    }
    if built_for != now {
        return PublishGate07::KeepOld(Reject::GenMismatch);
    }
    PublishGate07::Publish
}

/// R22 (N07-R12-04 / N07-R13-08): initialisation judged against the EXTERNAL world, not
/// only the pair's own (always self-consistent) stamps. Fall back to A and stop the frame
/// are distinct results.
#[must_use = "only Activate may put the pair into service; NoCommit also blocks the frame"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum InitWorld07 {
    /// The pair was built for exactly the current, consistent world.
    Activate,
    /// Do not activate; A (original library / flags 0) for this world, committable.
    DropOriginal(Reject),
    /// The world itself mixes generations: do not activate and do not commit.
    NoCommit(Reject),
}

pub fn init_world(world: World07, pair: &SceneStamps07) -> InitWorld07 {
    match world {
        World07::Unknown => InitWorld07::DropOriginal(Reject::BindingUnchecked),
        World07::Known(c) => {
            if let Decision07::NoCommit(why) = scene_decision(&c) {
                return InitWorld07::NoCommit(why);
            }
            if let Decision07::NoCommit(why) = scene_decision(pair) {
                return InitWorld07::DropOriginal(why);
            }
            if *pair != c {
                return InitWorld07::DropOriginal(Reject::GenMismatch);
            }
            InitWorld07::Activate
        }
    }
}

/// R22: publish gate anchored on the external world. The candidate must have been built
/// for, and the re-activation frame must belong to, the current consistent world.
pub fn publish_world(world: World07, built_for: &SceneStamps07, now: &SceneStamps07) -> PublishGate07 {
    let c = match world {
        World07::Unknown => return PublishGate07::KeepOld(Reject::BindingUnchecked),
        World07::Known(c) => c,
    };
    if let Decision07::NoCommit(why) = scene_decision(&c) {
        return PublishGate07::NoCommit(why);
    }
    match publish_gate(built_for, now) {
        PublishGate07::Publish if *now == c => PublishGate07::Publish,
        PublishGate07::Publish => PublishGate07::KeepOld(Reject::GenMismatch),
        other => other,
    }
}

/// Strict same-source check of the light direction: the admitted ticket key, the frozen
/// uniform, the DIR key recorded on the CPU by P2/S6 (never read back from the GPU) and
/// this frame's uniform carry identical xyz bits.
pub fn same_source(t: &Ticketed, fz: &Frozen07, dir_key_sun: [u32; 3], uniform: UniformSun) -> Result<(), Reject> {
    let u = uniform.bits();
    let now = [u[0], u[1], u[2]];
    if t.admit.key_sun != fz.key_sun() || dir_key_sun != fz.key_sun() || now != fz.key_sun() {
        return Err(Reject::KeyMismatch);
    }
    Ok(())
}

pub fn frame_check(f: &Frozen07, sun: UniformSun, optics_x: f32, s: &Stamps07) -> Route {
    match frame_check_why(f, sun, optics_x, s) {
        Ok(()) => Route::Table,
        Err((r, _)) => r,
    }
}

// ---------------------------------------------------------------------------
// R14: lightweight pre-build eligibility (M2) and one impact-merge entry (S6)

/// Capabilities known to the host before building: hardware RT available, P2 checked
/// budget admission passed, the DIR ABI assembled.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Caps07 {
    pub rt: bool,
    pub budget: bool,
    pub abi: bool,
}

#[must_use = "only Build may start a table build; NoCommit also blocks the frame"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Prebuild07 {
    Build(Ticketed),
    /// No capability / no resources / not admitted: hardware original path, no table.
    Original(Reject),
    /// World / AS / blocks / lights generations disagree: keep the previous frame.
    NoCommit(Reject),
}

/// One source for direction, intensity, period, projection domain and generations:
/// the actual uniform, the actual period, the builder view (s must equal the uniform
/// direction bit for bit) and one set of scene stamps. Integer / bit work only.
pub fn prebuild(
    sun: UniformSun,
    period: u32,
    stable_frames: u32,
    view: ([f32; 3], [f32; 3], [f32; 3]),
    blocks: &BlocksDirs,
    scene: &SceneStamps07,
    caps: Caps07,
) -> Prebuild07 {
    if let Decision07::NoCommit(why) = scene_decision(scene) {
        return Prebuild07::NoCommit(why);
    }
    if !caps.rt {
        return Prebuild07::Original(Reject::RtOff);
    }
    if !caps.abi {
        return Prebuild07::Original(Reject::GenMismatch);
    }
    if !caps.budget {
        return Prebuild07::Original(Reject::BindingUnchecked);
    }
    let p = Preflight { sun: sun.dir(), sun_w: sun.w(), period, stable_frames, view: Some(view), blocks: Some(blocks) };
    match issue(&p) {
        Ok(t) => Prebuild07::Build(t),
        Err(why) => Prebuild07::Original(why),
    }
}

/// One edit as S6 sees it. Undo is the inverse edit (impact sets are symmetric).
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Edit07 {
    Add { bounds: [f32; 6] },
    Remove { bounds: [f32; 6] },
    /// swept = continuous motion (hull of old and new also affected); a cross-region
    /// teleport may pass false (old and new only).
    Move { old: [f32; 6], new: [f32; 6], swept: bool },
    /// Uploaded g.sun.xyz before / after.
    Relight { old_sun: [f32; 3], new_sun: [f32; 3] },
}

impl Edit07 {
    pub fn inverse(&self) -> Edit07 {
        match *self {
            Edit07::Add { bounds } => Edit07::Remove { bounds },
            Edit07::Remove { bounds } => Edit07::Add { bounds },
            Edit07::Move { old, new, swept } => Edit07::Move { old: new, new: old, swept },
            Edit07::Relight { old_sun, new_sun } => Edit07::Relight { old_sun: new_sun, new_sun: old_sun },
        }
    }
}

/// Conservative affected region of one box: town_sun shadow receivers (1150 m capped)
/// and the street-header cells for both preset directions.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Region07 {
    pub town: [f32; 6],
    pub blocks_day: Option<shadow07::CellRect>,
    pub blocks_dusk: Option<shadow07::CellRect>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Impact07 {
    Nothing,
    Regions(Vec<Region07>),
    /// Any doubt: S6 rebuilds the whole table (218/221 always do: no stable ids).
    Whole(Reject),
}

fn hull(a: [f32; 6], b: [f32; 6]) -> [f32; 6] {
    [a[0].min(b[0]), a[1].min(b[1]), a[2].min(b[2]), a[3].max(b[3]), a[4].max(b[4]), a[5].max(b[5])]
}

fn dir_of(bits: [u32; 3]) -> [f32; 3] {
    [f32::from_bits(bits[0]), f32::from_bits(bits[1]), f32::from_bits(bits[2])]
}

fn region(b: [f32; 6], floor: f32, sun: [f32; 3], dirs: &BlocksDirs) -> Option<Region07> {
    let town = shadow07::town_shadow_bounds(b, floor, sun)?;
    // blocks_dirty: None also means "box entirely off the grid", which is a legal
    // empty set there; a non-finite box was already refused by town_shadow_bounds.
    Some(Region07 {
        town,
        blocks_day: shadow07::blocks_dirty(b, dir_of(dirs.day)),
        blocks_dusk: shadow07::blocks_dirty(b, dir_of(dirs.dusk)),
    })
}

/// The single safe entry for S6: merge every edit of one commit (cross-region moves,
/// deletes revealing casters behind, undo, relight) into conservative regions, or Whole.
pub fn impact(edits: &[Edit07], floor: f32, sun: [f32; 3], dirs: &BlocksDirs) -> Impact07 {
    if edits.is_empty() {
        return Impact07::Nothing;
    }
    if light07::guard_build(sun).is_err() {
        return Impact07::Whole(Reject::SunNonFinite);
    }
    let mut out = Vec::new();
    for e in edits {
        let boxes: [Option<[f32; 6]>; 3] = match *e {
            Edit07::Add { bounds } | Edit07::Remove { bounds } => [Some(bounds), None, None],
            Edit07::Move { old, new, swept } => [Some(old), Some(new), if swept { Some(hull(old, new)) } else { None }],
            Edit07::Relight { old_sun, new_sun } => {
                if shadow07::relight_scope(old_sun, new_sun) == shadow07::Relit::Whole {
                    return Impact07::Whole(Reject::KeyMismatch);
                }
                [None, None, None]
            }
        };
        for b in boxes.iter().flatten() {
            match region(*b, floor, sun, dirs) {
                Some(r) => out.push(r),
                None => return Impact07::Whole(Reject::OriginNonFinite),
            }
        }
    }
    if out.is_empty() {
        Impact07::Nothing
    } else {
        Impact07::Regions(out)
    }
}

// ---------------------------------------------------------------------------
// R15: one arbitration order, per-direction budget, in-frame revoke, impact accumulator

/// Every fact the frame decision depends on, recorded by M2 (never read back from GPU).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Facts07 {
    /// None = no 07 resource exists yet (unknown resources, table-less start).
    pub scene: Option<SceneStamps07>,
    pub rt: bool,
    /// An activated, not revoked table this frame (P2 acquire ok + checked_binding Some).
    pub table: bool,
    /// This direction's budget admission (see `budget_matches`); false = no resources.
    pub budget: bool,
    /// Uniform equals the preset direction of the blocks field it reads.
    pub blocks_dir_ok: bool,
    /// Uniform equals the frozen ticket bit for bit (false = relight).
    pub uniform_same: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Why07 {
    SceneMixed,
    RtOff,
    NoTable,
    Budget,
    BlocksStale,
    Relight,
}

/// The single, total order. NoCommit only for mixed scene generations; a missing
/// table, unknown resources, no budget, stale blocks direction or a relight are all
/// committable original queries (a missing table is never treated as an old frame).
pub fn arbitrate(f: &Facts07) -> (Decision07, Option<Why07>) {
    match f.scene {
        Some(s) => {
            if let Decision07::NoCommit(why) = scene_decision(&s) {
                return (Decision07::NoCommit(why), Some(Why07::SceneMixed));
            }
        }
        None => return (Decision07::Original, Some(Why07::NoTable)),
    }
    let checks = [
        (f.rt, Why07::RtOff),
        (f.table, Why07::NoTable),
        (f.budget, Why07::Budget),
        (f.blocks_dir_ok, Why07::BlocksStale),
        (f.uniform_same, Why07::Relight),
    ];
    for (ok, why) in checks {
        if !ok {
            return (Decision07::Original, Some(why));
        }
    }
    (Decision07::Table, None)
}

/// Result of P2's checked admission for ONE direction. Never shared across directions,
/// tickets or AS generations.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct BudgetGrant07 {
    pub day: bool,
    pub key_sun: [u32; 3],
    pub snapshot: u32,
    pub ok: bool,
}

pub fn budget_matches(g: &BudgetGrant07, t: &Ticketed, snapshot: u32) -> bool {
    g.ok && snapshot != 0 && g.snapshot == snapshot && g.day == t.admit.day && g.key_sun == t.admit.key_sun
}

/// R14 `prebuild` order with a per-direction grant instead of one budget flag.
pub fn prebuild_dir(
    sun: UniformSun,
    period: u32,
    stable_frames: u32,
    view: ([f32; 3], [f32; 3], [f32; 3]),
    blocks: &BlocksDirs,
    scene: &SceneStamps07,
    rt: bool,
    abi: bool,
    grant: &BudgetGrant07,
) -> Prebuild07 {
    let caps = Caps07 { rt, budget: true, abi };
    match prebuild(sun, period, stable_frames, view, blocks, scene, caps) {
        Prebuild07::Build(t) => {
            if budget_matches(grant, &t, scene.accel) {
                Prebuild07::Build(t)
            } else {
                Prebuild07::Original(Reject::BindingUnchecked)
            }
        }
        other => other,
    }
}

/// A ticket was revoked during this frame. Not yet encoded: a Table frame falls back to
/// the original query. Already encoded: the bound resources stay pinned by S6/P2 until
/// completion, so the frame is a consistent old snapshot and keeps its decision.
pub fn on_revoke(decided: Decision07, encoded: bool) -> Decision07 {
    match (decided, encoded) {
        (Decision07::Table, false) => Decision07::Original,
        (d, _) => d,
    }
}

/// S6 accumulator for one commit's edits. Never clears itself: S6 calls `clear` only
/// after the rebuild that used the result succeeded, so a failed apply can be retried.
#[derive(Clone, Debug, Default)]
pub struct ImpactAcc07 {
    edits: Vec<Edit07>,
    /// R16: the base generation every accumulated edit belongs to (None = not bound).
    base: Option<u32>,
    /// R16: edits from two base generations were mixed; take() is Whole until clear().
    mixed: bool,
}
impl ImpactAcc07 {
    pub fn new() -> ImpactAcc07 {
        ImpactAcc07::default()
    }
    pub fn push(&mut self, e: Edit07) {
        self.edits.push(e);
    }
    /// Undo of an earlier edit: its inverse joins the same commit (impact is symmetric).
    pub fn undo(&mut self, e: Edit07) {
        self.edits.push(e.inverse());
    }
    /// R16: bind (or confirm) the base generation of this accumulation. A different base
    /// (or 0) poisons the accumulator: take() returns Whole(GenMismatch) until clear().
    pub fn bind_base(&mut self, base: u32) -> bool {
        let ok = base != 0 && self.base.map_or(true, |b| b == base);
        if ok {
            self.base = Some(base);
        } else {
            self.mixed = true;
        }
        ok
    }
    pub fn base(&self) -> Option<u32> {
        self.base
    }
    /// R17: the net change of ONE object id in this commit, in exactly the multiset S6
    /// `StableBatch::impact` consumes (edit_stream): old position -> Remove, final
    /// position -> Add, every motion segment box -> Add. Unchanged with no path -> nothing
    /// (S6 skips it too). Cross-region teleport = old + new; delete = old only; create =
    /// new only; undo is folded into the net change by the caller before recording.
    pub fn record(&mut self, old: Option<[f32; 6]>, new: Option<[f32; 6]>, path: &[[f32; 6]]) {
        if old == new && path.is_empty() {
            return;
        }
        if let Some(bounds) = old {
            self.edits.push(Edit07::Remove { bounds });
        }
        if let Some(bounds) = new {
            self.edits.push(Edit07::Add { bounds });
        }
        for &bounds in path {
            self.edits.push(Edit07::Add { bounds });
        }
    }
    /// R22: a shared material edit. The city sun ray (town_sun / nativeAny) is opaque and
    /// never reads material values, so a colour / albedo change has NO 07 dependency.
    /// Only when the edit changes which triangles occlude (enters / leaves the city AS:
    /// glass, cut-out, removed) does every referrer change both the 07 table and the
    /// blocks tops: one Add per referrer box (all referrers, on-screen or not).
    pub fn record_material(&mut self, referrers: &[[f32; 6]], occlusion_changed: bool) {
        if !occlusion_changed {
            return;
        }
        for &bounds in referrers {
            self.edits.push(Edit07::Add { bounds });
        }
    }
    /// R17: a change of the light key inside the dependency domain (uploaded direction
    /// bits). Different bits -> a Relight edit, so take() returns Whole.
    pub fn record_relight(&mut self, old_key: [u32; 3], new_key: [u32; 3]) {
        if old_key != new_key {
            let f = |k: [u32; 3]| [f32::from_bits(k[0]), f32::from_bits(k[1]), f32::from_bits(k[2])];
            self.edits.push(Edit07::Relight { old_sun: f(old_key), new_sun: f(new_key) });
        }
    }
    pub fn take(&self, floor: f32, sun: [f32; 3], dirs: &BlocksDirs) -> Impact07 {
        if self.mixed {
            return Impact07::Whole(Reject::GenMismatch);
        }
        impact(&self.edits, floor, sun, dirs)
    }
    pub fn clear(&mut self) {
        self.edits.clear();
        self.base = None;
        self.mixed = false;
    }
    /// R21: merge another accumulation (e.g. an edit batch and a light-key change) into
    /// one commit. Different bound bases or an already mixed side -> mixed (Whole).
    pub fn merge(&mut self, other: &ImpactAcc07) {
        self.edits.extend_from_slice(&other.edits);
        match (self.base, other.base) {
            (Some(a), Some(b)) if a != b => self.mixed = true,
            (None, Some(b)) => self.base = Some(b),
            _ => {}
        }
        if other.mixed {
            self.mixed = true;
        }
    }
    pub fn len(&self) -> usize {
        self.edits.len()
    }
    pub fn is_empty(&self) -> bool {
        self.edits.is_empty()
    }
}

// ---------------------------------------------------------------------------
// R16: canonical light key, built once from the original UniformSun

/// The one canonical representation of the light, created once from the actual uniform
/// before any budget request, used unchanged for the grant, the ticket and the binding.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CanonLight07 {
    key_sun: [u32; 3],
    w_bits: u32,
    day: bool,
}

/// The only place the canonical key is made. Refuses (A) on any invalid light: R4
/// precision contract, intensity, horizon, and the table profile (y > 0.5) must agree
/// with the blocks field (w > 0.5).
pub fn canon(u: UniformSun) -> Result<CanonLight07, Reject> {
    let d = u.dir();
    light07::guard_build(d)?;
    if !light07::sun_gate(u.w()) {
        return Err(Reject::NoDirectSun);
    }
    let day = light07::day_of(d).ok_or(Reject::SunBelowHorizon)?;
    if shadow07::blocks_field_day(u.w()) != Some(day) {
        return Err(Reject::PeriodMismatch);
    }
    let b = u.bits();
    Ok(CanonLight07 { key_sun: [b[0], b[1], b[2]], w_bits: b[3], day })
}

impl CanonLight07 {
    pub fn key_sun(&self) -> [u32; 3] {
        self.key_sun
    }
    pub fn day(&self) -> bool {
        self.day
    }
    pub fn uniform(&self) -> UniformSun {
        UniformSun { bits: [self.key_sun[0], self.key_sun[1], self.key_sun[2], self.w_bits] }
    }
    /// Same canonical representation: all four uploaded components bit for bit.
    pub fn matches(&self, u: UniformSun) -> bool {
        u.bits() == [self.key_sun[0], self.key_sun[1], self.key_sun[2], self.w_bits]
    }
    /// The direction key to request THIS direction's budget with (P2 fills `ok`).
    pub fn grant(&self, snapshot: u32, ok: bool) -> BudgetGrant07 {
        BudgetGrant07 { day: self.day, key_sun: self.key_sun, snapshot, ok }
    }
}

pub fn budget_matches_canon(g: &BudgetGrant07, c: &CanonLight07, snapshot: u32) -> bool {
    g.ok && snapshot != 0 && g.snapshot == snapshot && g.day == c.day && g.key_sun == c.key_sun
}

/// Pre-build with the grant checked BEFORE the ticket exists (the canonical key is the
/// one the grant was requested with). Over budget / wrong light / no capability ->
/// Original; mixed generations -> NoCommit.
pub fn prebuild_canon(
    c: &CanonLight07,
    period: u32,
    stable_frames: u32,
    view: ([f32; 3], [f32; 3], [f32; 3]),
    blocks: &BlocksDirs,
    scene: &SceneStamps07,
    rt: bool,
    abi: bool,
    grant: &BudgetGrant07,
) -> Prebuild07 {
    if let Decision07::NoCommit(why) = scene_decision(scene) {
        return Prebuild07::NoCommit(why);
    }
    if !rt {
        return Prebuild07::Original(Reject::RtOff);
    }
    if !abi {
        return Prebuild07::Original(Reject::GenMismatch);
    }
    if !budget_matches_canon(grant, c, scene.accel) {
        return Prebuild07::Original(Reject::BindingUnchecked);
    }
    let caps = Caps07 { rt, budget: true, abi };
    match prebuild(c.uniform(), period, stable_frames, view, blocks, scene, caps) {
        Prebuild07::Build(t) if t.admit.key_sun == c.key_sun && t.admit.day == c.day => Prebuild07::Build(t),
        Prebuild07::Build(_) => Prebuild07::Original(Reject::KeyMismatch),
        other => other,
    }
}

/// After binding: this frame's uniform is still the same canonical light.
pub fn bind_canon(c: &CanonLight07, u: UniformSun) -> bool {
    c.matches(u)
}

// ---------------------------------------------------------------------------
// R18: whole-frame scene decision against the CURRENT world, with or without a pair

#[must_use = "NoCommit blocks the frame; OriginalOnly forbids the table (flags 0)"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FrameScene07 {
    /// The current world itself mixes generations: do not commit (keep the old frame).
    NoCommit(Reject),
    /// Committable A: no 07 information, no pair, or a pair of another world.
    OriginalOnly(Reject),
    /// The pair belongs to the current, consistent world: continue with bind_canon /
    /// Selector07::decide.
    MayUseTable,
}

/// `current`: the world's four stamps as the host knows them this frame (None if the
/// host cannot tell). `pair`: the selected pair's own stamps (None if no pair exists).
/// Closes M2 R17 gaps: a self-consistent pair of an older world is never used as a
/// table, and a mixed world is isolated even when no table exists.
pub fn frame_scene(current: Option<&SceneStamps07>, pair: Option<&SceneStamps07>) -> FrameScene07 {
    match (current, pair) {
        (None, None) => FrameScene07::OriginalOnly(Reject::BindingUnchecked),
        (None, Some(p)) => match scene_decision(p) {
            Decision07::NoCommit(why) => FrameScene07::NoCommit(why),
            _ => FrameScene07::MayUseTable, // R17-compatible: pair stamps only
        },
        (Some(c), pair) => {
            if let Decision07::NoCommit(why) = scene_decision(c) {
                return FrameScene07::NoCommit(why);
            }
            match pair {
                None => FrameScene07::OriginalOnly(Reject::BindingUnchecked),
                Some(p) if p != c => FrameScene07::OriginalOnly(Reject::GenMismatch),
                Some(_) => FrameScene07::MayUseTable,
            }
        }
    }
}

// ---------------------------------------------------------------------------
// R19: one place for the frame-state priority

/// Did a re-activation return this frame (publish_gate already evaluated)?
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Rebuild07 {
    Idle,
    Returned(PublishGate07),
}

/// Every per-frame state M2 knows, recorded independently (never read back from GPU).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FrameIn07 {
    pub drawable: bool,
    /// Independent world stamps (Slot / Scene::build snapshot in 218; C05 later).
    pub current: Option<SceneStamps07>,
    /// The selected pair's own frame stamps; None when no pair exists.
    pub pair: Option<SceneStamps07>,
    pub rebuild: Rebuild07,
    /// True only after S6 accepted the invalidation / cancel (N07-R4-02).
    pub revoked: bool,
    /// The command buffer was already encoded when the revoke arrived.
    pub encoded: bool,
    /// acquire ok, capacity ok, ABI ok, checked_binding Some.
    pub table_live: bool,
    /// The bound ticket is the pair's currently published one (not an old generation).
    pub table_current: bool,
    /// bind_canon true and the blocks field direction matches the uniform.
    pub dir_ok: bool,
}

#[must_use = "Abandon / NoCommit must not be committed; Consult means call Selector07::decide"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FrameState07 {
    /// No drawable: the host abandons this command buffer (never committed).
    Abandon,
    /// Mixed world generations: not committed, previous complete frame kept.
    NoCommit(Reject),
    /// Committable original query / A (flags 0).
    Original(Why07),
    /// Every precondition holds: ask Selector07::decide.
    Consult,
}

/// Fixed order, first hit wins: no drawable, world (and rebuild NoCommit) before any
/// revoke, revoke before encoding, no pair / foreign pair, no live table, old table,
/// wrong direction, then the selector. A missing table is never an old frame.
pub fn frame_state(i: &FrameIn07) -> FrameState07 {
    if !i.drawable {
        return FrameState07::Abandon;
    }
    if let Rebuild07::Returned(PublishGate07::NoCommit(why)) = i.rebuild {
        return FrameState07::NoCommit(why);
    }
    let scene = frame_scene(i.current.as_ref(), i.pair.as_ref());
    if let FrameScene07::NoCommit(why) = scene {
        return FrameState07::NoCommit(why);
    }
    if i.revoked && !i.encoded {
        return FrameState07::Original(Why07::NoTable);
    }
    if let FrameScene07::OriginalOnly(_) = scene {
        return FrameState07::Original(Why07::NoTable);
    }
    if !i.table_live || !i.table_current {
        return FrameState07::Original(Why07::NoTable);
    }
    if !i.dir_ok {
        return FrameState07::Original(Why07::BlocksStale);
    }
    FrameState07::Consult
}

// ---------------------------------------------------------------------------
// R20: the whole-frame priority with a mandatory world input (prefer over frame_state)

/// The current world as the host knows it. Mandatory, no default: `Unknown` always
/// means "cannot verify the world" and can only lead to A (never to a table).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum World07 {
    Known(SceneStamps07),
    Unknown,
}

/// Same facts as FrameIn07, but the world is a required enum (not an Option), so a
/// missing world stamp cannot silently fall into the pair-only path.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FrameInput07 {
    pub drawable: bool,
    pub world: World07,
    pub pair: Option<SceneStamps07>,
    pub rebuild: Rebuild07,
    pub revoked: bool,
    pub encoded: bool,
    pub table_live: bool,
    pub table_current: bool,
    pub dir_ok: bool,
}

/// Call FIRST every frame, before choosing a pair or a direction, also with no pair
/// and no direction at all. Order: no drawable; rebuild NoCommit; a known but mixed
/// world (also without any pair); revoke before encoding; unknown world; no pair;
/// foreign pair; no live / old table; wrong direction; then Selector07::decide.
pub fn frame_state_world(i: &FrameInput07) -> FrameState07 {
    if !i.drawable {
        return FrameState07::Abandon;
    }
    if let Rebuild07::Returned(PublishGate07::NoCommit(why)) = i.rebuild {
        return FrameState07::NoCommit(why);
    }
    if let World07::Known(c) = i.world {
        if let Decision07::NoCommit(why) = scene_decision(&c) {
            return FrameState07::NoCommit(why);
        }
    }
    if i.revoked && !i.encoded {
        return FrameState07::Original(Why07::NoTable);
    }
    let c = match i.world {
        World07::Known(c) => c,
        World07::Unknown => return FrameState07::Original(Why07::NoTable), // never Consult
    };
    match i.pair {
        None => return FrameState07::Original(Why07::NoTable),
        Some(p) if p != c => return FrameState07::Original(Why07::NoTable),
        Some(_) => {}
    }
    if !i.table_live || !i.table_current {
        return FrameState07::Original(Why07::NoTable);
    }
    if !i.dir_ok {
        return FrameState07::Original(Why07::BlocksStale);
    }
    FrameState07::Consult
}

// ---------------------------------------------------------------------------
// R21: world gate moved first with a proof token, so the selector need not repeat it

/// Proof that `frame_state_world` reached Consult for a KNOWN, consistent world whose
/// stamps equal the pair's. Only `frame_gate` can create it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct WorldOk07 {
    stamps: SceneStamps07,
}
impl WorldOk07 {
    pub fn stamps(&self) -> SceneStamps07 {
        self.stamps
    }
}

/// `frame_state_world`, returning a proof token instead of Consult.
pub fn frame_gate(i: &FrameInput07) -> Result<WorldOk07, FrameState07> {
    match frame_state_world(i) {
        FrameState07::Consult => match i.world {
            // Consult implies Known(c) and pair == c
            World07::Known(c) => Ok(WorldOk07 { stamps: c }),
            World07::Unknown => Err(FrameState07::Original(Why07::NoTable)),
        },
        other => Err(other),
    }
}

impl Selector07 {
    /// `decide` without re-running the scene check already proven by `ok`, but with the
    /// same-source check kept: the token's world stamps must equal the four scene fields
    /// of `s`, otherwise Original.
    pub fn decide_world(
        &mut self,
        ok: WorldOk07,
        t: &Ticketed,
        sun: UniformSun,
        optics_x: f32,
        period: u32,
        blocks: &BlocksDirs,
        s: &Stamps07,
        passes: &[(PassKind, PassBind)],
    ) -> Decision07 {
        let w = ok.stamps;
        if w.publisher != s.publisher || w.accel != s.accel || w.blocks != s.blocks || w.lights != s.lights {
            return Decision07::Original;
        }
        Decision07::from_route(
            self.select_inner(true, t, sun, optics_x, period, blocks, s, passes),
            Reject::SceneStale,
        )
    }
}

// ---------------------------------------------------------------------------
// R23: one world mapping, one outcome type, revoke / rebuild backoff

impl SceneStamps07 {
    /// The 218 mapping (= S6 `Frame::from_core`): ONE snapshot drives all four stamps.
    /// World (m2.rs:813), init (m2.rs:541) and prebuild (m2.rs:1857) must all use this.
    pub fn single(snapshot: u32) -> SceneStamps07 {
        SceneStamps07 { publisher: snapshot, accel: snapshot, blocks: snapshot, lights: snapshot }
    }
}

impl World07 {
    /// No world built yet (None or snapshot 0) is Unknown -> A, never NoCommit: an
    /// absent world is not a torn one.
    pub fn from_snapshot(snapshot: Option<u32>) -> World07 {
        match snapshot {
            Some(s) if s != 0 => World07::Known(SceneStamps07::single(s)),
            _ => World07::Unknown,
        }
    }
}

/// The one per-frame result M2 acts on. Only NoCommit and Abandon are not committed;
/// only Table may set 07 flags; every other "07 unusable" case is Original (A).
#[must_use = "NoCommit / Abandon must not be committed; only Table may set flags"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Outcome07 {
    Table,
    Original(Why07),
    NoCommit(Reject),
    Abandon,
}

impl Outcome07 {
    pub fn committable(&self) -> bool {
        !matches!(self, Outcome07::NoCommit(_) | Outcome07::Abandon)
    }
    pub fn flags_allowed(&self) -> bool {
        matches!(self, Outcome07::Table)
    }
    /// `why` is reported for Decision07::Original (Decision07 carries no reason).
    pub fn from_decision(d: Decision07, why: Why07) -> Outcome07 {
        match d {
            Decision07::Table => Outcome07::Table,
            Decision07::Original => Outcome07::Original(why),
            Decision07::NoCommit(r) => Outcome07::NoCommit(r),
        }
    }
    /// None = Consult: not final, go to the selector.
    pub fn from_frame(s: FrameState07) -> Option<Outcome07> {
        match s {
            FrameState07::Abandon => Some(Outcome07::Abandon),
            FrameState07::NoCommit(r) => Some(Outcome07::NoCommit(r)),
            FrameState07::Original(w) => Some(Outcome07::Original(w)),
            FrameState07::Consult => None,
        }
    }
    /// None = Activate: the pair enters service; the frame is still decided by
    /// `frame_outcome`. DropOriginal = no table for this world (A).
    pub fn from_init(i: InitWorld07) -> Option<Outcome07> {
        match i {
            InitWorld07::Activate => None,
            InitWorld07::DropOriginal(_) => Some(Outcome07::Original(Why07::NoTable)),
            InitWorld07::NoCommit(r) => Some(Outcome07::NoCommit(r)),
        }
    }
    /// None = Publish or KeepOld: the frame is decided as usual (old pair, or new one).
    pub fn from_publish(g: PublishGate07) -> Option<Outcome07> {
        match g {
            PublishGate07::NoCommit(r) => Some(Outcome07::NoCommit(r)),
            PublishGate07::Publish | PublishGate07::KeepOld(_) => None,
        }
    }
}

/// Facts `FrameInput07` does not carry, recorded by M2 on the CPU.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Extra07 {
    /// This frame's `init_world` result, if the pair was (re)initialised this frame.
    pub init: Option<InitWorld07>,
    pub caps: Caps07,
    /// `bind_canon(canon, uniform)`; false = relight since the ticket was cut.
    pub canon_ok: bool,
}

/// The single frame route. Order (first hit wins), the same total order as `arbitrate`:
/// no drawable; rebuild NoCommit; mixed world; init NoCommit; revoke before encoding;
/// init dropped / unknown world; RT off; no ABI / no pair / foreign pair / no live or
/// old table (NoTable); no budget; blocks direction; relight; then the selector.
/// A missing table is never an old frame. The light formula itself is not touched:
/// Original means the byte-identical A query, Table means the certificate.
pub fn frame_outcome(
    i: &FrameInput07,
    x: &Extra07,
    consult: impl FnOnce(WorldOk07) -> Decision07,
) -> Outcome07 {
    match frame_state_world(i) {
        FrameState07::Abandon => return Outcome07::Abandon,
        FrameState07::NoCommit(r) => return Outcome07::NoCommit(r),
        _ => {}
    }
    if let Some(InitWorld07::NoCommit(r)) = x.init {
        return Outcome07::NoCommit(r);
    }
    if i.revoked && !i.encoded {
        return Outcome07::Original(Why07::NoTable);
    }
    if let Some(InitWorld07::DropOriginal(_)) = x.init {
        return Outcome07::Original(Why07::NoTable);
    }
    if !x.caps.rt {
        return Outcome07::Original(Why07::RtOff);
    }
    if !x.caps.abi {
        return Outcome07::Original(Why07::NoTable);
    }
    // pair / table checks without the direction, so the order matches `arbitrate`
    let ok = match frame_gate(&FrameInput07 { dir_ok: true, ..*i }) {
        Ok(ok) => ok,
        Err(s) => return Outcome07::from_frame(s).unwrap_or(Outcome07::Original(Why07::NoTable)),
    };
    if !x.caps.budget {
        return Outcome07::Original(Why07::Budget);
    }
    if !i.dir_ok {
        return Outcome07::Original(Why07::BlocksStale);
    }
    if !x.canon_ok {
        return Outcome07::Original(Why07::Relight);
    }
    // a selector refusal means the frozen key no longer fits this frame
    Outcome07::from_decision(consult(ok), Why07::Relight)
}

/// Longest wait between a revoke (or a failed rebuild) and the next ticket request.
pub const BACKOFF_MAX_FRAMES: u32 = 64;

fn backoff_frames(streak: u32) -> u32 {
    if streak == 0 {
        0
    } else {
        (1u32 << streak.min(6)).min(BACKOFF_MAX_FRAMES)
    }
}

/// Consecutive revokes and waiting for a rebuild, per direction. C02 never issues
/// tickets: `floor` is S6's accepted `invalidate_before` epoch (tickets below it are
/// dead) and every ticket epoch comes from S6. Routing is unaffected: while waiting
/// or building, the frame is decided by `frame_outcome` (no live pair -> A).
/// Fixed order: S6 revoke accepted -> on_revoke_accepted + Selector07::revoke ->
/// tick per frame (A) -> may_request -> canon + prebuild_canon -> S6 issues ticket ->
/// on_rebuild_started -> build -> tracker.current (S6) -> publish_world ->
/// publish_backoff -> S6 activate -> on_rebuild_finished.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Backoff07 {
    streak: u32,
    wait: u32,
    floor: u32,
    last_started: u32,
    inflight: Option<u32>,
    /// R26: serial of the last frame credential that ticked (one tick per frame).
    last_frame: u64,
    /// R27: this direction's pending recovery intent (kept while waiting).
    intent: bool,
    /// R28: consecutive failed rebuilds in `world`; exhausted / withdrawn gates.
    fails: u32,
    world: Option<SceneStamps07>,
    exhausted: bool,
    withdrawn: bool,
}

impl Backoff07 {
    pub fn new() -> Backoff07 {
        Backoff07 {
            streak: 0,
            wait: 0,
            floor: 0,
            last_started: 0,
            inflight: None,
            last_frame: 0,
            intent: false,
            fails: 0,
            world: None,
            exhausted: false,
            withdrawn: false,
        }
    }
    /// Call ONLY after S6 returned Ok for invalidate_before / cancel. A refused revoke
    /// changes nothing. An in-flight build below the new floor is abandoned: its result
    /// can never be published.
    pub fn on_revoke_accepted(&mut self, floor: u32) {
        if floor > self.floor {
            self.floor = floor;
        }
        self.streak = self.streak.saturating_add(1);
        self.wait = backoff_frames(self.streak);
        if let Some(e) = self.inflight {
            if e < self.floor {
                self.inflight = None;
            }
        }
        // R27: a cancel clears the old intent; recovery needs a fresh `want`.
        self.intent = false;
    }
    /// Once per frame.
    pub fn tick(&mut self) {
        self.wait = self.wait.saturating_sub(1);
    }
    pub fn waiting(&self) -> bool {
        self.wait > 0
    }
    pub fn inflight(&self) -> Option<u32> {
        self.inflight
    }
    /// The wait is over and no rebuild is in flight: a new ticket may be requested.
    pub fn may_request(&self) -> bool {
        // R29 (N07-R28-04): exhausted / withdrawn is a hard cap for every issue path.
        self.wait == 0 && self.inflight.is_none() && !self.exhausted && !self.withdrawn
    }
    /// S6 issued `ticket_epoch`. Refused (false) while waiting / in flight, for epoch 0,
    /// below the revoke floor, or not strictly above the last started ticket: an old or
    /// revoked ticket is never reused.
    pub fn on_rebuild_started(&mut self, ticket_epoch: u32) -> bool {
        if !self.may_request()
            || ticket_epoch == 0
            || ticket_epoch < self.floor
            || ticket_epoch <= self.last_started
        {
            return false;
        }
        self.last_started = ticket_epoch;
        self.inflight = Some(ticket_epoch);
        self.intent = false; // R27: consumed by the started rebuild
        true
    }
    /// The finished build is still the one in flight and was not revoked meanwhile.
    pub fn may_publish(&self, ticket_epoch: u32) -> bool {
        self.inflight == Some(ticket_epoch) && ticket_epoch >= self.floor
    }
    /// `published` = S6 activated it. A superseded build is ignored. A failure (KeepOld,
    /// S6 refusal) backs off further; success resets the streak.
    pub fn on_rebuild_finished(&mut self, ticket_epoch: u32, published: bool) {
        if self.inflight != Some(ticket_epoch) {
            return;
        }
        if published {
            self.inflight = None;
            self.streak = 0;
            self.wait = 0;
            self.fails = 0; // R28
            self.exhausted = false;
        } else {
            // R28 (N07-R27-01): a bare failure is a bounded Retry, never an endless loop.
            self.on_rebuild_failed(ticket_epoch, Fail07::Retry);
        }
    }
}

/// `publish_world`, then the backoff: a build revoked or superseded while in flight
/// keeps the old pair (never published). NoCommit from the world is kept as is.
pub fn publish_backoff(b: &Backoff07, ticket_epoch: u32, gate: PublishGate07) -> PublishGate07 {
    match gate {
        PublishGate07::Publish if !b.may_publish(ticket_epoch) => PublishGate07::KeepOld(Reject::GenMismatch),
        other => other,
    }
}

// ---------------------------------------------------------------------------
// R24: one frozen world (from S6::freeze_scene) feeding settle, publish and the exit

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Wf07 {
    Known(SceneStamps07),
    Unknown,
    NoCommit(Reject),
}

/// The world frozen ONCE per command buffer, before settle / rebuild / pair choice.
/// Only `world_freeze` creates it, so settle and the exit cannot use a different world.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct WorldFreeze07 {
    state: Wf07,
}

/// Takes `S6::freeze_scene(current, confirmed, trackers)` verbatim. Err (lost stamp,
/// below the revoke floor, mixed) -> NoCommit; Ok(None) (untracked, table-less) ->
/// Unknown (A); Ok(Some) is re-checked here, so a mixed world is NoCommit either way.
pub fn world_freeze<E>(r: Result<Option<SceneStamps07>, E>) -> WorldFreeze07 {
    let state = match r {
        Err(_) => Wf07::NoCommit(Reject::SceneStale),
        Ok(None) => Wf07::Unknown,
        Ok(Some(c)) => match scene_decision(&c) {
            Decision07::NoCommit(why) => Wf07::NoCommit(why),
            _ => Wf07::Known(c),
        },
    };
    WorldFreeze07 { state }
}

impl WorldFreeze07 {
    /// None = NoCommit (no world may be passed on).
    pub fn world(&self) -> Option<World07> {
        match self.state {
            Wf07::Known(c) => Some(World07::Known(c)),
            Wf07::Unknown => Some(World07::Unknown),
            Wf07::NoCommit(_) => None,
        }
    }
    pub fn stamps(&self) -> Option<SceneStamps07> {
        match self.state {
            Wf07::Known(c) => Some(c),
            _ => None,
        }
    }
    pub fn no_commit(&self) -> Option<Reject> {
        match self.state {
            Wf07::NoCommit(r) => Some(r),
            _ => None,
        }
    }
    pub fn committable(&self) -> bool {
        !matches!(self.state, Wf07::NoCommit(_))
    }
}

/// What settle knows about a finished candidate, recorded on the CPU.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PublishIn07 {
    /// Stamps captured when the rebuild started (M2 `p.built_for`).
    pub built_for: Option<SceneStamps07>,
    pub ticket_epoch: u32,
    /// S6 `tracker.current(plan.ticket())` under the Slot lock.
    pub ticket_current: bool,
    /// Recipe withdrawn (WITHDRAWN bit or `tracker.withdrawn()`).
    pub withdrawn: bool,
}

#[must_use = "only Publish may activate; Drop aborts the candidate; NoCommit also blocks the frame"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Publish07 {
    Publish,
    /// S6 abort the candidate; keep the old pair and its in-flight pages.
    Drop(Reject),
    /// No publish and this frame is not committed (drain and hand back only).
    NoCommit(Reject),
}

impl Publish07 {
    /// For M2 `p.gate` / `Rebuild07::Returned`.
    pub fn as_gate(&self) -> PublishGate07 {
        match *self {
            Publish07::Publish => PublishGate07::Publish,
            Publish07::Drop(r) => PublishGate07::KeepOld(r),
            Publish07::NoCommit(r) => PublishGate07::NoCommit(r),
        }
    }
}

/// Every branch that forbids publishing, first hit wins: frozen world NoCommit; world
/// Unknown (never the candidate's own stamps as `now`); recipe withdrawn; ticket no
/// longer current; no recorded built_for; built_for mixed or not the frozen world;
/// the build revoked / superseded in flight (Backoff07). Then Publish.
pub fn publish_frozen(wf: &WorldFreeze07, b: &Backoff07, p: &PublishIn07) -> Publish07 {
    let c = match wf.state {
        Wf07::NoCommit(r) => return Publish07::NoCommit(r),
        Wf07::Unknown => return Publish07::Drop(Reject::BindingUnchecked),
        Wf07::Known(c) => c,
    };
    if p.withdrawn {
        return Publish07::Drop(Reject::BindingUnchecked);
    }
    if !p.ticket_current {
        return Publish07::Drop(Reject::GenMismatch);
    }
    let built = match p.built_for {
        Some(b) => b,
        None => return Publish07::Drop(Reject::BindingUnchecked),
    };
    match publish_backoff(b, p.ticket_epoch, publish_world(World07::Known(c), &built, &c)) {
        PublishGate07::Publish => Publish07::Publish,
        PublishGate07::KeepOld(r) => Publish07::Drop(r),
        PublishGate07::NoCommit(r) => Publish07::NoCommit(r),
    }
}

/// FrameInput07 without the world: the world comes only from WorldFreeze07.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FrameFacts07 {
    pub drawable: bool,
    pub pair: Option<SceneStamps07>,
    pub rebuild: Rebuild07,
    pub revoked: bool,
    pub encoded: bool,
    pub table_live: bool,
    pub table_current: bool,
    pub dir_ok: bool,
}

impl FrameFacts07 {
    fn with(&self, world: World07) -> FrameInput07 {
        FrameInput07 {
            drawable: self.drawable,
            world,
            pair: self.pair,
            rebuild: self.rebuild,
            revoked: self.revoked,
            encoded: self.encoded,
            table_live: self.table_live,
            table_current: self.table_current,
            dir_ok: self.dir_ok,
        }
    }
}

#[must_use = "act on outcome; request a ticket only when request_rebuild"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Exit07 {
    pub outcome: Outcome07,
    /// Ask S6 for a new ticket now (then canon + prebuild_canon, on_rebuild_started).
    pub request_rebuild: bool,
}

/// The single exit M2 calls once per direction per command buffer (no pair: a
/// Slot-wide Backoff07). Mixed world first (also before no drawable), then exactly
/// `frame_outcome`: no capability, no table and unknown world -> Original (A).
/// The backoff ticks here exactly once per call, including NoCommit / Abandon frames.
/// No ticket is requested for a NoCommit or Unknown world, without RT / ABI, while
/// waiting, or with a rebuild in flight.
pub fn frame_exit(
    wf: &WorldFreeze07,
    f: &FrameFacts07,
    x: &Extra07,
    b: &mut Backoff07,
    wants_rebuild: bool,
    consult: impl FnOnce(WorldOk07) -> Decision07,
) -> Exit07 {
    b.tick();
    let outcome = match wf.state {
        Wf07::NoCommit(r) => Outcome07::NoCommit(r),
        Wf07::Known(c) => frame_outcome(&f.with(World07::Known(c)), x, consult),
        Wf07::Unknown => frame_outcome(&f.with(World07::Unknown), x, consult),
    };
    let request_rebuild =
        wants_rebuild && matches!(wf.state, Wf07::Known(_)) && x.caps.rt && x.caps.abi && b.may_request();
    Exit07 { outcome, request_rebuild }
}

// ---------------------------------------------------------------------------
// R25: thin adapter over S6::freeze_host (Result<World07, Error>); one token for
// init / publish / exit / backoff. No stamp is built or copied here.

/// `S6::freeze_host(stamp, confirmed, trackers)` verbatim. Priority is S6's own
/// (InvalidInput, per-tracker source mismatch, missing stamp while tracked / floored,
/// below the floor, mixed): every Err is whole-frame NoCommit. Ok(Unknown) is A only.
/// Ok(Known) passes through; the scene_decision re-check is the same rule as S6's last
/// step (frame_scene), so it cannot reorder anything and is unreachable for S6 output.
pub fn world_host<E>(r: Result<World07, E>) -> WorldFreeze07 {
    let state = match r {
        Err(_) => Wf07::NoCommit(Reject::SceneStale),
        Ok(World07::Unknown) => Wf07::Unknown,
        Ok(World07::Known(c)) => match scene_decision(&c) {
            Decision07::NoCommit(why) => Wf07::NoCommit(why),
            _ => Wf07::Known(c),
        },
    };
    WorldFreeze07 { state }
}

impl WorldFreeze07 {
    /// Initial build / settle-time activation. NoCommit world: not activated, frame not
    /// committed. Otherwise exactly `init_world` (Unknown -> DropOriginal).
    pub fn init(&self, pair: &SceneStamps07) -> InitWorld07 {
        match self.state {
            Wf07::NoCommit(r) => InitWorld07::NoCommit(r),
            Wf07::Known(c) => init_world(World07::Known(c), pair),
            Wf07::Unknown => init_world(World07::Unknown, pair),
        }
    }
    /// = `publish_frozen`.
    pub fn publish(&self, b: &Backoff07, p: &PublishIn07) -> Publish07 {
        publish_frozen(self, b, p)
    }
    /// = `frame_exit`.
    pub fn exit(
        &self,
        f: &FrameFacts07,
        x: &Extra07,
        b: &mut Backoff07,
        wants_rebuild: bool,
        consult: impl FnOnce(WorldOk07) -> Decision07,
    ) -> Exit07 {
        frame_exit(self, f, x, b, wants_rebuild, consult)
    }
    /// No pair at all (M2 `s.pairs.is_empty()`): mixed first, then no drawable, then A.
    pub fn no_table(&self, drawable: bool) -> Outcome07 {
        match self.state {
            Wf07::NoCommit(r) => Outcome07::NoCommit(r),
            _ if !drawable => Outcome07::Abandon,
            _ => Outcome07::Original(Why07::NoTable),
        }
    }
    /// resume / deferred restart / first build of a direction: only a Known world,
    /// RT and ABI present, the backoff over and nothing in flight.
    pub fn may_rebuild(&self, b: &Backoff07, caps: Caps07) -> bool {
        matches!(self.state, Wf07::Known(_)) && caps.rt && caps.abi && b.may_request()
    }
}

impl Backoff07 {
    /// M2 `cancel` / an accepted `invalidate_before` (no ticket epoch at hand): every
    /// ticket up to the last started one is dead, the in-flight build is abandoned.
    pub fn on_revoke_all(&mut self) {
        let floor = self.last_started.saturating_add(1);
        self.on_revoke_accepted(floor);
    }
}

// ---------------------------------------------------------------------------
// R26: one credential per frame; backoff output and refusal boundary; J03 batch

/// The frozen world plus the frame serial. begin makes ONE per command buffer (after
/// M2 `s.serial += 1`); settle, restart, resume and the exit of that lock section all
/// take it. resume / poll do not advance frames: they re-freeze with the current serial.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FrameCred07 {
    wf: WorldFreeze07,
    serial: u64,
}

pub fn frame_cred(wf: WorldFreeze07, serial: u64) -> FrameCred07 {
    FrameCred07 { wf, serial }
}

impl FrameCred07 {
    pub fn world(&self) -> &WorldFreeze07 {
        &self.wf
    }
    pub fn serial(&self) -> u64 {
        self.serial
    }
}

/// Why a rebuild request is refused outright (not merely deferred).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Refuse07 {
    NoCommit(Reject),
    Unknown,
    NoRt,
    NoAbi,
}

/// The per-frame backoff output. Only Request may call start_rebuild.
#[must_use = "only Request may start a rebuild"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BackoffOut07 {
    Request,
    /// Frames still to wait.
    Wait(u32),
    /// Epoch of the build still in flight.
    InFlight(u32),
    Refuse(Refuse07),
    /// Nothing to rebuild.
    Idle,
}

impl Backoff07 {
    /// Ticks at most once per frame credential (a repeated call with the same serial
    /// does not count a frame), then the refusal boundary, first hit wins: world
    /// NoCommit; Unknown; no RT; no ABI; not wanted; in flight; waiting; Request.
    pub fn step(&mut self, c: &FrameCred07, caps: Caps07, wants: bool) -> BackoffOut07 {
        if c.serial > self.last_frame {
            self.last_frame = c.serial;
            self.tick();
        }
        match c.wf.state {
            Wf07::NoCommit(r) => return BackoffOut07::Refuse(Refuse07::NoCommit(r)),
            Wf07::Unknown => return BackoffOut07::Refuse(Refuse07::Unknown),
            Wf07::Known(w) => self.see_world(w),
        }
        // R28: exhausted / withdrawn directions never request (A), whatever M2 passes.
        let wants = wants && !self.exhausted && !self.withdrawn;
        if !caps.rt {
            return BackoffOut07::Refuse(Refuse07::NoRt);
        }
        if !caps.abi {
            return BackoffOut07::Refuse(Refuse07::NoAbi);
        }
        if !wants {
            return BackoffOut07::Idle;
        }
        if let Some(e) = self.inflight {
            return BackoffOut07::InFlight(e);
        }
        if self.wait > 0 {
            return BackoffOut07::Wait(self.wait);
        }
        BackoffOut07::Request
    }
}

/// `frame_outcome` under the frame credential plus one `step` (no double tick).
pub fn frame_exit_cred(
    c: &FrameCred07,
    f: &FrameFacts07,
    x: &Extra07,
    b: &mut Backoff07,
    wants: bool,
    consult: impl FnOnce(WorldOk07) -> Decision07,
) -> (Outcome07, BackoffOut07) {
    let out = b.step(c, x.caps, wants);
    let outcome = match c.wf.state {
        Wf07::NoCommit(r) => Outcome07::NoCommit(r),
        Wf07::Known(w) => frame_outcome(&f.with(World07::Known(w)), x, consult),
        Wf07::Unknown => frame_outcome(&f.with(World07::Unknown), x, consult),
    };
    (outcome, out)
}

/// J03: both directions of one recovery batch rebuild for the SAME world, admitted
/// under ONE frame credential. Not Clone: a batch never outlives its lock section
/// (serial check), and C02 never holds the point stream (S6 with_as_points lends it).
#[derive(Debug, PartialEq, Eq)]
pub struct Batch07 {
    world: SceneStamps07,
    serial: u64,
    epochs: [Option<u32>; 2],
}

/// Known world only; Unknown / NoCommit open no batch.
pub fn batch_open(c: &FrameCred07) -> Option<Batch07> {
    c.wf.stamps().map(|w| Batch07 { world: w, serial: c.serial, epochs: [None, None] })
}

impl Batch07 {
    /// dir 0 = Day, 1 = Dusk. Refused: another frame, another world, the direction
    /// already in this batch, the backoff not stepped this frame, or a ticket the
    /// backoff rejects (0, below its floor, not newer, waiting, in flight).
    pub fn admit(&mut self, dir: usize, c: &FrameCred07, b: &mut Backoff07, ticket_epoch: u32) -> bool {
        if dir > 1 || c.serial != self.serial || c.wf.stamps() != Some(self.world) {
            return false;
        }
        if self.epochs[dir].is_some() || b.last_frame != c.serial {
            return false;
        }
        if !b.on_rebuild_started(ticket_epoch) {
            return false;
        }
        self.epochs[dir] = Some(ticket_epoch);
        true
    }
    /// The one `built_for` of every direction in this batch.
    pub fn built_for(&self) -> SceneStamps07 {
        self.world
    }
    pub fn admitted(&self, dir: usize) -> Option<u32> {
        if dir > 1 {
            return None;
        }
        self.epochs[dir]
    }
}

// ---------------------------------------------------------------------------
// R27: explicit budget three states; per-direction recovery intent; library period

/// Why an explicitly given budget is unusable.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BudgetBad07 {
    Empty,
    NotDigits,
    Zero,
    Overflow,
    Duplicate,
    Conflict,
}

/// N07-R26-03 / N07-R16-04: never fold a bad explicit value into "unset".
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BudgetArg07 {
    /// Never specified: unlimited (the only path without a limit).
    Unset,
    /// Bytes (from 1..=u32::MAX MiB).
    Valid(u64),
    /// Explicit but unusable: no admission, A before any Solar allocation.
    Invalid(BudgetBad07),
}

/// One raw MiB value: ASCII decimal digits only (no sign, no space, no unit),
/// 1..=u32::MAX. Leading zeros are accepted ("064" = 64).
pub fn parse_budget_mib(raw: &str) -> BudgetArg07 {
    if raw.is_empty() {
        return BudgetArg07::Invalid(BudgetBad07::Empty);
    }
    let mut v: u64 = 0;
    for b in raw.bytes() {
        if !b.is_ascii_digit() {
            return BudgetArg07::Invalid(BudgetBad07::NotDigits);
        }
        v = match v.checked_mul(10).and_then(|x| x.checked_add(u64::from(b - b'0'))) {
            Some(x) if x <= u64::from(u32::MAX) => x,
            _ => return BudgetArg07::Invalid(BudgetBad07::Overflow),
        };
    }
    if v == 0 {
        return BudgetArg07::Invalid(BudgetBad07::Zero);
    }
    BudgetArg07::Valid(v << 20)
}

/// Every raw command-line value (both `--x=v` and `--x v` handed over as the raw `v`,
/// a flag with no value as "") and the environment value. More than one command-line
/// value: Duplicate. Command line and environment both valid but different: Conflict.
/// Any invalid present value wins over a valid one.
pub fn budget_arg(cli: &[&str], env: Option<&str>) -> BudgetArg07 {
    if cli.len() > 1 {
        return BudgetArg07::Invalid(BudgetBad07::Duplicate);
    }
    let c = cli.first().map(|r| parse_budget_mib(r));
    let e = env.map(parse_budget_mib);
    match (c, e) {
        (None, None) => BudgetArg07::Unset,
        (Some(x), None) | (None, Some(x)) => x,
        (Some(BudgetArg07::Invalid(b)), _) | (_, Some(BudgetArg07::Invalid(b))) => BudgetArg07::Invalid(b),
        (Some(x), Some(y)) if x == y => x,
        _ => BudgetArg07::Invalid(BudgetBad07::Conflict),
    }
}

impl BudgetArg07 {
    /// `Caps07.budget`: Unset -> true; Valid -> P2's checked grant; Invalid -> false.
    pub fn admits(&self, granted: bool) -> bool {
        match self {
            BudgetArg07::Unset => true,
            BudgetArg07::Valid(_) => granted,
            BudgetArg07::Invalid(_) => false,
        }
    }
    /// Invalid -> Some(Budget): the candidate stays off and the reason is logged.
    pub fn why(&self) -> Option<Why07> {
        match self {
            BudgetArg07::Invalid(_) => Some(Why07::Budget),
            _ => None,
        }
    }
}

impl Backoff07 {
    /// resume: record this direction's recovery intent (idempotent). Kept through the
    /// wait, consumed by `on_rebuild_started`, re-armed by a failed rebuild, cleared
    /// by a cancel (`on_revoke_accepted` / `on_revoke_all`).
    pub fn want(&mut self) {
        // R28: ignored while exhausted (same world, bounded retries spent) or withdrawn.
        if !self.exhausted && !self.withdrawn {
            self.intent = true;
        }
    }
    pub fn wants(&self) -> bool {
        self.intent
    }
    /// `step` with the stored intent: consumed once per frame credential.
    pub fn step_intent(&mut self, c: &FrameCred07, caps: Caps07) -> BackoffOut07 {
        let w = self.intent;
        self.step(c, caps, w)
    }
}

/// J07-R26-02 (parallel trial, default off): a period-specialised library.
pub const LIB_PERIOD_BOTH: u32 = 0;
pub const LIB_PERIOD_DAY: u32 = 1;
pub const LIB_PERIOD_DUSK: u32 = 2;

/// Some(true) = the library may consult its table for this uniform; Some(false) = the
/// opposite period: unresolved (0) -> the same library's original query; None = bad
/// value. The period is the uniform's sun.w bit test (> 0.5 = Day), the same selector
/// C02 uses for the blocks field, never the library name or sun.y.
pub fn lib_period_ok(lib_period: u32, sun: UniformSun) -> Option<bool> {
    let day = sun.bits()[3] > 0x3f00_0000;
    match lib_period {
        LIB_PERIOD_BOTH => Some(true),
        LIB_PERIOD_DAY => Some(day),
        LIB_PERIOD_DUSK => Some(!day),
        _ => None,
    }
}

// ---------------------------------------------------------------------------
// R28: failure classes with bounded retry; permanent withdrawal; two-direction fault
// merge before any ticket; host-aware budget admission

/// Why a started rebuild did not publish (N07-R27-01).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Fail07 {
    /// World moved, Busy, ticket superseded: retry after the wait, at most RETRY_LIMIT
    /// consecutive failures in the same world.
    Retry,
    /// Receipt / limit refused under the same configuration (e.g. a day rebuild without
    /// its frozen charge, a dusk build without its ticket limit): never retried as is.
    Refused,
    /// A real fault of this ticket (bits for FaultSet07): never retried as is.
    Fault(u32),
}

/// Consecutive failed rebuilds of one direction in one world before it stops (A).
pub const RETRY_LIMIT: u32 = 3;

impl Backoff07 {
    fn see_world(&mut self, w: SceneStamps07) {
        if self.world != Some(w) {
            if self.world.is_some() {
                // a different Known world is a natural rebuild boundary
                self.fails = 0;
                self.exhausted = false;
            }
            self.world = Some(w);
        }
    }
    /// Ignored unless `ticket_epoch` is the build in flight (late / superseded tasks
    /// can never re-arm anything). Always backs off further.
    pub fn on_rebuild_failed(&mut self, ticket_epoch: u32, why: Fail07) {
        if self.inflight != Some(ticket_epoch) {
            return;
        }
        self.inflight = None;
        self.streak = self.streak.saturating_add(1);
        self.wait = backoff_frames(self.streak);
        self.fails = self.fails.saturating_add(1);
        let retry = matches!(why, Fail07::Retry) && self.fails < RETRY_LIMIT && !self.withdrawn;
        if retry {
            self.intent = true;
        } else {
            self.intent = false;
            self.exhausted = true;
        }
    }
    pub fn exhausted(&self) -> bool {
        self.exhausted
    }
    /// Permanent for this Backoff (pair lifetime): no intent, no request, the build in
    /// flight can never publish. A failure callback cannot undo it.
    pub fn withdraw(&mut self) {
        self.withdrawn = true;
        self.intent = false;
        self.inflight = None;
    }
    pub fn withdrawn(&self) -> bool {
        self.withdrawn
    }
    /// J07-R27-02: withdraw this direction only if its attempt uses a merged fault bit.
    pub fn apply_mask(&mut self, attempt_bits: u32, mask: u32) -> bool {
        if attempt_bits & mask != 0 {
            self.withdraw();
            true
        } else {
            false
        }
    }
}

/// Both directions' verified fault bits of one lock section, merged BEFORE any
/// apply_mask / step / admit / publish of that frame (no same-frame resurrection).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct FaultSet07 {
    bits: u32,
}

impl FaultSet07 {
    pub fn new() -> FaultSet07 {
        FaultSet07 { bits: 0 }
    }
    /// Only bits already verified against the ticket that produced them (S6 take_fault).
    pub fn add(&mut self, bits: u32) {
        self.bits |= bits;
    }
    pub fn mask(&self) -> u32 {
        self.bits
    }
    pub fn is_empty(&self) -> bool {
        self.bits == 0
    }
}

/// The host the 07 candidate runs on.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Host07 {
    Desktop,
    /// iOS (iPhone Duo): no command line, environment usually absent; an unset budget
    /// must not mean unlimited.
    Ios,
}

impl BudgetArg07 {
    /// `admits` with the host rule: on iOS only an explicit valid budget admits.
    pub fn admits_on(&self, host: Host07, granted: bool) -> bool {
        match (host, self) {
            (Host07::Ios, BudgetArg07::Unset) => false,
            _ => self.admits(granted),
        }
    }
}

// ---------------------------------------------------------------------------
// R29: hard retry cap on every issue path; one fault merge per frame with a
// pre-encode recheck; staggered two-direction rebuilds (default off)

impl Backoff07 {
    /// Record the frozen world without ticking (resume / begin before any issue): a
    /// different Known world clears exhaustion. Unknown / NoCommit change nothing.
    pub fn observe(&mut self, wf: &WorldFreeze07) {
        if let Wf07::Known(w) = wf.state {
            self.see_world(w);
        }
    }
}

impl WorldFreeze07 {
    /// `observe` + `may_rebuild` in one call, for resume / restart_deferred.
    pub fn rebuild_gate(&self, b: &mut Backoff07, caps: Caps07) -> bool {
        b.observe(self);
        self.may_rebuild(b, caps)
    }
}

/// The one issue gate: this direction's intent, the frame's world, capabilities and
/// the backoff (`step_intent` == Request), plus the point stream / production scratch
/// already reserved by M2/S6. False -> no ticket, A.
pub fn issue_gate(c: &FrameCred07, b: &mut Backoff07, caps: Caps07, stream_reserved: bool) -> bool {
    matches!(b.step_intent(c, caps), BackoffOut07::Request) && stream_reserved
}

/// One fault merge per frame credential (N07-R28-03). Generic failures (no verified
/// bits) never enter: they only fail their own ticket (`on_rebuild_failed`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FaultFrame07 {
    serial: u64,
    bits: u32,
    unattributed: bool,
    sealed: bool,
}

impl FaultFrame07 {
    pub fn open(c: &FrameCred07) -> FaultFrame07 {
        FaultFrame07 { serial: c.serial, bits: 0, unattributed: false, sealed: false }
    }
    /// A real lost bit already verified by S6 against the ticket that produced it.
    pub fn add(&mut self, bits: u32) -> bool {
        if self.sealed {
            return false;
        }
        self.bits |= bits;
        true
    }
    /// A real fault whose owner cannot be proven: this whole frame goes to A.
    pub fn add_unattributed(&mut self) -> bool {
        if self.sealed {
            return false;
        }
        self.unattributed = true;
        true
    }
    /// Once per frame; later faults wait for the next frame.
    pub fn seal(&mut self) -> u32 {
        self.sealed = true;
        self.bits
    }
    /// Only after `seal`, only under the same frame credential: withdraw this direction
    /// if its attempt uses a merged bit.
    pub fn apply(&self, c: &FrameCred07, attempt_bits: u32, b: &mut Backoff07) -> bool {
        self.sealed && c.serial == self.serial && b.apply_mask(attempt_bits, self.bits)
    }
    /// An unattributed fault this frame: no table anywhere (A); NoCommit / Abandon kept.
    pub fn gate(&self, o: Outcome07) -> Outcome07 {
        match o {
            Outcome07::Table if self.unattributed => Outcome07::Original(Why07::NoTable),
            other => other,
        }
    }
}

/// Before the FIRST encode, re-read the cross-Slot withdrawal mask: not yet encoded
/// and hit -> A for the whole frame; already encoded -> unchanged (one ticket per frame,
/// never per pass; same rule as `on_revoke`).
pub fn pre_encode(o: Outcome07, attempt_bits: u32, global_mask: u32, encoded: bool) -> Outcome07 {
    match o {
        Outcome07::Table if !encoded && attempt_bits & global_mask != 0 => Outcome07::Original(Why07::NoTable),
        other => other,
    }
}

/// J07-R28-02 (parallel trial, default off): with a budget, at most one direction
/// rebuilds at a time. Another in flight -> None; both want -> the one not served
/// last (yield at most once); one wants -> that one. 0 = Day, 1 = Dusk.
pub fn stagger_pick(wants: [bool; 2], inflight: [bool; 2], last: Option<usize>) -> Option<usize> {
    if inflight[0] || inflight[1] {
        return None;
    }
    match (wants[0], wants[1]) {
        (true, true) => Some(match last {
            Some(0) => 1,
            _ => 0,
        }),
        (true, false) => Some(0),
        (false, true) => Some(1),
        (false, false) => None,
    }
}

// ---------------------------------------------------------------------------
// R30: receipt intake bound to the original ticket; intake and pre-encode share one
// frame credential; the single budget parser; memory warning

/// What M2 fills from P2 BuildCharge (with its original-ticket fields) or from S6's
/// strict stage-charge check. Never read back from the GPU.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Receipt07 {
    /// Original ticket key.
    pub snapshot: u32,
    pub epoch: u32,
    /// Direction the receipt was charged for.
    pub day: bool,
    /// S6 strict gate: every limit armed, this ticket, this pool, this recipe.
    pub complete: bool,
    /// S6 strict gate: every measured peak within this ticket's item (unmeasured = no).
    pub within: bool,
}

#[must_use = "only Accept may lead to publish_frozen"]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Intake07 {
    Accept,
    Refuse(Fail07),
}

/// C02 intake, under the same frame credential as the fault merge and pre-encode.
/// Order: world not Known -> Retry (no publish this frame); not this direction's ticket
/// in flight (late / old / zero) -> Retry (cleared only); built for another world ->
/// Retry; wrong direction -> Refused; incomplete or over an item -> Refused; Accept.
pub fn intake(c: &FrameCred07, b: &Backoff07, day: bool, r: &Receipt07) -> Intake07 {
    let w = match c.wf.state {
        Wf07::Known(w) => w,
        _ => return Intake07::Refuse(Fail07::Retry),
    };
    if r.epoch == 0 || b.inflight != Some(r.epoch) {
        return Intake07::Refuse(Fail07::Retry);
    }
    if r.snapshot != w.publisher {
        return Intake07::Refuse(Fail07::Retry);
    }
    if r.day != day {
        return Intake07::Refuse(Fail07::Refused);
    }
    if !r.complete || !r.within {
        return Intake07::Refuse(Fail07::Refused);
    }
    Intake07::Accept
}

impl FaultFrame07 {
    /// Pre-encode recheck bound to the SAME frame credential as the intake: already
    /// encoded -> unchanged; otherwise a Table frame becomes A when the credential is
    /// not this frame's, the merge is not sealed, an unattributed fault was seen, or
    /// the attempt uses a bit of (this frame's merge | the cross-Slot mask).
    pub fn pre_encode(&self, c: &FrameCred07, o: Outcome07, attempt_bits: u32, global_mask: u32, encoded: bool) -> Outcome07 {
        if encoded {
            return o;
        }
        match o {
            Outcome07::Table
                if !self.sealed
                    || c.serial != self.serial
                    || self.unattributed
                    || attempt_bits & (self.bits | global_mask) != 0 =>
            {
                Outcome07::Original(Why07::NoTable)
            }
            other => other,
        }
    }
}

/// The one budget flag (N07-R29-05: one parser for both hosts).
pub const BUDGET_FLAG: &str = "--solar07-budget-mib";

/// Every `--solar07-budget-mib=v` and `--solar07-budget-mib v` in `args`, plus the
/// environment value, through `budget_arg`. A valueless flag or a next token starting
/// with "--" is Invalid(Empty); duplicates, '+', non-decimal, zero, > u32 MiB and a
/// numeric command-line / environment conflict are Invalid; leading zeros are fine.
pub fn budget_from_args(args: &[String], env: Option<&str>) -> BudgetArg07 {
    let mut vals: Vec<&str> = Vec::new();
    let mut i = 0;
    while i < args.len() {
        let a = args[i].as_str();
        if a == BUDGET_FLAG {
            match args.get(i + 1) {
                Some(v) if !v.starts_with("--") => {
                    vals.push(v.as_str());
                    i += 2;
                    continue;
                }
                _ => return BudgetArg07::Invalid(BudgetBad07::Empty),
            }
        }
        if let Some(v) = a.strip_prefix(BUDGET_FLAG).and_then(|r| r.strip_prefix('=')) {
            vals.push(v);
        }
        i += 1;
    }
    budget_arg(&vals, env)
}

impl Backoff07 {
    /// iOS memory warning (host -> M2 Slot::cancel -> here): every ticket dead, no
    /// rebuild in this world (A until another Known world).
    pub fn on_memory_warning(&mut self) {
        self.on_revoke_all();
        self.exhausted = true;
    }
}

#[cfg(test)]
mod tests {
    // Written for the next compile round; NOT executed in R5-R16.
    use super::*;

    // Test-only stand-ins for the host's TimeOfDay::{Day,Dusk}.sun() (period.rs DAY_SUN /
    // LOW_SUN normalised by hand, |s|^2 - 1 within 4e-6). Production code never embeds them.
    const DAY: [f32; 3] = [0.52874, 0.77213, 0.35249];
    const DUSK: [f32; 3] = [-0.41345, 0.14561, -0.89881];

    fn dirs() -> BlocksDirs {
        BlocksDirs { day: DAY.map(f32::to_bits), dusk: DUSK.map(f32::to_bits) }
    }
    fn base<'a>(sun: [f32; 3], w: f32, period: u32, d: &'a BlocksDirs) -> Preflight<'a> {
        Preflight { sun, sun_w: w, period, stable_frames: 3, view: None, blocks: Some(d) }
    }

    #[test]
    fn presets_admit() {
        let d = dirs();
        let a = preflight(&base(DAY, 1.0, 0, &d)).unwrap();
        assert!(a.day && !a.low_sun && a.key_sun == DAY.map(f32::to_bits));
        let b = preflight(&base(DUSK, 0.24, 1, &d)).unwrap();
        assert!(!b.day && b.low_sun);
        // R7: a missing blocks record is never assumed same-generation
        assert_eq!(preflight(&Preflight { blocks: None, ..base(DUSK, 0.24, 1, &d) }), Err(Reject::BlocksUnknown));
        assert_eq!(issue(&Preflight { blocks: None, ..base(DAY, 1.0, 0, &d) }), Err(Reject::BlocksUnknown));
    }

    #[test]
    fn rejections_in_order() {
        let d = dirs();
        assert_eq!(preflight(&base([f32::NAN, 0.7, 0.7], 1.0, 0, &d)), Err(Reject::SunNonFinite));
        assert_eq!(preflight(&base(DAY, 0.0, 0, &d)), Err(Reject::NoDirectSun)); // twilight / night
        assert_eq!(preflight(&base(DAY, f32::from_bits(1), 0, &d)), Err(Reject::NoDirectSun));
        assert_eq!(preflight(&base(DAY, 1.0, 1, &d)), Err(Reject::PeriodMismatch));
        assert_eq!(preflight(&base(DAY, 0.24, 0, &d)), Err(Reject::PeriodMismatch)); // field disagrees
        assert_eq!(preflight(&base(DAY, 1.0, 3, &d)), Err(Reject::PeriodMismatch));
        assert_eq!(preflight(&base(DAY, 1.0, 9, &d)), Err(Reject::PeriodMismatch));
        // 2 deg sun: y = 0.0349, x = 0.99939
        assert_eq!(preflight(&base([0.99939, 0.0349, 0.0], 0.24, 1, &d)), Err(Reject::LowSun));
        assert_eq!(
            preflight(&Preflight { stable_frames: 1, ..base(DAY, 1.0, 0, &d) }),
            Err(Reject::SunChanging)
        );
        let bad_view = ([0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]);
        assert_eq!(
            preflight(&Preflight { view: Some(bad_view), ..base(DAY, 1.0, 0, &d) }),
            Err(Reject::KeyMismatch)
        );
        // continuous relight to a non-preset direction: blocks would leak first
        let moved = [0.6, 0.8, 0.0];
        assert_eq!(preflight(&base(moved, 1.0, 0, &d)), Err(Reject::BlocksStale));
        assert_eq!(preflight(&Preflight { blocks: None, ..base(moved, 1.0, 0, &d) }), Err(Reject::BlocksUnknown));
    }

    #[test]
    fn m2_contract_constants() {
        let c = m2_contract();
        assert_eq!(c.lit_d, light07::LIMIT);
        assert_eq!(c.dark_d, light07::DARK_D);
        assert_eq!(c.blocks_component, shadow07::BLOCK_DIR_COMPONENT);
        assert!(c.gate.starts_with("l07_site_open(o07,") && c.fast_ret_line.contains("l07_direct_fast("));
        assert!(!c.fast_ret_default && c.lights_must_equal_publisher && c.main_pass_required);
    }

    fn gen(sun: [f32; 3], w: f32) -> light07::FrameGen {
        light07::FrameGen {
            sun,
            sun_w: w,
            optics_x: 1.0,
            publisher: 5,
            accel: 5,
            blocks: 5,
            dir_snapshot: 5,
            dir_epoch: 9,
            ticket_snapshot: 5,
            ticket_epoch: 9,
            binding_ok: true,
        }
    }

    #[test]
    fn bind_checkpoint() {
        let d = dirs();
        assert_eq!(blocks_dirs(DAY, DUSK), Some(d));
        assert_eq!(blocks_dirs(DAY, [0.0, -1.0, 0.0]), None);
        let t = issue(&base(DUSK, 0.24, 1, &d)).unwrap();
        assert_eq!(t.period, 1);
        let pb = PassBind { snapshot: 5, epoch: 9 };
        let mm = [(PassKind::Main, pb), (PassKind::Mirror, pb), (PassKind::Probe, pb)];
        let ok = BindFacts { frame: gen(DUSK, 0.24), period: 1, lights: 5, blocks: Some(&d), passes: &mm };
        assert_eq!(bind(&t, &ok), Route::Table);
        // scene first: stale blocks generation or lights beat everything else
        assert_eq!(bind(&t, &BindFacts { frame: light07::FrameGen { blocks: 4, ..gen(DUSK, 0.24) }, ..ok }), Route::HoldPrevious);
        assert_eq!(bind(&t, &BindFacts { lights: 4, ..ok }), Route::HoldPrevious);
        // blocks projected for another direction: R10 -> A (218 renders A with these blocks)
        let other = BlocksDirs { day: d.day, dusk: DAY.map(f32::to_bits) };
        assert_eq!(
            bind_why(&t, &BindFacts { blocks: Some(&other), ..ok }),
            Err((Route::Original, Reject::BlocksStale))
        );
        // continuous direction change since the ticket
        let turn = [DUSK[0], f32::from_bits(DUSK[1].to_bits() + 1), DUSK[2]];
        // a 1-ulp move off the preset must never freeze the display: original query
        assert_eq!(bind(&t, &BindFacts { frame: gen(turn, 0.24), ..ok }), Route::Original);
        // R7: without a blocks record nothing is assumed: original query
        assert_eq!(
            bind_why(&t, &BindFacts { frame: gen(turn, 0.24), blocks: None, ..ok }),
            Err((Route::Original, Reject::BlocksUnknown))
        );
        assert_eq!(bind_why(&t, &BindFacts { blocks: None, ..ok }), Err((Route::Original, Reject::BlocksUnknown)));
        // scene incoherence still wins over a missing record
        assert_eq!(bind(&t, &BindFacts { lights: 4, blocks: None, ..ok }), Route::HoldPrevious);
        // intensity: night, subnormal, or a field flip
        assert_eq!(bind(&t, &BindFacts { frame: gen(DUSK, 0.0), ..ok }), Route::Original);
        assert_eq!(bind(&t, &BindFacts { frame: gen(DUSK, f32::from_bits(1)), ..ok }), Route::Original);
        // w = 0.6 reads the day field: the DAY projection does not match DUSK -> A (R10)
        assert_eq!(bind(&t, &BindFacts { frame: gen(DUSK, 0.6), ..ok }), Route::Original);
        // period changed
        assert_eq!(bind(&t, &BindFacts { period: 0, ..ok }), Route::Original);
        // main missing, mirror on another binding, or a zero binding
        let no_main = [(PassKind::Mirror, pb)];
        assert_eq!(bind(&t, &BindFacts { passes: &no_main, ..ok }), Route::Original);
        let split = [(PassKind::Main, pb), (PassKind::Mirror, PassBind { snapshot: 5, epoch: 8 })];
        assert_eq!(bind(&t, &BindFacts { passes: &split, ..ok }), Route::Original);
        // table / ticket layer
        assert_eq!(bind(&t, &BindFacts { frame: light07::FrameGen { binding_ok: false, ..gen(DUSK, 0.24) }, ..ok }), Route::Original);
        assert_eq!(bind(&t, &BindFacts { frame: light07::FrameGen { optics_x: 0.5, ..gen(DUSK, 0.24) }, ..ok }), Route::Original);
    }

    #[test]
    fn r8_type_gates_freeze_frame_check() {
        // zenith sun: exact orthonormal view, so the precision gate can be satisfied by hand
        let up = [0.0f32, 1.0, 0.0];
        let day = BlocksDayDir::from_sun_bounds_input(up).unwrap();
        let dusk = BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap();
        assert!(BlocksDayDir::from_sun_bounds_input([0.0, -1.0, 0.0]).is_none());
        let d = blocks_dirs_typed(day, dusk);
        assert_eq!(d.day, up.map(f32::to_bits));
        let view = Some((up, [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]));
        let pre = Preflight { sun: up, sun_w: 1.0, period: 0, stable_frames: 3, view, blocks: Some(&d) };
        let t = issue(&pre).unwrap();
        assert!(t.view_checked && t.admit.day);
        let pb = PassBind { snapshot: 5, epoch: 9 };
        let s = Stamps07 {
            publisher: 5,
            accel: 5,
            blocks: 5,
            lights: 5,
            dir_snapshot: 5,
            dir_epoch: 9,
            ticket_snapshot: 5,
            ticket_epoch: 9,
            binding_ok: true,
            pass: pb,
        };
        let passes = [(PassKind::Main, pb), (PassKind::Mirror, pb)];
        let u = UniformSun::from_uniform([0.0, 1.0, 0.0, 1.0]);
        let fz = freeze(&t, u, 1.0, 0, &d, &s, &passes).unwrap();
        assert!(fz.day() && fz.period() == 0 && fz.binding() == pb);
        assert_eq!(frame_check(&fz, u, 1.0, &s), Route::Table);
        // precision unproven (no view at issue): freeze refuses, nothing can be lit
        let t2 = issue(&Preflight { view: None, ..pre }).unwrap();
        assert_eq!(freeze(&t2, u, 1.0, 0, &d, &s, &passes), Err((Route::Original, Reject::ViewNotOrthonormal)));
        // per-frame: uniform bit change (direction or w) -> original, re-freeze needed
        let w2 = UniformSun::from_uniform([0.0, 1.0, 0.0, 0.9]);
        assert_eq!(frame_check_why(&fz, w2, 1.0, &s), Err((Route::Original, Reject::KeyMismatch)));
        let turn = UniformSun::from_uniform([f32::from_bits(1), 1.0, 0.0, 1.0]);
        assert_eq!(frame_check(&fz, turn, 1.0, &s), Route::Original);
        // RT bits
        assert_eq!(frame_check(&fz, u, 0.5, &s), Route::Original);
        assert_eq!(frame_check(&fz, u, f32::NAN, &s), Route::Original);
        // scene incoherent -> hold; coherent but new -> original (no old-table reuse)
        assert_eq!(frame_check(&fz, u, 1.0, &Stamps07 { blocks: 4, ..s }), Route::HoldPrevious);
        assert_eq!(frame_check(&fz, u, 1.0, &Stamps07 { lights: 4, ..s }), Route::HoldPrevious);
        let next = Stamps07 { publisher: 6, accel: 6, blocks: 6, lights: 6, ..s };
        assert_eq!(frame_check_why(&fz, u, 1.0, &next), Err((Route::Original, Reject::GenMismatch)));
        // ticket / pass / binding
        assert_eq!(frame_check(&fz, u, 1.0, &Stamps07 { dir_epoch: 10, ..s }), Route::Original);
        assert_eq!(frame_check(&fz, u, 1.0, &Stamps07 { pass: PassBind { snapshot: 5, epoch: 8 }, ..s }), Route::Original);
        assert_eq!(frame_check(&fz, u, 1.0, &Stamps07 { binding_ok: false, ..s }), Route::Original);
        // exceptions as types
        assert!(shadow07::DirFreeComponent::new(0).is_some() && shadow07::DirFreeComponent::new(2).is_none());
        assert!(shadow07::GuardCell::new(3, 400).is_some() && shadow07::GuardCell::new(384, 384).is_none());
    }

    #[test]
    fn r10_selector_once_per_frame() {
        let up = [0.0f32, 1.0, 0.0];
        let d = blocks_dirs_typed(
            BlocksDayDir::from_sun_bounds_input(up).unwrap(),
            BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap(),
        );
        let view = Some((up, [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]));
        let t = issue(&Preflight { sun: up, sun_w: 1.0, period: 0, stable_frames: 3, view, blocks: Some(&d) }).unwrap();
        let pb = PassBind { snapshot: 5, epoch: 9 };
        let s = Stamps07 {
            publisher: 5,
            accel: 5,
            blocks: 5,
            lights: 5,
            dir_snapshot: 5,
            dir_epoch: 9,
            ticket_snapshot: 5,
            ticket_epoch: 9,
            binding_ok: true,
            pass: pb,
        };
        let passes = [(PassKind::Main, pb), (PassKind::Mirror, pb), (PassKind::Main, pb)];
        let u = UniformSun::from_uniform([0.0, 1.0, 0.0, 1.0]);
        let mut sel = Selector07::new();
        assert_eq!(sel.select(&t, u, 1.0, 0, &d, &s, &passes), Route::Table); // freeze
        assert!(sel.frozen().is_some());
        assert_eq!(sel.select(&t, u, 1.0, 0, &d, &s, &passes), Route::Table); // frame_check only
        // mixed snapshots: hold, twice in a row (never cached as an original)
        let mixed = Stamps07 { blocks: 4, ..s };
        assert_eq!(sel.select(&t, u, 1.0, 0, &d, &mixed, &passes), Route::HoldPrevious);
        assert_eq!(sel.select(&t, u, 1.0, 0, &d, &mixed, &passes), Route::HoldPrevious);
        assert_eq!(scene_consistent(&mixed), Err(Reject::BlocksStale));
        // a 1-ulp uniform move off the blocks preset: original, twice (cached with its route)
        let moved = UniformSun::from_uniform([f32::from_bits(1), 1.0, 0.0, 1.0]);
        assert_eq!(sel.select(&t, moved, 1.0, 0, &d, &s, &passes), Route::Original);
        assert!(sel.frozen().is_none());
        assert_eq!(sel.select(&t, moved, 1.0, 0, &d, &s, &passes), Route::Original);
        // back to the admitted value: freeze again
        assert_eq!(sel.select(&t, u, 1.0, 0, &d, &s, &passes), Route::Table);
        // night (w = 0): original, scene still consistent
        let night = UniformSun::from_uniform([0.0, 1.0, 0.0, 0.0]);
        assert_eq!(sel.select(&t, night, 1.0, 0, &d, &s, &passes), Route::Original);
        // mirror pass on another binding: original
        let split = [(PassKind::Main, pb), (PassKind::Mirror, PassBind { snapshot: 5, epoch: 8 })];
        assert_eq!(sel.select(&t, u, 1.0, 0, &d, &s, &split), Route::Original);
        sel.revoke();
        assert!(sel.frozen().is_none());
    }

    #[test]
    fn r11_no_commit_and_same_source() {
        // scene check without any ticket or table
        let ok = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        assert_eq!(scene_decision(&ok), Decision07::Original);
        let torn = SceneStamps07 { accel: 6, ..ok };
        let d = scene_decision(&torn);
        assert!(!d.committable() && !d.flags_allowed() && d.route() == Route::HoldPrevious);
        assert_eq!(scene_decision(&SceneStamps07 { blocks: 4, ..ok }), Decision07::NoCommit(Reject::BlocksStale));
        assert_eq!(scene_decision(&SceneStamps07 { lights: 0, ..ok }), Decision07::NoCommit(Reject::LightsStale));
        assert!(Decision07::Table.flags_allowed() && Decision07::Original.committable());
        assert!(!Decision07::Original.flags_allowed());
        // decide maps a hold to NoCommit and keeps Table / Original
        let up = [0.0f32, 1.0, 0.0];
        let bd = blocks_dirs_typed(
            BlocksDayDir::from_sun_bounds_input(up).unwrap(),
            BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap(),
        );
        let view = Some((up, [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]));
        let t = issue(&Preflight { sun: up, sun_w: 1.0, period: 0, stable_frames: 3, view, blocks: Some(&bd) }).unwrap();
        let pb = PassBind { snapshot: 5, epoch: 9 };
        let s = Stamps07 {
            publisher: 5,
            accel: 5,
            blocks: 5,
            lights: 5,
            dir_snapshot: 5,
            dir_epoch: 9,
            ticket_snapshot: 5,
            ticket_epoch: 9,
            binding_ok: true,
            pass: pb,
        };
        let passes = [(PassKind::Main, pb), (PassKind::Mirror, pb)];
        let u = UniformSun::from_uniform([0.0, 1.0, 0.0, 1.0]);
        let mut sel = Selector07::new();
        assert_eq!(sel.decide(&t, u, 1.0, 0, &bd, &s, &passes), Decision07::Table);
        assert_eq!(
            sel.decide(&t, u, 1.0, 0, &bd, &Stamps07 { accel: 6, ..s }, &passes),
            Decision07::NoCommit(Reject::SceneStale)
        );
        // same source: ticket key, frozen uniform, CPU DIR key and this frame's uniform
        let fz = *sel.frozen().unwrap();
        let key = up.map(f32::to_bits);
        assert_eq!(same_source(&t, &fz, key, u), Ok(()));
        let other = [0u32, 0x3f80_0001, 0];
        assert_eq!(same_source(&t, &fz, other, u), Err(Reject::KeyMismatch));
        let moved = UniformSun::from_uniform([0.0, f32::from_bits(0x3f80_0001), 0.0, 1.0]);
        assert_eq!(same_source(&t, &fz, key, moved), Err(Reject::KeyMismatch));
        // w is not a direction bit: same source still holds (frame_check handles w)
        assert_eq!(same_source(&t, &fz, key, UniformSun::from_uniform([0.0, 1.0, 0.0, 0.9])), Ok(()));
    }

    #[test]
    fn r12_no_commit_loop() {
        let ok = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        let torn = SceneStamps07 { blocks: 4, ..ok };
        // initialisation follows the frame-start rule
        assert_eq!(init_decision(&ok), Decision07::Original);
        assert_eq!(init_decision(&torn), Decision07::NoCommit(Reject::BlocksStale));
        // before publishing a new pair
        assert_eq!(publish_gate(&ok, &ok), PublishGate07::Publish);
        assert_eq!(publish_gate(&ok, &torn), PublishGate07::NoCommit(Reject::BlocksStale));
        let next = SceneStamps07 { publisher: 6, accel: 6, blocks: 6, lights: 6 };
        assert_eq!(publish_gate(&ok, &next), PublishGate07::KeepOld(Reject::GenMismatch));
        assert_eq!(publish_gate(&torn, &ok), PublishGate07::KeepOld(Reject::BlocksStale));
    }

    #[test]
    fn r14_prebuild_and_impact() {
        let up = [0.0f32, 1.0, 0.0];
        let dirs = blocks_dirs_typed(
            BlocksDayDir::from_sun_bounds_input(up).unwrap(),
            BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap(),
        );
        let view = (up, [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]);
        let u = UniformSun::from_uniform([0.0, 1.0, 0.0, 1.0]);
        let scene = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        let caps = Caps07 { rt: true, budget: true, abi: true };
        assert!(matches!(prebuild(u, 0, 3, view, &dirs, &scene, caps), Prebuild07::Build(_)));
        let torn = SceneStamps07 { accel: 6, ..scene };
        assert_eq!(prebuild(u, 0, 3, view, &dirs, &torn, caps), Prebuild07::NoCommit(Reject::SceneStale));
        assert_eq!(prebuild(u, 0, 3, view, &dirs, &scene, Caps07 { rt: false, ..caps }), Prebuild07::Original(Reject::RtOff));
        assert_eq!(
            prebuild(u, 0, 3, view, &dirs, &scene, Caps07 { budget: false, ..caps }),
            Prebuild07::Original(Reject::BindingUnchecked)
        );
        // view s must be the uniform direction (one source)
        let other_view = ([0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]);
        assert!(matches!(prebuild(u, 0, 3, other_view, &dirs, &scene, caps), Prebuild07::Build(_)));
        let tilted = UniformSun::from_uniform([0.6, 0.8, 0.0, 1.0]);
        assert_eq!(prebuild(tilted, 0, 3, view, &dirs, &scene, caps), Prebuild07::Original(Reject::KeyMismatch));

        // impact merge
        let sun = [0.70710677f32, 0.70710677, 0.0]; // unit within 4e-6 (45 deg)
        let a = [0.0, 0.0, 0.0, 10.0, 50.0, 10.0];
        let b = [5000.0, 0.0, 5000.0, 5010.0, 30.0, 5010.0];
        assert_eq!(impact(&[], 0.0, sun, &dirs), Impact07::Nothing);
        match impact(&[Edit07::Move { old: a, new: b, swept: false }], 0.0, sun, &dirs) {
            Impact07::Regions(r) => assert_eq!(r.len(), 2), // cross-region teleport: old + new
            other => panic!("{other:?}"),
        }
        match impact(&[Edit07::Move { old: a, new: b, swept: true }], 0.0, sun, &dirs) {
            Impact07::Regions(r) => assert_eq!(r.len(), 3), // plus the swept hull
            other => panic!("{other:?}"),
        }
        let undo = Edit07::Move { old: a, new: b, swept: true }.inverse();
        assert_eq!(undo, Edit07::Move { old: b, new: a, swept: true });
        match impact(&[Edit07::Remove { bounds: a }, Edit07::Relight { old_sun: up, new_sun: up }], 0.0, sun, &dirs) {
            Impact07::Regions(r) => assert!(r.len() == 1 && r[0].town[0] <= -8.0),
            other => panic!("{other:?}"),
        }
        assert_eq!(
            impact(&[Edit07::Relight { old_sun: up, new_sun: [0.6, 0.8, 0.0] }], 0.0, sun, &dirs),
            Impact07::Whole(Reject::KeyMismatch)
        );
        let bad = [f32::NAN, 0.0, 0.0, 1.0, 1.0, 1.0];
        assert_eq!(impact(&[Edit07::Add { bounds: bad }], 0.0, sun, &dirs), Impact07::Whole(Reject::OriginNonFinite));
        assert_eq!(impact(&[Edit07::Add { bounds: a }], 0.0, [0.0, -1.0, 0.0], &dirs), Impact07::Whole(Reject::SunNonFinite));
    }

    #[test]
    fn r15_arbitrate_budget_revoke_acc() {
        let ok = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        let all = Facts07 { scene: Some(ok), rt: true, table: true, budget: true, blocks_dir_ok: true, uniform_same: true };
        assert_eq!(arbitrate(&all), (Decision07::Table, None));
        // mixed scene beats everything, even with no table / no budget
        let mixed = Facts07 { scene: Some(SceneStamps07 { blocks: 4, ..ok }), table: false, budget: false, ..all };
        assert_eq!(arbitrate(&mixed), (Decision07::NoCommit(Reject::BlocksStale), Some(Why07::SceneMixed)));
        // unknown resources: table-less start is a committable original, never an old frame
        assert_eq!(arbitrate(&Facts07 { scene: None, ..all }), (Decision07::Original, Some(Why07::NoTable)));
        assert_eq!(arbitrate(&Facts07 { rt: false, table: false, ..all }), (Decision07::Original, Some(Why07::RtOff)));
        assert_eq!(arbitrate(&Facts07 { table: false, budget: false, ..all }), (Decision07::Original, Some(Why07::NoTable)));
        assert_eq!(arbitrate(&Facts07 { budget: false, ..all }), (Decision07::Original, Some(Why07::Budget)));
        assert_eq!(
            arbitrate(&Facts07 { blocks_dir_ok: false, uniform_same: false, ..all }),
            (Decision07::Original, Some(Why07::BlocksStale))
        );
        assert_eq!(arbitrate(&Facts07 { uniform_same: false, ..all }), (Decision07::Original, Some(Why07::Relight)));

        // per-direction budget, no cross inheritance
        let up = [0.0f32, 1.0, 0.0];
        let dirs = blocks_dirs_typed(
            BlocksDayDir::from_sun_bounds_input(up).unwrap(),
            BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap(),
        );
        let view = (up, [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]);
        let u = UniformSun::from_uniform([0.0, 1.0, 0.0, 1.0]);
        let day = BudgetGrant07 { day: true, key_sun: up.map(f32::to_bits), snapshot: 5, ok: true };
        assert!(matches!(prebuild_dir(u, 0, 3, view, &dirs, &ok, true, true, &day), Prebuild07::Build(_)));
        let dusk_grant = BudgetGrant07 { day: false, ..day };
        assert_eq!(
            prebuild_dir(u, 0, 3, view, &dirs, &ok, true, true, &dusk_grant),
            Prebuild07::Original(Reject::BindingUnchecked)
        );
        let old_gen = BudgetGrant07 { snapshot: 4, ..day };
        assert_eq!(prebuild_dir(u, 0, 3, view, &dirs, &ok, true, true, &old_gen), Prebuild07::Original(Reject::BindingUnchecked));
        let other_dir = BudgetGrant07 { key_sun: DUSK.map(f32::to_bits), ..day };
        assert_eq!(prebuild_dir(u, 0, 3, view, &dirs, &ok, true, true, &other_dir), Prebuild07::Original(Reject::BindingUnchecked));
        assert_eq!(prebuild_dir(u, 0, 3, view, &dirs, &ok, false, true, &day), Prebuild07::Original(Reject::RtOff));

        // revoke inside a frame
        assert_eq!(on_revoke(Decision07::Table, false), Decision07::Original);
        assert_eq!(on_revoke(Decision07::Table, true), Decision07::Table);
        assert_eq!(on_revoke(Decision07::NoCommit(Reject::SceneStale), false), Decision07::NoCommit(Reject::SceneStale));

        // accumulator: never clears itself, undo = inverse, retry after failure
        let sun = [0.70710677f32, 0.70710677, 0.0];
        let a = [0.0, 0.0, 0.0, 10.0, 50.0, 10.0];
        let mut acc = ImpactAcc07::new();
        acc.push(Edit07::Add { bounds: a });
        acc.undo(Edit07::Add { bounds: a });
        assert_eq!(acc.len(), 2);
        assert!(matches!(acc.take(0.0, sun, &dirs), Impact07::Regions(_)));
        assert_eq!(acc.len(), 2); // still there for a retry
        acc.clear();
        assert!(acc.is_empty() && acc.take(0.0, sun, &dirs) == Impact07::Nothing);
    }

    #[test]
    fn r16_canonical_light_and_base_binding() {
        let up = [0.0f32, 1.0, 0.0];
        let dirs = blocks_dirs_typed(
            BlocksDayDir::from_sun_bounds_input(up).unwrap(),
            BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap(),
        );
        let view = (up, [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]);
        let scene = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        let u = UniformSun::from_uniform([0.0, 1.0, 0.0, 1.0]);
        // built once from the uniform, before any budget request
        let c = canon(u).unwrap();
        assert!(c.day() && c.key_sun() == up.map(f32::to_bits) && c.uniform() == u && c.matches(u));
        let grant = c.grant(5, true);
        match prebuild_canon(&c, 0, 3, view, &dirs, &scene, true, true, &grant) {
            Prebuild07::Build(t) => assert_eq!(t.admit.key_sun, c.key_sun()),
            other => panic!("{other:?}"),
        }
        // over budget, other direction's grant, old generation: original
        let none = c.grant(5, false);
        assert_eq!(prebuild_canon(&c, 0, 3, view, &dirs, &scene, true, true, &none), Prebuild07::Original(Reject::BindingUnchecked));
        let dusk = BudgetGrant07 { day: false, ..grant };
        assert_eq!(prebuild_canon(&c, 0, 3, view, &dirs, &scene, true, true, &dusk), Prebuild07::Original(Reject::BindingUnchecked));
        assert_eq!(
            prebuild_canon(&c, 0, 3, view, &dirs, &scene, true, true, &c.grant(4, true)),
            Prebuild07::Original(Reject::BindingUnchecked)
        );
        // no capability: original; mixed generations: no commit
        assert_eq!(prebuild_canon(&c, 0, 3, view, &dirs, &scene, false, true, &grant), Prebuild07::Original(Reject::RtOff));
        let torn = SceneStamps07 { lights: 4, ..scene };
        assert_eq!(prebuild_canon(&c, 0, 3, view, &dirs, &torn, true, true, &grant), Prebuild07::NoCommit(Reject::LightsStale));
        // wrong light never gets a canonical key
        assert_eq!(canon(UniformSun::from_uniform([0.0, 1.0, 0.0, 0.0])), Err(Reject::NoDirectSun));
        assert_eq!(canon(UniformSun::from_uniform([0.0, 1.0, 0.0, 0.24])), Err(Reject::PeriodMismatch)); // y>0.5 but dusk field
        assert_eq!(canon(UniformSun::from_uniform([0.0, -1.0, 0.0, 1.0])), Err(Reject::SunBelowHorizon));
        // after binding: same canonical representation, w included
        assert!(bind_canon(&c, u) && !bind_canon(&c, UniformSun::from_uniform([0.0, 1.0, 0.0, 0.9])));

        // accumulator bound to one base generation
        let sun = [0.70710677f32, 0.70710677, 0.0];
        let a = [0.0, 0.0, 0.0, 10.0, 50.0, 10.0];
        let mut acc = ImpactAcc07::new();
        assert!(acc.bind_base(7) && acc.bind_base(7));
        acc.push(Edit07::Add { bounds: a });
        assert!(matches!(acc.take(0.0, sun, &dirs), Impact07::Regions(_)));
        assert!(!acc.bind_base(8)); // edits from another base: poisoned
        assert_eq!(acc.take(0.0, sun, &dirs), Impact07::Whole(Reject::GenMismatch));
        acc.clear();
        assert!(acc.base().is_none() && acc.take(0.0, sun, &dirs) == Impact07::Nothing && !acc.bind_base(0));
    }

    #[test]
    fn r17_record_matches_s6_multiset() {
        let up = [0.0f32, 1.0, 0.0];
        let dirs = blocks_dirs_typed(
            BlocksDayDir::from_sun_bounds_input(up).unwrap(),
            BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap(),
        );
        let sun = [0.70710677f32, 0.70710677, 0.0];
        let a = [0.0, 0.0, 0.0, 10.0, 50.0, 10.0];
        let b = [9000.0, 0.0, -9000.0, 9010.0, 40.0, -8990.0];
        let seg = [0.0, 0.0, 0.0, 9010.0, 50.0, 10.0];
        let mut acc = ImpactAcc07::new();
        acc.record(Some(a), Some(a), &[]); // unchanged: nothing
        assert!(acc.is_empty());
        acc.record(Some(a), Some(b), &[]); // cross-region teleport: old + new
        assert_eq!(acc.len(), 2);
        acc.record(Some(b), None, &[]); // delete: old only
        acc.record(None, Some(a), &[seg]); // create with one motion segment
        assert_eq!(acc.len(), 5);
        match acc.take(0.0, sun, &dirs) {
            Impact07::Regions(r) => assert_eq!(r.len(), 5), // one region per recorded box
            other => panic!("{other:?}"),
        }
        // same light key: nothing; different: Whole
        let k = up.map(f32::to_bits);
        acc.record_relight(k, k);
        assert_eq!(acc.len(), 5);
        acc.record_relight(k, DUSK.map(f32::to_bits));
        assert_eq!(acc.take(0.0, sun, &dirs), Impact07::Whole(Reject::KeyMismatch));
    }

    #[test]
    fn r18_frame_scene_and_s6_sequence() {
        let w5 = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        let w6 = SceneStamps07 { publisher: 6, accel: 6, blocks: 6, lights: 6 };
        let torn = SceneStamps07 { blocks: 4, ..w5 };
        assert_eq!(frame_scene(None, None), FrameScene07::OriginalOnly(Reject::BindingUnchecked));
        assert_eq!(frame_scene(None, Some(&w5)), FrameScene07::MayUseTable); // R17-compatible
        assert_eq!(frame_scene(None, Some(&torn)), FrameScene07::NoCommit(Reject::BlocksStale));
        assert_eq!(frame_scene(Some(&torn), None), FrameScene07::NoCommit(Reject::BlocksStale)); // no table, mixed A
        assert_eq!(frame_scene(Some(&w5), None), FrameScene07::OriginalOnly(Reject::BindingUnchecked));
        assert_eq!(frame_scene(Some(&w6), Some(&w5)), FrameScene07::OriginalOnly(Reject::GenMismatch)); // old pair
        assert_eq!(frame_scene(Some(&w5), Some(&w5)), FrameScene07::MayUseTable);

        // S6 table: move -> delete -> undo -> relight
        let up = [0.0f32, 1.0, 0.0];
        let dirs = blocks_dirs_typed(
            BlocksDayDir::from_sun_bounds_input(up).unwrap(),
            BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap(),
        );
        let sun = [0.70710677f32, 0.70710677, 0.0];
        let a = [0.0, 0.0, 0.0, 10.0, 50.0, 10.0];
        let b = [100.0, 0.0, 0.0, 110.0, 50.0, 10.0];
        let s = [0.0, 0.0, 0.0, 110.0, 50.0, 10.0];
        let n = |acc: &ImpactAcc07| match acc.take(0.0, sun, &dirs) {
            Impact07::Regions(r) => r.len(),
            Impact07::Nothing => 0,
            Impact07::Whole(_) => usize::MAX,
        };
        let mut c1 = ImpactAcc07::new();
        c1.record(Some(a), Some(b), &[s]); // 1: move
        assert_eq!(n(&c1), 3);
        let mut c2 = ImpactAcc07::new();
        c2.record(Some(b), None, &[]); // 2: delete
        assert_eq!(n(&c2), 1);
        let mut c3 = ImpactAcc07::new();
        c3.record(None, Some(b), &[]); // 3: undo delete
        assert_eq!(n(&c3), 1);
        let mut c4 = ImpactAcc07::new();
        c4.record_relight(up.map(f32::to_bits), DUSK.map(f32::to_bits)); // 4: relight
        assert_eq!(n(&c4), usize::MAX);
        let mut all = ImpactAcc07::new(); // all four in one commit
        all.record(Some(a), Some(b), &[s]);
        all.record_relight(up.map(f32::to_bits), DUSK.map(f32::to_bits));
        assert_eq!(n(&all), usize::MAX);
        let mut md = ImpactAcc07::new(); // move + delete in one commit: B never published
        md.record(Some(a), None, &[s]);
        assert_eq!(n(&md), 2);
    }

    #[test]
    fn r19_frame_state_priority() {
        let w5 = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        let w6 = SceneStamps07 { publisher: 6, accel: 6, blocks: 6, lights: 6 };
        let ok = FrameIn07 {
            drawable: true,
            current: Some(w5),
            pair: Some(w5),
            rebuild: Rebuild07::Idle,
            revoked: false,
            encoded: false,
            table_live: true,
            table_current: true,
            dir_ok: true,
        };
        assert_eq!(frame_state(&ok), FrameState07::Consult);
        // no drawable beats everything
        let torn = SceneStamps07 { blocks: 4, ..w5 };
        assert_eq!(frame_state(&FrameIn07 { drawable: false, current: Some(torn), ..ok }), FrameState07::Abandon);
        // world first, before a revoke (N07-R4-02)
        assert_eq!(
            frame_state(&FrameIn07 { current: Some(torn), revoked: true, ..ok }),
            FrameState07::NoCommit(Reject::BlocksStale)
        );
        assert_eq!(
            frame_state(&FrameIn07 { rebuild: Rebuild07::Returned(PublishGate07::NoCommit(Reject::SceneStale)), ..ok }),
            FrameState07::NoCommit(Reject::SceneStale)
        );
        // revoke: before encoding -> original; after encoding -> continue
        assert_eq!(frame_state(&FrameIn07 { revoked: true, ..ok }), FrameState07::Original(Why07::NoTable));
        assert_eq!(frame_state(&FrameIn07 { revoked: true, encoded: true, ..ok }), FrameState07::Consult);
        // no pair (table-less A, same generation) and a foreign pair: committable original
        assert_eq!(frame_state(&FrameIn07 { pair: None, ..ok }), FrameState07::Original(Why07::NoTable));
        assert_eq!(frame_state(&FrameIn07 { current: Some(w6), ..ok }), FrameState07::Original(Why07::NoTable));
        // no live table, old table, wrong direction
        assert_eq!(frame_state(&FrameIn07 { table_live: false, ..ok }), FrameState07::Original(Why07::NoTable));
        assert_eq!(frame_state(&FrameIn07 { table_current: false, ..ok }), FrameState07::Original(Why07::NoTable));
        assert_eq!(frame_state(&FrameIn07 { dir_ok: false, ..ok }), FrameState07::Original(Why07::BlocksStale));
        // a rebuild that keeps the old pair does not change the frame decision
        assert_eq!(
            frame_state(&FrameIn07 { rebuild: Rebuild07::Returned(PublishGate07::KeepOld(Reject::GenMismatch)), ..ok }),
            FrameState07::Consult
        );
    }

    #[test]
    fn r20_world_mandatory() {
        let w5 = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        let w6 = SceneStamps07 { publisher: 6, accel: 6, blocks: 6, lights: 6 };
        let torn = SceneStamps07 { accel: 4, ..w5 };
        let ok = FrameInput07 {
            drawable: true,
            world: World07::Known(w5),
            pair: Some(w5),
            rebuild: Rebuild07::Idle,
            revoked: false,
            encoded: false,
            table_live: true,
            table_current: true,
            dir_ok: true,
        };
        assert_eq!(frame_state_world(&ok), FrameState07::Consult);
        // no pair and no direction: the world is still checked first
        let none = FrameInput07 { pair: None, table_live: false, table_current: false, dir_ok: false, ..ok };
        assert_eq!(frame_state_world(&FrameInput07 { world: World07::Known(torn), ..none }), FrameState07::NoCommit(Reject::SceneStale));
        assert_eq!(frame_state_world(&none), FrameState07::Original(Why07::NoTable)); // table-less A, same world
        // unknown world: never a table, even with a perfectly self-consistent pair
        assert_eq!(frame_state_world(&FrameInput07 { world: World07::Unknown, ..ok }), FrameState07::Original(Why07::NoTable));
        // known world beats a revoke; foreign pair is original
        assert_eq!(
            frame_state_world(&FrameInput07 { world: World07::Known(torn), revoked: true, ..ok }),
            FrameState07::NoCommit(Reject::SceneStale)
        );
        assert_eq!(frame_state_world(&FrameInput07 { world: World07::Known(w6), ..ok }), FrameState07::Original(Why07::NoTable));
        assert_eq!(frame_state_world(&FrameInput07 { drawable: false, world: World07::Known(torn), ..ok }), FrameState07::Abandon);
        assert_eq!(frame_state_world(&FrameInput07 { dir_ok: false, ..ok }), FrameState07::Original(Why07::BlocksStale));
    }

    #[test]
    fn r21_fast_path_blocks_world_token_merge() {
        let up = [0.0f32, 1.0, 0.0];
        let d = blocks_dirs_typed(
            BlocksDayDir::from_sun_bounds_input(up).unwrap(),
            BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap(),
        );
        assert!(blocks_dirs_valid(&d));
        // both directions dusk-like / swapped: invalid before any route
        let swapped = BlocksDirs { day: d.dusk, dusk: d.day };
        assert!(!blocks_dirs_valid(&swapped));
        let view = Some((up, [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]));
        let t = issue(&Preflight { sun: up, sun_w: 1.0, period: 0, stable_frames: 3, view, blocks: Some(&d) }).unwrap();
        let pb = PassBind { snapshot: 5, epoch: 9 };
        let s = Stamps07 {
            publisher: 5,
            accel: 5,
            blocks: 5,
            lights: 5,
            dir_snapshot: 5,
            dir_epoch: 9,
            ticket_snapshot: 5,
            ticket_epoch: 9,
            binding_ok: true,
            pass: pb,
        };
        let passes = [(PassKind::Main, pb), (PassKind::Mirror, pb)];
        let u = UniformSun::from_uniform([0.0, 1.0, 0.0, 1.0]);
        let mut sel = Selector07::new();
        assert_eq!(sel.select(&t, u, 1.0, 0, &d, &s, &passes), Route::Table); // freeze
        assert_eq!(sel.select(&t, u, 1.0, 0, &d, &s, &passes), Route::Table); // fast path
        // N07-R10-03: other directions on the fast path -> re-freeze -> blocks stale -> A
        let moved_day = BlocksDirs { day: [0, 0x3f80_0000, 0x0000_0001 + 0x0080_0000], ..d };
        assert_eq!(sel.select(&t, u, 1.0, 0, &moved_day, &s, &passes), Route::Original);
        assert_eq!(sel.select(&t, u, 1.0, 0, &swapped, &s, &passes), Route::Original);
        // world token: skips the repeated scene check but keeps the same-source check
        let w5 = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        let input = FrameInput07 {
            drawable: true,
            world: World07::Known(w5),
            pair: Some(w5),
            rebuild: Rebuild07::Idle,
            revoked: false,
            encoded: false,
            table_live: true,
            table_current: true,
            dir_ok: true,
        };
        let ok = frame_gate(&input).unwrap();
        assert_eq!(ok.stamps(), w5);
        let mut sel2 = Selector07::new();
        assert_eq!(sel2.decide_world(ok, &t, u, 1.0, 0, &d, &s, &passes), Decision07::Table);
        assert_eq!(sel2.decide_world(ok, &t, u, 1.0, 0, &d, &Stamps07 { accel: 6, ..s }, &passes), Decision07::Original);
        assert_eq!(frame_gate(&FrameInput07 { world: World07::Unknown, ..input }), Err(FrameState07::Original(Why07::NoTable)));
        // merge: edit batch + light change, same base -> Whole from the relight
        let sun = [0.70710677f32, 0.70710677, 0.0];
        let a = [0.0, 0.0, 0.0, 10.0, 50.0, 10.0];
        let mut edits = ImpactAcc07::new();
        assert!(edits.bind_base(7));
        edits.record(Some(a), None, &[]);
        let mut light = ImpactAcc07::new();
        assert!(light.bind_base(7));
        light.record_relight(up.map(f32::to_bits), DUSK.map(f32::to_bits));
        edits.merge(&light);
        assert_eq!(edits.take(0.0, sun, &d), Impact07::Whole(Reject::KeyMismatch));
        let mut other_base = ImpactAcc07::new();
        assert!(other_base.bind_base(8));
        let mut e2 = ImpactAcc07::new();
        assert!(e2.bind_base(7));
        e2.record(Some(a), None, &[]);
        e2.merge(&other_base);
        assert_eq!(e2.take(0.0, sun, &d), Impact07::Whole(Reject::GenMismatch));
    }

    #[test]
    fn r22_init_publish_world_and_material() {
        let w5 = SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 };
        let w6 = SceneStamps07 { publisher: 6, accel: 6, blocks: 6, lights: 6 };
        let torn = SceneStamps07 { blocks: 4, ..w5 };
        // init against the external world: activate / fall back to A / stop the frame
        assert_eq!(init_world(World07::Known(w5), &w5), InitWorld07::Activate);
        assert_eq!(init_world(World07::Known(w6), &w5), InitWorld07::DropOriginal(Reject::GenMismatch));
        assert_eq!(init_world(World07::Known(torn), &w5), InitWorld07::NoCommit(Reject::BlocksStale));
        assert_eq!(init_world(World07::Known(w5), &torn), InitWorld07::DropOriginal(Reject::BlocksStale));
        assert_eq!(init_world(World07::Unknown, &w5), InitWorld07::DropOriginal(Reject::BindingUnchecked));
        // publish against the external world
        assert_eq!(publish_world(World07::Known(w5), &w5, &w5), PublishGate07::Publish);
        assert_eq!(publish_world(World07::Known(w6), &w5, &w5), PublishGate07::KeepOld(Reject::GenMismatch));
        assert_eq!(publish_world(World07::Known(torn), &w5, &w5), PublishGate07::NoCommit(Reject::BlocksStale));
        assert_eq!(publish_world(World07::Unknown, &w5, &w5), PublishGate07::KeepOld(Reject::BindingUnchecked));
        assert_eq!(publish_world(World07::Known(w6), &w5, &w6), PublishGate07::KeepOld(Reject::GenMismatch));
        // shared material: colour-only edits have no 07 dependency; occlusion edits mark
        // every referrer
        let up = [0.0f32, 1.0, 0.0];
        let d = blocks_dirs_typed(
            BlocksDayDir::from_sun_bounds_input(up).unwrap(),
            BlocksDuskDir::from_sun_bounds_input(DUSK).unwrap(),
        );
        let sun = [0.70710677f32, 0.70710677, 0.0];
        let a = [0.0, 0.0, 0.0, 10.0, 50.0, 10.0];
        let b = [5000.0, 0.0, 0.0, 5010.0, 30.0, 10.0];
        let mut acc = ImpactAcc07::new();
        acc.record_material(&[a, b], false);
        assert!(acc.is_empty());
        acc.record_material(&[a, b], true);
        match acc.take(0.0, sun, &d) {
            Impact07::Regions(r) => assert_eq!(r.len(), 2),
            other => panic!("{other:?}"),
        }
    }

    // R23 (written, not executed)
    #[test]
    fn r23_world_outcome_backoff() {
        let w5 = SceneStamps07::single(5);
        assert_eq!(w5, SceneStamps07 { publisher: 5, accel: 5, blocks: 5, lights: 5 });
        assert_eq!(World07::from_snapshot(None), World07::Unknown);
        assert_eq!(World07::from_snapshot(Some(0)), World07::Unknown);
        assert_eq!(World07::from_snapshot(Some(5)), World07::Known(w5));

        let base = FrameInput07 {
            drawable: true,
            world: World07::Known(w5),
            pair: Some(w5),
            rebuild: Rebuild07::Idle,
            revoked: false,
            encoded: false,
            table_live: true,
            table_current: true,
            dir_ok: true,
        };
        let caps = Caps07 { rt: true, budget: true, abi: true };
        let x = Extra07 { init: None, caps, canon_ok: true };
        let table = |_: WorldOk07| Decision07::Table;
        assert_eq!(frame_outcome(&base, &x, table), Outcome07::Table);
        assert_eq!(frame_outcome(&FrameInput07 { drawable: false, ..base }, &x, table), Outcome07::Abandon);
        let torn = SceneStamps07 { accel: 6, ..w5 };
        // mixed world wins over everything below, also without RT and without a pair
        let xr = Extra07 { caps: Caps07 { rt: false, ..caps }, ..x };
        assert_eq!(
            frame_outcome(&FrameInput07 { world: World07::Known(torn), pair: None, ..base }, &xr, table),
            Outcome07::NoCommit(Reject::SceneStale)
        );
        let xi = Extra07 { init: Some(InitWorld07::NoCommit(Reject::BlocksStale)), ..x };
        assert_eq!(frame_outcome(&base, &xi, table), Outcome07::NoCommit(Reject::BlocksStale));
        let xd = Extra07 { init: Some(InitWorld07::DropOriginal(Reject::GenMismatch)), ..x };
        assert_eq!(frame_outcome(&base, &xd, table), Outcome07::Original(Why07::NoTable));
        assert_eq!(frame_outcome(&FrameInput07 { revoked: true, ..base }, &x, table), Outcome07::Original(Why07::NoTable));
        assert_eq!(frame_outcome(&base, &xr, table), Outcome07::Original(Why07::RtOff));
        let xa = Extra07 { caps: Caps07 { abi: false, ..caps }, ..x };
        assert_eq!(frame_outcome(&base, &xa, table), Outcome07::Original(Why07::NoTable));
        assert_eq!(frame_outcome(&FrameInput07 { pair: None, ..base }, &x, table), Outcome07::Original(Why07::NoTable));
        assert_eq!(
            frame_outcome(&FrameInput07 { world: World07::Unknown, ..base }, &x, table),
            Outcome07::Original(Why07::NoTable)
        );
        let xb = Extra07 { caps: Caps07 { budget: false, ..caps }, ..x };
        assert_eq!(frame_outcome(&base, &xb, table), Outcome07::Original(Why07::Budget));
        // no table outranks budget, budget outranks direction (arbitrate order)
        assert_eq!(
            frame_outcome(&FrameInput07 { table_live: false, dir_ok: false, ..base }, &xb, table),
            Outcome07::Original(Why07::NoTable)
        );
        assert_eq!(frame_outcome(&FrameInput07 { dir_ok: false, ..base }, &xb, table), Outcome07::Original(Why07::Budget));
        assert_eq!(frame_outcome(&FrameInput07 { dir_ok: false, ..base }, &x, table), Outcome07::Original(Why07::BlocksStale));
        let xc = Extra07 { canon_ok: false, ..x };
        assert_eq!(frame_outcome(&base, &xc, table), Outcome07::Original(Why07::Relight));
        assert_eq!(frame_outcome(&base, &x, |_| Decision07::Original), Outcome07::Original(Why07::Relight));
        assert!(Outcome07::Original(Why07::NoTable).committable());
        assert!(!Outcome07::Abandon.committable() && !Outcome07::NoCommit(Reject::SceneStale).committable());
        assert_eq!(Outcome07::from_publish(PublishGate07::KeepOld(Reject::GenMismatch)), None);

        // backoff: consecutive revokes double the wait, capped at 64
        let mut b = Backoff07::new();
        assert!(b.may_request());
        b.on_revoke_accepted(3);
        assert!(b.waiting() && !b.may_request());
        b.tick();
        b.tick();
        assert!(b.may_request());
        b.on_revoke_accepted(3);
        for _ in 0..3 {
            b.tick();
        }
        assert!(b.waiting());
        b.tick();
        assert!(b.may_request());
        for _ in 0..10 {
            b.on_revoke_accepted(3);
        }
        for _ in 0..63 {
            b.tick();
        }
        assert!(b.waiting());
        b.tick();
        assert!(b.may_request());
        // ticket below the floor, epoch 0, or not strictly newer is refused
        assert!(!b.on_rebuild_started(2));
        assert!(!b.on_rebuild_started(0));
        assert!(b.on_rebuild_started(3));
        assert!(!b.may_request());
        assert!(b.may_publish(3));
        // revoke while building: the in-flight build can never be published
        b.on_revoke_accepted(4);
        assert_eq!(b.inflight(), None);
        assert!(!b.may_publish(3));
        assert_eq!(publish_backoff(&b, 3, PublishGate07::Publish), PublishGate07::KeepOld(Reject::GenMismatch));
        b.on_rebuild_finished(3, true); // superseded: ignored
        assert!(b.waiting());
        while b.waiting() {
            b.tick();
        }
        assert!(!b.on_rebuild_started(3));
        assert!(b.on_rebuild_started(4));
        assert_eq!(publish_backoff(&b, 4, PublishGate07::Publish), PublishGate07::Publish);
        assert_eq!(
            publish_backoff(&b, 4, PublishGate07::NoCommit(Reject::SceneStale)),
            PublishGate07::NoCommit(Reject::SceneStale)
        );
        b.on_rebuild_finished(4, true);
        assert!(b.may_request() && !b.waiting());
        // failed rebuild backs off
        assert!(b.on_rebuild_started(5));
        b.on_rebuild_finished(5, false);
        assert!(b.waiting());
    }

    // R24 (written, not executed)
    #[test]
    fn r24_frozen_world_publish_exit() {
        let w5 = SceneStamps07::single(5);
        let torn = SceneStamps07 { blocks: 4, ..w5 };
        let known = world_freeze::<()>(Ok(Some(w5)));
        let unknown = world_freeze::<()>(Ok(None));
        let lost = world_freeze(Err(()));
        let mixed = world_freeze::<()>(Ok(Some(torn)));
        assert_eq!(known.world(), Some(World07::Known(w5)));
        assert_eq!(unknown.world(), Some(World07::Unknown));
        assert_eq!(lost.no_commit(), Some(Reject::SceneStale));
        assert_eq!(mixed.no_commit(), Some(Reject::BlocksStale));
        assert!(mixed.world().is_none() && !mixed.committable());

        // publish: every forbidden branch
        let mut b = Backoff07::new();
        assert!(b.on_rebuild_started(7));
        let ok = PublishIn07 { built_for: Some(w5), ticket_epoch: 7, ticket_current: true, withdrawn: false };
        assert_eq!(publish_frozen(&known, &b, &ok), Publish07::Publish);
        assert_eq!(publish_frozen(&mixed, &b, &ok), Publish07::NoCommit(Reject::BlocksStale));
        assert_eq!(publish_frozen(&lost, &b, &ok), Publish07::NoCommit(Reject::SceneStale));
        assert_eq!(publish_frozen(&unknown, &b, &ok), Publish07::Drop(Reject::BindingUnchecked));
        assert_eq!(publish_frozen(&known, &b, &PublishIn07 { withdrawn: true, ..ok }), Publish07::Drop(Reject::BindingUnchecked));
        assert_eq!(publish_frozen(&known, &b, &PublishIn07 { ticket_current: false, ..ok }), Publish07::Drop(Reject::GenMismatch));
        assert_eq!(publish_frozen(&known, &b, &PublishIn07 { built_for: None, ..ok }), Publish07::Drop(Reject::BindingUnchecked));
        let w6 = SceneStamps07::single(6);
        assert_eq!(publish_frozen(&known, &b, &PublishIn07 { built_for: Some(w6), ..ok }), Publish07::Drop(Reject::GenMismatch));
        assert_eq!(publish_frozen(&known, &b, &PublishIn07 { built_for: Some(torn), ..ok }), Publish07::Drop(Reject::BlocksStale));
        assert_eq!(publish_frozen(&known, &b, &PublishIn07 { ticket_epoch: 8, ..ok }), Publish07::Drop(Reject::GenMismatch));
        b.on_revoke_accepted(8);
        assert_eq!(publish_frozen(&known, &b, &ok), Publish07::Drop(Reject::GenMismatch));
        assert_eq!(Publish07::Drop(Reject::GenMismatch).as_gate(), PublishGate07::KeepOld(Reject::GenMismatch));

        // single exit
        let f = FrameFacts07 {
            drawable: true,
            pair: Some(w5),
            rebuild: Rebuild07::Idle,
            revoked: false,
            encoded: false,
            table_live: true,
            table_current: true,
            dir_ok: true,
        };
        let caps = Caps07 { rt: true, budget: true, abi: true };
        let x = Extra07 { init: None, caps, canon_ok: true };
        let mut nb = Backoff07::new();
        let e = frame_exit(&known, &f, &x, &mut nb, false, |_| Decision07::Table);
        assert_eq!(e, Exit07 { outcome: Outcome07::Table, request_rebuild: false });
        // mixed first, even before no drawable; never a ticket request
        let e = frame_exit(&mixed, &FrameFacts07 { drawable: false, ..f }, &x, &mut nb, true, |_| Decision07::Table);
        assert_eq!(e, Exit07 { outcome: Outcome07::NoCommit(Reject::BlocksStale), request_rebuild: false });
        let e = frame_exit(&known, &FrameFacts07 { drawable: false, ..f }, &x, &mut nb, false, |_| Decision07::Table);
        assert_eq!(e.outcome, Outcome07::Abandon);
        // unknown world, no table, no capability -> A; no request without a known world / RT
        let e = frame_exit(&unknown, &f, &x, &mut nb, true, |_| Decision07::Table);
        assert_eq!(e, Exit07 { outcome: Outcome07::Original(Why07::NoTable), request_rebuild: false });
        let e = frame_exit(&known, &FrameFacts07 { pair: None, ..f }, &x, &mut nb, true, |_| Decision07::Table);
        assert_eq!(e, Exit07 { outcome: Outcome07::Original(Why07::NoTable), request_rebuild: true });
        let xr = Extra07 { caps: Caps07 { rt: false, ..caps }, ..x };
        let e = frame_exit(&known, &f, &xr, &mut nb, true, |_| Decision07::Table);
        assert_eq!(e, Exit07 { outcome: Outcome07::Original(Why07::RtOff), request_rebuild: false });
        // backoff ticks once per exit, also on NoCommit frames
        let mut rb = Backoff07::new();
        rb.on_revoke_accepted(2); // wait 2
        let e = frame_exit(&mixed, &f, &x, &mut rb, true, |_| Decision07::Table);
        assert!(!e.request_rebuild && rb.waiting());
        let e = frame_exit(&known, &FrameFacts07 { revoked: true, ..f }, &x, &mut rb, true, |_| Decision07::Table);
        assert_eq!(e, Exit07 { outcome: Outcome07::Original(Why07::NoTable), request_rebuild: true });
    }
    // R25 (written, not executed)
    #[test]
    fn r25_world_host_single_token() {
        let w5 = SceneStamps07::single(5);
        let known = world_host::<()>(Ok(World07::Known(w5)));
        let unknown = world_host::<()>(Ok(World07::Unknown));
        let err = world_host::<u8>(Err(1));
        assert_eq!(known, world_freeze::<()>(Ok(Some(w5))));
        assert_eq!(unknown, world_freeze::<()>(Ok(None)));
        assert_eq!(err.no_commit(), Some(Reject::SceneStale));
        // init through the same token
        assert_eq!(known.init(&w5), InitWorld07::Activate);
        assert_eq!(known.init(&SceneStamps07::single(6)), InitWorld07::DropOriginal(Reject::GenMismatch));
        assert_eq!(unknown.init(&w5), InitWorld07::DropOriginal(Reject::BindingUnchecked));
        assert_eq!(err.init(&w5), InitWorld07::NoCommit(Reject::SceneStale));
        // no table
        assert_eq!(err.no_table(false), Outcome07::NoCommit(Reject::SceneStale));
        assert_eq!(known.no_table(false), Outcome07::Abandon);
        assert_eq!(unknown.no_table(true), Outcome07::Original(Why07::NoTable));
        // rebuild permission and revoke-all
        let caps = Caps07 { rt: true, budget: true, abi: true };
        let mut b = Backoff07::new();
        assert!(known.may_rebuild(&b, caps));
        assert!(!unknown.may_rebuild(&b, caps) && !err.may_rebuild(&b, caps));
        assert!(!known.may_rebuild(&b, Caps07 { abi: false, ..caps }));
        assert!(b.on_rebuild_started(9));
        let pin = PublishIn07 { built_for: Some(w5), ticket_epoch: 9, ticket_current: true, withdrawn: false };
        assert_eq!(known.publish(&b, &pin), Publish07::Publish);
        assert_eq!(unknown.publish(&b, &pin), Publish07::Drop(Reject::BindingUnchecked));
        b.on_revoke_all();
        assert_eq!(b.inflight(), None);
        assert_eq!(known.publish(&b, &pin), Publish07::Drop(Reject::GenMismatch));
        while b.waiting() {
            b.tick();
        }
        assert!(!b.on_rebuild_started(9));
        assert!(b.on_rebuild_started(10));
    }

    // R26 (written, not executed)
    #[test]
    fn r26_cred_step_batch() {
        let w5 = SceneStamps07::single(5);
        let known = world_host::<()>(Ok(World07::Known(w5)));
        let unknown = world_host::<()>(Ok(World07::Unknown));
        let err = world_host::<u8>(Err(1));
        let caps = Caps07 { rt: true, budget: true, abi: true };
        let c1 = frame_cred(known, 1);
        let mut b = Backoff07::new();
        // refusal boundary
        assert_eq!(b.step(&frame_cred(err, 1), caps, true), BackoffOut07::Refuse(Refuse07::NoCommit(Reject::SceneStale)));
        assert_eq!(b.step(&frame_cred(unknown, 1), caps, true), BackoffOut07::Refuse(Refuse07::Unknown));
        assert_eq!(b.step(&c1, Caps07 { rt: false, ..caps }, true), BackoffOut07::Refuse(Refuse07::NoRt));
        assert_eq!(b.step(&c1, Caps07 { abi: false, ..caps }, true), BackoffOut07::Refuse(Refuse07::NoAbi));
        assert_eq!(b.step(&c1, caps, false), BackoffOut07::Idle);
        assert_eq!(b.step(&c1, caps, true), BackoffOut07::Request);
        // one tick per frame: wait 2 needs two new serials, not two calls
        b.on_revoke_accepted(1);
        assert_eq!(b.step(&c1, caps, true), BackoffOut07::Wait(2));
        assert_eq!(b.step(&c1, caps, true), BackoffOut07::Wait(2));
        let c2 = frame_cred(known, 2);
        assert_eq!(b.step(&c2, caps, true), BackoffOut07::Wait(1));
        assert_eq!(b.step(&c2, caps, true), BackoffOut07::Wait(1));
        let c3 = frame_cred(known, 3);
        assert_eq!(b.step(&c3, caps, true), BackoffOut07::Request);
        // J03: one batch, both directions, same world, same frame
        let mut day = b;
        let mut dusk = Backoff07::new();
        assert_eq!(dusk.step(&c3, caps, true), BackoffOut07::Request);
        let mut batch = batch_open(&c3).unwrap();
        assert!(batch_open(&frame_cred(unknown, 3)).is_none());
        assert!(batch.admit(0, &c3, &mut day, 11));
        assert!(!batch.admit(0, &c3, &mut day, 12)); // already in batch
        assert!(!batch.admit(1, &c2, &mut dusk, 12)); // other frame
        assert!(!batch.admit(1, &frame_cred(world_host::<()>(Ok(World07::Known(SceneStamps07::single(6)))), 3), &mut dusk, 12));
        assert!(batch.admit(1, &c3, &mut dusk, 12));
        assert_eq!(batch.built_for(), w5);
        assert_eq!((batch.admitted(0), batch.admitted(1)), (Some(11), Some(12)));
        assert_eq!(day.step(&frame_cred(known, 4), caps, true), BackoffOut07::InFlight(11));
        // a backoff not stepped this frame cannot join
        let mut fresh = Backoff07::new();
        let mut b4 = batch_open(&frame_cred(known, 4)).unwrap();
        assert!(!b4.admit(1, &frame_cred(known, 4), &mut fresh, 20));
        // day revoke does not kill dusk
        day.on_revoke_all();
        assert_eq!(dusk.inflight(), Some(12));
        let pin = PublishIn07 { built_for: Some(batch.built_for()), ticket_epoch: 12, ticket_current: true, withdrawn: false };
        assert_eq!(known.publish(&dusk, &pin), Publish07::Publish);
        // exit under the credential: NoCommit first, one step
        let f = FrameFacts07 {
            drawable: false,
            pair: Some(w5),
            rebuild: Rebuild07::Idle,
            revoked: false,
            encoded: false,
            table_live: true,
            table_current: true,
            dir_ok: true,
        };
        let x = Extra07 { init: None, caps, canon_ok: true };
        let mut eb = Backoff07::new();
        let (o, out) = frame_exit_cred(&frame_cred(err, 5), &f, &x, &mut eb, true, |_| Decision07::Table);
        assert_eq!(o, Outcome07::NoCommit(Reject::SceneStale));
        assert_eq!(out, BackoffOut07::Refuse(Refuse07::NoCommit(Reject::SceneStale)));
        let (o, out) = frame_exit_cred(&frame_cred(known, 6), &FrameFacts07 { drawable: true, ..f }, &x, &mut eb, true, |_| Decision07::Table);
        assert_eq!((o, out), (Outcome07::Table, BackoffOut07::Request));
    }

    // R27 (written, not executed)
    #[test]
    fn r27_budget_intent_period() {
        assert_eq!(parse_budget_mib("64"), BudgetArg07::Valid(64 << 20));
        assert_eq!(parse_budget_mib("064"), BudgetArg07::Valid(64 << 20));
        assert_eq!(parse_budget_mib(""), BudgetArg07::Invalid(BudgetBad07::Empty));
        assert_eq!(parse_budget_mib("0"), BudgetArg07::Invalid(BudgetBad07::Zero));
        assert_eq!(parse_budget_mib("-1"), BudgetArg07::Invalid(BudgetBad07::NotDigits));
        assert_eq!(parse_budget_mib("64M"), BudgetArg07::Invalid(BudgetBad07::NotDigits));
        assert_eq!(parse_budget_mib("4294967295"), BudgetArg07::Valid(u64::from(u32::MAX) << 20));
        assert_eq!(parse_budget_mib("4294967296"), BudgetArg07::Invalid(BudgetBad07::Overflow));
        assert_eq!(parse_budget_mib("99999999999999999999999"), BudgetArg07::Invalid(BudgetBad07::Overflow));
        assert_eq!(budget_arg(&[], None), BudgetArg07::Unset);
        assert_eq!(budget_arg(&["64"], None), BudgetArg07::Valid(64 << 20));
        assert_eq!(budget_arg(&[], Some("64")), BudgetArg07::Valid(64 << 20));
        assert_eq!(budget_arg(&["64", "64"], None), BudgetArg07::Invalid(BudgetBad07::Duplicate));
        assert_eq!(budget_arg(&["64"], Some("32")), BudgetArg07::Invalid(BudgetBad07::Conflict));
        assert_eq!(budget_arg(&["64"], Some("64")), BudgetArg07::Valid(64 << 20));
        assert_eq!(budget_arg(&["x"], Some("64")), BudgetArg07::Invalid(BudgetBad07::NotDigits));
        assert_eq!(budget_arg(&["64"], Some("")), BudgetArg07::Invalid(BudgetBad07::Empty));
        assert!(BudgetArg07::Unset.admits(false));
        assert!(BudgetArg07::Valid(1 << 20).admits(true) && !BudgetArg07::Valid(1 << 20).admits(false));
        assert!(!BudgetArg07::Invalid(BudgetBad07::Zero).admits(true));
        assert_eq!(BudgetArg07::Invalid(BudgetBad07::Zero).why(), Some(Why07::Budget));

        // intent kept through the wait, consumed once, cleared by cancel
        let known = world_host::<()>(Ok(World07::Known(SceneStamps07::single(5))));
        let caps = Caps07 { rt: true, budget: true, abi: true };
        let mut b = Backoff07::new();
        assert_eq!(b.step_intent(&frame_cred(known, 1), caps), BackoffOut07::Idle);
        b.on_revoke_all(); // cancel: wait 2, no intent
        b.want(); // resume right after
        assert_eq!(b.step_intent(&frame_cred(known, 2), caps), BackoffOut07::Wait(1));
        assert!(b.wants());
        assert_eq!(b.step_intent(&frame_cred(known, 3), caps), BackoffOut07::Request);
        assert!(b.on_rebuild_started(4));
        assert!(!b.wants());
        b.on_rebuild_finished(4, false); // failed: re-armed, waits again
        assert!(b.wants() && b.waiting());
        b.on_revoke_all(); // another cancel clears it
        assert!(!b.wants());

        // library period: sun.w bit test only
        let day = UniformSun::from_uniform([0.5, 0.7, 0.5, 1.0]);
        let dusk = UniformSun::from_uniform([0.5, 0.7, 0.5, 0.5]);
        assert_eq!(lib_period_ok(LIB_PERIOD_BOTH, dusk), Some(true));
        assert_eq!(lib_period_ok(LIB_PERIOD_DAY, day), Some(true));
        assert_eq!(lib_period_ok(LIB_PERIOD_DAY, dusk), Some(false));
        assert_eq!(lib_period_ok(LIB_PERIOD_DUSK, dusk), Some(true));
        assert_eq!(lib_period_ok(3, day), None);
    }

    // R28 (written, not executed)
    #[test]
    fn r28_bounded_retry_withdraw_merge_host() {
        let w5 = world_host::<()>(Ok(World07::Known(SceneStamps07::single(5))));
        let w6 = world_host::<()>(Ok(World07::Known(SceneStamps07::single(6))));
        let caps = Caps07 { rt: true, budget: true, abi: true };
        let mut b = Backoff07::new();
        let mut serial = 0u64;
        let mut next = |b: &mut Backoff07, wf: WorldFreeze07| {
            serial += 1;
            b.step_intent(&frame_cred(wf, serial), caps)
        };
        assert_eq!(next(&mut b, w5), BackoffOut07::Idle);
        b.want();
        let mut epoch = 0u32;
        // bounded: RETRY_LIMIT bare failures in one world -> exhausted
        for k in 1..=RETRY_LIMIT {
            while next(&mut b, w5) != BackoffOut07::Request {}
            epoch += 1;
            assert!(b.on_rebuild_started(epoch));
            b.on_rebuild_finished(epoch, false);
            assert_eq!(b.exhausted(), k == RETRY_LIMIT);
            assert_eq!(b.wants(), k < RETRY_LIMIT);
        }
        b.want(); // ignored while exhausted
        assert!(!b.wants());
        for _ in 0..80 {
            assert_eq!(next(&mut b, w5), BackoffOut07::Idle);
        }
        assert_eq!(b.step(&frame_cred(w5, 1000), caps, true), BackoffOut07::Idle);
        // a new world clears exhaustion; Refused stops at once
        let _ = next(&mut b, w6);
        assert!(!b.exhausted());
        b.want();
        while next(&mut b, w6) != BackoffOut07::Request {}
        epoch += 1;
        assert!(b.on_rebuild_started(epoch));
        b.on_rebuild_failed(epoch, Fail07::Refused);
        assert!(b.exhausted() && !b.wants());
        // late callback of an older ticket changes nothing
        b.on_rebuild_failed(epoch - 1, Fail07::Retry);
        assert!(b.exhausted() && !b.wants());

        // two-direction merge: day fault bit 0b10 withdraws only the user of that bit
        let mut day = Backoff07::new();
        let mut dusk = Backoff07::new();
        day.want();
        dusk.want();
        let mut set = FaultSet07::new();
        assert!(set.is_empty());
        set.add(0b10);
        assert_eq!(set.mask(), 0b10);
        assert!(day.apply_mask(0b11, set.mask()));
        assert!(!dusk.apply_mask(0b01, set.mask()));
        assert!(day.withdrawn() && !day.wants());
        day.want();
        assert!(!day.wants());
        assert_eq!(day.step(&frame_cred(w5, 1), caps, true), BackoffOut07::Idle);
        assert_eq!(dusk.step_intent(&frame_cred(w5, 1), caps), BackoffOut07::Request);
        // withdrawn while in flight: never published
        assert!(dusk.on_rebuild_started(7));
        dusk.withdraw();
        let pin = PublishIn07 { built_for: Some(SceneStamps07::single(5)), ticket_epoch: 7, ticket_current: true, withdrawn: false };
        assert_eq!(w5.publish(&dusk, &pin), Publish07::Drop(Reject::GenMismatch));
        dusk.on_rebuild_failed(7, Fail07::Retry); // late: ignored
        assert!(!dusk.wants());

        // host rule
        assert!(BudgetArg07::Unset.admits_on(Host07::Desktop, false));
        assert!(!BudgetArg07::Unset.admits_on(Host07::Ios, true));
        assert!(BudgetArg07::Valid(64 << 20).admits_on(Host07::Ios, true));
        assert!(!BudgetArg07::Valid(64 << 20).admits_on(Host07::Ios, false));
        assert!(!BudgetArg07::Invalid(BudgetBad07::Zero).admits_on(Host07::Desktop, true));
    }

    // R29 (written, not executed)
    #[test]
    fn r29_cap_fault_frame_stagger() {
        let w5 = world_host::<()>(Ok(World07::Known(SceneStamps07::single(5))));
        let w6 = world_host::<()>(Ok(World07::Known(SceneStamps07::single(6))));
        let caps = Caps07 { rt: true, budget: true, abi: true };
        // hard cap: after exhaustion no issue path opens in the same world
        let mut b = Backoff07::new();
        b.observe(&w5);
        let mut e = 0u32;
        for _ in 0..RETRY_LIMIT {
            while b.waiting() {
                b.tick();
            }
            e += 1;
            assert!(w5.rebuild_gate(&mut b, caps));
            assert!(b.on_rebuild_started(e));
            b.on_rebuild_finished(e, false);
        }
        assert!(b.exhausted());
        while b.waiting() {
            b.tick();
        }
        assert!(!b.may_request());
        assert!(!w5.may_rebuild(&b, caps));
        assert!(!w5.rebuild_gate(&mut b, caps));
        assert!(!b.on_rebuild_started(e + 1)); // no fourth ticket
        assert!(w6.rebuild_gate(&mut b, caps)); // a new world unlocks
        // issue gate needs the stream reservation
        let mut g = Backoff07::new();
        g.want();
        assert!(!issue_gate(&frame_cred(w5, 1), &mut g, caps, false));
        assert!(issue_gate(&frame_cred(w5, 2), &mut g, caps, true));

        // one merge per frame
        let c = frame_cred(w5, 7);
        let mut ff = FaultFrame07::open(&c);
        assert!(ff.add(0b100));
        let mut day = Backoff07::new();
        let mut dusk = Backoff07::new();
        assert!(!ff.apply(&c, 0b100, &mut day)); // not sealed yet
        assert_eq!(ff.seal(), 0b100);
        assert!(!ff.add(0b1)); // late fault waits for the next frame
        assert!(!ff.apply(&frame_cred(w5, 8), 0b100, &mut day)); // other frame
        assert!(ff.apply(&c, 0b110, &mut day));
        assert!(!ff.apply(&c, 0b011, &mut dusk));
        assert!(day.withdrawn() && !dusk.withdrawn());
        assert_eq!(ff.gate(Outcome07::Table), Outcome07::Table);
        let mut fu = FaultFrame07::open(&c);
        assert!(fu.add_unattributed());
        let _ = fu.seal();
        assert_eq!(fu.gate(Outcome07::Table), Outcome07::Original(Why07::NoTable));
        assert_eq!(fu.gate(Outcome07::NoCommit(Reject::SceneStale)), Outcome07::NoCommit(Reject::SceneStale));

        // pre-encode recheck
        assert_eq!(pre_encode(Outcome07::Table, 0b10, 0b10, false), Outcome07::Original(Why07::NoTable));
        assert_eq!(pre_encode(Outcome07::Table, 0b10, 0b10, true), Outcome07::Table);
        assert_eq!(pre_encode(Outcome07::Table, 0b01, 0b10, false), Outcome07::Table);

        // stagger
        assert_eq!(stagger_pick([true, true], [false, false], None), Some(0));
        assert_eq!(stagger_pick([true, true], [false, false], Some(0)), Some(1));
        assert_eq!(stagger_pick([true, true], [false, false], Some(1)), Some(0));
        assert_eq!(stagger_pick([true, true], [true, false], None), None);
        assert_eq!(stagger_pick([false, true], [false, false], Some(1)), Some(1));
        assert_eq!(stagger_pick([false, false], [false, false], None), None);
    }

    // R30 (written, not executed)
    #[test]
    fn r30_intake_pre_encode_budget_memory() {
        let w5 = world_host::<()>(Ok(World07::Known(SceneStamps07::single(5))));
        let unknown = world_host::<()>(Ok(World07::Unknown));
        let caps = Caps07 { rt: true, budget: true, abi: true };
        let c = frame_cred(w5, 3);
        let mut b = Backoff07::new();
        assert!(b.on_rebuild_started(9));
        let r = Receipt07 { snapshot: 5, epoch: 9, day: true, complete: true, within: true };
        assert_eq!(intake(&c, &b, true, &r), Intake07::Accept);
        assert_eq!(intake(&frame_cred(unknown, 3), &b, true, &r), Intake07::Refuse(Fail07::Retry));
        assert_eq!(intake(&c, &b, true, &Receipt07 { epoch: 8, ..r }), Intake07::Refuse(Fail07::Retry));
        assert_eq!(intake(&c, &b, true, &Receipt07 { epoch: 0, ..r }), Intake07::Refuse(Fail07::Retry));
        assert_eq!(intake(&c, &b, true, &Receipt07 { snapshot: 4, ..r }), Intake07::Refuse(Fail07::Retry));
        assert_eq!(intake(&c, &b, false, &r), Intake07::Refuse(Fail07::Refused));
        assert_eq!(intake(&c, &b, true, &Receipt07 { complete: false, ..r }), Intake07::Refuse(Fail07::Refused));
        assert_eq!(intake(&c, &b, true, &Receipt07 { within: false, ..r }), Intake07::Refuse(Fail07::Refused));

        // pre-encode on the intake's credential
        let mut ff = FaultFrame07::open(&c);
        assert_eq!(ff.pre_encode(&c, Outcome07::Table, 0, 0, false), Outcome07::Original(Why07::NoTable)); // not sealed
        assert!(ff.add(0b100));
        let _ = ff.seal();
        assert_eq!(ff.pre_encode(&c, Outcome07::Table, 0b001, 0, false), Outcome07::Table);
        assert_eq!(ff.pre_encode(&c, Outcome07::Table, 0b100, 0, false), Outcome07::Original(Why07::NoTable));
        assert_eq!(ff.pre_encode(&c, Outcome07::Table, 0b010, 0b010, false), Outcome07::Original(Why07::NoTable));
        assert_eq!(ff.pre_encode(&frame_cred(w5, 4), Outcome07::Table, 0b001, 0, false), Outcome07::Original(Why07::NoTable));
        assert_eq!(ff.pre_encode(&frame_cred(w5, 4), Outcome07::Table, 0b100, 0, true), Outcome07::Table);
        assert_eq!(
            ff.pre_encode(&c, Outcome07::NoCommit(Reject::SceneStale), 0b100, 0, false),
            Outcome07::NoCommit(Reject::SceneStale)
        );

        // one parser
        let a = |v: &[&str]| v.iter().map(|s| s.to_string()).collect::<Vec<String>>();
        assert_eq!(budget_from_args(&a(&[]), None), BudgetArg07::Unset);
        assert_eq!(budget_from_args(&a(&["--solar07-budget-mib=64"]), None), BudgetArg07::Valid(64 << 20));
        assert_eq!(budget_from_args(&a(&["--solar07-budget-mib", "64"]), None), BudgetArg07::Valid(64 << 20));
        assert_eq!(budget_from_args(&a(&["--solar07-budget-mib", "064"]), Some("64")), BudgetArg07::Valid(64 << 20));
        assert_eq!(budget_from_args(&a(&["--solar07-budget-mib"]), None), BudgetArg07::Invalid(BudgetBad07::Empty));
        assert_eq!(
            budget_from_args(&a(&["--solar07-budget-mib", "--solar07"]), None),
            BudgetArg07::Invalid(BudgetBad07::Empty)
        );
        assert_eq!(budget_from_args(&a(&["--solar07-budget-mib=+64"]), None), BudgetArg07::Invalid(BudgetBad07::NotDigits));
        assert_eq!(
            budget_from_args(&a(&["--solar07-budget-mib=64", "--solar07-budget-mib", "64"]), None),
            BudgetArg07::Invalid(BudgetBad07::Duplicate)
        );
        assert_eq!(budget_from_args(&a(&["--solar07-budget-mib=128"]), Some("64")), BudgetArg07::Invalid(BudgetBad07::Conflict));
        assert_eq!(budget_from_args(&a(&["--solar07-budget-mibX=1"]), None), BudgetArg07::Unset);
        assert_eq!(budget_from_args(&a(&[]), Some("0")), BudgetArg07::Invalid(BudgetBad07::Zero));

        // memory warning: no rebuild in this world
        let mut m = Backoff07::new();
        m.observe(&w5);
        assert!(m.on_rebuild_started(1));
        m.on_memory_warning();
        assert_eq!(m.inflight(), None);
        assert!(m.exhausted());
        m.want();
        assert!(!m.wants());
        while m.waiting() {
            m.tick();
        }
        assert!(!w5.rebuild_gate(&mut m, caps));
        let w6 = world_host::<()>(Ok(World07::Known(SceneStamps07::single(6))));
        assert!(w6.rebuild_gate(&mut m, caps));
    }
}
