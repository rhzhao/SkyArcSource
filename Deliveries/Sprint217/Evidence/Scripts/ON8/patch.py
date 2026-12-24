#!/usr/bin/env python3
"""ON8 · Sprint217 follow-up to FleetFix (static, not built).

apply(root) edits a PRIVATE copy on which FleetFix R1+R2 is already applied
(main thread: D/stock/fleetfix/second). Fixes the two AN7 blockers:

B1  An airframe whose own BLAS failed (global RT still fine) showed a
    clickable "场景光追与反射 · 已关闭"; one click / KeyR flipped the shared RT
    preference for Arc07 and Quad. Now the menu shows "本机型光追不可用" with
    no action, the RT action (menu and KeyR) keeps the preference and toasts
    the reason, and the HUD repaints on demand when the type state changes.
    The first transition per type state is logged (the scene-side FleetFix log
    is unreachable for normal clients because v.rays is filtered first).
B2  The raster district shadow cache is keyed by (192 m focus cell, time) but
    its casters were also culled by camera distance and visibility, which the
    key does not hold. Casters are now chosen by the light-box side planes
    alone (fully determined by the key). Cost only on cache rebuild frames.

Rollback without reverting: RT_LOCK_PER_TYPE (mod.rs) / DISTRICT_LIGHT_ONLY
(scene.rs) = false restores the FleetFix behaviour.
Every file must hash-match the post-FleetFix (R1+R2) text or the Build 217
ui.rs; anchors must match exactly once; writes are staged then renamed.
"""
import hashlib
import os
import sys

D = "/Volumes/SkyArcStorage/Diagnostics/Sprint217"
ALLOWED = [os.path.join(D, "stock", "fleetfix", "second"), os.path.join(D, "stock", "fleetfix", "secondc"), os.path.join(D, "jobs", "ON8")]
FORBIDDEN = [
    os.path.join(D, "stock", "frozen"),
    os.path.join(D, "frozen"),
    os.path.join(D, "phone217"),
    "/Volumes/SkyArcStorage/Workspace",
]
MARK = "ON8 B"
A = "graphics/src/apple/"
BASE = {
    # scene.rs / mod.rs: Build 217 + FleetFix R1+R2 (K/FleetFix/patch.py 391c549abd37).
    A + "scene.rs": "e956cddb5978ab891355b5f70245a5f36e0e4452b8f0c071d599f8b581ecf566",
    A + "mod.rs": "d0abb79ae60d8feed8f02c06a8f6657fefa50bdb8bdf17c15da0198537853576",
    # ui.rs: untouched by FleetFix, Build 217 (phone217/src.sha256).
    A + "ui.rs": "06d70efdeeb146c5617e4d0abe3d65352f5656cb1675ce0c65e8546e31e20a46",
}

