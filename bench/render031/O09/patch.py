"""O09 · test-only evidence patch for a private clone of D/dynloop1 (D/dynextra09).

apply(root): root must be D/dynextra09 (or D/dynextra*), byte-identical to the
pinned dynloop1 sources. Refuses drifted anchors, a second application, and
any other directory (masters, dynloop1, dynlight*, Sprint217 archives).

Nothing changes unless an O09 variable is set; the original checks, the
mismatch-NNN raw dumps and every original CSV keep their exact behaviour.
Every addition is `#[cfg(all(test, target_os = "macos"))]` or inside the
already test-only `rebuild` module. No shader, pipeline, sampling, draw order
or default changes. Each switch is independent:

  SKYARC_DYN_EVIDENCE=1     per-draw evidence.csv + evdiff.csv (all equal checks)
  SKYARC_DYN_ARMS=solo,same,towers   arms inside scene A, in the given order
                            (implies EVIDENCE). solo = no second scene,
                            same = A' (same empty revision) resident, not drawn,
                            towers = B (rev towers) resident, not drawn.
  SKYARC_DYN_ARM_CYCLES=48  draws per arm, same 24-slot schedule as DYN_CYCLES
  SKYARC_DYN_DEEP=1         raw image/cloud/shadow/foliage/district/landing
                            (+depth) for A base frames (deep/) and for both
                            sides of every mismatch (implies EVIDENCE)
  SKYARC_DYN_KEEP_DEPTH=1   stores the main/mirror depth attachment instead of
                            DontCare so it can be read. Changes store traffic;
                            run only as its own arm, never mixed with the others.
"""
from pathlib import Path
import hashlib, os, sys

D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
APPLE = 'graphics/src/apple'
PINNED = {  # dynloop1 at O09 time (2026-12-19)
    'dyn_world.rs': 'b9445b1c2fef15fd71f2be9e718717188d0dfcd8edf29fa04a9ab44ff10a7bce',
    'scene.rs': '2b049d51a858ca81b092fb5995742c903f43ec7dcbcbfccd7e4b1b4a9fb1eedc',
    'ray.rs': 'c4c05614634834bdcc82fe0178ab1a110313324e75a01df6d76eeb4979a9664d',
    'trace.rs': '998211a662ea7fc7840a2c35ce052c98694ef8e7537d3f3b74f25b81dd3218cc',
}
MARK = 'O09:'


def once(text, a, b, where):
    n = text.count(a)
    if n != 1:
        raise SystemExit(f'O09 anchor drift in {where}: {n} matches for {a[:70]!r}')
    return text.replace(a, b)


# ---------------------------------------------------------------- ray.rs
RAY = [(
    '''    pub(super) fn triangles(&self) -> usize {
        self.triangles
    }
''',
    '''    pub(super) fn triangles(&self) -> usize {
        self.triangles
    }
    // O09: object identity of the bound acceleration structure (test only).
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn ident09(&self) -> usize {
        let r: &metal::AccelerationStructureRef = &self.structure;
        r as *const metal::AccelerationStructureRef as usize
    }
''')]

# ---------------------------------------------------------------- trace.rs
TRACE = [(
    '''    pub fn triangles(&self) -> usize {
        self.rays.triangles() + self.terrain.triangles()
    }
''',
    '''    pub fn triangles(&self) -> usize {
        self.rays.triangles() + self.terrain.triangles()
    }
    // O09: every structure and table `bind_for` can bind, by object identity.
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn ident09(&self) -> Vec<usize> {
        fn b(x: &metal::BufferRef) -> usize {
            x as *const metal::BufferRef as usize
        }
        let mut v = vec![self.rays.ident09(), self.terrain.ident09(), b(&self.surfaces)];
        for j in self.jets.iter().chain(std::iter::once(&self.drone)) {
            v.push(j.rays.ident09());
            v.push(b(&j.paint));
        }
        v
    }
''')]

