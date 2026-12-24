r"""O05 · DEPTH05 per-frame probe witness (one item, observe arm only).

Applies to a NEW private clone of D/occd05 (for example D/occdepth2), never to
D/occd05, D/occView, D/occ or any mother copy. Changes depth05.rs, pipeline.rs
and one line of scene.rs. No colour or depth write is added; the main image,
draw order and every non-observe arm are unchanged.

Confirmed defect (N05, re-run by O05 as in-memory negative controls):
  harvest() reports probes = number of result slots and treats a pre-zeroed
  slot as "hidden". A frame whose visibility buffer was never attached,
  counted or read back looks exactly like a fully occluded frame, and
  check31.py accepts it. In A-1-1-time-d05obs frames 623..689 (raw 563..629)
  every one of 2,408 probes is zero; nothing in the output can tell real
  occlusion from a dead probe path.

Fix (positive control in the same encoder, same buffer, every frame):
  * one extra visibility slot per snapshot (index = slots - 1, never used by
    a batch probe: n <= cap);
  * after the batch probes, `witness()` draws two full-screen triangles (both
    windings) at reverse-Z depth 0.9999999 with the probe depth state
    (GreaterEqual, no depth write) and colour mask none. Every covered pixel
    passes, so the count must be > 0 (W*H or 2*W*H);
  * harvest() reads the witness and re-reads the GPU-written probe arguments
    (index_count / index_start / instance / base) against the CPU batch list;
  * a frame with witness 0, a missing witness or any altered argument marks
    all its candidates unverified (old checkers then fail too);
  * new columns at the END of depth05-frames: witness_samples,args_bad;
    summary appends witnessed / witness_fail / args_bad.

apply(root) refuses masters, a second application and anchor drift, and
checks the exact DEPTH05 module hash before writing.
"""
from pathlib import Path
import hashlib

V = Path('/Volumes/SkyArcStorage')
D = V / 'Diagnostics' / 'Metal217'
K = V / 'Workspace' / 'SkyArcEngine' / 'bench' / 'render031'
MARK = 'O05 witness'
REFUSE = [D / n for n in ('template', 'frozen', 'lab', 'proof', 'occ', 'occView', 'occd05')]


class PatchError(RuntimeError):
    pass


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


