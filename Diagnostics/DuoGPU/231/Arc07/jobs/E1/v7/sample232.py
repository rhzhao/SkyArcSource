"""Build isolated synthetic fixtures and a read-only legacy positive control.
The synthetic PNGs contain position codes, not rendered scene data.
"""
from pathlib import Path
import csv
import json
import os
import runpy
import shutil
import struct
import subprocess
import sys
import zlib
from collections import defaultdict
from datetime import datetime,timedelta
from archive221 import mirror_draws
from basecheck232 import intervals
from cpu232 import B, HERE, O, both, digest
import collect232 as c

def put(p, obj):
    with p.open('x') as fp:
        json.dump(obj,fp,sort_keys=True,indent=2)

def load(path):
    return json.loads(path.read_text())

def crc(data):
    return f'{zlib.crc32(data):08x}'

def legacy(out):
    # Do not edit the old run or trust new fixture data in its place.
    src=O/'runs/r6-day-F'
    dst=out/'legacy230-control'
    dst.mkdir()
    (dst/'data').mkdir()
    rec=load(src/'record.json')
    for key,expected in rec['hashes'].items():
        assert digest(src/key)==expected
        if key=='launch.log' or key.startswith('data/'):
            subprocess.run(['cp','-c',src/key,dst/key],check=True)
    spec=load(src/'spec.json')
    meta=dict(arm='F',mode='nora-photos',period=0,build=230,ids=['01','02','03','04','05'],
              model='Arc07',quality=1,weather=0,run=spec['label'])
    put(dst/'run.json',meta)
    old=runpy.run_path(str(B/'platform/Apple/duo-nora.py'))['validate'](dst)
    new=runpy.run_path(str(out/'duo-nora.py'))['validate'](dst)
    assert new==old and len(old['photos'])==5 and old['rows']==690
    put(out/'legacy230-positive.json',dict(origin=str(src),old_validator=digest(B/'platform/Apple/duo-nora.py'),
                                         new_validator=digest(out/'duo-nora.py'),identical=True,result=old))
    print('legacy 230 unchanged',old['rows'],len(old['photos']),flush=True)

def chunk(kind,data):
    return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))

def png_stream():
    # A cached deflate prefix, followed by a unique four-byte frame code.
    # Yield no photos to the user. These are intentionally synthetic test bytes.
    w,h=2853,2007
    prefix=bytes((w*4+1)*h-4)
    z=zlib.compressobj(6)
    head=z.compress(prefix)
    seed=zlib.crc32(bytes((w*h-1)*4))
    header=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
    def image(index):
        code=struct.pack('>I',(index<<8)|255)
        writer=z.copy()
        body=head+writer.compress(code)+writer.flush()
        encoded=header+chunk(b'IDAT',body)+chunk(b'IEND',b'')
        return encoded, f'{zlib.crc32(code,seed):08x}'
    return image

def bundle():
    pins={k:{'F':f,'FN':c.digest(('TEST-ONLY-'+k).encode()) if k in ('daylight','clear_dusk') else f}
          for k,f in c.FROZEN_F.items()}
    return dict(version='0.10.39',synthetic=True,build=232,libs=pins,arms={'FN':'TEST ONLY'})

