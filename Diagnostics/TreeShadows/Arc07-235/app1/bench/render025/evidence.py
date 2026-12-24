"""Verify capture identity and PNG integrity. No image processing or reencoding."""
import csv,os,re,struct,zlib,hashlib,sys,subprocess,json
from pathlib import Path
from run import D,digest
from collections import defaultdict
R=Path('/Volumes/SkyArcStorage/Deliveries/Materials211')
def valid(p):
    b=p.read_bytes()
    assert b.startswith(b'\x89PNG\r\n\x1a\n')
    i=8
    while i<len(b):
        n,=struct.unpack_from('>I',b,i)
        data=memoryview(b)[i+4:i+8+n]
        assert zlib.crc32(data)==struct.unpack_from('>I',b,i+8+n)[0],p
        tag=b[i+4:i+8]
        i+=n+12
    assert tag==b'IEND' and i==len(b)
    return (*struct.unpack_from('>II',b,16),len(b),hashlib.sha256(b).hexdigest())
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def write(name,rows):
    with (R/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
if __name__=='__main__':
    data=[];main=[]; runs=[]; seen=set()
    exes={digest(D/p):p for p in ['replay','replay2','replay3','replay4','replay5']}
    for job in sorted((D/'run').iterdir()):
        if job.name=='AA-photo':
            mode='photo';quality='2';exe='manual'
        else:
            assert (job/'ok').exists(),job
            meta=json.loads((job/'inputs.json').read_text())
            name,mode,quality,ids,*more=meta['spec'].split(':')
            exe=exes[meta['binary']]
            runs.append({'spec':meta['spec'],'exe':exe,'start':meta['started'],'end':float((job/'ok').read_text()),'path':str(job)})
        if mode not in ['photo','weather','motion','landing']:continue
        by_file=defaultdict(dict)
        for r in read(job/'diff.csv'):
            shot=r['id'];file=shot+'.png'
            if mode=='landing':file='L'+file
            if mode=='motion':file=f"{shot}-{int(r['ms']):05}-0.png"
            if mode=='weather':
                n=len([s for s in by_file if s.startswith(shot+'-')])
                idx=n if r['pair']=='AA' else n-1
                file=f"{shot}-{int(r['ms']):05}-{idx}.png"
            by_file[file][r['pair']]=r
        for file,t in sorted(by_file.items()):
            assert set(t)=={'AA','BB','AB','AB2'}
            paths={}
            for arm,ref in [('A',None),('B',None),('repeatAA','AA'),('repeatBB','BB')]:
                p=job/arm/file
                assert p.exists()==(ref is None or int(t[ref]['n'])+int(t[ref]['alpha'])>0)
                if not p.exists():continue
                w,h,size,sha=valid(p)
                assert (w,h)==((2853,2007) if quality=='2' else (1536,1081))
                seen.add(p)
                row=dict(job=job.name,id=t['AA']['id'],ms=t['AA']['ms'],file=file,arm=arm,width=w,height=h,bytes=size,sha256=sha,path=str(p))
                data.append(row)
                if job.name=='Checked-photo-2':
                    outfile=R/'Checked'/arm/file
                    outfile.parent.mkdir(exist_ok=True,parents=True)
                    if not outfile.exists():subprocess.run(['cp','-c',p,outfile],check=True)
                    assert digest(outfile)==sha
                    paths[arm]=str(outfile)
            if job.name=='Checked-photo-2':
                main.append(dict(id=t['AA']['id'],ms=t['AA']['ms'],first_peak=t['AB']['peak'],control_peak=t['AA']['peak'],candidate_peak=t['BB']['peak'],repeat_peak=t['AB2']['peak'],pixels=t['AB2']['n'],gt8=t['AB2']['gt8'],A=paths['A'],B=paths['B'],A2=paths.get('repeatAA',paths['A']),B2=paths.get('repeatBB',paths['B'])))
    runs.sort(key=lambda x:x['start'])
    assert all(a['end']<=b['start'] for a,b in zip(runs,runs[1:]))
    assert seen==set((D/'run').rglob('*.png'))
    assert [x['id'] for x in main]==[f'{i:02}' for i in range(1,57)]
    write('runs.csv',runs);write('images.csv',sorted(data,key=lambda x:(x['id'],x['job'],x['file'],x['arm'])));write('checked.csv',main)
    print('PNG',len(data),'bytes',sum(x['bytes'] for x in data),'shots',len(main),'serial',len(runs))
