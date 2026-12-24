#!/usr/bin/env python3
"""FleetFix · Build 217 R1/R2 minimal repair candidate (static, not built).

apply(root, parts=("R1", "R2")) edits a PRIVATE copy of the Build 217 tree.
Allowed roots: D/stock/fleetfix or D/jobs/FleetFix (and below).  The frozen
baseline D/stock/frozen, D/frozen, phone217 and the Workspace engine are refused.
Every touched file must hash-match the Build 217 baseline (= phone217/src.sha256)
and must not already carry a FleetFix marker; otherwise nothing is written.
All writes are staged and renamed only after every anchor matched exactly once.

R1 and R2 are independent: apply(root, ("R2",)) or ("R1",) for separate builds.
Switch back without reverting: set FLEET_SINGLE_SOURCE (scene.rs) or
ISOLATE_FLEET_FAILURE (trace.rs) to false; both restore the 217 behaviour.
"""
import hashlib
import os
import sys

D = "/Volumes/SkyArcStorage/Diagnostics/Sprint217"
ALLOWED = [os.path.join(D, "stock", "fleetfix"), os.path.join(D, "jobs", "FleetFix")]
FORBIDDEN = [
    os.path.join(D, "stock", "frozen"),
    os.path.join(D, "frozen"),
    os.path.join(D, "phone217"),
    "/Volumes/SkyArcStorage/Workspace",
]
MARK = "FleetFix R"
A = "graphics/src/apple/"
BASE = {
    A + "trace.rs": "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960",
    A + "scene.rs": "d924081efe9f4d96f5025d6e5e9f0636dac1ec459277310fe9da893e433489ff",
    A + "frame.rs": "bae864c9ff9201cdb143940667d56686dadbd5ba570f121f704dfe75f917567d",
    A + "render.rs": "ccead114c04f87e19a033b0d1ae3e91ecc4a10bfa5cc63381528f5c0127dab67",
    A + "mod.rs": "886bf48b18b3aed32b3ee099c16ba5be30277281b50268b0829c4523208904ab",
}