# ------------------------------------------------------------- B1 · mod.rs
B1_MOD = [
    ("    quality: u8,\n    rt: bool,\n    fps: u32,\n",
     "    quality: u8,\n    rt: bool,\n"
     "    /// ON8 B1: global RT works but the selected type has no BLAS; the menu\n"
     "    /// row is locked and the shared preference is left alone.\n"
     "    rt_type_off: bool,\n    fps: u32,\n"),
    ("    fn message(&mut self, s: String) {\n",
     """    /// ON8 B1: live check for the flying Session (map/home have none).
    fn rt_type_off(&self) -> bool {
        self.session.as_ref().is_some_and(|s| {
            rt_type_blocked(
                self.gpu.supports_rt(),
                self.gpu.supports_rt_for(s.is_quad(), s.is_arc49()),
            )
        })
    }
    fn message(&mut self, s: String) {
"""),
    ("""            RT => {
                self.rt = !self.rt;
                if self.rt && !self.gpu.supports_rt() {
                    self.message("此环境暂不可用硬件光追".into())
                }
            }""",
     """            RT => {
                // ON8 B1: menu row and KeyR both land here.
                let blocked = self.rt_type_off();
                let (rt, note) = rt_request(self.rt, self.session.is_some(), self.gpu.ready(), blocked, self.gpu.supports_rt());
                self.rt = rt;
                if let Some(note) = note {
                    self.message(note.into())
                }
            }"""),
    ("        if let Some(s) = &mut self.session {\n            if fly {\n",
     "        let mut type_off = false;\n"
     "        if let Some(s) = &mut self.session {\n            if fly {\n"),
    ("            v.rays &= self.gpu.supports_rt_for(s.is_quad(), s.is_arc49());\n",
     """            v.rays &= self.gpu.supports_rt_for(s.is_quad(), s.is_arc49());
            // ON8 B1: log the refusal where the request is still live.
            type_off = rt_type_blocked(
                self.gpu.supports_rt(),
                self.gpu.supports_rt_for(s.is_quad(), s.is_arc49()),
            );
            if type_off && !self.ui.rt_type_off {
                let name = if s.is_quad() { "Quad" } else if s.is_arc49() { "Arc49" } else { "Arc07" };
                eprintln!("SkyArc A1 RT OFF while {name} selected • no BLAS for this type; preference kept");
            }
"""),
    ("""        if self.ui.rt != v.rays {
            self.ui.rt = v.rays;
            self.dirty = true
        }
""",
     """        if self.ui.rt != v.rays {
            self.ui.rt = v.rays;
            self.dirty = true
        }
        // ON8 B1: repaint the menu on demand when the type lock changes.
        if self.ui.rt_type_off != type_off {
            self.ui.rt_type_off = type_off;
            self.dirty = true
        }
"""),
]
B1_MOD_TAIL = '''
/// ON8 B1. true: an airframe without its own BLAS locks the RT switch and
/// keeps the shared preference. false: FleetFix behaviour (click flips it).
const RT_LOCK_PER_TYPE: bool = true;
const RT_TYPE_OFF: &str = "本机型光追不可用，已保留光追偏好";
const RT_ENV_OFF: &str = "此环境暂不可用硬件光追";

/// Global RT available, but this Session's type has no BLAS.
fn rt_type_blocked(global: bool, for_type: bool) -> bool {
    RT_LOCK_PER_TYPE && global && !for_type
}

/// New preference and optional toast for one RT action (menu or KeyR).
fn rt_request(pref: bool, flying: bool, ready: bool, blocked: bool, global: bool)
    -> (bool, Option<&'static str>) {
    if RT_LOCK_PER_TYPE && flying && !ready {
        return (pref, Some("正在加载机型，已保留光追偏好"));
    }
    rt_toggle(pref, blocked, global)
}

#[test]
fn loading_jet_must_not_flip_shared_preference() {
    for pref in [true, false] {
        assert_eq!(rt_request(pref, true, false, false, false).0, pref);
        assert_eq!(rt_request(pref, true, true, true, true), (pref, Some(RT_TYPE_OFF)));
        assert_eq!(rt_request(pref, true, true, false, true), (!pref, None));
        assert_eq!(rt_request(pref, false, false, false, false), rt_toggle(pref, false, false));
        assert_eq!(rt_request(pref, true, true, false, false), rt_toggle(pref, false, false));
    }
}

fn rt_toggle(pref: bool, blocked: bool, global: bool) -> (bool, Option<&'static str>) {
    if blocked {
        return (pref, Some(RT_TYPE_OFF));
    }
    let next = !pref;
    (next, (next && !global).then_some(RT_ENV_OFF))
}

#[test]
fn on8_rt_toggle_keeps_preference_for_a_type_without_blas() {
    // Negative: only Arc49 lacks a BLAS. Neither preference may flip.
    let blocked = rt_type_blocked(true, false);
    assert!(blocked);
    for pref in [true, false] {
        assert_eq!(rt_toggle(pref, blocked, true), (pref, Some(RT_TYPE_OFF)));
        // Repeated KeyR presses stay put too.
        let (once, _) = rt_toggle(pref, blocked, true);
        assert_eq!(rt_toggle(once, blocked, true).0, pref);
    }
    // Arc07/Quad with BLAS, and the global-off 217 path, keep the manual switch.
    assert!(!rt_type_blocked(true, true));
    assert!(!rt_type_blocked(false, false));
    assert_eq!(rt_toggle(true, false, true), (false, None));
    assert_eq!(rt_toggle(false, false, true), (true, None));
    assert_eq!(rt_toggle(true, false, false), (false, None));
    assert_eq!(rt_toggle(false, false, false), (true, Some(RT_ENV_OFF)));
}
'''

