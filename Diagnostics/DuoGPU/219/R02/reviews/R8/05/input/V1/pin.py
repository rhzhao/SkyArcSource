"""Read-only identity checks for the precise offline V1 R8 inputs."""
import sys
from pathlib import Path

import archive
import patch
import index_model as model
from assemble import A,D,HERE,R7,PREV,sha
from check_cpu import BUILD,I2
from check_joint import I2_SRC,OPS,SRC,V3,V2,V26,C03,C6,C7,G1,G5,load
from check_collect import FLIGHT,I27
from check_registry import PREV as R5_V1
from dependencies import deps


def frozen_index(root,digest,count):
    manifest=root/'input.sha256'
    assert sha(manifest)==digest
    rows=manifest.read_text().splitlines()
    assert len(rows)==count
    seen=set()
    for row in rows:
        ref,n=row.split('  ',1)
        p=root/'input'/n
        assert p not in seen and p.resolve(strict=True)==p and sha(p)==ref,p
        seen.add(p)


def inputs():
    storage=D.parents[3]
    k=storage/'Workspace/SkyArcEngine'
    h=storage/'SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md'
    assert sha(h)=='a96c3ab48f0bf623e505c67e048fff59d921f4fda1ed9034c4a769d864e385cc'
    R6=D/'reviews/R6/05'
    frozen_index(R7,'7c39dab2dd40318a5a6efb3eed3275e1a8b821877c8cfff99ca5246fc5dd8d7c',333)
    frozen_index(C7.parent.parent,'490b72ef823f48d3e88a99efa169c4a238df6c3b7cca0395c9b3f1577f04cc20',191)
    frozen_index(R6,'8e86d1adfe08ca2ab07c2a8d0acf221b1f13c958b87efe999eea2063e099f6d9',228)
    frozen_index(OPS.parent,'5eb2db86ee81a1792c4cb51431890b406015343be950442f219af772052f770a',176)
    pins={k/'AGENTS.md',k/'Architecture/DevelopmentCycle.md',k/'Architecture/DynamicWorldCache.md',
          k/'bench/render032/CONTRACT.md',h,D/'baseline/218.sha256',D/'baseline/A1.sha256',
          R6/'input.sha256',R7/'input.sha256',R7/'decision.md',D/'jobs/05/R7/N05/report.md',D/'jobs/05/R7/J05/report.md',
          C7.parent.parent/'input.sha256',C7.parent.parent/'decision.md',
          OPS.parent/'input.sha256',OPS.parent/'decision.md',I2/'trial.rs',I2/'render.rs',
          FLIGHT,FLIGHT.with_name('duo-nora.py'),A/'graphics/assets/atlas154/cape.f32',A/'.local/rust-home'}
    pins.update(A/p for p in patch.INPUTS)
    pins.update(SRC/n for n in ('mod.rs','lab218.rs','trial.rs','ui.rs','host.rs','inputs.rs','notes.rs','trace.rs'))
    pins.update(D/'baseline/A1'/row.split()[1] for row in (D/'baseline/A1.sha256').read_text().splitlines())
    pins.update(model.DISTRICTS)
    pins.update((model.OLD/'DELIVERY.sha256',model.OLD/'evidence/replay.log'))
    pins.update(model.OLD/'evidence'/n for n in ('pages.csv','frames.csv','ranges.csv'))
    live=HERE.parent/'V3'
    assert sha(live/'host_hooks.py')=='81017a5909910ff7029e720cd7cfa4c3f745b7838c42e6e2a9b78c3fae3cedaf'
    pins.update(live/n for n in ('host_hooks.py','verify.py','inventory.py'))
    assert sha(FLIGHT)==sha(I2_SRC/'full/platform/Apple/duo-flight.py')
    assert sha(PREV/'DELIVERY.sha256')=='f7cdd5ad593f8e0be980af10ab9da20d3a2e0842f664d464b1a624b57db2f45d'
    for row in (PREV/'DELIVERY.sha256').read_text().splitlines():
        h,n=row.split('  ',1)
        assert sha(PREV/n)==h,n
    for root in (I2_SRC,I27):
        pins.add(root.parent/'I1/patch.py')
        pins.update(root/n for n in ('patch.py','probe.rs','motion_patch.py','map_patch.py','map_cut219.rs',
                                     'api.md','duo-nora.py','ledger_guard.py','ledger_patch.py'))
    pins.add(I27/'use_patch.py')
    for root in (C03,C6,C7):
        pins.update(root/n for n in ('api.md','patch.py','src/lab218_tail.rs'))
        pins.update((root/'src/edits').glob('*'))
    assert sha(C7/'patch.py')=='bc8ce6c72fdbba71ecb0d8a289dbe8817a10da3208d53defba389c014e8e1bd3'
    assert sha(C7/'src/lab218_tail.rs')=='038d37cef3ea93e9e7aed5eace41c4ab194a73b7fcbb75c84b6a934337835c7c'
    pins.add(C7/'report.md')
    for root in (G1,G5):
        pins.update(root/n for n in ('patch.py','gp219.rs','gc3.json','gc3_deltas.json'))
        g=load(root)
        pins.update(SRC/n for n,_,_ in g.host_edits()+g.installed_edits())
    pins.update(PREV/n for n in ('patch.py','collector.py','frames.py','v219.rs','c04b219.rs',
                 'mirror/mirror_parent.rs','mirror/c04mirror219.rs','DELIVERY.sha256','report.md'))
    pins.update(PREV/'evidence'/n for n in ('pages.csv','parents.csv','windows.csv','index.log'))
    pins.add(R6/'input/V1/collector.py')
    pins.add(I2_SRC/'full/platform/Apple/duo-flight.py')
    pins.add(PREV/'minimal.patch')
    pins.update((PREV/'full'/patch.APPLE).glob('*.rs'))
    pins.update(R5_V1/n for n in ('patch.py','collector.py'))
    for root in (R7/'input',R6/'input'):
        pins.update(root/'C04/src'/n for n in ('c04b219.rs','c04mirror219.rs','c04oblique219.rs'))
        pins.add(root/'V2/cohort/V1/collector.py')
        pins.add(root/'V3/host_hooks.py')
        pins.update(root/'V2'/n for n in ('interface.sha256','patch.py','hiz_math.rs','hiz219.rs','hiz219.metal'))
    pins.update(D/'reviews/R7/05/input'/'C04'/n for n in ('report.md','evidence/index_stats.log'))
    pins.update(V2/n for n in ('g5.py','source-take.sha256','partners.sha256','receivers/V1/collector.py'))
    assert sha(V2/'receivers/V1/collector.py')==sha(PREV/'collector.py')
    assert sha(V2/'cohort/V1/collector.py')==sha(R6/'input/V1/collector.py')
    pins.update(V3/n for n in ('patch.py','merge_probe.py','v3.rs','v3_core.rs','v3_close.rs','tail_io.rs',
                'verify.py','inventory.py','indirect.rs','indirect.metal','v3_vb.rs','v3_merge.rs','mirror/mod.rs'))
    for root in (V3,V3/'c03-r7'):
        for mode in ('VA','VM','VB'):
            pins.add(root/f'before-{mode}.sha256')
            pins.update((root/'full'/mode/patch.APPLE).glob('*'))
    pins.update(Path(x.split('=',1)[1]) for x in deps() if x.startswith(('flate2=','serde_json=')))
    pins.add(sorted((BUILD/'glam').glob('*/out/libglam-*.rlib'))[0])
    for group,name,arm,_ in archive.CASES:
        run=archive.ROOT/group/name
        pins.add(run.parent/'finished.json')
        pins.update(run/n for n in ('complete.json','run.json','data/nora219.json','data/nora.csv','data/flight.csv'))
        if arm=='VO': pins.add(run/'data/v3.pages.csv')
    return pins


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B pin.py')
    for p in sorted(inputs()):
        assert p.is_file() and not p.is_symlink(),p
        print(sha(p)+'  '+str(p))