# ---------------------------------------------------------------- R2 · trace.rs
R2_TRACE = [
    # Switch + names, ahead of the Trace struct.
    ("pub(super) struct Trace {\n    rays: Rays,",
     """/// FleetFix R2. true: a failed optional airframe BLAS (slot >= 1, Arc49)
/// turns RT off only for that type and is logged; Arc07 (slot 0) and the
/// quad stay mandatory. false: exact Build 217 behaviour (any failure turns
/// all RT off; a missing slot falls back to slot 0).
pub(super) const ISOLATE_FLEET_FAILURE: bool = true;
const FLEET_NAMES: [&str; 2] = ["Arc07", "Arc49"];

pub(super) struct Trace {
    rays: Rays,"""),
    ("    jets: Vec<Vehicle>,\n    drone: Vehicle,\n}",
     "    // FleetFix R2: None = this type's BLAS failed; it never borrows another's.\n"
     "    jets: Vec<Option<Vehicle>>,\n    drone: Vehicle,\n}"),
    ("""    fn vehicle(&self, quad: bool, arc49: bool) -> &Vehicle {
        if quad {
            &self.drone
        } else {
            self.jets.get(usize::from(arc49)).unwrap_or(&self.jets[0])
        }
    }""",
     """    fn vehicle(&self, quad: bool, arc49: bool) -> Option<&Vehicle> {
        if quad {
            return Some(&self.drone);
        }
        let i = fleet_slot(self.jets.len(), |i| self.jets[i].is_some(), arc49)?;
        self.jets[i].as_ref()
    }
    /// FleetFix R2: this frame's own airframe type has a hardware BLAS.
    pub fn traces(&self, quad: bool, arc49: bool) -> bool {
        self.vehicle(quad, arc49).is_some()
    }"""),
    ("""        let plane = self.vehicle(quad, arc49);
        plane.rays.bind(enc, 6);""",
     """        // FleetFix R2: the scene turns RT off for a type without its own
        // BLAS, so None is unreachable there. Never bind a substitute.
        let Some(plane) = self.vehicle(quad, arc49) else {
            debug_assert!(false, "bind_for without this airframe's BLAS");
            return;
        };
        plane.rays.bind(enc, 6);"""),
    ("            self.vehicle(quad, arc49).rays.triangles() + 18,",
     "            self.vehicle(quad, arc49).map_or(0, |v| v.rays.triangles()) + 18,"),
    ("""        let jets = proxies
            .iter()
            .map(|proxy| Vehicle::new(d, q, gate, proxy))
            .collect::<Result<Vec<_>, _>>()?;""",
     """        let jets = keep_fleet(
            proxies.iter().map(|proxy| Vehicle::new(d, q, gate, proxy)),
            |i, reason| {
                let name = FLEET_NAMES.get(i).copied().unwrap_or("airframe");
                eprintln!("SkyArc A1 RT OFF for {name} only • {reason}");
            },
        )?;"""),
    # Pure helpers + tests, after Trace::finish_fleet's impl (before concatenate).
    ("fn concatenate<T: bytemuck::Pod>(",
     """/// FleetFix R2. Slot 0 (Arc07, the default) is mandatory: its failure keeps
/// the 217 result (whole RT off). A later slot that fails is reported through
/// `skipped` and left empty. Lazy: stops at the first mandatory failure.
fn keep_fleet<T>(
    built: impl IntoIterator<Item = Result<T, String>>,
    mut skipped: impl FnMut(usize, &str),
) -> Result<Vec<Option<T>>, String> {
    let mut out = Vec::new();
    for (i, r) in built.into_iter().enumerate() {
        match r {
            Ok(v) => out.push(Some(v)),
            Err(e) if ISOLATE_FLEET_FAILURE && i > 0 => {
                skipped(i, &e);
                out.push(None);
            }
            Err(e) => return Err(e),
        }
    }
    Ok(out)
}

/// FleetFix R2. The jet slot a frame may bind: its own type or nothing.
/// With the switch off this is the 217 lookup (missing slot -> slot 0).
fn fleet_slot(len: usize, has: impl Fn(usize) -> bool, arc49: bool) -> Option<usize> {
    let want = usize::from(arc49);
    if want < len && has(want) {
        return Some(want);
    }
    if !ISOLATE_FLEET_FAILURE && len > 0 && has(0) {
        return Some(0);
    }
    None
}

fn concatenate<T: bytemuck::Pod>("""),
]
R2_TRACE_TESTS = """
#[cfg(test)]
mod fleetfix_r2 {
    use super::{fleet_slot, keep_fleet};

    fn slots(built: &[bool]) -> impl Fn(bool) -> Option<usize> + '_ {
        move |arc49| fleet_slot(built.len(), |i| built[i], arc49)
    }

    #[test]
    fn injected_arc49_failure_keeps_arc07_and_records_the_reason() {
        let mut log = vec![];
        let built = vec![Ok(7u8), Err("vehicle material allocation".to_string())];
        let jets = keep_fleet(built, |i, r| log.push((i, r.to_string()))).unwrap();
        assert_eq!(jets, vec![Some(7), None]);
        assert_eq!(log, vec![(1, "vehicle material allocation".to_string())]);
    }

    #[test]
    fn arc07_failure_still_turns_all_rt_off_and_skips_arc49() {
        let mut tried = 0;
        let built = [Err::<u8, _>("a07".to_string()), Ok(49)].into_iter().inspect(|_| tried += 1);
        assert_eq!(keep_fleet(built, |_, _| panic!("not optional")), Err("a07".to_string()));
        assert_eq!(tried, 1, "stops before building Arc49, as the 217 collect did");
    }

    #[test]
    fn single_type_build_without_the_feature_is_unchanged() {
        assert_eq!(keep_fleet([Ok(7u8)], |_, _| unreachable!()), Ok(vec![Some(7)]));
    }

    #[test]
    fn arc49_never_binds_the_arc07_proxy() {
        let pick = slots(&[true, false]);
        assert_eq!(pick(false), Some(0));
        assert_eq!(pick(true), None);
        // Legacy finish() with one proxy: 217 bound slot 0 for Arc49.
        let legacy = slots(&[true]);
        assert_eq!(legacy(true), None);
    }

    /// The tour order 07 -> 49 -> 49 (Reset) -> Quad -> 07, with and without
    /// an injected Arc49 BLAS failure. Quad always uses the drone BLAS.
    #[test]
    fn aircraft_switch_sequence_rt_per_type() {
        let tour = [(false, false), (false, true), (false, true), (true, false), (false, false)];
        let traces = |built: &[bool], quad: bool, arc49: bool| {
            quad || fleet_slot(built.len(), |i| built[i], arc49).is_some()
        };
        let ok: Vec<_> = tour.iter().map(|&(q, a)| traces(&[true, true], q, a)).collect();
        assert_eq!(ok, [true; 5]);
        let failed: Vec<_> = tour.iter().map(|&(q, a)| traces(&[true, false], q, a)).collect();
        assert_eq!(failed, [true, false, false, true, true]);
        let slot: Vec<_> = tour.iter().filter(|t| !t.0)
            .map(|&(_, a)| fleet_slot(2, |_| true, a)).collect();
        assert_eq!(slot, [Some(0), Some(1), Some(1), Some(0)]);
    }
}
"""