DEPTH = [
    (r'''pub(super) const PROBE_MSL: &str = "#include <metal_stdlib>\nusing namespace metal;\nfragment void depth05_probe_fs() {}\n";
''',
     r'''pub(super) const PROBE_MSL: &str = r#"#include <metal_stdlib>
using namespace metal;
fragment void depth05_probe_fs() {}
// O05 witness: two full-screen triangles, both windings, at the nearest
// reverse-Z depth that is not on the clip boundary.
vertex float4 depth05_witness_vs(uint vid [[vertex_id]]) {
    uint k = vid % 6u;
    float x = (k == 1u || k == 5u) ? 3.0 : -1.0;
    float y = (k == 2u || k == 4u) ? 3.0 : -1.0;
    return float4(x, y, 0.9999999, 1.0);
}
"#;
'''),
    (r'''    pub(super) town_probe: RenderPipelineState,
    pub(super) facade_probe: RenderPipelineState,
}
''',
     r'''    pub(super) town_probe: RenderPipelineState,
    pub(super) facade_probe: RenderPipelineState,
    /// O05 witness: full-screen positive control for the probe results.
    pub(super) witness: RenderPipelineState,
}
'''),
    (r'''    probe: bool,
    check: bool,
}
''',
     r'''    probe: bool,
    check: bool,
    witness: bool,
}
'''),
    (r'''            vis: b(cap.min(VIS_CAP) as u64 * 8)?,
''',
     r'''            // O05 witness: one extra slot after every batch probe slot.
            vis: b((cap.min(VIS_CAP) as u64 + 1) * 8)?,
'''),
    (r'''cpu_pre_us,cpu_post_us,stall_us,fallback,poisoned\n";
''',
     r'''cpu_pre_us,cpu_post_us,stall_us,fallback,poisoned,witness_samples,args_bad\n";
'''),
    (r'''    stalls: u64,
    gpu: [f64; 5],
''',
     r'''    stalls: u64,
    witnessed: u64,
    witness_fail: u64,
    args_bad: u64,
    gpu: [f64; 5],
'''),
    (r'''        e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
        e.set_depth_bias(0., 0., 0.);
        s.ran.probe = true;
    }
''',
     r'''        e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
        e.set_depth_bias(0., 0., 0.);
        s.ran.probe = true;
    }
    /// O05 witness: after `probe`, with its depth state still bound
    /// (GreaterEqual, no depth write). Colour writes are off in `pipe`. Every
    /// covered pixel passes, so zero means this frame's results were not
    /// attached, counted or read back.
    pub(super) fn witness(&mut self, e: &Encoder, pipe: &RenderPipelineStateRef) {
        let Some(i) = self.cur else { return };
        let s = &mut self.slots[i];
        if !s.ran.probe {
            return;
        }
        let at = (s.vis.length() / 8).saturating_sub(1);
        e.set_render_pipeline_state(pipe);
        e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, at * 8);
        e.draw_primitives(MTLPrimitiveType::Triangle, 0, 6);
        e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
        s.ran.witness = true;
    }
'''),
    (r'''        // Original merged batches entirely made of candidates, and the draw
        // count left if candidates were removed and the rest re-merged.
''',
     r'''        // O05 witness: this frame's positive control and the GPU-written
        // probe arguments. Without both, no zero in this frame proves anything.
        let probed_frame = s.ran.probe;
        let witness = if s.ran.witness {
            let at = (s.vis.length() / 8).saturating_sub(1) as usize;
            // SAFETY: the command buffer completed; `at` is inside the buffer.
            Some(unsafe { *s.vis.contents().cast::<u64>().add(at) })
        } else {
            None
        };
        let args_bad = if culled && probed_frame {
            // SAFETY: the command buffer completed; n <= cap entries.
            let args = unsafe { std::slice::from_raw_parts(s.probe_args.contents().cast::<Args>(), n) };
            (0..vis.len())
                .filter(|&k| {
                    let q = s.meta[k];
                    let want = if verdict[k] == 4 || probe_all { q.end - q.start } else { 0 };
                    let a = args[k];
                    a.index_count != want
                        || a.instance_count != 1
                        || a.index_start != q.start
                        || a.base_vertex != 0
                        || a.base_instance != 0
                })
                .count() as u64
        } else {
            0
        };
        let witness_bad = probed_frame && (witness.map_or(true, |c| c == 0) || args_bad > 0);
        if witness_bad {
            unverified = class[4];
        }
        // Original merged batches entirely made of candidates, and the draw
        // count left if candidates were removed and the rest re-merged.
'''),
    (r'''            "{},{},{},{},{},{},{n},{tris},{},{},{},{},{},{tris_cand},{},{},{},{},{},{},{},{},{},{},{},{},{:.5},{:.5},{:.5},{:.5},{:.5},{:.1},{:.1},{:.1},{},{}\n",
''',
     r'''            "{},{},{},{},{},{},{n},{tris},{},{},{},{},{},{tris_cand},{},{},{},{},{},{},{},{},{},{},{},{},{:.5},{:.5},{:.5},{:.5},{:.5},{:.1},{:.1},{:.1},{},{},{},{}\n",
'''),
    (r'''            s.fallback.as_deref().unwrap_or("").replace(',', ";"),
            u8::from(self.poisoned || misjudged > 0)
        );
''',
     r'''            s.fallback.as_deref().unwrap_or("").replace(',', ";"),
            u8::from(self.poisoned || misjudged > 0),
            witness.map_or(String::new(), |c| c.to_string()),
            if culled && probed_frame { args_bad.to_string() } else { String::new() }
        );
'''),
    (r'''        self.sum.unverified += unverified;
''',
     r'''        self.sum.unverified += unverified;
        self.sum.args_bad += args_bad;
        if probed_frame {
            if witness_bad {
                self.sum.witness_fail += 1;
                if self.sum.witness_fail <= 8 {
                    eprintln!("DEPTH05 WITNESS seq {seq} frame {frame}: witness {witness:?} args_bad {args_bad}; candidates unverified");
                }
            } else {
                self.sum.witnessed += 1;
            }
        }
'''),
    (r''' poisoned {} disabled {:?}",
''',
     r''' poisoned {} disabled {:?} witnessed {} witness_fail {} args_bad {}",
'''),
    (r'''            self.poisoned,
            self.disabled
        );
''',
     r'''            self.poisoned,
            self.disabled,
            s.witnessed,
            s.witness_fail,
            s.args_bad
        );
'''),
]

