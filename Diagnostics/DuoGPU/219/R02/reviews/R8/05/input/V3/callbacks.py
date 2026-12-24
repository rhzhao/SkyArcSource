"""Read only Build 221c fixed captures with completed group and signed CSV hashes."""
import csv, hashlib, io, json, zlib
from collections import Counter
from pathlib import Path
from static_check import D, OUT

ROOT=D/'frames/b221/images'
LOCK='844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'

def digest(data):return hashlib.sha256(data).hexdigest()
def raw(p):
    assert p.resolve(strict=True)==p and p.is_file() and 0<p.stat().st_size<=4194304
    return p.read_bytes()

def scan():
    assert digest(raw(D/'packages/dev221c/proof/valid.json'))==LOCK
    seen=set()
    for done in sorted(ROOT.glob('*/finished.json')):
        seals=json.loads(raw(done))['runs']
        files=sorted(done.parent.glob('*/data/nora.csv'))
        if not files:continue
        assert len(seals)==len(set(seals))==len(files),done
        for csvpath in files:
            root=csvpath.parents[1]
            ticket=raw(root/'complete.json')
            assert digest(ticket) in seals
            receipt=json.loads(ticket)
            def signed(name):
                body=raw(root/name)
                assert receipt['hashes'][name]==digest(body)
                return body
            meta=json.loads(signed('run.json'))
            app=json.loads(signed('data/nora219.json'))
            assert meta['lock']==LOCK and meta['build']==221 and app['build']=='221'
            assert app['mode']==meta['mode'] and app['mode'] in ('nora-stages','nora-photos')
            assert meta['run']==app['run']==receipt['run'] and meta['run'] not in seen
            seen.add(meta['run'])
            assert meta['arm']==app['lab']['actual']==app['lab']['requested']
            assert app['period']==meta['period'] in (0,1) and app['quality']==meta['quality']
            assert app['rows']==690 and app['interrupted'] is False
            body=signed('data/nora.csv')
            assert app['files_crc32']['nora.csv']==f'{zlib.crc32(body):08x}' and body.endswith(b'\n')
            rows=list(csv.DictReader(io.StringIO(body.decode()),strict=True))
            assert len(rows)==690
            missing=[]; undisplayed=[]
            for i,r in enumerate(rows,1):
                assert r['serial']==str(i) and r['present_seen'] in ('1','0') and r['displayed'] in ('1','0')
                if r['present_seen']!='1':missing.append(i)
                elif r['displayed']=='0':undisplayed.append(i)
            yield (str(root.relative_to(ROOT)),meta['run'],meta['arm'],meta['mode'],meta['period'],meta['quality'],
                   len(rows),len(missing),'|'.join(map(str,missing)),rows[-1]['present_seen'],len(undisplayed),
                   digest(ticket),digest(body))

def check():
    out=io.StringIO()
    writer=csv.writer(out,lineterminator='\n')
    writer.writerow('folder run arm mode period quality rows missing missing_serials final_seen seen_but_undisplayed receipt_sha256 nora_sha256'.split())
    by_group=Counter()
    for row in scan():
        writer.writerow(row)
        by_group[row[2],row[4]]+=1
        if row[7] or row[2] in ('VS','VO'):print(row[0],row[6:11])
    assert sum(by_group.values())>0
    for k,n in sorted(by_group.items()): print(k,n,'sealed runs')
    return out.getvalue()

if __name__=='__main__':
    if not __debug__:raise SystemExit('requires assertions')
    path=Path(__file__).with_name('callbacks.csv')
    assert path.read_text()==check(),'new or changed evidence'