# -------------------------------------------------------------- B1 · ui.rs
B1_UI = [
    ("""                    action: None,
                }
            } else {
                Row::Item {
                    title: "场景光追与反射".into(),""",
     """                    action: None,
                }
            } else if s.rt_type_off {
                // ON8 B1: not clickable, the shared preference stays.
                Row::Item {
                    title: "本机型光追不可用".into(),
                    glyph: Glyph::Rays,
                    value: String::new(),
                    checked: false,
                    page: None,
                    action: None,
                }
            } else {
                Row::Item {
                    title: "场景光追与反射".into(),"""),
]
B1_UI_TAIL = '''
/// ON8 B1: a type without BLAS gets a locked row; others keep the switch.
#[cfg(test)]
#[test]
fn on8_rt_row_locks_when_the_type_has_no_blas() {
    let row = |quality, rt, rt_type_off| {
        let s = Ui { mode: 2, flyout: 4, quality, rt, rt_type_off, ..Ui::default() };
        let Row::Item { title, value, action, .. } = &pages(&s).2[3] else { panic!() };
        (title.clone(), value.clone(), *action)
    };
    // Negative: Arc49 failed, global RT fine. Nothing to click.
    for rt in [true, false] {
        assert_eq!(row(1, rt, true), ("本机型光追不可用".into(), String::new(), None));
        assert_eq!(row(2, rt, true).2, None);
    }
    assert_eq!(row(1, true, false), ("场景光追与反射".into(), "已开启".into(), Some(Action::RT)));
    assert_eq!(row(1, false, false), ("场景光追与反射".into(), "已关闭".into(), Some(Action::RT)));
    assert_eq!(row(0, false, true).0, "省电模式 · 光追已关闭");
}
'''

