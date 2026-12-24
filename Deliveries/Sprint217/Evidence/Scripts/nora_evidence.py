"""Attach the complete offline audit. No communication with the device or new capture."""
from freeze_nora import D,P,R,put,read,digest
import re,runpy,json
from pathlib import Path
J=D/'jobs'
for src in (J/'FX05/verified').iterdir(): 
    if src.is_file(): put(src,'Audit/verified/'+src.name)
for name in ('inspect217.py','test_inspect217.py','verified-tests.log'):
    put(J/'FX05'/name,'Audit/'+name)
for src in sorted((J/'FX14').glob('*')):
    if src.is_file():put(src,'Stages/'+src.name)
for src in sorted((J/'FX12/lakeexit').glob('*')):
    if src.is_file():put(src,'Mac/SeaExit/'+src.name)
for name in ('report.md','continuity.py'):
    put(J/'FX12'/name,'Mac/'+name)
for ref in read(R/'Trace.csv'):
    path=P/ref['source']/'launch.log'
    assert digest(path)==ref['log_sha']
    assert not re.search(r'[A-Fa-f0-9]{8}-[A-Fa-f0-9]{16}|/Users/|DeviceIdentifier',path.read_text())
    put(path,ref['folder']+'/launch.log')
for p in ('Dusk','Day'):
    for i in (1,2,3,4):
        path=R/p/f'Flight{i}'
        fun=runpy.run_path(str(R/'Track/duo-nora.py'))['validate']
        assert json.loads(json.dumps(fun(path)))==json.loads((path/'metrics.json').read_text())
print('audit attached')
for period in ('Dusk','Day'):
    for i in range(1,5):
        n=f'{i:02}.png'
        put(R/period/n,f'{period}/Anchors/data/{n}')
put(Path(__file__).with_name('check_bundle.py'),'check_bundle.py')