# ---------------------------------------------------------------- R2 · scene.rs
R2_SCENE = [
    ("const FLEET: &[bool] = if cfg!(feature = \"arc49\") { &[false, true] } else { &[false] };",
     """const FLEET: &[bool] = if cfg!(feature = "arc49") { &[false, true] } else { &[false] };

/// FleetFix R2. RT for this frame needs the selected type's own BLAS. The
/// first refusal per process is logged with the type; the build log already
/// carries the failure reason ("RT OFF for Arc49 only").
fn rt_for_type(ok: bool, quad: bool, arc49: bool) -> bool {
    use std::sync::atomic::{AtomicBool, Ordering};
    static LOGGED: AtomicBool = AtomicBool::new(false);
    if !ok && !LOGGED.swap(true, Ordering::Relaxed) {
        let name = if quad { "Quad" } else if arc49 { "Arc49" } else { "Arc07" };
        eprintln!("SkyArc A1 RT OFF while {name} selected • no BLAS for this type");
    }
    ok
}"""),
    ("""            .filter(|_| v.rays && v.quality != 0 && !v.preview);
        let pipes = hardware.map_or(&self.raster, |(p, _)| p);""",
     """            .filter(|_| v.rays && v.quality != 0 && !v.preview)
            // FleetFix R2: without its own BLAS this type takes the regular
            // raster library, quality 0 (the RT-off path); D/N/clear-dusk
            // RT libraries are then excluded by their hardware argument.
            .filter(|rt| rt_for_type(rt.1.traces(quad, arc49), quad, arc49));
        let pipes = hardware.map_or(&self.raster, |(p, _)| p);"""),
    ("""    pub fn supports_rt(&self) -> bool {
        self.rt.is_some()
    }""",
     """    pub fn supports_rt(&self) -> bool {
        self.rt.is_some()
    }
    /// FleetFix R2: RT exists for this airframe type's own BLAS.
    pub fn supports_rt_for(&self, quad: bool, arc49: bool) -> bool {
        self.rt.as_ref().is_some_and(|rt| rt.1.traces(quad, arc49))
    }"""),
]
R2_RENDER = [
    ("""    pub fn supports_rt(&self) -> bool {
        !self.disable_rt && self.scene.as_ref().is_some_and(|s| s.supports_rt())
    }""",
     """    pub fn supports_rt(&self) -> bool {
        !self.disable_rt && self.scene.as_ref().is_some_and(|s| s.supports_rt())
    }
    /// FleetFix R2: per selected type, so the HUD shows RT off for a type
    /// whose own BLAS failed instead of claiming RT.
    pub fn supports_rt_for(&self, quad: bool, arc49: bool) -> bool {
        !self.disable_rt && self.scene.as_ref().is_some_and(|s| s.supports_rt_for(quad, arc49))
    }"""),
]
R2_MOD = [
    ("            v.pose = f;\n            v.camera = view;",
     "            v.pose = f;\n            v.camera = view;\n"
     "            // FleetFix R2: RT only with this type's own BLAS (HUD and frame agree).\n"
     "            v.rays &= self.gpu.supports_rt_for(s.is_quad(), s.is_arc49());"),
]