# ----------------------------------------------------------- B2 · scene.rs
B2_SCENE = [
    ("const FLEET_SINGLE_SOURCE: bool = true;\n",
     """const FLEET_SINGLE_SOURCE: bool = true;

/// ON8 B2. true: district shadow casters are chosen by the light-box side
/// planes only, which the (focus cell, time) cache key fully determines.
/// false: FleetFix/217 (also cut by camera distance and visibility, which
/// the key does not hold, so a cache hit could reuse a short caster set).
const DISTRICT_LIGHT_ONLY: bool = true;

/// Tile (camera-relative centre `c`) overlaps the district light box.
fn district_caster(sides: &[Vec4; 4], c: Vec3, radius: f32) -> bool {
    sides.iter().all(|side| side.dot(c.extend(1.)) >= -radius)
}
"""),
    ("""                subset(m, e, &m.scenery, |t| {
                    m.casters.contains(&t.far.start) && visible(&sides, t)
                });""",
     """                subset(m, e, &m.scenery, |t| {
                    m.casters.contains(&t.far.start)
                        && if DISTRICT_LIGHT_ONLY {
                            district_caster(&sides, t.center - s.p, t.radius)
                        } else {
                            visible(&sides, t)
                        }
                });"""),
]
B2_SCENE_TAIL = '''
/// ON8 B2 negative case (AN7, atlas150/01.z harbour group (0,1,-8)): Day,
/// visibility 3.5 km, same 192 m cell [4,-17], camera at 5600 m then 250 m.
#[test]
fn on8_district_casters_do_not_depend_on_the_camera() {
    let centre = Vec3::new(770.863, 34., -3316.382);
    let radius = 343.952;
    let cutoff: f32 = 3500. * 1.35;
    let mut picks = Vec::new();
    for h in [5600., 250.] {
        let p = Vec3::new(768., h, -3264.);
        let s = crate::session::Sample::map(p, 0.);
        let u = frame::make(Mat4::IDENTITY, Vec3::ZERO, &s, None, [64, 64], TimeOfDay::Day, 1, 0);
        let sides = planes(Mat4::from_cols_array(&u.district));
        let c = centre - p;
        // FleetFix/217 rule: light box AND camera range.
        let old = c.length_squared() <= (cutoff + radius).powi(2) && district_caster(&sides, c, radius);
        picks.push((([(p.x / 192.).round(), (p.z / 192.).round()]), old, district_caster(&sides, c, radius)));
    }
    // Same key, the old rule flips (stale cache hit), the new one does not.
    assert_eq!(picks[0].0, picks[1].0);
    assert_eq!((picks[0].1, picks[1].1), (false, true));
    assert_eq!((picks[0].2, picks[1].2), (true, true));
    // A tile outside the 4096 m light box is still dropped.
    let s = crate::session::Sample::map(Vec3::new(768., 250., -3264.), 0.);
    let u = frame::make(Mat4::IDENTITY, Vec3::ZERO, &s, None, [64, 64], TimeOfDay::Day, 1, 0);
    let sides = planes(Mat4::from_cols_array(&u.district));
    assert!(!district_caster(&sides, Vec3::new(9000., 0., 0.), radius));
}
'''

PLAN = [
    (A + "mod.rs", B1_MOD, B1_MOD_TAIL),
    (A + "ui.rs", B1_UI, B1_UI_TAIL),
    (A + "scene.rs", B2_SCENE, B2_SCENE_TAIL),
]


def _inside(path, base):
    base = os.path.realpath(base)
    return path == base or path.startswith(base + os.sep)


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def apply(root):
    root = os.path.realpath(root)
    if any(_inside(root, f) for f in FORBIDDEN) or not any(_inside(root, a) for a in ALLOWED):
        raise SystemExit(f"ON8 refused: {root} is not a private copy under {ALLOWED}")
    if not os.path.exists(os.path.join(root, ".fleetfix-applied")):
        raise SystemExit("ON8 refused: FleetFix R1+R2 must be applied first (.fleetfix-applied)")
    if os.path.exists(os.path.join(root, ".on8-applied")):
        raise SystemExit("ON8 refused: already applied here (.on8-applied)")
    files = {}
    for rel, edits, tail in PLAN:
        p = os.path.join(root, rel)
        if os.path.islink(p) or not os.path.isfile(p):
            raise SystemExit(f"ON8 refused: {rel} missing or a link")
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        if MARK in text:
            raise SystemExit(f"ON8 refused: {rel} already carries an ON8 edit")
        if _sha(text) != BASE[rel]:
            raise SystemExit(f"ON8 refused: {rel} is not Build 217 + FleetFix R1+R2")
        for old, new in edits:
            n = text.count(old)
            if n != 1:
                raise SystemExit(f"ON8 refused: anchor in {rel} matched {n}x: {old[:60]!r}")
            text = text.replace(old, new)
        files[rel] = text + tail
    staged = []
    for rel, text in files.items():
        p = os.path.join(root, rel)
        tmp = p + ".on8-tmp"
        with open(tmp, "x", encoding="utf-8") as fh:
            fh.write(text)
        staged.append((tmp, p))
    for tmp, p in staged:
        os.replace(tmp, p)
    with open(os.path.join(root, ".on8-applied"), "x") as fh:
        for rel, text in sorted(files.items()):
            fh.write(f"{_sha(text)}  {rel}\n")
    return {rel: _sha(t) for rel, t in files.items()}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch.py ROOT")
    print(apply(sys.argv[1]))
