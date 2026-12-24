"""OWN11 · source-object building edit for an independent copy of D/isolateA.

apply(root) edits only graphics/src/world/revision.rs and graphics/src/world/kovik.rs.
- Unset SKYARC_DYN_OWN11: the legacy shell-box cut runs byte-for-byte as before.
- SKYARC_DYN_OWN11=1: every Remove/Move must resolve to a registered source instance
  (ASSETS). Faces are matched bit-exactly against the records re-decoded from the
  embedded packet; the shell and attachments by identity. The legacy box rule only
  runs as a diagnostic: any structural face or metadata it would still take, any
  missing, extra or wrong-detail face refuses the revision (caller keeps its scene).
Refuses masters, refuses unknown roots, refuses drifted or already patched sources.
Usage: python3 -B patch.py <D/owned11...>
"""
from pathlib import Path
import hashlib, os, sys

D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
EXPECT = {
    'graphics/src/world/revision.rs': '962f12fb694591b26b8987bbb371c56b0432184be63555f547c19bdddef478ec',
    'graphics/src/world/kovik.rs': 'cde4d77df228e95be7ed7cf68d790db2e350c4f46ab96deb013b01149290a9ff',
}

REV = []  # (old, new) pairs for revision.rs, each old must occur exactly once
KOV = []

REV.append(('''use super::{reflection::Shell, Mesh, Vertex};
use crate::period::TimeOfDay;
use glam::{Vec2, Vec3};
''', '''use super::{kovik, reflection::Shell, Mesh, Vertex};
use crate::period::TimeOfDay;
use glam::{Vec2, Vec3};
use std::collections::HashMap;
'''))

REV.append(('''    /// Shell nearest to `near`, for a manual pick from a screenshot.
    Nearest { near: Vec3 },
}
''', '''    /// Shell nearest to `near`, for a manual pick from a screenshot.
    Nearest { near: Vec3 },
    /// OWN11 · one registered source instance (see `ASSETS`), by ID.
    #[allow(dead_code)] // explicit entry; the DYN cases pick by shell
    Source { id: &'static str },
}
'''))

