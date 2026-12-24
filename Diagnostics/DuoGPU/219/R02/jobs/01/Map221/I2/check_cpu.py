"""Read frozen 221 original records. Only synthetic fixtures and private clone stubs use tmp/."""
from collections import Counter
import json
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import zlib

HERE = Path(__file__).resolve().parent
D = HERE.parents[3]
F = D/'frames/b221/map'
P = D/'jobs/01/R3/I2'
S = D/'packages/dev221c/proof/src'
v = SimpleNamespace(**runpy.run_path(str(HERE/'map_replay.py')))
p = runpy.run_path(str(HERE/'patch.py'))
assert __debug__
cases = []


def reject(label, fn):
    try:
        fn()
    except (ValueError,OSError,KeyError):
        cases.append(label)
        return
    raise AssertionError(label)


def original():
    # Only the pure analyze functions are called. main, launch, record and collect never run.
    for file,expected in [('duo-map-cut.py','d8553f996320cf7f356f7e6791ec40cb5577433f7522f87e69690cfe4663c1ed'),
                          ('duo-nora.py','1fb627cd58b85fd2a42bdf637f1b35b2d35d081657a3e1018d0a2333dbb143cf')]:
        assert v.sha((P/file).read_bytes())==expected
    old=runpy.run_path(str(P/'duo-map-cut.py'))['analyze']
    platform=S/'platform/Apple'
    assert v.sha((platform/'duo-map-cut.py').read_bytes())=='a1fc61f76dbd571cb3b82a5fa070b345ad377bd7fac59820980e38b645989119'
    assert v.sha((platform/'duo-nora.py').read_bytes())=='f81ba750c7e517772c2874348963ab57232bdafc346926764ee2da2c5b833399'
    offline=runpy.run_path(str(platform/'duo-map-cut.py'))['offline']
    paths=list(v.scan(F))
    assert len(paths)==8
    all_runs=[]
    for i,path in enumerate(paths,1):
        meta,data,saved,receipt=v.archive(path)
        result=v.replay(path)
        assert offline(path)==saved
        strict=old(meta,data['launch.log'].decode())[0]
        assert strict['status']==saved['status']==result['original']['status']=='incomplete'
        assert strict['flight_eligible']==result['acceptance']==result['flight_eligible']==False
        assert result['view_evidence']=='vp_unproven' and result['remaining_to_60']==58
        assert result['map_submissions']==2 and result['flight_submissions']==(60 if meta['entry']=='flight' else 0)
        assert result['gpu_completed_map_serials']==[1,2] and result['complete_callback_coverage']
        assert result['zero_present_map_serials']==([2] if meta['entry']=='flight' else [1,2])
        assert result['streaming']['last_snapshot_settled'] and not result['streaming']['issues']
        assert all(r['present_callback_before_gpu_end'] for r in result['callbacks']
                   if r['presentation']=='zero_not_displayed')
        assert result['final_settled_display']=='unproven' and result['display']!='display_complete'
        assert result['first_screen']==('displayed' if i in (2,5,6) else 'unproven')
        assert (result['cut_to_first_present_ms'] is not None)==(i in (2,5,6))
        wire=result['export']['console']
        assert wire['status']==('delimiter_anomaly' if i==3 else 'complete')
        assert not wire['missing_seq'] and not wire['duplicates'] and wire['ordered']
        assert wire['end']['reserved']+1==wire['events']
        if i==3:
            issue,=wire['issues']
            assert issue['seq']==195 and issue['cr_before_lf']==2 and issue['event']=='expand'
            pos=issue['offset']
            line=data['launch.log'][pos:].split(b'\n',1)[0]
            assert line.endswith(b'}\r\r') and v.record(line[10:])['seq']==195
            assert strict['errors'].count('Event sequence gap')==702
        row=dict(directory=path.parent.name,run=meta['run'],receipt_sha256=receipt,
                 original_status=saved['status'],r3_status=strict['status'],
                 r3_failures=dict(Counter('missing vp' if "'vp'" in msg else msg for msg in strict['errors'])),
                 frame_count=result['map_submissions'], console=wire['status'])
        all_runs.append(row)
        print(row['directory'],row['r3_status'],row['r3_failures'],row['console'])
    print('8 sealed 221 originals, strict R3 failures retained. GPU 16/16, zero timestamps 12/16, settled display 0/8.')
    return all_runs