# ---------------------------------------------------------------- scene.rs
SCENE = [(
    '''fn send(e: &Encoder, u: &Uniforms) {
    let data = bytemuck::bytes_of(u);
''',
    '''// O09: per-draw log of every Uniforms block bound (hash only). Disarmed
// (None) unless the offscreen DYN evidence run arms it around one draw.
#[cfg(all(test, target_os = "macos"))]
thread_local! {
    static SENT09: std::cell::RefCell<Option<Vec<u64>>> = std::cell::RefCell::new(None);
}
#[cfg(all(test, target_os = "macos"))]
fn sent09(arm: bool) -> Option<Vec<u64>> {
    SENT09.with(|x| std::mem::replace(&mut *x.borrow_mut(), if arm { Some(Vec::new()) } else { None }))
}
// O09: opt-in, test only. Keeps the main/mirror depth so it can be read back.
#[cfg(all(test, target_os = "macos"))]
fn keep_depth09() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("SKYARC_DYN_KEEP_DEPTH").is_some())
}
fn send(e: &Encoder, u: &Uniforms) {
    let data = bytemuck::bytes_of(u);
    #[cfg(all(test, target_os = "macos"))]
    SENT09.with(|x| {
        if let Some(v) = x.borrow_mut().as_mut() {
            let mut h = 0xcbf2_9ce4_8422_2325u64;
            for &b in data {
                h = (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3);
            }
            v.push(h);
        }
    });
'''), (
    '''        z.set_store_action(if color.is_some() {
            MTLStoreAction::DontCare''',
    '''        // O09: false outside tests and unless SKYARC_DYN_KEEP_DEPTH is set.
        #[cfg(all(test, target_os = "macos"))]
        let keep = keep_depth09();
        #[cfg(not(all(test, target_os = "macos")))]
        let keep = false;
        z.set_store_action(if color.is_some() && !keep {
            MTLStoreAction::DontCare''')]