SOURCE_BLOCK = r'''
/// OWN11 · source-registered building instances.
///
/// Kovik packets carry no object ID per face: a record header is vertex
/// count, detail, material and colour. An instance is therefore one
/// contiguous record range of one embedded packet whose ownership was
/// proven offline (bench/render031/OWN11: spatial breaks at both ends, no
/// other structural record of any embedded source in the footprint, one
/// shell, no lamp, beacon or tree within 40 m). The whole instance is the
/// edit unit. Faces are matched bit-exactly against the re-decoded records
/// and their detail reach. The legacy box rule only runs as a diagnostic,
/// and anything it would still take refuses the revision.
pub(crate) struct SourceAsset {
    pub(crate) id: &'static str,
    packet: &'static str,
    first: u32,
    last: u32,
    /// FNV-1a 64 over the raw record bytes `first..=last`.
    record_fnv: u64,
    /// FNV-1a 64 over the sorted triangle keys (position, normal, paint bits).
    key_digest: u64,
    triangles: usize,
    /// Detail-0 triangles: the always-resident RT class.
    detail0: usize,
    /// Reflection shell centre, extent and axis, bit-exact as imported.
    shell: [u32; 8],
    /// Proven attachments, bit-exact xyzw. Empty: none exist.
    lamps: &'static [[u32; 4]],
    lights: &'static [[u32; 4]],
}
pub(crate) const ASSETS: &[SourceAsset] = &[SourceAsset {
    id: "K06-340",
    packet: "atlas152/06",
    first: 465_473,
    last: 467_098,
    record_fnv: 0x1229_0b54_ac5e_e058,
    key_digest: 0xe7e2_6d1b_468d_ebd9,
    triangles: 3245,
    detail0: 843,
    shell: [
        0x44e3_c982, 0x41f0_f379, 0xc524_9a39, 0x4087_faa3, 0x40fa_8635, 0x40fa_327b, 0x3d3e_1345, 0xbf7f_b966,
    ],
    lamps: &[],
    lights: &[],
}];
/// Opt-in switch. Unset keeps the legacy shell-box cut unchanged.
const SWITCH: &str = "SKYARC_DYN_OWN11";
const REACH: [f32; 4] = [f32::INFINITY, 2500., 5000., 10000.];
type Key = [u32; 30];

fn key(v: &[Vertex; 3]) -> Key {
    let mut k = [0u32; 30];
    let mut i = 0;
    for q in v {
        for x in q.p.iter().chain(&q.n).chain(&q.paint) {
            k[i] = x.to_bits();
            i += 1;
        }
    }
    k
}
fn shell_bits(s: &Shell) -> [u32; 8] {
    [s.center.x, s.center.y, s.center.z, s.extent.x, s.extent.y, s.extent.z, s.axis.x, s.axis.y].map(f32::to_bits)
}
fn fnv(mut h: u64, bytes: &[u8]) -> u64 {
    for &b in bytes {
        h = (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3);
    }
    h
}
fn digest(mut keys: Vec<Key>) -> u64 {
    keys.sort_unstable();
    keys.iter()
        .fold(0xcbf2_9ce4_8422_2325, |h, k| k.iter().fold(h, |h, x| fnv(h, &x.to_le_bytes())))
}
fn source_shell(city: &Mesh, id: &str) -> Option<usize> {
    let a = ASSETS.iter().find(|a| a.id == id)?;
    let mut hits = city.shells.iter().enumerate().filter(|(_, s)| shell_bits(s) == a.shell);
    let (i, _) = hits.next()?;
    hits.next().is_none().then_some(i)
}
struct Slot {
    reach: f32,
    taken: bool,
}
struct Source {
    asset: &'static SourceAsset,
    want: HashMap<Key, Slot>,
    /// Exact bounds of every manifest triangle's first vertex (prefilter).
    lo: Vec3,
    hi: Vec3,
    matched: usize,
    detail0: usize,
    over: usize,
    wrong_detail: usize,
    residual: usize,
    example: Option<String>,
}
impl Source {
    fn new(asset: &'static SourceAsset, tris: impl IntoIterator<Item = ([Vertex; 3], u8)>) -> Result<Self, String> {
        let mut want = HashMap::new();
        let (mut lo, mut hi) = (Vec3::splat(f32::INFINITY), Vec3::splat(f32::NEG_INFINITY));
        for (v, detail) in tris {
            let reach = *REACH
                .get(detail as usize)
                .ok_or_else(|| format!("{}: detail {detail} unknown; refusing", asset.id))?;
            let p = Vec3::from(v[0].p);
            lo = lo.min(p);
            hi = hi.max(p);
            if want.insert(key(&v), Slot { reach, taken: false }).is_some() {
                return Err(format!("{}: duplicate source triangle, ownership ambiguous; refusing", asset.id));
            }
        }
        Ok(Self { asset, want, lo, hi, matched: 0, detail0: 0, over: 0, wrong_detail: 0, residual: 0, example: None })
    }
    /// Re-decode the registered records and check them against the manifest.
    fn load(asset: &'static SourceAsset) -> Result<Self, String> {
        let (tris, h) = kovik::source_records(asset.packet, asset.first, asset.last)?;
        let d0 = tris.iter().filter(|t| t.detail == 0).count();
        let keys: Vec<Key> = tris.iter().map(|t| key(&t.v)).collect();
        let g = digest(keys);
        if h != asset.record_fnv || tris.len() != asset.triangles || d0 != asset.detail0 || g != asset.key_digest {
            return Err(format!(
                "{}: source records drifted (fnv {h:016x}, digest {g:016x}, {} triangles, {d0} detail 0); refusing",
                asset.id,
                tris.len()
            ));
        }
        Self::new(asset, tris.into_iter().map(|t| (t.v, t.detail)))
    }
    fn near(&self, p: Vec3) -> bool {
        p.cmpge(self.lo).all() && p.cmple(self.hi).all()
    }
}
/// OWN11 · resolve a picked shell to its registered instance. In source
/// mode an unregistered shell refuses the revision; there is no box fallback.
fn bind(city: &Mesh, label: &str, target: Target, index: usize, on: bool) -> Result<Option<Box<Source>>, String> {
    if !on && !matches!(target, Target::Source { .. }) {
        return Ok(None);
    }
    let bits = shell_bits(&city.shells[index]);
    let asset = ASSETS.iter().find(|a| a.shell == bits).ok_or_else(|| {
        format!(
            "{label}: shell {index} c={} has no registered source instance; refusing",
            v3(city.shells[index].center)
        )
    })?;
    if let Target::Source { id } = target {
        if id != asset.id {
            return Err(format!("{label}: shell {index} belongs to {} not {id}; refusing", asset.id));
        }
    }
    if city.shells.iter().filter(|s| shell_bits(s) == bits).count() != 1 {
        return Err(format!("{label}: the {} shell is not unique; refusing", asset.id));
    }
    Ok(Some(Box::new(Source::load(asset)?)))
}

struct Cut {
    label: &'static str,
    index: usize,
    b: OBox,
    by: Option<Vec3>,
    removed: usize,
    lo: Vec3,
    hi: Vec3,
    /// OWN11: `Some` edits exactly one registered source instance.
    src: Option<Box<Source>>,
}'''