PIPELINE = [
    (r'''fn depth05_pipes(d: &DeviceRef, shader: &LibraryRef) -> Option<super::depth05::Pipes> {
''',
     r'''// O05 witness: full-screen positive control, same attachments as the probes.
fn depth05_witness(d: &DeviceRef, probe: &LibraryRef) -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();
    p.set_label("depth05_witness_vs + depth05_probe_fs");
    p.set_vertex_function(Some(&*probe.get_function("depth05_witness_vs", None)?));
    p.set_depth_attachment_pixel_format(DEPTH);
    p.set_fragment_function(Some(&*probe.get_function("depth05_probe_fs", None)?));
    let a = p.color_attachments().object_at(0).unwrap();
    a.set_pixel_format(COLOR);
    a.set_write_mask(MTLColorWriteMask::None);
    d.new_render_pipeline_state(&p)
        .map_err(|e| format!("depth05_witness_vs + depth05_probe_fs: {e}"))
}
fn depth05_pipes(d: &DeviceRef, shader: &LibraryRef) -> Option<super::depth05::Pipes> {
'''),
    (r'''            facade_probe: depth05_probe(d, shader, &probe, "facade_vs")?,
        })
''',
     r'''            facade_probe: depth05_probe(d, shader, &probe, "facade_vs")?,
            witness: depth05_witness(d, &probe)?,
        })
'''),
]

SCENE = [
    (r'''                self.depth05.probe(e, &self.city, &dp.town_probe, &dp.facade_probe, &self.alpha);
''',
     r'''                self.depth05.probe(e, &self.city, &dp.town_probe, &dp.facade_probe, &self.alpha);
                // O05 witness: same encoder, depth state and visibility buffer.
                self.depth05.witness(e, &dp.witness);
'''),
]

FILES = {
    'graphics/src/apple/depth05.rs': DEPTH,
    'graphics/src/apple/pipeline.rs': PIPELINE,
    'graphics/src/apple/scene.rs': SCENE,
}


def _guard(root: Path) -> Path:
    r = root.resolve()
    if not r.is_dir():
        raise PatchError(f'{r} is not a directory')
    if 'Sprint217' in r.parts or r == V / 'Workspace' or (V / 'Workspace') in r.parents:
        raise PatchError(f'refusing archive or workspace tree {r}')
    for m in REFUSE:
        if r == m or m in r.parents:
            raise PatchError(f'refusing mother or shared clone {r}; make a new private clone')
    return r


def _balance(t):
    return tuple(t.count(o) - t.count(c) for o, c in ('()', '[]', '{}'))


def plan(root):
    """Return {path: new text} without writing; raises on any drift."""
    r = _guard(Path(root))
    dep = r / 'graphics/src/apple/depth05.rs'
    if not dep.is_file():
        raise PatchError(f'missing {dep}: root must be a clone of D/occd05 (DEPTH05 applied)')
    base = (K / 'DEPTH05' / 'depth05.rs').read_text()
    out = {}
    for rel, edits in FILES.items():
        p = r / rel
        if not p.is_file():
            raise PatchError(f'missing {p}')
        text = p.read_text()
        if MARK in text:
            raise PatchError(f'{p}: O05 witness already applied')
        if rel.endswith('depth05.rs') and _sha(text) != _sha(base):
            raise PatchError(f'{p}: depth05.rs differs from K/DEPTH05/depth05.rs')
        before = _balance(text)
        for old, new in edits:
            n = text.count(old)
            if n != 1:
                raise PatchError(f'{rel}: anchor found {n} times: {old[:80]!r}')
            text = text.replace(old, new)
        if _balance(text) != before:
            raise PatchError(f'{rel}: bracket balance changed')
        out[p] = text
    return out


def apply(root):
    """Patch one new private clone of D/occd05. Not idempotent by design."""
    out = plan(root)
    for p, text in out.items():
        p.write_text(text)
    return {str(p): _sha(t) for p, t in out.items()}


if __name__ == '__main__':
    import sys
    if len(sys.argv) != 2:
        sys.exit('usage: depth_witness.py <new private clone of D/occd05>')
    print(apply(sys.argv[1]))