def flight_fixture(out,name,period=0,arm='F',kind='nora-photos'):
    assert name.startswith('TEST-')
    root=out/name
    root.mkdir()
    data=root/'data'
    data.mkdir()
    photo=kind=='nora-photos'
    if photo and period==0:(data/'Motion').mkdir()
    if not photo:
        source='six2-1-F'
    elif period:
        source='r5-dusk-F' if arm=='F' else 'r6-dusk-F'
    elif arm!='F':
        source='r5-day-F'
    else:
        source='r4-day-F' if name=='TEST-DAY' else 'r6-day-F'
    src=O/'runs'/source
    stamps={k:load(src/f'{k}.json')['at'] for k in ('before','spec','after')}
    # Old packages lack a separate ended marker. This synthetic marker is
    # bounded by the original launch and after times, and never evidence.
    end=datetime.fromisoformat(stamps['after'])-timedelta(milliseconds=100)
    old=src/'data'
    labdata=load(old/'nora219.json')
    label=f"ArcF232-{arm}-{name}"
    spec=dict(arm=arm,build=232,label=label,period=period,kind=kind,
              args=c.capture(label,kind,arm,period),synthetic=True,source=str(src),at=stamps['spec'])
    put(root/'spec.json',spec)
    put(root/'ended.json',dict(at=end.isoformat(timespec='milliseconds'),epoch=end.timestamp(),synthetic=True))
    for marker in ('before','after'):
        put(root/f'{marker}.json',dict(build=232,version=bundle()['version'],pin='0'*64,
            connection='wired',bundle='org.skyarc.flightlab',matched=True,synthetic=True,at=stamps[marker]))
    v=runpy.run_path(str(out/'duo-nora.py'))
    app=labdata
    oldlabel=app['run']
    app.update(build='232',run=label,synthetic=True)
    x=app['lab']
    x['requested']=x['actual']=arm
    for k,item in x['libs'].items():
        if k!='apple' and item['loaded']:
            item.update(origin=arm,sha256=bundle()['libs'][k][arm])
    x['seal']=v['generation'](x)
    for file in ('flight.csv','nora.csv'):
        original=old/file
        assert digest(original)==load(src/'record.json')['hashes']['data/'+file]
        (data/file).write_bytes(original.read_bytes())
    original=(old/'route218.csv').read_text()
    if arm!='F':
        original=original.replace(',F,',',FN,').replace(',F,',',FN,').replace(',F\n',',FN\n')
        original=original.replace(c.FROZEN_F['daylight'],bundle()['libs']['daylight'][arm])
        original=original.replace(c.FROZEN_F['clear_dusk'],bundle()['libs']['clear_dusk'][arm])
    (data/'route218.csv').write_text(original)
    logs=[line.replace(oldlabel,label) for line in (src/'launch.log').read_text().splitlines()
          if not line.startswith(('S07Tiles','Duo done ','App terminated'))]
    if arm!='F':
        for j,line in enumerate(logs):
            if line.startswith('Duo219'):
                line=line.replace('=F','=FN')
                for key,d in c.FROZEN_F.items():line=line.replace(d,bundle()['libs'][key][arm])
                logs[j]=line
    logs.insert(0,'SYNTHETIC OFFLINE FIXTURE. NO PHONE. NO NEW PERFORMANCE OR IMAGE EVIDENCE.')
    if photo:
        app['capture232']=('two60','fixed')[period]
        parents=defaultdict(list)
        for r in csv.DictReader((O/'jobs/D1/parent.csv').open()):
            p,i,j=(int(r[k]) for k in ('page','first_index','end_index'))
            parents[int(r['serial'])].append([p,'facade_vs + facade_fs',v['WIDTHS232'][p],i,j,v['LENGTHS232'][p]])
        frames=[json.loads(x) for x in (out/'camera_cpu.jsonl').read_text().splitlines()]
        cars=[json.loads(x) for x in (out/'traffic_cpu.jsonl').read_text().splitlines()]
        mirrors=mirror_draws(v)
        scene=[json.loads(x) for x in (out/'base_cpu.jsonl').read_text().splitlines()]
        trace=list(csv.DictReader((data/'nora.csv').open()))
        image=png_stream()
        rows=[]
        for i,s,marker,names in v['expected232'](period):
            row=trace[s-1]
            png,rawcrc=image(i)
            for filename in names:
                with (data/filename).open('xb') as f: f.write(png)
            # Pure CPU reference only. No device submission or rendered image is claimed.
            active,fine=scene[s][2:4]
            logs.append(f"S07Tiles shot={marker:02} cold=false t={row['t']} settled=true pending=false "
                        f"uploads={row['uploads']} charged={row['charged_bytes']} active={active}")
            base,shadow=intervals(scene[s],v)
            pages=[[k,v['CITY_V_BYTES232'][k] or 140194460,w*v['LENGTHS232'][k],w,bool(k)]
                   for k,w in enumerate(v['WIDTHS232'])]
            binding=dict(serial=s,draws_main=base+parents[s],draws_mirror=shadow+mirrors[s],
                         fine=fine,active=active,vehicles=cars[s-1])
            for name,size,u in zip(('main','mirror'),([1536,1081],[768,541]),both(frames[s-1],period)):
                binding[name]={'epoch':1,'lib':period+2,'origin':arm,
                              'sha':x['libs'][v['LIBS'][period+2]]['sha256'],
                              'sizes20':[10609696,59522528,331376],'hw':True,'view':name,
                              'size':size,'camera':0,'map':False,'preview':False,'period':period,
                              'quality':1,'arc49':False,'globals':u,'pages':pages}
            rows.append(dict(same_city_buffers=True,index=i,id=marker,run=label,clock_bits=frames[s-1][0],files=names,
                             rgba_crc32=rawcrc,gpu=4,content=x['content'],resources=x['resources'],
                             seal=x['seal'],arm=arm,binding=binding))
        (data/'capture232.jsonl').write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rows))
    logs.append(f"Duo done rows={app['rows']} interrupted=false")
    (root/'launch.log').write_text('\n'.join(logs)+'\n')
    paths={p.relative_to(data).as_posix():p for p in data.rglob('*') if p.is_file()}
    app['files_crc32']={k:crc(p.read_bytes()) for k,p in paths.items()}
    if photo:app['files_sha256']={k:digest(p) for k,p in paths.items()}
    put(data/'nora219.json',app)
    if photo:anchor(root)
    return root

def anchor(root):
    meta=root/'data/nora219.json'
    app=load(meta)
    assert app['synthetic'] is True and (root.name.startswith('TEST-') or 'negative' in root.parts)
    assert root.resolve().is_relative_to(HERE/'samples')
    log=root/'launch.log'
    lines=[x for x in log.read_text().splitlines() if not x.startswith('Duo232 manifest ')]
    assert lines[0].startswith('SYNTHETIC OFFLINE FIXTURE.')
    at=next(j for j,x in enumerate(lines) if x.startswith('Duo done '))
    lines.insert(at,'Duo232 manifest run='+app['run']+' sha256='+digest(meta))
    log.write_text('\n'.join(lines)+'\n')

def opts(out):
    return dict(bundle=bundle(),expected_pin='0'*64,validator=out/'duo-nora.py',validator_sha256=digest(out/'duo-nora.py'))

def verify(root):
    result=c.check(root,**opts(root.parent))
    put(root/'record.json',dict(**result,hashes=c.hashes(root)))
    second=c.extra(root,**opts(root.parent))
    assert result==second and not second['identity_verified'] and not second['grant_timing']
    report=second.get('capture232',{})
    print(root.name,second['mode'],second['rows'],report.get('readbacks',0),report.get('image_files',0),
          'timing grant',second['grant_timing'],flush=True)
    return second

def run(out):
    assert out.parent.samefile(HERE/'samples')
    put(out/'SYNTHETIC-ONLY-BUNDLE.json',bundle())
    legacy(out)
    for name,period,arm,kind in [('TEST-TIMING-OFF',0,'F','nora'),('TEST-DUSK',1,'F','nora-photos'),
                                 ('TEST-DAY',0,'F','nora-photos')]:
        root=flight_fixture(out,name,period,arm,kind)
        verify(root)

if __name__=='__main__':run(HERE/'samples'/sys.argv[1])