REV.append(('''
struct Cut {
    label: &'static str,
    index: usize,
    b: OBox,
    by: Option<Vec3>,
    removed: usize,
    lo: Vec3,
    hi: Vec3,
}''', SOURCE_BLOCK))

REV.append(('''    shells_added: usize,
    notes: Vec<String>,
}
''', '''    shells_added: usize,
    notes: Vec<String>,
    /// OWN11: ownership problems found while editing; `finish` refuses.
    refuse: Vec<String>,
}
'''))

REV.append(('''                    .then(flat(b.1, near).total_cmp(&flat(a.1, near)))
            })
            .map(|(i, _)| i),
    }
}
''', '''                    .then(flat(b.1, near).total_cmp(&flat(a.1, near)))
            })
            .map(|(i, _)| i),
        Target::Source { id } => source_shell(city, id),
    }
}
'''))

REV.append(('''impl Revision {
    pub(crate) fn resolve(&self, city: &Mesh) -> Result<Plan, String> {
        let mut plan = Plan { id: self.id, ..Default::default() };
''', '''impl Revision {
    /// OWN11: `SKYARC_DYN_OWN11` unset runs the legacy shell-box cut. `1`
    /// requires every Remove and Move to resolve to a registered source
    /// instance, otherwise the revision is refused. Other values refuse.
    pub(crate) fn resolve(&self, city: &Mesh) -> Result<Plan, String> {
        let source = match std::env::var(SWITCH) {
            Err(std::env::VarError::NotPresent) => false,
            Ok(v) if v == "1" => true,
            Ok(v) => return Err(format!("{SWITCH}={v:?} is not understood; refusing")),
            Err(e) => return Err(format!("{SWITCH}: {e}; refusing")),
        };
        self.resolve_with(city, source)
    }
    pub(crate) fn resolve_with(&self, city: &Mesh, source: bool) -> Result<Plan, String> {
        let mut plan = Plan { id: self.id, ..Default::default() };
'''))

REV.append(('''                    let index = plan.claim(city, label, target)?;
                    let b = OBox::of(&city.shells[index]);
                    taken.push(b);
                    plan.cuts.push(Cut::new(label, index, b, None));
''', '''                    let index = plan.claim(city, label, target)?;
                    let src = bind(city, label, target, index, source)?;
                    let b = OBox::of(&city.shells[index]);
                    taken.push(b);
                    plan.cuts.push(Cut { src, ..Cut::new(label, index, b, None) });
'''))

REV.append(('''                    let index = plan.claim(city, label, target)?;
                    let b = OBox::of(&city.shells[index]);
                    let mut avoid = taken.clone();
''', '''                    let index = plan.claim(city, label, target)?;
                    let src = bind(city, label, target, index, source)?;
                    let b = OBox::of(&city.shells[index]);
                    let mut avoid = taken.clone();
'''))

