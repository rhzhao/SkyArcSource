"""Stable ordering of the original route. No new phone interaction."""
from package_217 import *
import struct
from collections import Counter
def inspect():
    dest=R/'Duo'
    imgs={}
    for p in sorted(P.glob('photos-217-*')):
        record=json.loads((p/'run.json').read_text())
        assert record['build']==217 and record['mode']=='photos' and p.name==record['run']
        log=(p/'launch.log').read_text()
        assert 'Duo aircraft=Arc07' in log
        with (p/'data/flight.csv').open() as h:rows=list(csv.DictReader(h))
        for name in record['ids']:
            assert name not in imgs
            f=p/'data'/f'{name}.png'
            r=[row for row in rows if row['id']==name][-1]
            assert int(r['period'])==(int(name)-1)//14 and all(int(r[k])==1 for k in ('rt','fx','quality'))
            assert r['weather']=='0'
            with f.open('rb') as h:header=h.read(24)
            assert header[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',header[16:])==(2853,2007)
            imgs[name]=dict(id=name,scene=r['scene'],period='黄昏' if r['period']=='1' else '白天',file=f'{name}.png',source=p.name,sha256=digest(f))
    assert sorted(imgs)==[f'{i:02}' for i in range(1,29)]
    for name,item in sorted(imgs.items()):cp(P/item['source']/'data'/item['file'],dest/'Photos'/item['file'])
    save_csv(dest/'Photos/Index.csv',[imgs[k] for k in sorted(imgs)])
    for f in sorted((D/'jobs/FX13/pulse4').iterdir()):
        if f.is_file():cp(f,dest/'Live'/f.name)
    for src in (D/'jobs/FX13/analyze.py',D/'jobs/FX13/test_analysis.py'):cp(src,dest/'Live'/src.name)
    for kind in ('timing','city','photos','stages'):
        for p in sorted(P.glob(kind+'-217-*')):
            for f in sorted((p/'data').glob('*.csv'))+[p/'run.json']:
                cp(f,dest/'Raw'/p.name/f.relative_to(p))
    print(len(imgs),'photos + live telemetry')
if __name__=='__main__':inspect()
