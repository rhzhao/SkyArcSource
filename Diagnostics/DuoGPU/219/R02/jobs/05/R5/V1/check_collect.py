"""Handmade synthetic inputs only. Never calls a collector, I2, V3 proof or a clock."""
import ast
import hashlib
import json
from pathlib import Path
import runpy
import sys
import tempfile
import zlib

from check_cpu import D, HERE, stub
import collector
import frames

FLIGHT=D/'reviews/R3/01/input/I2/full/platform/Apple/duo-flight.py'
MODE='nora-stages'
RUN='cpu-test'
START=f'Duo start mode={MODE} run={RUN} legs=5\n'
DONE='Duo done rows=690 interrupted=false\n'
CLOSE='V219 closed valid=true\n'
LOG=START+DONE+CLOSE


def reject(call, *a):
    try:
        call(*a)
    except (ValueError,RuntimeError,TimeoutError,OSError):
        return
    raise AssertionError('unexpected acceptance')


def test_gate():
    # Only syntax-check transformed source. The two independent pure functions
    # see the same complete lines and synthetic numbers.
    source=FLIGHT.read_text()
    text=collector.after_flush(source)
    ast.parse(text)
    assert text.count('def barrier(')==1
    assert text.index('if ready219:')<text.index('# Keep the console attached')
    assert text.split('# Keep the console attached')[1]==source.split('# Keep the console attached')[1]
    reject(collector.after_flush,text)
    reject(collector.after_flush,source.replace(' + 700',' + 701'))
    peer=runpy.run_path(str(HERE.parent/'V3/host_hooks.py'))
    reject(collector.after_flush,peer['after_flush'](source))
    reject(peer['after_flush'],text)
    def v3(s,*args):
        return peer['barrier'](s.rpartition('\n')[0].splitlines(),*args)
    faults=[
        (DONE+CLOSE,0,None,False),(START+CLOSE,0,None,False),
        (LOG.replace('690','689'),0,None,False),(LOG.replace('cpu-test','other'),0,None,False),
        (LOG.replace('nora-stages','nora-photos'),0,None,False),
        (START+LOG,0,None,False),(LOG+DONE,0,None,False),(LOG+CLOSE,0,None,False),
        (LOG.replace('valid=true','valid=false'),0,None,False),
        (LOG.replace('interrupted=false','interrupted=true'),0,None,False),
        (START+DONE,8,8,False),(LOG,8,8,False),(LOG,2,8,False),
        (START+DONE,4,8,True),(START,4,8,False),(START,4,None,True),
        (LOG,float('nan'),None,False),(LOG,4,float('inf'),False),
        (LOG[:-1],2,None,True)]
    for prefix in ('V3 INVALID','V1 invalid','V1 staging rejected','V1 receipt unavailable','V1 plan rejected',
                   'Duo capture allocation failed','Duo save error','Duo photo error','Duo219 stale',
                   'Metal submission error','Metal render target allocation failed'):
        faults.append((LOG+prefix+' forced\n',0,None,False))
    for gate in (collector.barrier,v3):
        for raw,now,until,exit in faults:
            reject(gate,raw,MODE,RUN,now,until,exit)
        assert gate('',MODE,RUN,1)==(False,None)
        assert gate(START,MODE,RUN,2)==(False,None)
        assert gate(START+DONE,MODE,RUN,3)==(False,8)
        assert gate(LOG[:-1],MODE,RUN,4,8)==(False,8)
        assert gate(LOG,MODE,RUN,7,8)==(True,8)
        assert gate(LOG,MODE,RUN,7,None,True)==(True,None)
    print('V1 and V3 barriers agree on 6 transitions and',len(faults),'faults each')
    print('I2 transformed text parses, duplicate/mixed hooks and changed anchor rejected')