REV.append(('''                    plan.cuts.push(Cut::new(label, index, b, Some(by)));
''', '''                    plan.cuts.push(Cut { src, ..Cut::new(label, index, b, Some(by)) });
'''))

REV.append(('''            removed: 0,
            lo: Vec3::splat(f32::INFINITY),
            hi: Vec3::splat(f32::NEG_INFINITY),
        }
''', '''            removed: 0,
            lo: Vec3::splat(f32::INFINITY),
            hi: Vec3::splat(f32::NEG_INFINITY),
            src: None,
        }
'''))

REV.append(('''    fn hit(&self, v: &[Vertex; 3]) -> Option<usize> {
        if !structural(&v[0]) {
            return None;
        }
        let p = v.map(|x| Vec3::from(x.p));
        let top = p[0].y.max(p[1].y).max(p[2].y);
        self.cuts.iter().position(|c| {
            top > c.b.bottom() + 1. && p.iter().all(|&q| c.b.holds(q, MARGIN, ABOVE))
        })
    }
''', '''    /// Source cuts first: bit-exact membership in the registered records,
    /// never a box. The legacy box rule then decides legacy cuts and, for a
    /// source cut, only counts what it would still take (refused in `finish`).
    fn hit(&mut self, m: &Mesh, t: usize, v: &[Vertex; 3]) -> Option<usize> {
        let p = v.map(|x| Vec3::from(x.p));
        let mut k = None;
        for (ci, c) in self.cuts.iter_mut().enumerate() {
            let Some(s) = c.src.as_deref_mut() else {
                continue;
            };
            if !s.near(p[0]) {
                continue;
            }
            let k = k.get_or_insert_with(|| key(v));
            match s.want.get_mut(&*k) {
                Some(slot) if !slot.taken => {
                    slot.taken = true;
                    let reach = slot.reach;
                    s.matched += 1;
                    if reach_of(m, 3 * t as u32) != reach {
                        s.wrong_detail += 1;
                    }
                    if reach == f32::INFINITY {
                        s.detail0 += 1;
                    }
                    return Some(ci);
                }
                Some(_) => s.over += 1,
                None => {}
            }
        }
        if !structural(&v[0]) {
            return None;
        }
        let top = p[0].y.max(p[1].y).max(p[2].y);
        let legacy = |b: &OBox| top > b.bottom() + 1. && p.iter().all(|&q| b.holds(q, MARGIN, ABOVE));
        let mut taken = None;
        for (ci, c) in self.cuts.iter_mut().enumerate() {
            if !legacy(&c.b) {
                continue;
            }
            match c.src.as_deref_mut() {
                None => {
                    if taken.is_none() {
                        taken = Some(ci);
                    }
                }
                Some(s) => {
                    s.residual += 1;
                    if s.example.is_none() {
                        s.example = Some(format!("{}|{}|{}", v3(p[0]), v3(p[1]), v3(p[2])));
                    }
                }
            }
        }
        taken
    }
'''))

REV.append(('''            let Some(ci) = self.hit(&v) else {
''', '''            let Some(ci) = self.hit(&m, t, &v) else {
'''))

