"""List only frozen parents, exact peer inputs and the four sealed 221 ledgers."""
import sys
from pathlib import Path

import archive
import patch
from assemble import A,D,HERE,R5,PREV,sha
from check_cpu import BUILD,I2
from check_joint import I2_SRC,OPS,R3,SRC,V3,C03
from check_collect import FLIGHT
from check_registry import NEXT
from dependencies import deps


def frozen_index(root,digest,count):
    manifest=root/'input.sha256'
    assert sha(manifest)==digest
    rows=manifest.read_text().splitlines()
    assert len(rows)==count
    for row in rows:
        ref,n=row.split('  ',1)
        p=root/'input'/n
        assert p.resolve(strict=True)==p and sha(p)==ref,p


def inputs():
    storage=D.parents[3]
    k=storage/'Workspace/SkyArcEngine'
    h=storage/'SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md'
    assert sha(h)=='a96c3ab48f0bf623e505c67e048fff59d921f4fda1ed9034c4a769d864e385cc'
    frozen_index(R5,'c0a3cb9ddfce2aa13625fe55ba2db627fff36fb510462067daba7a86525344a8',179)
    frozen_index(OPS.parent,'6e204c3a309c5292fed3a6daa3f993ddda326edd81e981184f1376497808388b',154)
    pins={k/'AGENTS.md',k/'Architecture/DevelopmentCycle.md',k/'Architecture/DynamicWorldCache.md',
          k/'bench/render032/CONTRACT.md',h,D/'baseline/218.sha256',D/'baseline/A1.sha256',
          R5/'input.sha256',R5/'decision.md',D/'jobs/05/R5/N05/report.md',D/'jobs/05/R5/J05/report.md',
          OPS.parent/'input.sha256',OPS.parent/'decision.md',I2/'trial.rs',I2/'render.rs',
          FLIGHT,FLIGHT.with_name('duo-nora.py'),A/'graphics/assets/atlas154/cape.f32',A/'.local/rust-home'}
    pins.update(A/p for p in patch.INPUTS)
    pins.update(SRC/n for n in ('mod.rs','lab218.rs','trial.rs','ui.rs','host.rs','inputs.rs','notes.rs','trace.rs'))
    pins.update(OPS/owner/'patch.py' for owner in ('I1','I2','C03'))
    pins.update(I2_SRC/n for n in ('probe.rs','motion_patch.py','map_patch.py','map_cut219.rs','api.md',
                                  'duo-nora.py','ledger_guard.py','ledger_patch.py'))
    pins.update(NEXT/'I2'/n for n in ('api.md','patch.py','ledger_guard.py','ledger_patch.py'))
    for root in (C03,NEXT/'C03'):
        pins.update(root/n for n in ('api.md','patch.py','src/lab218_tail.rs'))
        pins.update((root/'src/edits').glob('*'))
    for name in ('patch.py','gp219.rs'):
        frozen=R3/'02/input/G1'/name
        current=D/'jobs/02/R3/G1'/name
        assert sha(frozen)==sha(current)
        pins.update((frozen,current))
    pins.update(PREV/n for n in ('patch.py','collector.py','frames.py','v219.rs','c04b219.rs','mirror/mirror_parent.rs',
                                 'mirror/c04mirror219.rs','DELIVERY.sha256','report.md'))
    pins.update((PREV/'full'/patch.APPLE).glob('*.rs'))
    pins.update(HERE.parent/'C04/src'/n for n in ('c04b219.rs','c04mirror219.rs','c04oblique219.rs'))
    pins.update(HERE.parent/'V2'/n for n in ('api.md','partners.sha256','cohort/V1/collector.py'))
    pins.update(V3/n for n in ('patch.py','host_hooks.py','v3.rs','v3_core.rs','v3_close.rs','tail_io.rs','verify.py',
                               'v3_vb.rs','v3_merge.rs','mirror/mod.rs','partners.sha256','collector.patch'))
    pins.update((V3/'full/VA'/patch.APPLE).glob('*.rs'))
    pins.update(Path(x.split('=',1)[1]) for x in deps() if x.startswith(('flate2=','serde_json=')))
    pins.add(sorted((BUILD/'glam').glob('*/out/libglam-*.rlib'))[0])
    for group,name,_,_ in archive.CASES:
        run=archive.ROOT/group/name
        pins.add(run.parent/'finished.json')
        pins.update(run/n for n in ('complete.json','run.json','data/nora219.json','data/nora.csv','data/flight.csv'))
    for role in ('V2','V3'):
        partner=HERE.parent/role/'partners.sha256'
        records={D/rel:ref for ref,rel in (line.split('  ',1) for line in partner.read_text().splitlines())}
        for name in (C03/'patch.py',C03/'src/lab218_tail.rs',I2_SRC/'patch.py'):
            assert records[name]==sha(name),name
        if role=='V3':
            matches={p:h for p,h in records.items() if HERE in p.parents}
            assert len(matches)==5 and all(sha(p)==h for p,h in matches.items())
        else:
            for n in ('patch.py','v219.rs','c04b219.rs'):
                copy=HERE.parent/'V2/cohort/V1'/n
                assert records[copy]==sha(copy)==sha(HERE/n)
            original=HERE.parent/'V2/cohort/V1/collector.py'
            assert records[original]==sha(original)
            expected=original.read_text().replace('(waited,waited+"""','(waited,"""                console_status=proc.wait(timeout=15)').replace(
                'if (console_status not in (None,0) or not final.startswith(tail)',
                'if (type(console_status) is not int or console_status!=0 or not final.startswith(tail)')
            expected=expected.replace('src.index(waited)',"src.index('proc.wait(timeout=15)')")
            assert expected==(HERE/'collector.py').read_text()
    return pins


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B pin.py')
    for p in sorted(inputs()):
        assert p.is_file() and not p.is_symlink(),p
        print(sha(p)+'  '+str(p))