def patch_test(tmp):
    target=p['RENDER']
    root=tmp/'work/normal'
    p['apply'].__globals__['WORK']=tmp/'work'
    dst=root/target
    dst.parent.mkdir(parents=True)
    reject('app path',lambda:p['apply'](tmp/'work/app'))
    reject('non-clone',lambda:p['apply'](tmp))
    for base in (S,P/'opt-in'):
        src=(base/target).read_bytes()
        dst.write_bytes(src)
        p['apply'](root)
        after=dst.read_bytes()
        if base==S:
            assert after==(HERE/'full'/target).read_bytes()
        assert src.split(p['MARK'].encode())[0]==after.split(p['NEW'].encode())[0]
        for left,right in [(b'    pub(in super::super) fn event(',b'            std::thread::sleep(std::time::Duration::from_millis(50));'),
                           (b'    fn bundle_build()',b'        let (uploads, charged_bytes) = scene.uploaded();'),
                           (b'    pub(super) fn submitted(',b'\x00')]:
            assert src.split(left)[1].split(right)[0]==after.split(left)[1].split(right)[0]
        reject('double apply',lambda:p['apply'](root))
        dst.write_bytes(after+b'\n')
        reject('modified revert',lambda:p['revert'](root))
        dst.write_bytes(after)
        p['revert'](root)
        assert dst.read_bytes()==src
        dst.write_bytes(src+b' ')
        reject('drift',lambda:p['apply'](root))
    print('221c + R3: reversible in isolated stubs, renderer prefix, callbacks, sampling loop and scheduling intact')


