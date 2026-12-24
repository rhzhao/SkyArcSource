"""FX11: group strictly implied SEA cell proofs on a private 217 Arc07 lab copy."""
from hashlib import sha256
from pathlib import Path
import stat

KEYS = ("FX11",)
D = Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217")
SCENE = "graphics/src/apple/scene.rs"
REPLAY = "bench/render025/replay.rs"
BASE = {
    SCENE: "1141bf99cfb76ee0a78ab98dd9acd8d6ec6745649a39b9cacf75f8e17e131d3b",
    REPLAY: "195820d27c7f34086fd7aeef61342891c92674636f7fe443c5e08860e245073b",
}

DISPATCH = """            self.hidden_impl::<0>(vp, local, eye, cutoff)
        }

        // FX11. 0 = original, 1 = grouped, 2 = grouped with per-block and frame checks.
        pub(crate) fn hidden_mode(&self, mode: u8, vp: Mat4, local: Vec3, eye: Vec3, cutoff: f32) -> bool {
            match mode {
                0 => self.hidden(vp, local, eye, cutoff),
                1 => self.hidden_impl::<1>(vp, local, eye, cutoff),
                2 => {
                    let original = self.hidden(vp, local, eye, cutoff);
                    let checked = self.hidden_impl::<2>(vp, local, eye, cutoff);
                    assert_eq!(original, checked, "FX11 frame mismatch eye={eye:?} cutoff={cutoff}");
                    original
                }
                _ => panic!("invalid FX11 mode"),
            }
        }

        fn hidden_impl<const MODE: u8>(&self, vp: Mat4, local: Vec3, eye: Vec3, cutoff: f32) -> bool {"""

DISPATCH_GRID = """            if MODE != 0 {
                return self.grouped::<MODE>(&p, sx, sy);
            }
"""

GROUPED = """        // Preserve every original x calculation, including x(last) + sx.
        // A successful group implies a direct proof for ALL constituent cells.
        // An unresolved group always goes through the original recursion.
        fn grouped<const MODE: u8>(&self, p: &Probe, sx: f32, sy: f32) -> bool {
            const GROUP: usize = 8;
            const _: () = assert!(W % GROUP == 0);
            let x = |i: usize| -1.002 + i as f32 * sx;
            let mut hint = 0; // Only an ordering hint, local to this one invocation.
            for j in 0..H {
                let y = -1.002 + j as f32 * sy;
                for i in (0..W).step_by(GROUP) {
                    let end = i + GROUP;
                    let passed = self.group_direct(p, x(i), x(end - 1) + sx, y, y + sy, &mut hint);
                    if !passed || MODE == 2 {
                        for k in i..end {
                            if !self.cell(p, x(k), y, sx, sy, DEPTH) {
                                assert!(!passed, "FX11 invalid group at {k},{j} eye={:?}", p.eye);
                                return false;
                            }
                        }
                    }
                }
            }
            true
        }

        // At each of the two original y coordinates, each component of
        // d + dx*u + dy*v is monotone in u, including FP32 rounding. Bound
        // the component AND the scale separately. Cross products of the
        // endpoint intervals include every projected interior corner even
        // when dx.y != 0. No horizon or azimuth assumption is used here.
        fn group_direct(&self, p: &Probe, x0: f32, x1: f32, y0: f32, y1: f32, hint: &mut usize) -> bool {
            let at = |u: f32, v: f32| p.d + p.dx * u + p.dy * v;
            let rows = [[at(x0, y0), at(x1, y0)], [at(x0, y1), at(x1, y1)]];
            if !rows.iter().flatten().all(|v| v.is_finite()) {
                return false;
            }
            if rows.iter().flatten().all(|v| v.y > 0.) {
                return true;
            }
            if !rows.iter().flatten().all(|v| v.y < -1e-6) {
                return false;
            }
            let xz = Vec2::new(p.eye.x, p.eye.z);
            for offset in 0..LEVELS {
                let k = (*hint + offset) % LEVELS;
                let h = p.levels[k];
                let drop = p.eye.y - h;
                if !(drop > 0. && drop.is_finite()) {
                    return false;
                }
                let mut lo = Vec2::splat(f32::INFINITY);
                let mut hi = Vec2::splat(f32::NEG_INFINITY);
                for [a, b] in rows {
                    let u = Vec2::new(a.x, a.z);
                    let v = Vec2::new(b.x, b.z);
                    let sa = drop / -a.y;
                    let sb = drop / -b.y;
                    if !sa.is_finite() || !sb.is_finite() {
                        return false;
                    }
                    lo = lo.min(u * sa).min(v * sa).min(u * sb).min(v * sb);
                    hi = hi.max(u * sa).max(v * sa).max(u * sb).max(v * sb);
                }
                // A larger box can only increase far and select the same
                // or a coarser pyramid level. Every parent is the minimum
                // of all its children (missing entries are -infinity).
                let far = lo.abs().max(hi.abs()).extend(drop).length();
                if far < p.cutoff && self.lowest(xz + lo - 2., xz + hi + 2.) > h + 0.5 {
                    *hint = k;
                    return true;
                }
            }
            false
        }

"""