# ---------------------------------------------------------------- dyn_world.rs
DYN = [
    # imports
    ('''    use metal::*;
    use std::{env, fs, io::Write, path::PathBuf, time::Instant};
''',
     '''    use metal::*;
    use objc::{class, msg_send, runtime::Object, sel, sel_impl};
    use std::{
        cell::{Cell, RefCell},
        env, fs,
        io::Write,
        path::PathBuf,
        time::Instant,
    };
'''),
    # Frame + evidence record
    ('''    struct Frame {
        color: Vec<u8>,
        mirror: Option<Vec<u8>>,
        district: Option<Vec<u8>>,
    }
''',
     '''    struct Frame {
        color: Vec<u8>,
        mirror: Option<Vec<u8>>,
        district: Option<Vec<u8>>,
        // O09: None unless SKYARC_DYN_EVIDENCE / ARMS / DEEP.
        ev: Option<Ev>,
        deep: Option<Vec<(&'static str, Vec<u8>)>>,
    }
    /// O09: non-intrusive per-draw evidence, read after the draw completed.
    struct Ev {
        draw: u64,
        ctx: String,
        reread: bool,
        image: u64,
        cloud: u64,
        depth: u64,
        shadow: u64,
        foliage: u64,
        district: u64,
        landing: u64,
        uni: Vec<u64>,
        view: u64,
        stream: u64,
        cell: u64,
        leaves: u64,
        lib: &'static str,
        res: u64,
        rt: u64,
        thermal: isize,
    }
    fn pt(x: &TextureRef) -> usize {
        x as *const TextureRef as usize
    }
    fn pb(x: &BufferRef) -> usize {
        x as *const BufferRef as usize
    }
    fn hash_words(v: &[u64]) -> u64 {
        hash(&v.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>())
    }
    fn hash_ptrs(v: &[usize]) -> u64 {
        hash_words(&v.iter().map(|&x| x as u64).collect::<Vec<u64>>())
    }
    /// O09: same blit as `read`, any bytes per pixel (depth 4, RGBA16F 8).
    fn read_px(d: &DeviceRef, q: &CommandQueueRef, t: &TextureRef, bpp: u64) -> Vec<u8> {
        let (w, h) = (t.width(), t.height());
        let n = w * h * bpp;
        let buf = d.new_buffer(n, MTLResourceOptions::StorageModeShared);
        objc::rc::autoreleasepool(|| {
            let cmd = q.new_command_buffer();
            let blit = cmd.new_blit_command_encoder();
            blit.copy_from_texture_to_buffer(
                t,
                0,
                0,
                MTLOrigin { x: 0, y: 0, z: 0 },
                MTLSize { width: w, height: h, depth: 1 },
                &buf,
                0,
                w * bpp,
                n,
                MTLBlitOption::None,
            );
            blit.end_encoding();
            cmd.commit();
            cmd.wait_until_completed();
            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
        });
        contents(&buf).to_vec()
    }
    fn thermal09() -> isize {
        // SAFETY: NSProcessInfo is always available; read-only property.
        unsafe {
            let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
            msg_send![info, thermalState]
        }
    }
    fn arms09() -> Vec<&'static str> {
        env::var("SKYARC_DYN_ARMS").map_or(vec![], |s| {
            s.split(',')
                .map(|x| match x.trim() {
                    "solo" => "solo",
                    "same" => "same",
                    "towers" => "towers",
                    other => panic!("SKYARC_DYN_ARMS: unknown arm {other:?} (solo, same, towers)"),
                })
                .collect()
        })
    }
'''),
    # Run fields
    ('''        ledger: fs::File,
        failures: Vec<String>,
    }
''',
     '''        ledger: fs::File,
        failures: Vec<String>,
        // O09 (all inert unless an O09 variable is set).
        ev_on: bool,
        deep_on: bool,
        ev_out: RefCell<Option<fs::File>>,
        evdiff: Option<fs::File>,
        arms_out: Option<fs::File>,
        draw: Cell<u64>,
        ctx: RefCell<String>,
    }
'''),
    # one(): arm the uniform log, time the draw
    ('''            s.settle_only(&self.d, &v);
            objc::rc::autoreleasepool(|| {
                let cmd = self.q.new_command_buffer();
                s.encode(&self.d, cmd, &self.t, &v, Some(&session), true);
''',
     '''            s.settle_only(&self.d, &v);
            if self.ev_on {
                let _ = super::super::sent09(true);
            }
            let started = Instant::now();
            objc::rc::autoreleasepool(|| {
                let cmd = self.q.new_command_buffer();
                s.encode(&self.d, cmd, &self.t, &v, Some(&session), true);
'''),
    # one(): build the frame, then collect evidence
    ('''            let direct = period <= 1;
            Frame {
                color: read(&self.d, &self.q, &self.t.color),
                mirror: s.planar_encoded.then(|| read(&self.d, &self.q, &self.t.mirror)),
                district: (!self.rays && direct).then(|| read(&self.d, &self.q, &s.district)),
            }
        }
''',
     '''            let ms = started.elapsed().as_secs_f64() * 1e3;
            let sent = if self.ev_on { super::super::sent09(false) } else { None };
            let direct = period <= 1;
            let mut frame = Frame {
                color: read(&self.d, &self.q, &self.t.color),
                mirror: s.planar_encoded.then(|| read(&self.d, &self.q, &self.t.mirror)),
                district: (!self.rays && direct).then(|| read(&self.d, &self.q, &s.district)),
                ev: None,
                deep: None,
            };
            if self.ev_on {
                self.evidence(s, &v, i, flip, ms, sent.unwrap_or_default(), &mut frame);
            }
            frame
        }
        /// O09: everything here reads state after the draw completed; it never
        /// encodes into the measured command buffer or changes Scene state.
        #[allow(clippy::too_many_arguments)]
        fn evidence(&self, s: &Scene, v: &View, i: usize, flip: bool, ms: f64, uni: Vec<u64>, f: &mut Frame) {
            let n = self.draw.get();
            self.draw.set(n + 1);
            let ctx = self.ctx.borrow().clone();
            let (d, q, t) = (&self.d, &self.q, &self.t);
            // Same completed texture, second readback: separates readback or
            // synchronisation faults from rendering differences.
            let color2 = read(d, q, &t.color);
            let color_ok = color2 == f.color;
            if !color_ok {
                fs::write(self.out.join(format!("reread-{n:05}-color-1.bgra")), &f.color).unwrap();
                fs::write(self.out.join(format!("reread-{n:05}-color-2.bgra")), &color2).unwrap();
            }
            let mirror_ok = match &f.mirror {
                Some(m) => {
                    let m2 = read(d, q, &t.mirror);
                    let ok = m2 == *m;
                    if !ok {
                        fs::write(self.out.join(format!("reread-{n:05}-mirror-1.bgra")), m).unwrap();
                        fs::write(self.out.join(format!("reread-{n:05}-mirror-2.bgra")), &m2).unwrap();
                    }
                    ok
                }
                None => true,
            };
            let image = read_px(d, q, &t.image, 4);
            let cloud = read_px(d, q, &t.cloud, 8);
            let shadow = read_px(d, q, &s.shadow, 4);
            let foliage = read_px(d, q, &s.foliage, 4);
            let district = read_px(d, q, &s.district, 4);
            let landing = s.landing_depth.as_deref().map(|x| read_px(d, q, x, 4));
            let depth = super::super::keep_depth09().then(|| read_px(d, q, &t.depth, 4));
            let opt = |x: &Option<Vec<u8>>| x.as_deref().map_or(0, hash);
            // Streaming set: tile id, geometry identity, length, tree flag.
            let mut keys: Vec<[u64; 4]> = s
                .stream
                .active
                .iter()
                .map(|(id, g)| [*id as u64, pb(&g.v) as u64, u64::from(g.len), u64::from(g.has_trees())])
                .collect();
            keys.sort_unstable();
            let stream = hash_words(&keys.concat());
            let cell = hash(format!("{:?}", s.cell).as_bytes());
            let leaves = s.leaves.as_ref().map_or(0, |k| {
                let mut h = H(0x09);
                h.eat(&k.center.map(f32::to_bits).map(u32::to_le_bytes).concat());
                h.eat(&[u8::from(k.specialized), u8::from(k.clear)]);
                h.eat(format!("{:?}", k.time).as_bytes());
                h.eat(&k.tiles.map(u64::to_le_bytes).concat());
                h.0
            });
            // Derived from the shadow key the draw itself wrote (direct sun).
            let hw = self.rays && s.rt.is_some();
            let lib = s.leaves.as_ref().map_or("-", |k| {
                if k.clear {
                    "clear_dusk"
                } else if k.specialized {
                    "daylight"
                } else if hw {
                    "hardware"
                } else {
                    "raster"
                }
            });
            let mut res = vec![
                pt(&t.color), pt(&t.image), pt(&t.mirror), pt(&t.depth), pt(&t.cloud),
                pt(&s.shadow), pt(&s.foliage), pt(&s.district),
                pb(s.inputs.blocks_buffer()), pb(&s.land.v),
            ];
            res.extend(s.landing_depth.as_deref().map(pt));
            res.extend(s.city.iter().map(|g| pb(&g.v)));
            res.extend(s.beacons.as_deref().map(pb));
            let rt_ids = s.rt.as_ref().map(|(_, tr)| tr.ident09()).unwrap_or_default();
            let mut vh = H(0x0909);
            vh.eat(&v.vp.to_cols_array().map(f32::to_bits).map(u32::to_le_bytes).concat());
            vh.eat(&v.eye.to_array().map(f32::to_bits).map(u32::to_le_bytes).concat());
            vh.eat(&v.pose.p.to_array().map(f32::to_bits).map(u32::to_le_bytes).concat());
            vh.eat(&v.pose.q.to_array().map(f32::to_bits).map(u32::to_le_bytes).concat());
            vh.eat(&[v.period, u8::from(flip), u8::from(v.rays)]);
            let ev = Ev {
                draw: n,
                ctx: ctx.clone(),
                reread: color_ok && mirror_ok,
                image: hash(&image),
                cloud: hash(&cloud),
                depth: opt(&depth),
                shadow: hash(&shadow),
                foliage: hash(&foliage),
                district: hash(&district),
                landing: opt(&landing),
                view: vh.0,
                stream,
                cell,
                leaves,
                lib,
                res: hash_ptrs(&res),
                rt: hash_ptrs(&rt_ids),
                thermal: thermal09(),
                uni,
            };
            if let Some(w) = self.ev_out.borrow_mut().as_mut() {
                writeln!(
                    w,
                    "{n},{ctx},{i},{},{flip},{ms:.3},{:016x},{color_ok},{},{mirror_ok},{:016x},{:016x},{:016x},{:016x},{:016x},{:016x},{:016x},{},{:016x},{},{:016x},{},{:016x},{:016x},{:016x},{lib},{},{},{:016x},{:016x},{},{},{}",
                    SHOTS[i].0,
                    hash(&f.color),
                    f.mirror.as_deref().map_or("-".into(), |m| format!("{:016x}", hash(m))),
                    ev.image, ev.cloud, ev.depth, ev.shadow, ev.foliage, ev.district, ev.landing,
                    ev.uni.len(),
                    hash_words(&ev.uni),
                    ev.uni.iter().map(|x| format!("{:08x}", x >> 32)).collect::<Vec<_>>().join(";"),
                    ev.view,
                    keys.len(),
                    ev.stream, ev.cell, ev.leaves,
                    s.planar_encoded,
                    s.sea_hidden,
                    ev.res, ev.rt,
                    rt_ids.len(),
                    ev.thermal,
                    self.d.current_allocated_size() >> 20,
                )
                .unwrap();
            }
            if self.deep_on {
                let mut kinds = vec![
                    ("image", image), ("cloud", cloud), ("shadow", shadow),
                    ("foliage", foliage), ("district", district),
                ];
                if let Some(x) = landing {
                    kinds.push(("landing", x));
                }
                if let Some(x) = depth {
                    kinds.push(("depth", x));
                }
                // Only the base shots the loop schedule compares against (0 1 3 4 5 6).
                if ctx == "A-base" && matches!(i, 0 | 1 | 3 | 4 | 5 | 6) {
                    for (k, b) in &kinds {
                        fs::write(self.out.join(format!("deep/A-base-{i:02}-{k}.raw")), b).unwrap();
                    }
                } else if !ctx.ends_with("-base") {
                    f.deep = Some(kinds);
                }
            }
            f.ev = Some(ev);
        }
'''),
    # compare(): evidence diff for every equal check, deep dump on mismatch
    ('''            if same && !pass {
''',
     '''            if same && self.ev_on {
                if let (Some(x), Some(y), Some(w)) = (&a.ev, &b.ev, self.evdiff.as_mut()) {
                    let eq = |p: u64, q: u64| if p == q { "=" } else { "x" };
                    let tail = x.uni.ends_with(&y.uni) || y.uni.ends_with(&x.uni);
                    writeln!(
                        w,
                        "{check},{shot},{n},{pass},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
                        x.draw, x.ctx, y.draw, y.ctx,
                        x.reread && y.reread,
                        eq(x.image, y.image), eq(x.cloud, y.cloud), eq(x.depth, y.depth),
                        eq(x.shadow, y.shadow), eq(x.foliage, y.foliage), eq(x.district, y.district),
                        eq(x.landing, y.landing),
                        eq(hash_words(&x.uni), hash_words(&y.uni)), if tail { "=" } else { "x" },
                        eq(x.view, y.view), eq(x.stream, y.stream), eq(x.cell, y.cell), eq(x.leaves, y.leaves),
                        x.lib, y.lib, eq(x.res, y.res), eq(x.rt, y.rt), x.thermal, y.thermal,
                    )
                    .unwrap();
                }
            }
            if same && !pass {
'''),
    ('''                eprintln!("{tag} check={check} shot={shot} bounds={bbox}");''',
     '''                // O09: raw stage buffers (only with SKYARC_DYN_DEEP). The base side
                // of a loop or arm pair is deep/A-base-<shot index>-<kind>.raw.
                for (suffix, point) in [("A", a), ("B", b)] {
                    for (k, bytes) in point.deep.iter().flatten() {
                        fs::write(self.out.join(format!("{tag}-{suffix}-{k}.raw")), bytes).unwrap();
                    }
                }
                eprintln!("{tag} check={check} shot={shot} bounds={bbox}");'''),
    # repeats(): label each draw
    ('''                let name=format!("{tag}-{:03}",i);
''',
     '''                let name=format!("{tag}-{:03}",i);
                *self.ctx.borrow_mut() = name.clone();
'''),
    # cycle + arms, placed before scene()
    ('''        fn scene(
''',
     '''        /// O09: the `repeats` schedule with an explicit count.
        fn cycle(&mut self, scene: &mut Scene, base: &[Frame], tag: &str, count: u32) {
            for i in 0..count {
                let k = match i % 24 { 6 => 1, 7 => 6, 14 => 3, 15 => 4, 16 => 5, _ => 0 };
                if i % 24 == 12 {
                    scene.invalidate_shadows();
                }
                let name = format!("{tag}-{i:03}");
                *self.ctx.borrow_mut() = name.clone();
                let trial = self.one(scene, k);
                self.compare(&name, SHOTS[k].0, &base[k], &trial, true);
            }
        }
        /// O09: single-variable arms on scene A. The resident scene is built
        /// through the same path as the original overlap and never drawn.
        fn arms(&mut self, s: &mut Scene, base: &[Frame], spec: &[&'static str]) {
            if spec.is_empty() {
                return;
            }
            let count = env::var("SKYARC_DYN_ARM_CYCLES").ok().map_or(48, |x| x.parse::<u32>().unwrap());
            let a_stamp = stamp(s).0;
            let a_rt = s.rt.as_ref().map(|(_, tr)| tr.ident09()).unwrap_or_default();
            for (n, &arm) in spec.iter().enumerate() {
                let tag = format!("arm{n}-{arm}");
                let before = self.d.current_allocated_size() >> 20;
                let first_fail = self.failures.len();
                let (rev, built) = match arm {
                    "same" => {
                        let id = 20 + n as u64;
                        (id, Some(Scene::build_world(&self.d, &self.q, Default::default(), Some(&revision(Case::Baseline, id)))))
                    }
                    "towers" => {
                        let id = 40 + n as u64;
                        (id, Some(Scene::build_world(&self.d, &self.q, Default::default(), Some(&revision(Case::Towers, id)))))
                    }
                    _ => (0, None),
                };
                let other = match built {
                    None => None,
                    Some(Ok(o)) => Some(o),
                    Some(Err(e)) => {
                        self.failures.push(format!("{tag}: build failed: {e}"));
                        continue;
                    }
                };
                let peak = self.d.current_allocated_size() >> 20;
                let (o_stamp, o_rt) = other.as_ref().map_or((0, vec![]), |o| {
                    (stamp(o).0, o.rt.as_ref().map(|(_, tr)| tr.ident09()).unwrap_or_default())
                });
                let shared = o_rt.iter().filter(|p| a_rt.contains(p)).count();
                let first_draw = self.draw.get();
                self.cycle(s, base, &tag, count);
                let last_draw = self.draw.get();
                let a_after = stamp(s).0;
                drop(other);
                let after = self.d.current_allocated_size() >> 20;
                let fails = self.failures.len() - first_fail;
                if let Some(w) = self.arms_out.as_mut() {
                    writeln!(
                        w,
                        "{n},{arm},{rev},{count},{first_draw},{last_draw},{fails},{a_stamp:016x},{o_stamp:016x},{},{a_after:016x},{},{},{shared},{before},{peak},{after}",
                        arm == "same" && o_stamp == a_stamp,
                        a_rt.len(),
                        o_rt.len(),
                    )
                    .unwrap();
                }
                if arm == "same" && o_stamp != a_stamp {
                    self.failures.push(format!("{tag}: resident A' stamp {o_stamp:016x} != A {a_stamp:016x}"));
                }
                if a_after != a_stamp {
                    self.failures.push(format!("{tag}: A snapshot changed during the arm"));
                }
                if shared != 0 {
                    self.failures.push(format!("{tag}: resident scene shares {shared} RT objects with A"));
                }
            }
        }
        fn scene(
'''),
    # scene(): label base and extra draws
    ('''            let frames: Vec<Frame> = (0..SHOTS.len()).map(|i| self.one(&mut s, i)).collect();
''',
     '''            *self.ctx.borrow_mut() = format!("{label}-base");
            let frames: Vec<Frame> = (0..SHOTS.len()).map(|i| self.one(&mut s, i)).collect();
            *self.ctx.borrow_mut() = format!("{label}-extra");
'''),
    # dyn_world_rebuild(): switches, files, headers
    ('''        let file = |name: &str| fs::File::create_new(out.join(name)).unwrap();
        let mut failures = vec![];
''',
     '''        let file = |name: &str| fs::File::create_new(out.join(name)).unwrap();
        let mut failures = vec![];
        // O09: parse first so a bad spec fails before any scene is built.
        let arms = arms09();
        let deep_on = env::var_os("SKYARC_DYN_DEEP").is_some();
        let ev_on = deep_on || !arms.is_empty() || env::var_os("SKYARC_DYN_EVIDENCE").is_some();
        if deep_on {
            fs::create_dir(out.join("deep")).unwrap();
        }
'''),
    ('''                ledger: file("ledger.csv"),
                failures: vec![],
            };
''',
     '''                ledger: file("ledger.csv"),
                failures: vec![],
                ev_on,
                deep_on,
                ev_out: RefCell::new(ev_on.then(|| file("evidence.csv"))),
                evdiff: ev_on.then(|| file("evdiff.csv")),
                arms_out: ev_on.then(|| file("arms.csv")),
                draw: Cell::new(0),
                ctx: RefCell::new(String::new()),
            };
            if let Some(w) = run.ev_out.borrow_mut().as_mut() {
                writeln!(w, "draw,ctx,shot,name,flip,ms,color,color_reread,mirror,mirror_reread,image,cloud,depth,shadow,foliage,district,landing,uni_n,uni,uni_list,view,stream_n,stream,cell,leaves,lib,planar,sea_hidden,res,rt,rt_n,thermal,mib").unwrap();
            }
            if let Some(w) = run.evdiff.as_mut() {
                writeln!(w, "check,shot,diff_px,pass,a_draw,a_ctx,b_draw,b_ctx,reread_ok,image,cloud,depth,shadow,foliage,district,landing,uni,uni_tail,view,stream,cell,leaves,lib_a,lib_b,res,rt,thermal_a,thermal_b").unwrap();
            }
            if let Some(w) = run.arms_out.as_mut() {
                writeln!(w, "arm,name,revision,cycles,first_draw,end_draw,failures,a_stamp,resident_stamp,same_version,a_stamp_after,a_rt_n,resident_rt_n,shared_rt,mib_before,mib_built,mib_after").unwrap();
            }
'''),
    # arms run inside scene A after the original overlap block
    ('''                    run.repeats(s,frames,"released");
                }
''',
     '''                    run.repeats(s,frames,"released");
                }
                // O09: no-op unless SKYARC_DYN_ARMS is set.
                run.arms(s, frames, &arms);
'''),
]