REV.append(('''            match c.by {
                None => {
                    let before = city.shells.len() + city.screens.len();
''', '''            match (c.src.as_deref(), c.by) {
                (Some(s), by) => {
                    // OWN11: edit the registered shell and attachments by
                    // identity. Metadata the legacy box would have edited but
                    // which is not registered refuses the revision.
                    let a = s.asset;
                    let own = |x: &Shell| shell_bits(x) == a.shell;
                    let lamp = |l: &glam::Vec4| a.lamps.contains(&l.to_array().map(f32::to_bits));
                    let light = |l: &[f32; 4]| a.lights.contains(&l.map(f32::to_bits));
                    let foreign = city.shells.iter().filter(|x| inside(x.center) && !own(*x)).count()
                        + city.screens.iter().filter(|x| inside(x.center)).count()
                        + city.lamps.iter().filter(|l| inside(l.truncate()) && !lamp(*l)).count()
                        + city
                            .lights
                            .iter()
                            .filter(|l| inside(Vec3::new(l[0], l[1], l[2])) && !light(*l))
                            .count();
                    if foreign > 0 {
                        self.refuse.push(format!(
                            "{}: {foreign} unregistered shells, screens, lamps or beacons in the old footprint of {}",
                            c.label, a.id
                        ));
                    }
                    let (mut shells, mut lamps, mut lights) = (0, 0, 0);
                    match by {
                        None => {
                            let before = (city.shells.len(), city.lamps.len(), city.lights.len());
                            city.shells.retain(|x| !own(x));
                            city.lamps.retain(|l| !lamp(l));
                            city.lights.retain(|l| !light(l));
                            shells = before.0 - city.shells.len();
                            lamps = before.1 - city.lamps.len();
                            lights = before.2 - city.lights.len();
                            self.shells_removed += shells;
                        }
                        Some(by) => {
                            for x in city.shells.iter_mut() {
                                if own(&*x) {
                                    x.center += by;
                                    shells += 1;
                                }
                            }
                            for l in city.lamps.iter_mut() {
                                if lamp(&*l) {
                                    *l += by.extend(by.y);
                                    lamps += 1;
                                }
                            }
                            for l in city.lights.iter_mut() {
                                if light(&*l) {
                                    let q = Vec3::new(l[0], l[1], l[2]) + by;
                                    [l[0], l[1], l[2]] = q.to_array();
                                    lights += 1;
                                }
                            }
                            self.shells_moved += shells;
                        }
                    }
                    if shells != 1 || lamps != a.lamps.len() || lights != a.lights.len() {
                        self.refuse.push(format!(
                            "{}: {} attachments resolved shells {shells}/1 lamps {lamps}/{} beacons {lights}/{}",
                            c.label,
                            a.id,
                            a.lamps.len(),
                            a.lights.len()
                        ));
                    }
                    self.notes.push(format!(
                        "{},attach,{},{} shell#{},-,-,-,-,shells {shells} lamps {lamps} beacons {lights} foreign {foreign},-,-",
                        self.id, c.label, a.id, c.index
                    ));
                }
                (None, None) => {
                    let before = city.shells.len() + city.screens.len();
'''))

REV.append(('''                Some(by) => {
                    let (mut lamps, mut lights) = (0, 0);
''', '''                (None, Some(by)) => {
                    let (mut lamps, mut lights) = (0, 0);
'''))

REV.append(('''        let mut removed = 0;
        for c in &self.cuts {
            if c.removed == 0 {
''', '''        let mut removed = 0;
        for c in &self.cuts {
            let Some(s) = c.src.as_deref() else {
                continue;
            };
            let missing = s.want.values().filter(|x| !x.taken).count();
            if missing != 0
                || s.matched != s.asset.triangles
                || s.over != 0
                || s.wrong_detail != 0
                || s.residual != 0
                || s.detail0 != s.asset.detail0
            {
                return Err(format!(
                    "{}: source {} matched {}/{} (missing {missing}, over {}, wrong detail {}, detail 0 {}/{}), legacy residual {} e.g. {}; refusing",
                    c.label,
                    s.asset.id,
                    s.matched,
                    s.asset.triangles,
                    s.over,
                    s.wrong_detail,
                    s.detail0,
                    s.asset.detail0,
                    s.residual,
                    s.example.as_deref().unwrap_or("-")
                ));
            }
        }
        if !self.refuse.is_empty() {
            return Err(self.refuse.join("; "));
        }
        for c in &self.cuts {
            if c.removed == 0 {
'''))