def test_local(root,arm,mode):
    run=root/(arm+'-'+mode)
    data=run/'data'
    data.mkdir(parents=True)
    stub(data,arm,mode,'zero-display')
    path=data/'nora219.json'
    app=json.loads(path.read_bytes())
    app['run']=RUN
    path.write_text(json.dumps(app))
    base=dict(run=RUN,build=221,mode=mode,arm=arm,quality=1,period=1,model='Arc07',
              library_sha256='synthetic',resources='none',weather=0,content='synthetic')
    (run/'run.json').write_text(json.dumps(base))
    (run/'launch.log').write_text(LOG.replace(MODE,mode))
    v3=arm=='VO' and mode==MODE
    if v3: (data/'v3.seal').write_text('VO,690,'+RUN+'\n')
    table=[frames.HEADER]
    for i in range(1,691):
        active=int(i>39)
        proposed=active*int(arm=='VO')
        table.append(','.join(map(str,(i,arm,23,22,active,active,active,proposed,active,proposed,
                                        '1'*16,'2'*16,'3'*16,'3'*16,1))))
    (data/'v1.frames.csv').write_text('\n'.join(table)+'\n')
    names=[p for p in run.rglob('*') if p.is_file()]
    original={p:p.read_bytes() for p in names}
    def sign():
        sums={str(p.relative_to(run)):hashlib.sha256(p.read_bytes()).hexdigest() for p in names if p.exists()}
        (run/'complete.json').write_text(json.dumps(dict(run=RUN,hashes=sums)))
    sign()
    clean=frames.preflight(run)
    assert clean[0]['empty_frames']==39 and clean[0]['slots']==651
    # Passing local preflight must not itself authorize a proof.
    reject(frames.verify,run,FLIGHT)
    n=0
    def corrupt(p,raw,redo=True):
        nonlocal n
        old=p.read_bytes()
        p.write_bytes(raw)
        if redo: sign()
        reject(frames.preflight,run)
        p.write_bytes(old)
        sign()
        n+=1
    console=run/'launch.log'
    corrupt(console,original[console]+b'extra\n',False)
    corrupt(console,original[console][:-len(CLOSE)])
    corrupt(console,original[console][:-1])
    corrupt(console,original[console]+CLOSE.encode())
    corrupt(run/'run.json',json.dumps(dict(base,recovery=True)).encode())
    corrupt(path,json.dumps(dict(app,lab=dict(app['lab'],requested='A'))).encode())
    corrupt(path,json.dumps(dict(app,files_crc32=dict(app['files_crc32'],**{'nora.csv':'bad'}))).encode())
    for file in ('flight.csv','route218.csv','nora.csv','v1.frames.csv'):
        p=data/file
        corrupt(p,original[p][:-1])
    if v3:
        seal=data/'v3.seal'
        corrupt(seal,b'VB,690,cpu-test\n')
        corrupt(seal,b'VO,690,wrong\n')
        seal.rename(run/'detached')
        sign()
        reject(frames.preflight,run)
        (run/'detached').rename(seal)
        sign()
        n+=1
    for name in ('v1.frames.csv.part','v3.seal.part','v3.invalid'):
        p=data/name
        p.touch()
        reject(frames.preflight,run)
        p.unlink()
        n+=1
    for p in (run/'run.json',run/'launch.log',data/'nora.csv'):
        other=p.with_suffix('.foreign')
        p.rename(other)
        p.symlink_to(other)
        reject(frames.preflight,run)
        p.unlink()
        other.rename(p)
        n+=1
    # Mutate the last row even after recomputing outer hashes and inner CRC.
    for file,field,bad in [('flight.csv','status','3'),('flight.csv','gpu_start_s','nan'),
                           ('nora.csv','present_seen','0'),('nora.csv','submit_s','1'),
                           ('nora.csv','displayed','1'),('nora.csv','id','9'),
                           ('route218.csv','charged','10'),('route218.csv','library_origin','F'),
                           ('route218.csv','serial','1'),('route218.csv','actual','A'),
                           ('v1.frames.csv','uploads','0'*16),('v1.frames.csv','merged_hash','0'*16),
                           ('v1.frames.csv','valid','0'),('v1.frames.csv','tris','01')]:
        p=data/file
        lines=original[p].decode().splitlines()
        last=lines[-1].split(',')
        last[lines[0].split(',').index(field)]=bad
        lines[-1]=','.join(last)
        raw=('\n'.join(lines)+'\n').encode()
        p.write_bytes(raw)
        if file!='v1.frames.csv':
            edited=json.loads(original[path])
            edited['files_crc32'][file]=f'{zlib.crc32(raw):08x}'
            path.write_text(json.dumps(edited))
        sign()
        reject(frames.preflight,run)
        p.write_bytes(original[p])
        path.write_bytes(original[path])
        sign()
        n+=1
    assert clean==frames.preflight(run)
    print(arm,mode,'synthetic local preflight, rejected',n,'mutations including 14 recomputed final rows')
    return clean


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_collect.py')
    test_gate()
    root=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='host-'))
    clean=test_local(root,'VS',MODE)
    other=test_local(root,'VO',MODE)
    frames.compare(clean,other)
    other[2]['period']=0
    reject(frames.compare,clean,other)
    test_local(root,'VS','nora-photos')
    test_local(root,'VO','nora-photos')
    print('Synthetic pair agrees, cross-period rejected. No real I2/V3 proof consumed.')
