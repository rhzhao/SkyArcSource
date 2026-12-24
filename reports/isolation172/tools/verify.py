"""Check raw captures, the unchanged solver input, and hashes of all archived shaders."""
from analyze import base,raw,read,cams,write,span
from pathlib import Path
from hashlib import sha256
import re,tarfile,json,tempfile
from shaders import make_shaders

def checksum(data):return sha256(data).hexdigest()
def test_sources():
    with tarfile.open(base/'checks/diagnostic173.tgz') as tar,tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        src=tar.extractfile('172.metal').read()
        make_shaders(src.decode(),d)
        edits=(base/'checks/diagnostic173.sha256').read_text().splitlines()
        assert len(edits)==8
        for pair in edits:
            val,name=pair.split()
            assert checksum(tar.extractfile(name).read())==val

        data=(base/'checks/generations.sha256').read_text().splitlines()
        assert len(data)==16
        for pair in data:
            val,name=pair.split()
            text=src if name=='172.metal' else tar.extractfile('graphics/src/apple/'+name).read()
            assert checksum(text)==val
            if name!='172.metal':
                assert (d/name).read_bytes()==text
    with tarfile.open(base.parent/'duo170/checks/172.tgz') as tar:
        files=[f for f in tar if f.isfile() and not Path(f.name).name.startswith('._')]
        assert len(files)==48
        diff=[f.name for f in files if tar.extractfile(f).read()!=(base.parents[1]/f.name).read_bytes()]
    print('MSL reference and 15 generated sources match. Original 172 files differing in current tree',diff)
    return diff

def run():
    reference={}
    keys='period t x y z speed mach bank yaw pitch'.split()
    def pose(row):return tuple(row[k] for k in keys)
    for r in read(raw/'172-A1'/'flight.csv'):
        reference[r['id']]=pose(r)
    assert len(reference)==56
    records=[]
    for cfg in sorted(raw.glob('*/run.json')):
        p=cfg.parent
        run=json.loads(cfg.read_text())
        data=read(p/'flight.csv')
        build=run['build']
        mode=run['mode']
        rt=str(run.get('rt',1))
        assert data
        for r in data:
            values=tuple(r[k] for k in 'quality rt fx w h out_w out_h low_power interrupted status mist_test full_mirror'.split())
            assert values==('1',rt,'1','1536','1081','2853','2007','0','0','4','0','0'),(p,r)
            assert float(r['gpu_end_s'])>float(r['gpu_start_s'])>0
            if mode in ('stages','photos') or build==173:
                if r.get('pose','0')=='0':assert reference[r['id']]==pose(r),(p,r,reference[r['id']])
            if build==173:
                assert r['streaming']=='0'
                assert r['id'] in cams
        lines=(p/'progress.txt').read_text() if (p/'progress.txt').exists() else ''
        if lines and rt=='1':
            assert 'SkyArc A1 Metal hardware RT • 4947196 triangles' in lines
            assert 'Metal [1536, 1081] → [2853, 2007] MetalFX available=true' in lines
        if build==173:
            assert f'Duo done rows={len(data)} interrupted=false' in lines
            if 'G' in run['arms']:assert 'geometry full=3628816 proxy=191316 common_rock=106068' in lines
            for arm in set(run['arms'])-set('AG'):
                for period in ({int(r['period']) for r in data} if arm=='N' else {0}):
                    assert f'ISO ready {arm} period={period}' in lines,(p,arm,period)
            if mode!='photos':
                for r in data:
                    if mode=='timing' and float(r['segment_s'])<.45:continue
                    if mode=='stages' and int(r['rep'])<3:continue
                    assert r['thermal'] in ('0','1','2')
        timed = ([r for r in data if float(r['segment_s'])>=.45] if build==173 else [r for r in data if float(r['t'])>=0]) if mode in ('timing','city') else []
        bad_time=sum(float(r['present_s'])<=0 for r in timed)
        d=re.search(r'([0-9.]+)s build',lines)
        records.append(dict(run=p.name,build=build,mode=mode,order=','.join(dict.fromkeys(r['id'] for r in data)),rt=rt,
                 views=len(set(r['id'] for r in data)),frames=len(data),timed=len(timed),missing_after_warmup=bad_time,thermal=span(r['thermal'] for r in data),
                 streaming=sum(int(r['streaming']) for r in data),missing_present=sum(float(r['present_s'])<=0 for r in data),
                 allocated_max_mib=max(int(r['allocated_bytes']) for r in data)/1048576,
                 scene_build_s=float(d[1]) if d else '',flight_sha256=checksum((p/'flight.csv').read_bytes())))
    write('checks/runs.csv',records)
    print('Verified files',len(records),'rows per build and mode')
    for key in sorted({(s['build'],s['mode']) for s in records}):
        print(*key,sum(s['frames'] for s in records if key==(s['build'],s['mode'])))
    test_sources()
if __name__=='__main__':run()