def artificial(tmp):
    # No archived callbacks are changed. The following small records are invented unit inputs only.
    _,data,_,_=v.archive(next(v.scan(F)))
    lab=v.record(data['libraries.json'])
    meta=dict(schema=2,run='map-unit-test',entry='cold',mode='cold-map',quality=1,period=1,build=222,stop='idle')
    run=meta['run']
    host=v.record(data['before.json'])
    host['app']['bundleVersion']='222'
    events=[]
    def add(k,t,**fields):
        events.append(dict(run=run,event=k,s=t,seq=len(events),**fields))
    add('renderer',1,entry='cold',build=222)
    add('cut',2,flight_frames=0)
    add('notes',3,start_s=2.7,phase='absent',ok=True,bytes=0)
    add('texture',4,start_s=3.5,bytes=100)
    add('ready',5,lab=lab)
    phases=['init','scene_build_start','rt_gate','lib_apple','lib_hardware','content_digest','scene_build_end']
    extra='content='+lab['content']+' res='+lab['resources']
    add('load',6,detail=dict(schema=1,enabled=True,phases=[dict(phase=k,ms=i,extra=extra) for i,k in enumerate(phases)]))
    add('stream',7,start_s=6.5,jobs=0,missing=[],active=1,wanted=1,pending=False,uploads=1,
        charged_bytes=100,resident_bytes=100,settle=False,stopped=False)
    for i,t in [(1,10),(2,20)]:
        add('frame',t,map=True,serial=i,start_s=t-.5,submit_s=t-.1,quality=1,period=1,rt=True,
            fx=True,preview=False,w=1536,h=1081,out_w=2853,out_h=2007,camera=0,library=1,
            allocated_bytes=100,x=12,y=34,z=56,streaming=False,vp=[1.0]*16,encode_ms=4,drawable_ms=1)
        add('present',t+3,map=True,serial=i,present_s=t+2)
        add('complete',t+4,map=True,serial=i,status=4,gpu_start_s=t+.1,gpu_end_s=t+1)
    add('end',25,stop='idle',reserved=len(events))
    def assess(items):
        return v.analyze(items,meta,True)
    result=assess(events)
    assert result['display']=='display_complete' and result['final_settled_display']=='displayed'
    assert result['natural_short'] and result['remaining_to_60']==58
    def variant(i,**fields):
        alt=events.copy()
        alt[i]=dict(alt[i],**fields)
        return assess(alt)
    for i,update in [(8,dict(present_s=0)),(8,dict(present_s=-1)),(8,dict(present_s=10.2)),
                     (8,dict(present_s=14)),(9,dict(status=5)),(9,dict(gpu_end_s=10)),
                     (9,dict(gpu_start_s=8)),(7,dict(rt=False)),(7,dict(fx=False)),(7,dict(camera=8)),
                     (7,dict(library=2)),(7,dict(vp=None)),(7,dict(period=0)),(7,dict(quality=2)),
                     (4,dict(lab=dict(lab,seal='0'*16))),(7,dict(vp=[0]*16)),(1,dict(flight_frames=60))]:
        out=variant(i,**update)
        assert out['first_screen']=='unproven' and out['cut_to_first_present_ms'] is None
        cases.append('first '+str(i)+' '+str(next(iter(update))))
    assert variant(8,present_s=0)['callbacks'][0]['state']=='gpu_completed_not_displayed'
    assert variant(11,present_s=0)['display']=='first_displayed_later_incomplete'
    assert variant(11,present_s=11)['callbacks'][1]['presentation']=='invalid_or_unordered'
    for i in (7,8,9):
        for alt in (events[:i]+events[i+1:],events[:i]+[events[i]]+events[i:]):
            assert assess(alt)['first_screen']=='unproven'
            cases.append('missing/duplicate '+str(i))
    assert variant(6,pending=True,jobs=1)['final_settled_display']=='unproven'
    assert variant(10,streaming=True)['final_settled_display']=='unproven'
    assert variant(6,missing=[-1])['streaming']['issues']
    print('Synthetic only: full display, zero, missing, duplicate, GPU errors, quality drift, timing order, unsettled stream')
    enc=lambda obj:json.dumps(obj,separators=(',',':')).encode()
    lines=[enc(r)+b'\n' for r in events]
    body=b''.join(lines)
    marker=dict(schema=1,run=run,entry='cold',build=222,lines=len(lines),reserved=len(lines)-1,
                crc32=f'{zlib.crc32(body):08x}',bytes=len(body),stop='idle')
    path=tmp/'archive'
    path.mkdir()
    def files(raw,receipt,console=None):
        contents={'run.json':enc(meta),'before.json':enc(host),'after.json':enc(host),
                  v.RAW:raw, v.COMMIT:enc(receipt)}
        if console is not None:
            contents.update({k:b'' for k in v.REQUIRED if k not in contents})
            contents['launch.log']=console
            contents['metrics.json']=enc(dict(run=run,status='incomplete',errors=['synthetic'],flight_eligible=False,
                                              log_sha256=v.sha(console)))
        for k,b in contents.items():
            (path/k).write_bytes(b)
        (path/'complete.json').write_bytes(enc(dict(run=run,hashes={k:v.sha(b) for k,b in contents.items()})))
        return v.replay(path)
    assert files(body,marker)['display']=='display_complete'
    assert files(body,dict(marker,crc32='00000000'))['first_screen']=='unproven'
    assert files(body[:-1],marker)['display']!='display_complete'
    assert files(body,dict(marker,run='map-other'))['display']!='display_complete'
    console=b''.join(v.PREFIX+x for x in lines)
    assert files(body,marker,console)['display']=='display_complete'
    torn=files(body,marker,console[:-4])
    assert torn['original']['status']=='incomplete' and torn['export']['console']['status']=='truncated_or_gap'
    assert torn['display']=='display_complete' and not torn['acceptance'] and torn['evidence']==v.RAW
    mixed=files(body,marker,console.replace(b'"present_s":12',b'"present_s":0'))
    assert mixed['export']['console_conflicts']==[8] and mixed['first_screen']=='unproven'
    gap=console.replace(v.PREFIX+lines[8],b'')
    assert v.parse(gap,run,True)[1]['missing_seq']==[8]
    assert v.parse(console+v.PREFIX+lines[8],run,True)[1]['duplicates']
    assert v.parse(console.replace(b'"seq":8',b'"seq":8,"seq":8'),run,True)[1]['status']=='truncated_or_gap'
    assert v.parse(console[:-1],run,True)[1]['status']=='truncated_or_gap'
    reject('no complete',lambda:v.replay(tmp))
    (path/'launch.log').write_bytes(b'changed')
    reject('hash drift',lambda:v.replay(path))
    print('Synthetic only: no-console, sealed file, CRC, wrong run, truncation, conflict, explicit gaps, archive mutation')


if __name__=='__main__':
    original()
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as d:
        patch_test(Path(d))
        artificial(Path(d))
    print('Guard cases:',len(cases),'plus explicit assertions. No device result or acceptance.')
