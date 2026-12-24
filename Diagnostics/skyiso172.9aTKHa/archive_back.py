from pathlib import Path
import json,os,csv,shutil
t=Path(os.environ['t'])
root=Path('reports/isolation172')
def copy(f,dest):
    if not dest.exists():shutil.copyfile(f,dest)
    assert dest.read_bytes()==f.read_bytes()
for name in ('back','backall'):
    logs=list((t/name).glob('*/run.json'))
    assert len(logs)==1
    cfg=logs[0];path=cfg.parent
    run=json.loads(cfg.read_text())
    assert run['build']==174 and run['mode']==('stages' if name=='back' else 'photos')
    assert run['ids']==['%02d'%i for i in range(1,57)]
    out=root/'raw'/('174-'+name)
    out.mkdir(exist_ok=True)
    for f in [cfg,*(path/'data').glob('*.csv')]:copy(f,out/f.name)
    progress=[s for s in (path/'launch.log').read_text().splitlines() if s.startswith(('Duo ','Metal [','SkyArc A1','A1 RT','SkyArc Apple'))]
    assert 'Duo done rows=%d interrupted=false'%(504 if name=='back' else 56) in progress
    assert not any('ISO ' in s for s in (path/'launch.log').read_text().splitlines())
    (out/'progress.txt').write_text('\n'.join(progress)+'\n')
    if name=='backall':
        dest=root/'images'/'174'
        dest.mkdir(exist_ok=True)
        for f in sorted((path/'data').glob('*.png')):copy(f,dest/f.name)
        assert sorted(p.stem for p in dest.glob('*.png'))==run['ids']
    print('174',name,len(progress),len(list(csv.DictReader((out/'flight.csv').open()))))
