"""Read-only inputs. Produce the review delta, provenance and compact evidence inside I2."""
import hashlib,json
from pathlib import Path
import snapshot
import patch
import entry_diag as entry
import map_replay

HERE=patch.HERE
D=patch.D
P=D/'jobs/01/R3/I2'
W=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
M=Path('/Volumes/SkyArcStorage/SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md')
E=HERE/'evidence'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    inputs=[W/n for n in ('AGENTS.md','Architecture/DevelopmentCycle.md','Architecture/DynamicWorldCache.md',
                          'bench/render032/CONTRACT.md')]+[M]
    inputs+=[D/n for n in (
        'baseline/218.sha256','baseline/A1.sha256','reviews/R3/01/input.sha256','reviews/R3/01/decision.md',
        'jobs/01/R3/N01/report.md','jobs/01/R3/J01/report.md','reviews/R4/05/decision.md',
        'jobs/05/R4/N05/report.md','jobs/01/Map221/I2/report.md','jobs/01/Map221/I2/export_tail.rs',
        'jobs/01/Map221/I2/map_replay.py','jobs/01/R4/I1/api.md','jobs/01/R4/I1/patch.py',
        'jobs/01/R4/I1/meter/report.rs','jobs/01/R4/I1/lean/full/graphics/src/apple/meter/worker.rs',
        'jobs/01/R4/C03/api.md','jobs/01/R4/C03/src/lab218_tail.rs','jobs/01/R4/C03/patch.py',
        'jobs/01/R4/C03/report.md','jobs/02/R4/G1/patch.py','jobs/02/R4/G1/host_hooks.py',
        'jobs/05/R5/V1/api.md','jobs/05/R5/V1/patch.py','jobs/05/R5/V1/collector.py','jobs/05/R5/V1/v219.rs',
        'jobs/05/R5/V3/api.md','jobs/05/R5/V3/patch.py','jobs/05/R5/V3/host_hooks.py','jobs/05/R5/V3/verify.py')]
    for r,track,review in [(3,'01','N01'),(3,'01','J01'),(4,'05','N05')]:
        original=D/f'jobs/{track}/R{r}/{review}/report.md'
        assert sha(original) in (D/f'reviews/R{r}/{track}/decision.md').read_text()
    for key in patch.SHA:
        baseline=snapshot.S/key
        assert sha(baseline)==patch.SHA[key]
        inputs.append(baseline)
    for folder,out in [('full','r3-to-r4.diff'),('opt-in','map-r3-to-r4.diff')]:
        delta=[]
        for path in sorted((HERE/folder).rglob('*')):
            if not path.is_file():continue
            name=str(path.relative_to(HERE/folder))
            old=P/folder/name
            inputs.append(old)
            delta.append(snapshot.diff(name,old.read_text(),path.read_text()))
        (HERE/out).write_text(''.join(delta))
    for name in ('motion/changes.patch','motion/check.py'):
        inputs.append(P/name)
        assert (P/name).read_bytes()==(HERE/name).read_bytes()
    base=D/'frames/b221'
    runs=list(map_replay.scan(base/'map'))
    for run in runs:
        inputs.extend(run/file for file in ('complete.json','launch.log','metrics.json'))
    a=base/'timed/balF1/01-A-d0q1'
    inputs.extend(a/n for n in ('complete.json','run.json','data/flight.csv','data/nora.csv','data/nora219.json'))
    case=entry.nora(a)
    frames=case.pop('frames')
    lead=case['identity']['lead_frames']
    case['lead_tail_and_first_formal']=frames[lead-1:lead+1]
    data=dict(acceptance=False,frequency='unknown',fps_adjusted=False,nora=case,
              maps=[entry.archive(run) for run in runs])
    (E/'entry.json').write_text(json.dumps(data,indent=2,allow_nan=False,ensure_ascii=False)+'\n')
    for root in sorted((HERE.parent/'I1/tmp').glob('CPU-FIXTURE-*/Documents/SkyTrials')):
        for case in sorted(root.glob('CPU-FIXTURE-*/checks.json')):
            if all((case.parent/name).is_file() for name in ('device.json','meter.csv')):
                inputs.extend(case.parent/k for k in ('device.json','checks.json','meter.csv'))
    (E/'inputs.sha256').write_text(''.join(f'{sha(p)}  {p}\n' for p in inputs))
    print('Frozen review hashes, 218 anchors, motion delta unchanged, 8 closed archive receipts, Nora windows and R3 deltas OK')


if __name__=='__main__':
    main()
