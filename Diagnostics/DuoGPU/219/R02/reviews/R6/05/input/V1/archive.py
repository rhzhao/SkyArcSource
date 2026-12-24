"""Read only sealed Build 221 VS/VO ledgers. No V, GPU or measurement."""
import csv,hashlib,io,json,math,sys,zlib
from pathlib import Path
from patch import D
ROOT=D/'frames/b221/images'
CASES=[('VS01','01-VS-d1q1','VS',1),('VS01','02-VS-d0q1','VS',0),
       ('voProof','01-VO-d0q1','VO',0),('voProof','02-VO-d1q1','VO',1)]


def raw(p):
    assert p.resolve(strict=True)==p and p.is_file() and 0<p.stat().st_size<=4*1024*1024
    return p.read_bytes()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def check():
    print('set,folder,arm,period,rows,missing_count,missing_serials,zero_display_serials,final_seen,completion_sha256')
    for group,name,arm,period in CASES:
        run=ROOT/group/name
        done=json.loads(raw(run.parent/'finished.json'))
        receipt=raw(run/'complete.json')
        assert sha(receipt) in done['runs']
        index=json.loads(receipt)
        def signed(name):
            r=raw(run/name)
            assert sha(r)==index['hashes'][name]
            return r
        app=json.loads(signed('data/nora219.json'))
        meta=json.loads(signed('run.json'))
        assert meta['arm']==app['lab']['requested']==app['lab']['actual']==arm
        assert meta['period']==app['period']==period and app['rows']==690
        assert meta['quality']==app['quality']==1 and not meta.get('recovery')
        assert meta['build']==221 and app['build']=='221' and app['interrupted'] is False
        assert meta['run']==index['run']==app['run']
        assert meta['mode']==app['mode']==('nora-photos' if arm=='VS' else 'nora-stages')
        def table(n):
            b=signed('data/'+n)
            assert app['files_crc32'][n]==f'{zlib.crc32(b):08x}' and b.endswith(b'\n')
            rows=list(csv.DictReader(io.StringIO(b.decode()),strict=True))
            assert len(rows)==690
            return rows
        nora=table('nora.csv')
        flight=table('flight.csv')
        miss=[]
        zero=[]
        for i,(n,f) in enumerate(zip(nora,flight),1):
            assert n['serial']==str(i) and n['id']==f['id'] and n['t']==f['t']
            assert n['present_seen'] in ('0','1') and n['displayed'] in ('0','1')
            show=float(f['present_s'])
            assert math.isfinite(show) and (show==-1 or show>=0)
            assert f['quality']=='1' and f['period']==str(period)
            assert (show==-1)==(n['present_seen']=='0') and (show>0)==(n['displayed']=='1')
            if n['present_seen']!='1': miss.append(i)
            elif show==0: zero.append(i)
        fmt=lambda xs:'|'.join(map(str,xs)) or '-'
        print(group,name,arm,period,len(nora),len(miss),fmt(miss),fmt(zero),nora[-1]['present_seen'],sha(receipt),sep=',')


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B archive.py')
    check()