# ---------------------------------------------------------------- R1 (hardening)
R1_SCENE = [
    ("const FLEET: &[bool] = if cfg!(feature = \"arc49\") { &[false, true] } else { &[false] };",
     """const FLEET: &[bool] = if cfg!(feature = "arc49") { &[false, true] } else { &[false] };
/// FleetFix R1. true: the seat uniform (shader gate + BLAS choice) follows the
/// Session that already picks the raster mesh. false: Build 217 (pose.arc49).
const FLEET_SINGLE_SOURCE: bool = true;"""),
    ("        let mut u = frame::make(v.vp, eye, &s, session, t.size, time, quality, v.camera);\n",
     "        let mut u = frame::make(v.vp, eye, &s, session, t.size, time, quality, v.camera);\n"
     "        // FleetFix R1: mesh, shader gate and BLAS from one source (the Session).\n"
     "        if FLEET_SINGLE_SOURCE {\n"
     "            frame::follow_session(&mut u, s.arc49, arc49);\n"
     "        }\n"),
]
R1_FRAME = [
    ("// Compute this once. Rasterization, receivers and the CPU cache key must",
     """/// FleetFix R1. The raster fleet is chosen from the Session (map/preview:
/// Arc07). Force the seat uniform, which drives the shader gate and the BLAS
/// slot, to that type. Unreachable in 217 call paths; logged once if hit.
pub(super) fn follow_session(u: &mut Uniforms, pose_arc49: bool, session_arc49: bool) {
    if pose_arc49 == session_arc49 {
        return;
    }
    use std::sync::atomic::{AtomicBool, Ordering};
    static LOGGED: AtomicBool = AtomicBool::new(false);
    if !LOGGED.swap(true, Ordering::Relaxed) {
        eprintln!("SkyArc fleet source mismatch pose={pose_arc49} session={session_arc49}; using session");
    }
    let seat = sky_view::seat_for(session_arc49);
    u.seat[0] = seat.x;
    u.seat[1] = seat.y;
    u.seat[2] = seat.z;
}

#[test]
fn fleetfix_r1_seat_follows_the_session_type() {
    for (pose, session) in [(false, false), (true, true), (true, false), (false, true)] {
        let mut s = Sample::map(Vec3::ZERO, 1.);
        s.arc49 = pose;
        let mut u = make(Mat4::IDENTITY, Vec3::ZERO, &s, None, [64, 64], TimeOfDay::Day, 1, 0);
        // Build 217: the seat follows the pose alone.
        assert_eq!(u.seat[2] < -5., pose);
        let cabin = u.seat[3];
        follow_session(&mut u, pose, session);
        assert_eq!(u.seat[2] < -5., session);
        assert_eq!(u.seat[3], cabin);
        assert_eq!(u.mirror().seat[2], u.seat[2]);
    }
}

// Compute this once. Rasterization, receivers and the CPU cache key must"""),
]

PLAN = {
    "R2": [(A + "trace.rs", R2_TRACE, R2_TRACE_TESTS), (A + "scene.rs", R2_SCENE, ""),
           (A + "render.rs", R2_RENDER, ""), (A + "mod.rs", R2_MOD, "")],
    "R1": [(A + "scene.rs", R1_SCENE, ""), (A + "frame.rs", R1_FRAME, "")],
}


def _inside(path, base):
    base = os.path.realpath(base)
    return path == base or path.startswith(base + os.sep)


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def apply(root, parts=("R1", "R2")):
    root = os.path.realpath(root)
    if any(_inside(root, f) for f in FORBIDDEN) or not any(_inside(root, a) for a in ALLOWED):
        raise SystemExit(f"FleetFix refused: {root} is not a private copy under {ALLOWED}")
    parts = tuple(p for p in ("R1", "R2") if p in parts)
    if not parts:
        raise SystemExit("FleetFix refused: parts must name R1 and/or R2")
    if os.path.exists(os.path.join(root, ".fleetfix-applied")):
        raise SystemExit("FleetFix refused: already applied here (.fleetfix-applied)")
    files = {}
    for part in parts:
        for rel, edits, tail in PLAN[part]:
            if rel not in files:
                p = os.path.join(root, rel)
                if os.path.islink(p) or not os.path.isfile(p):
                    raise SystemExit(f"FleetFix refused: {rel} missing or a link")
                with open(p, encoding="utf-8") as fh:
                    text = fh.read()
                if MARK in text:
                    raise SystemExit(f"FleetFix refused: {rel} already carries a FleetFix edit")
                if _sha(text) != BASE[rel]:
                    raise SystemExit(f"FleetFix refused: {rel} is not the Build 217 baseline")
                files[rel] = text
            text = files[rel]
            for old, new in edits:
                n = text.count(old)
                if n != 1:
                    raise SystemExit(f"FleetFix refused: {part} anchor in {rel} matched {n}x: {old[:60]!r}")
                text = text.replace(old, new)
            files[rel] = text + tail
    staged = []
    for rel, text in files.items():
        p = os.path.join(root, rel)
        tmp = p + ".fleetfix-tmp"
        with open(tmp, "x", encoding="utf-8") as fh:
            fh.write(text)
        staged.append((tmp, p))
    for tmp, p in staged:
        os.replace(tmp, p)
    with open(os.path.join(root, ".fleetfix-applied"), "x") as fh:
        for rel, text in sorted(files.items()):
            fh.write(f"{_sha(text)}  {rel}  ({'+'.join(parts)})\n")
    return {rel: _sha(t) for rel, t in files.items()}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: patch.py ROOT [R1] [R2]")
    print(apply(sys.argv[1], tuple(sys.argv[2:]) or ("R1", "R2")))