FILES = [('ray.rs', RAY), ('trace.rs', TRACE), ('scene.rs', SCENE), ('dyn_world.rs', DYN)]


def _patch(apple):
    texts = {}
    for name, _ in FILES:
        p = apple / name
        raw = p.read_bytes()
        if MARK.encode() in raw:
            raise SystemExit(f'O09 already applied: {p}')
        got = hashlib.sha256(raw).hexdigest()
        if got != PINNED[name]:
            raise SystemExit(f'O09 base drift: {p} sha256 {got} != pinned dynloop1 {PINNED[name]}')
        texts[name] = raw.decode()
    for name, edits in FILES:
        for a, b in edits:
            texts[name] = once(texts[name], a, b, name)
    for name, _ in FILES:  # write only after every anchor matched
        (apple / name).write_text(texts[name])
    return {n: hashlib.sha256((apple / n).read_bytes()).hexdigest() for n, _ in FILES}


def apply(root):
    r = Path(root).resolve()
    if r.parent != D or not r.name.startswith('dynextra'):
        raise SystemExit(f'O09 refuses {r}: only a private D/dynextra* clone of dynloop1')
    return _patch(r / APPLE)


def dryrun(copy):
    """Anchor check on a scratch copy under D/jobs/O09 (no build)."""
    c = Path(copy).resolve()
    if not str(c).startswith(str(D / 'jobs/O09') + '/'):
        raise SystemExit('dryrun only under D/jobs/O09')
    return _patch(c)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--dryrun':
        print(dryrun(sys.argv[2]))
    elif len(sys.argv) == 2:
        print(apply(sys.argv[1]))
    else:
        raise SystemExit('usage: patch.py <D/dynextra09> | --dryrun <D/jobs/O09/...>')
