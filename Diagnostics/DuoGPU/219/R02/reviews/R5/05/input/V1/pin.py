"""Print the exact inputs used by V1 R5. Never follow links to active runs."""
from pathlib import Path
import sys

from assemble import A,D,HERE,R4,PREV,sha
from check_cpu import BUILD,I2
from check_joint import I2_SRC,R3,SRC,V3
from check_collect import FLIGHT
from dependencies import deps
import patch

if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B pin.py')
    storage=D.parents[3]
    k=storage/'Workspace/SkyArcEngine'
    h=storage/'SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md'
    assert sha(h)=='a96c3ab48f0bf623e505c67e048fff59d921f4fda1ed9034c4a769d864e385cc'
    pins={k/'AGENTS.md',k/'Architecture/DevelopmentCycle.md',k/'Architecture/DynamicWorldCache.md',
          k/'bench/render032/CONTRACT.md',h,D/'baseline/218.sha256',D/'baseline/A1.sha256',
          R4/'input.sha256',R4/'decision.md',D/'jobs/05/R4/N05/report.md',D/'jobs/05/R4/J05/report.md',
          R3/'05/input/C04/src/c04b219.rs',I2/'trial.rs',I2/'render.rs',I2_SRC/'probe.rs',
          I2_SRC/'motion_patch.py',I2_SRC/'map_patch.py',FLIGHT,FLIGHT.with_name('duo-nora.py'),
          A/'graphics/assets/atlas154/cape.f32',A/'.local/rust-home'}
    pins.update((R3/'01/input/C03/src/edits').glob('*'))
    pins.add(I2_SRC/'map_cut219.rs')
    pins.update(A/p for p in patch.INPUTS)
    pins.update(SRC/n for n in ('mod.rs','trial.rs','ui.rs','host.rs','inputs.rs','notes.rs','trace.rs'))
    pins.update(R3/'01/input'/owner/'patch.py' for owner in ('I1','I2','C03'))
    pins.update(R3/'02/input/G1'/n for n in ('patch.py','gp219.rs'))
    pins.update(R4/'input'/n for n in ('V3/minimal-vb.patch','V3/v3_close.rs','V2/partners.sha256','C04/src/c04b219.rs','C04/src/c04mirror219.rs'))
    pins.update(PREV/n for n in ('patch.py','frames.py','v219.rs','c04b219.rs','mirror/mirror_parent.rs','mirror/c04mirror219.rs','evidence/inputs.sha256','validate_patches.py'))
    pins.update((PREV/'full'/patch.APPLE).glob('*.rs'))
    pins.update(HERE.parent/'C04/src'/n for n in ('c04b219.rs','c04mirror219.rs'))
    pins.update(HERE.parent/'V2'/n for n in ('api.md','batches219.rs','partners.sha256'))
    pins.update(V3/n for n in ('patch.py','host_hooks.py','v3.rs','v3_core.rs','v3_close.rs','tail_io.rs','verify.py',
                               'v3_vb.rs','v3_merge.rs','mirror/mod.rs','mirror/v1.rs','mirror/indices.rs','partners.sha256'))
    pins.update((V3/'full/VA'/patch.APPLE).glob('*.rs'))
    pins.add(V3/'full/VB'/patch.APPLE/'v3.rs')
    pins.update(Path(x.split('=',1)[1]) for x in deps() if x.startswith(('flate2=','serde_json=')))
    pins.add(sorted((BUILD/'glam').glob('*/out/libglam-*.rlib'))[0])
    # V2 pins the historical copy. Compare both formerly stale rows against the
    # frozen R4 intake, not against V3 R5's separate source.
    v2=(HERE.parent/'V2/partners.sha256').read_text()
    for n in ('v3_close.rs','minimal-vb.patch'):
        assert sha(R4/'input/V3'/n)+'  jobs/05/R4/V3/'+n in v2
    for p in sorted(pins):
        assert p.is_file() and not p.is_symlink(),p
        print(sha(p)+'  '+str(p))
