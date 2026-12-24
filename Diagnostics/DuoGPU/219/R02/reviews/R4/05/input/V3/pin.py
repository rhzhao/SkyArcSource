"""Freeze exactly the inputs read by the assembly, including drifted R3 helpers."""
from pathlib import Path
from hashlib import sha256
import sys
from static_check import D,J,REAL
HERE=J/'V3'
OPS=D/'jobs/01/R3'
R3=J.parent/'R3'
def digest(p):return sha256(p.read_bytes()).hexdigest()
def manifest(name,paths):
    out=HERE/name
    data=''.join(f'{digest(p)}  {p}\n' for p in sorted(set(paths)))
    if sys.argv[1:]==['--freeze']:
        if out.exists():raise ValueError('already pinned')
        out.write_text(data)
    if out.read_text()!=data:
        print('changed inputs',sorted(set(data.splitlines())-set(out.read_text().splitlines())))
        raise ValueError('stale '+name)
    print(name,len(data.splitlines()),'verified')
def source(path,names):return [path/n for n in names.split()]
manifest('review-inputs.sha256', [R3/'N05/report.md',R3/'J05/report.md',D/'reviews/R3/05/decision.md',
    D/'reviews/R3/05/input.sha256',D/'work/mix-dev221c/mix.json',D/'work/mix-dev221c/src.sha256',
    D/'baseline/218.sha256',D/'baseline/A1.sha256'])
peers=[]
for parent in (J,R3):
    peers+=source(parent/'V1','patch.py v219.rs c04b219.rs')+source(parent/'V2','patch.py hiz219.rs hiz_math.rs hiz219.metal')
    peers+=source(parent/'C04/src','c04b219.rs')
peers+=source(J/'V1/mirror','mirror_parent.rs c04mirror219.rs check.py fixture.rs adversarial.rs')
peers+=source(J/'V1','census.rs costs.py frames.py')+source(J/'C04/src','c04mirror219.rs')
peers+=source(J/'V2','interface.sha256')
peers+=source(R3/'V3','patch.py v3.rs v3_core.rs partners.sha256')
for name in ['I1','I2','C03']:peers.append(OPS/name/'patch.py')
peers+=source(OPS/'I2','map_patch.py motion_patch.py map_cut219.rs duo-nora.py selftest.py probe.rs')
peers+=source(D/'jobs/02/R3/G1','patch.py gp219.rs')
peers+=source(REAL/'platform/Apple','duo-flight.py duo-nora.py')
peers+=source(REAL/'graphics/src/apple','v219.rs v3.rs v3_core.rs scene.rs geometry.rs render.rs trial.rs mod.rs pipeline.rs frame.rs mirror_crop.rs lab218.rs')
for name in ['patch.py','hiz_math.rs']:
    assert digest(R3/'V2'/name)==digest(D/'reviews/R3/05/input/V2'/name)
manifest('partners.sha256',peers)