REV.append(('''            ));
        }
        for t in &self.towers {
            let lo = Vec3::new(t.b.c.x - t.b.e.x - 0.6, t.base, t.b.c.z - t.b.e.z - 0.6);
''', '''            ));
        }
        for c in &self.cuts {
            if let Some(s) = c.src.as_deref() {
                let a = s.asset;
                lines.push(format!(
                    "{},source,{},{} rec {}..={},-,-,-,-,{},detail0 {} fnv {:016x},digest {:016x} residual 0",
                    self.id, c.label, a.id, a.first, a.last, s.matched, s.detail0, a.record_fnv, a.key_digest
                ));
            }
        }
        for t in &self.towers {
            let lo = Vec3::new(t.b.c.x - t.b.e.x - 0.6, t.base, t.b.c.z - t.b.e.z - 0.6);
'''))

TESTS = r'''        assert_eq!(m.casters, 0..12);
    }

    // OWN11 · building A at the origin plus a small kiosk. At x = 11.5 the
    // kiosk lies wholly inside A's shell margin, so the legacy box takes it.
    fn source_city(kiosk_at: f32) -> (Mesh, Mesh, Vec<([Vertex; 3], u8)>) {
        let mut city = Mesh::default();
        let mut page = Mesh::default();
        page.block(Vec3::ZERO, Vec3::new(20., 40., 20.), [0.5, 0.5, 0.5, 1.], 3.5);
        let own = page.indices.chunks_exact(3).map(|t| (corners(&page, t).unwrap(), 0)).collect();
        page.block(Vec3::new(kiosk_at, 0., 0.), Vec3::new(1.5, 4., 1.5), [0.2, 0.3, 0.4, 0.], 3.5);
        city.reflector(Vec3::new(0., 20., 0.), Vec3::new(20., 40., 20.), Vec3::X, [0.5, 0.5, 0.5, 1.]);
        page.cluster(0);
        page.casters = 0..page.indices.len() as u32;
        (city, page, own)
    }
    fn source_plan(city: &Mesh, own: Vec<([Vertex; 3], u8)>, by: Option<Vec3>) -> Plan {
        let asset: &'static SourceAsset = Box::leak(Box::new(SourceAsset {
            id: "test",
            packet: "-",
            first: 0,
            last: 0,
            record_fnv: 0,
            key_digest: 0,
            triangles: own.len(),
            detail0: own.len(),
            shell: shell_bits(&city.shells[0]),
            lamps: &[],
            lights: &[],
        }));
        let b = OBox::of(&city.shells[0]);
        let mut plan = Plan { id: 31, ..Default::default() };
        plan.cuts.push(Cut { src: Some(Box::new(Source::new(asset, own).unwrap())), ..Cut::new("s", 0, b, by) });
        plan
    }

    #[test]
    fn source_cut_takes_only_registered_faces_and_refuses_an_unattributed_neighbour() {
        // Legacy reference: the box rule takes A and the kiosk.
        let (city, legacy_page, _) = source_city(11.5);
        let legacy = Revision {
            id: 30,
            ops: vec![Op::Remove { label: "l", target: Target::Nearest { near: Vec3::ZERO } }],
        };
        let mut lp = legacy.resolve_with(&city, false).unwrap();
        assert_eq!(lp.page(legacy_page).indices.len(), 0);
        let (mut city, page, own) = source_city(11.5);
        assert_eq!(own.len(), 10);
        let mut plan = source_plan(&city, own, None);
        let left = plan.page(page);
        assert_eq!(left.indices.len(), 30, "the kiosk must survive");
        plan.base(&mut city);
        assert!(city.shells.is_empty());
        assert!(plan.extra().is_empty());
        let err = plan.finish().unwrap_err();
        assert!(err.contains("legacy residual 10"), "{err}");
    }

    #[test]
    fn source_move_carries_exact_faces_and_the_registered_shell() {
        let (mut city, page, own) = source_city(40.);
        let n = own.len();
        let by = Vec3::new(120., 1., 0.);
        let mut plan = source_plan(&city, own, Some(by));
        assert_eq!(plan.page(page).indices.len(), 30);
        plan.base(&mut city);
        assert_eq!(city.shells.len(), 1);
        assert_eq!(city.shells[0].center, Vec3::new(120., 21., 0.));
        let extra = plan.extra();
        assert_eq!(extra.len(), 1);
        assert_eq!(extra[0].indices.len(), 3 * n);
        assert!(extra[0].vertices.iter().all(|v| v.p[0] >= 109.99));
        let ledger = plan.finish().unwrap();
        assert_eq!((ledger.removed, ledger.added, ledger.moved, ledger.shells_moved), (n, n, n, 1));
        assert!(ledger.lines.iter().any(|l| l.contains(",source,s,test rec ")));
        assert!(ledger.lines.iter().any(|l| l.contains(",attach,s,test shell#0,")));
    }

    #[test]
    fn duplicates_and_extra_copies_refuse() {
        let (city, _, own) = source_city(40.);
        let twice: Vec<_> = own.iter().chain(&own).copied().collect();
        let asset: &'static SourceAsset = Box::leak(Box::new(SourceAsset {
            id: "twice",
            packet: "-",
            first: 0,
            last: 0,
            record_fnv: 0,
            key_digest: 0,
            triangles: twice.len(),
            detail0: twice.len(),
            shell: shell_bits(&city.shells[0]),
            lamps: &[],
            lights: &[],
        }));
        assert!(Source::new(asset, twice).is_err());
        // A second, bit-identical copy of A in another page.
        let (mut city, page, own) = source_city(40.);
        let (_, copy, _) = source_city(40.);
        let mut plan = source_plan(&city, own, None);
        let _ = plan.page(page);
        let _ = plan.page(copy);
        plan.base(&mut city);
        let err = plan.finish().unwrap_err();
        assert!(err.contains("over 10"), "{err}");
    }

    #[test]
    fn source_mode_refuses_unregistered_shells() {
        let (city, _) = two_buildings();
        let rev = Revision {
            id: 32,
            ops: vec![Op::Remove { label: "t", target: Target::Nearest { near: Vec3::ZERO } }],
        };
        let err = rev.resolve_with(&city, true).err().unwrap();
        assert!(err.contains("no registered source instance"), "{err}");
        assert!(rev.resolve_with(&city, false).is_ok());
        let by_id = Revision {
            id: 33,
            ops: vec![Op::Remove { label: "t", target: Target::Source { id: "K06-340" } }],
        };
        assert!(by_id.resolve_with(&city, false).is_err());
    }

    #[test]
    fn registered_k06_340_matches_its_offline_manifest() {
        for a in ASSETS {
            let s = Source::load(a).unwrap();
            assert_eq!(s.want.len(), a.triangles);
        }
        let s = Source::load(&ASSETS[0]).unwrap();
        // manifest.py bounds of every vertex: x 1813.93..1831.32, z -2637.83..-2628.77.
        assert!(s.lo.x >= 1813.9 && s.hi.x <= 1831.4 && s.lo.z >= -2637.9 && s.hi.z <= -2628.7);
    }
}
'''

