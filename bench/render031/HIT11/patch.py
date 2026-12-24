"""HIT11 · test-only hardware RT witness for the DYN offscreen rebuild.

apply(root) edits an independent copy of D/isolateA (D/hit11*): it retains the
exact city point stream behind a test-only HIT11 switch in apple/trace.rs,
adds apple/hit11.rs + apple/hit11.metal, and hooks them into the rebuild test
in apple/dyn_world.rs. Unset HIT11 = original path (nothing retained, no
probe, no extra file). All new code is cfg(all(test, target_os = "macos")):
the app build is unchanged. AA shaders, every existing binding and
world/revision.rs are not touched (sha256 checked before and after).
Drifted anchors, a second call or an unexpected root raise.
"""
from pathlib import Path
import hashlib
import sys

V = Path('/Volumes/SkyArcStorage')
D = V / 'Diagnostics/Metal217'
HERE = Path(__file__).resolve().parent
ORIG = {
    'trace.rs': 'b6d4681bd311301c801aa5c3892a92280a61e3daa41c3abb4aba97ff4c7dc3e7',
    'dyn_world.rs': '997bbeedbfa7b662573653cb253d91954228ff55f69440e46d5f7b81350bd01d',
}
# nativeAny + nativeHit + reflectedHit, identical in AA clear_dusk/daylight/hardware.
AA_QUERIES = 'a9e4d9b80ef64459777cc2bee9222c3adde1a3e562dd36ec96864026ce84a86f'
KEEP = ['graphics/src/world/revision.rs', 'graphics/src/apple/ray.rs',
        'graphics/src/apple/scene.rs', 'graphics/src/apple/solar31.rs']


def sha(b):
    return hashlib.sha256(b).hexdigest()


def once(s, a, b, name):
    n = s.count(a)
    assert n == 1, (name, n, a[:90])
    return s.replace(a, b)


def aa_queries():
    out = None
    for lib in ('clear_dusk', 'daylight', 'hardware'):
        s = (D / 'proof/AA' / f'{lib}.metal').read_text()
        assert s.count('metal::float2 nativeAny(') == 1, lib
        q = s[s.index('metal::float2 nativeAny('):s.index('metal::float4 material(')]
        assert sha(q.encode()) == AA_QUERIES, (lib, sha(q.encode()))
        out = q
    return out


def trace(s):
    s = once(s, 'pub(super) struct Trace {\n    pub(super) id31:u64,\n', '''pub(super) struct Trace {
    pub(super) id31:u64,
    // HIT11 (Metal217): retained only under the test-only HIT11 switch.
    #[cfg(all(test, target_os = "macos"))]
    hit11: Option<(Buffer, Vec<usize>)>,
''', 'trace field')
    s = once(s, '''    pub(super) fn surface_buffer(&self) -> &Buffer {
        &self.surfaces
    }
''', '''    pub(super) fn surface_buffer(&self) -> &Buffer {
        &self.surfaces
    }
    // HIT11 (Metal217): the shared point stream that built the city BLAS,
    // in primitive order, and the per-tier counts of that order.
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn hit11_points(&self) -> Option<(&Buffer, &[usize])> {
        self.hit11.as_ref().map(|(b, l)| (b, l.as_slice()))
    }
''', 'trace accessor')
    s = once(s, '        let saved31=std::env::var_os("SS07").map(|_|points.clone());\n', '''        let saved31=std::env::var_os("SS07").map(|_|points.clone());
        // HIT11: a retained reference to the same immutable buffer, no copy.
        #[cfg(all(test, target_os = "macos"))]
        let hit11 = std::env::var_os("HIT11").map(|_| (points.clone(), levels.to_vec()));
''', 'trace retain')
    s = once(s, '            id31,\n            solar31: None, pending31,\n', '''            id31,
            #[cfg(all(test, target_os = "macos"))]
            hit11,
            solar31: None, pending31,
''', 'trace literal')
    return s


def dyn_world(s):
    s = once(s, '    time::{Duration, Instant},\n};\n', '''    time::{Duration, Instant},
};
// HIT11 (Metal217): test-only RT witness, active only with HIT11 set.
#[cfg(all(test, target_os = "macos"))]
#[path = "hit11.rs"]
mod hit11;
''', 'dyn mod')
    s = once(s, '    use crate::session::Session;\n    use crate::world::revision::{Ledger, Revision, HEADER};\n', '''    use crate::session::Session;
    use crate::world::revision::{Ledger, Revision, HEADER};
    use super::hit11;
''', 'dyn use')
    s = once(s, '        ledger: fs::File,\n        failures: Vec<String>,\n    }\n', '''        ledger: fs::File,
        failures: Vec<String>,
        hit11: Option<hit11::State>,
    }
''', 'dyn field')
    s = once(s, '            let (stamp, pages, rt) = stamp(&s);\n            assert!(self.rays);\n', '''            let (stamp, pages, rt) = stamp(&s);
            assert!(self.rays);
            if let Some(h) = self.hit11.as_mut() {
                h.scene(&self.d, &self.q, label, case, &s, &mut self.failures);
            }
''', 'dyn scene hook')
    s = once(s, '            extra(self, &mut s, &frames);\n', '''            extra(self, &mut s, &frames);
            if let Some(h) = self.hit11.as_mut() {
                h.recheck(&self.d, &self.q, label, &s, &mut self.failures);
            }
''', 'dyn recheck hook')
    s = once(s, '                ledger: file("ledger.csv"),\n                failures: vec![],\n            };\n', '''                ledger: file("ledger.csv"),
                failures: vec![],
                hit11: hit11::State::from_env(&out, size[0] as f32 / size[1] as f32, &SHOTS.map(|(n, t, _, f)| (n, t, f))),
            };
''', 'dyn literal')
    s = once(s, '            failures = std::mem::take(&mut run.failures);\n        });\n', '''            if let Some(h) = run.hit11.as_mut() {
                h.finish(&mut run.failures);
            }
            failures = std::mem::take(&mut run.failures);
        });
''', 'dyn finish')
    return s


def apply(root):
    r = Path(root).resolve()
    jobs = D / 'jobs/HIT11'
    assert (r.parent == D and r.name.startswith('hit11')) or jobs in r.parents, r
    a = r / 'graphics/src/apple'
    for name, h in ORIG.items():
        got = sha((a / name).read_bytes())
        assert got == h, f'{name}: anchor base drifted or already patched ({got})'
    for name in ('hit11.rs', 'hit11.metal'):
        assert not (a / name).exists(), f'{name} already present'
    keep = {k: sha((r / k).read_bytes()) for k in KEEP if (r / k).exists()}
    metal = once((HERE / 'src/hit11.metal').read_text(), '//@@AA_QUERIES@@\n', aa_queries(), 'metal')
    rust = (HERE / 'src/hit11.rs').read_text()
    t = trace((a / 'trace.rs').read_text())
    w = dyn_world((a / 'dyn_world.rs').read_text())
    with open(a / 'hit11.metal', 'x') as f:
        f.write(metal)
    with open(a / 'hit11.rs', 'x') as f:
        f.write(rust)
    (a / 'trace.rs').write_text(t)
    (a / 'dyn_world.rs').write_text(w)
    for k, h in keep.items():
        assert sha((r / k).read_bytes()) == h, k
    return {n: sha((a / n).read_bytes()) for n in ('trace.rs', 'dyn_world.rs', 'hit11.rs', 'hit11.metal')}


if __name__ == '__main__':
    for n, h in apply(sys.argv[1]).items():
        print(h, n)