SCENE_INIT = """            fx11: match std::env::var("M217_FX11").as_deref() {
                Ok("1") => 1,
                Ok("2") => 2,
                Ok("0") | Err(std::env::VarError::NotPresent) => 0,
                _ => panic!("M217_FX11 expects 0, 1 or 2"),
            },
"""

PAIR = """        let fx11 = match env::var("M217_FX11_PAIR") {
            Ok(pair) => {
                assert_eq!(switches, "11", "FX11 pair requires M211_SEA=11");
                assert_eq!(pair.len(), 2);
                assert!(pair.bytes().all(|c| (b'0'..=b'2').contains(&c)));
                [pair.as_bytes()[0] - b'0', pair.as_bytes()[1] - b'0']
            }
            Err(env::VarError::NotPresent) => [scene.fx11; 2],
            Err(_) => panic!("invalid M217_FX11_PAIR"),
        };
        eprintln!("FX11 modes A={} B={}", fx11[0], fx11[1]);
"""

def once(src, old, new):
    if src.count(old) != 1:
        raise ValueError("missing or repeated anchor " + old[:90])
    return src.replace(old, new)


def change(src):
    if "FX11" in src:
        raise ValueError("duplicate FX11")
    anchor = "    pub(super) sea_hidden: bool,"
    src = once(src, anchor, "    pub(super) fx11: u8,\n" + anchor)
    anchor = "            sea_hidden: false,"
    src = once(src, anchor, SCENE_INIT + anchor)
    src = once(src, "self.relief.hidden(v.vp, eye, absolute, cutoff)",
               "self.relief.hidden_mode(self.fx11, v.vp, eye, absolute, cutoff)")
    anchor = "        pub(crate) fn hidden(&self, vp: Mat4, local: Vec3, eye: Vec3, cutoff: f32) -> bool {"
    src = once(src, anchor, anchor + "\n" + DISPATCH)
    anchor = "            let (sx, sy) = (2.004 / W as f32, 2.004 / H as f32);\n"
    src = once(src, anchor, anchor + DISPATCH_GRID)
    anchor = "        fn cell(&self, p: &Probe,"
    return once(src, anchor, GROUPED + anchor)


def connect(src):
    if "FX11" in src:
        raise ValueError("duplicate FX11 harness")
    anchor = "        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();\n"
    src = once(src, anchor, anchor + PAIR)
    anchor = "                            scene.sea_proof=sea;"
    src = once(src, anchor, "                            scene.fx11=fx11[usize::from(arm=='B')];\n" + anchor)
    src = once(src, 'pending,sea,skip"', 'pending,sea,skip,fx11"')
    src = once(src, '{cpu:.6},{},{},{},{}",', '{cpu:.6},{},{},{},{},{}",')
    return once(src, 'scene.sea_hidden as u8).unwrap();', 'scene.sea_hidden as u8,scene.fx11).unwrap();')


def private(root, name):
    root = Path(root).absolute()
    path = root / name
    if not root.is_relative_to(D) or path.resolve(strict=True) != path:
        raise ValueError("private Sprint217 regular file required")
    for base in (D, D / "stock"):
        if any(root.is_relative_to(base / part) for part in (
                "lab", "frozen", "proof", "baseline", "target", "hostbound", "nora", "run")):
            raise ValueError("protected input")
    st = path.stat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        raise ValueError("independent, non-linked copy required")
    return path


def write(root, name, fn):
    path = private(root, name)
    old = path.read_bytes()
    if sha256(old).hexdigest() != BASE[name]:
        raise ValueError("duplicate patch or unexpected input " + name)
    new = fn(old.decode()).encode()
    path.write_bytes(new)
    return {name: (BASE[name], sha256(new).hexdigest())}


def apply(root: Path) -> dict:
    """Change only scene.rs. M217_FX11 defaults to zero."""
    return write(root, SCENE, change)


def apply_harness(root: Path) -> dict:
    """Optional second step for per-slot ABBA/BAAB replay after apply(root)."""
    patched = change((D / "stock/lab" / SCENE).read_text()).encode()
    if private(root, SCENE).read_bytes() != patched:
        raise ValueError("apply FX11 to private scene.rs first")
    return write(root, REPLAY, connect)