REV.append(('''        assert_eq!(m.casters, 0..12);
    }
}
''', TESTS))

KOV.append(('''    assert!(grid.iter().all(|a| a[..2] == [2., 3.]));
}
''', '''    assert!(grid.iter().all(|a| a[..2] == [2., 3.]));
}

/// OWN11 · read-only decode of one contiguous record range of an embedded
/// district packet, with the vertex construction of `append_city` before
/// `Mesh::cluster` (which only rewrites detail tags to 3.5 afterwards).
/// The regular district load above is unchanged. Returns every emitted
/// triangle with its detail, and FNV-1a 64 of the raw record bytes.
pub(crate) struct SourceTriangle {
    pub(crate) v: [Vertex; 3],
    pub(crate) detail: u8,
}
pub(crate) fn source_records(packet: &str, first: u32, last: u32) -> Result<(Vec<SourceTriangle>, u64), String> {
    let bytes: &[u8] = match packet {
        "atlas152/06" => include_bytes!("../../assets/atlas152/06.z"),
        _ => return Err(format!("source packet {packet} is not registered; refusing")),
    };
    let mut city = Pack::open(bytes);
    if &city.next::<[u8; 8]>() != b"KOVIK005" {
        return Err(format!("source packet {packet}: unexpected magic; refusing"));
    }
    let [faces, _, _] = city.next::<[u32; 3]>();
    if first > last || last >= faces {
        return Err(format!("source packet {packet}: records {first}..={last} outside 0..{faces}; refusing"));
    }
    let fnv = |mut h: u64, bytes: &[u8]| {
        for &b in bytes {
            h = (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3);
        }
        h
    };
    let mut hash = 0xcbf2_9ce4_8422_2325u64;
    let mut out = Vec::new();
    for j in 0..=last {
        let head = city.next::<[u8; 6]>();
        let [n, detail, k, r, g, b] = head;
        if !(3..=4).contains(&n) || detail > 3 {
            return Err(format!("source packet {packet}: record {j} malformed; refusing"));
        }
        let mut q = [[0f32; 3]; 4];
        city.0
            .read_exact(bytemuck::cast_slice_mut(&mut q[..n as usize]))
            .map_err(|e| format!("source packet {packet}: {e}; refusing"))?;
        let ribbon = (24..=27).contains(&k);
        let [s, t, w] = if ribbon {
            city.next::<[f32; 3]>()
        } else {
            [0.; 3]
        };
        if j < first {
            continue;
        }
        let points = &q[..n as usize];
        hash = fnv(hash, &head[..]);
        hash = fnv(hash, bytemuck::cast_slice(points));
        if ribbon {
            hash = fnv(hash, bytemuck::cast_slice(&[s, t, w][..]));
        }
        let [r, g, b] = [r, g, b].map(|c| (c as f32 / 255.).powi(2));
        let part = [3.5, 3.51, 3.52, 3.53][detail as usize];
        let mut normal = [0.6, -0.8, 0.];
        if (54..=60).contains(&k) {
            let a = Vec3::from(points[0]);
            let ab = Vec3::from(points[1]) - a;
            let ac = Vec3::from(points[2]) - a;
            if let Some(unit) = ab.cross(ac).try_normalize() {
                normal = unit.to_array();
            }
        }
        let vs: Vec<Vertex> = points
            .iter()
            .enumerate()
            .map(|(i, &p)| {
                let paint = if ribbon {
                    [[s, s, t, t][i], [-0.5, 0.5, 0.5, -0.5][i] * w, w, k as f32]
                } else {
                    [r, g, b, k as f32]
                };
                Vertex { p, n: normal, paint, part }
            })
            .collect();
        out.push(SourceTriangle { v: [vs[0], vs[1], vs[2]], detail });
        if n == 4 {
            out.push(SourceTriangle { v: [vs[0], vs[2], vs[3]], detail });
        }
    }
    Ok((out, hash))
}
'''))


def transform(text, pairs, name):
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f'{name}: anchor occurs {n} times (drift or repeat): {old[:80]!r}')
        text = text.replace(old, new, 1)
    return text


def check_root(root):
    root = Path(root).resolve()
    trial = D / 'jobs' / 'OWN11'
    ok = (root.parent == D and root.name.startswith('owned11')) or trial in root.parents
    if not ok:
        raise SystemExit(f'refusing {root}: only D/owned11* (or a trial under D/jobs/OWN11)')
    return root


def apply(root):
    root = check_root(root)
    out = {}
    for rel, sha in EXPECT.items():
        p = root / rel
        raw = p.read_bytes()
        got = hashlib.sha256(raw).hexdigest()
        if got != sha:
            raise SystemExit(f'{rel}: sha256 {got} != isolateA {sha} (drifted or already patched)')
        text = raw.decode()
        out[p] = transform(text, REV if rel.endswith('revision.rs') else KOV, rel)
    for p, text in out.items():
        tmp = p.with_name(p.name + '.own11.tmp')
        tmp.write_text(text)
        os.replace(tmp, p)
    for p in out:
        print('patched', p, hashlib.sha256(p.read_bytes()).hexdigest())


if __name__ == '__main__':
    apply(sys.argv[1])
