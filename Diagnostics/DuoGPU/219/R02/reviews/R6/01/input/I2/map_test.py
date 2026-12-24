"""In-memory map trace tests and parse-only checks, without a device."""
import json,zlib
import runpy
import subprocess
import tempfile
from pathlib import Path
import map_patch as m
import patch
from selftest import N,A1,S,HERE,FMT

MAP=runpy.run_path(str(HERE/'duo-map-cut.py'))


def fixture(n=3,q=1,p=1,entry='cold'):
    meta=dict(protocol=MAP['PROTOCOL'],run='map-fixture',schema=2,build=221,quality=q,period=p,entry=entry,
              mode=entry+'-map',stop='observed' if n==60 else 'idle')
    meta['console']=dict(end=meta['stop'],exit_code=0,detached=False)
    libs={name:dict(id=i,loaded=True,note='',origin='A',sha256=A1[name+'.metal'])
          for i,name in enumerate(N['LIBS'])}
    lab=dict(table='on',build_scope='legacy',build_manifest='c'*64,libs=libs,actual='A',requested='A',schema=1,resources='b'*16,partial='',post=A1['post.metal'],
        content='c'*16,seal_version=2,rt='apple9=true rt=true rt_render=true requested=true active=true')
    lab['seal']=N['generation'](lab)
    events=[]
    def add(kind,t,**kw):
        events.append(dict(run=meta['run'],event=kind,s=t,seq=len(events),**kw))
    def frame(i,t,is_map):
        w,h,x,y=N['SIZES'][q]
        add('frame',t+.1,map=is_map,serial=i,start_s=t,submit_s=t+.05,quality=q,period=p,rt=True,preview=False,
            uploads=0,charged_bytes=0,streaming=False,fx=q==1,library=1 if is_map or q==2 else 2+p,w=w,h=h,out_w=x,out_h=y,camera=0,vp=[1.]*16,
            x=1 if is_map else i,y=2,z=3,encode_ms=.5,drawable_ms=.1,allocated_bytes=100)
        if is_map or i==60:
            add('present',t+.3,map=is_map,serial=i,present_s=t+.27)
            add('complete',t+.4,map=is_map,serial=i,gpu_start_s=t+.12,gpu_end_s=t+.16,status=4)
    add('renderer',1.,entry=entry,build=221)
    if entry=='cold':
        add('cut',1.01,flight_frames=0)
        add('notes',1.2,start_s=1.1,phase='absent',bytes=0,ok=True)
    else:
        add('notes',1.2,start_s=1.1,phase='read',bytes=11,ok=True)
        add('notes',1.3,start_s=1.2,phase='decode',bytes=11,ok=True)
    add('shell',1.5,start_s=1.4,period=p,quality=q)
    add('texture',1.6,start_s=1.5,name='noise',bytes=100,w=10,h=10)
    add('ready',2.,lab=lab)
    phases=[dict(phase=k,ms=i,extra='content='+lab['content'] if k=='content_digest' else ('res='+lab['resources']+' content='+lab['content'] if k=='scene_build_end' else '')) for i,k in enumerate(
            ('init','scene_build_start','rt_gate','lib_apple','lib_hardware','content_digest','scene_build_end'))]
    add('load',2.01,detail=dict(enabled=True,schema=1,phases=phases))
    if entry=='flight':
        for i in range(1,61):
            frame(i,2+i,False)
        add('cut',63.,flight_frames=60)
    add('request',64.02,tile=5)
    add('stream',64.03,start_s=64.02,pending=True,missing=[5],jobs=1,wanted=1,active=0,
        stopped=False,settle=False,uploads=0,charged_bytes=0,resident_bytes=0)
    add('expand',64.04,start_s=64.03,tile=5,charged_bytes=100)
    add('upload',64.05,start_s=64.04,tile=5,charged_bytes=100,ok=True)
    add('stream',64.07,start_s=64.05,pending=False,missing=[],jobs=0,wanted=1,active=1,
        stopped=False,settle=False,uploads=1,charged_bytes=100,resident_bytes=100)
    for i in range(1,n+1):
        frame(i,65+i,True)
    add('end',130.,reserved=len(events),stop=meta['stop'])
    identity(events)
    return meta,events


def identity(events):
    frames={}
    for i,r in enumerate(events):
        r['seq']=i
        if r['event']=='frame':
            frames[r['map'],r['serial']]=r
            r.update(epoch=i+1,drawable_id=i,settle_epoch=r['serial'] if r['map'] else 0)
        elif r['event'] in ('complete','present'):
            row=frames[r['map'],r['serial']]
            r['epoch']=row['epoch']
            if r['event']=='present':
                r.update(drawable_id=row['drawable_id'],settle_epoch=row['settle_epoch'])
    maps=[r for (m,i),r in frames.items() if m]
    count=len(maps)+int((False,60) in frames)
    events[-1].update(reserved=len(events)-1,handoff=dict(schema=2,map_frames=len(maps),
        final_epoch=maps[-1]['epoch'],settle_epoch=maps[-1]['settle_epoch'],settled=True,
        gpu_callbacks=count,present_callbacks=count,zero_present=0,confirmed=True))


def device_pair(meta,ev,dest):
    d=dest/'device'
    d.mkdir()
    body=b''.join((json.dumps(e,separators=(',',':'))+'\n').encode() for e in ev)
    (d/MAP['RAW']).write_bytes(body)
    marker=dict(schema=2,run=meta['run'],build=meta['build'],entry=meta['entry'],bytes=len(body),
                lines=len(ev),crc32=f'{zlib.crc32(body):08x}',stop=ev[-1]['stop'],reserved=len(ev)-1)
    (d/MAP['COMMIT']).write_text(json.dumps(marker))



def log(events):
    return ''.join('DuoMap219 '+json.dumps(row,separators=(',',':'))+'\n' for row in events)


def analyze(meta,events):
    return MAP['analyze'](meta,log(events))


def reject(meta,events):
    assert analyze(meta,events)[0]['status']=='incomplete'


def traces():
    from unittest.mock import patch as mock
    for entry in ['cold','flight']:
        for q in [1,2]:
            for p in [0,1]:
                for n in [1,3,60]:
                    meta,ev=fixture(n,q,p,entry)
                    result,tables,lab=analyze(meta,ev)
                    assert len(tables['first60.csv'])==n and result['flight_eligible'] is False
                    assert result['status']==('complete' if n==60 else 'settled_short'),result
                    assert result['missing_frames']==60-n and result['charged_bytes']==100
                    assert (result['read_ms'] is None)==(entry=='cold')
                    assert (result['decode_ms'] is None)==(entry=='cold')
                    assert MAP['terminal'](log(ev)[:-1],meta['run']) is None
                    assert MAP['terminal'](log(ev),meta['run'])==meta['stop']
                    reject(meta,ev[:-1])
                    reject(meta,ev+[ev[-1]])
                    reject(meta,ev[:3]+ev[4:])
                    reject(meta,[dict(ev[0],run='map-other')]+ev[1:])
                    for index,change in [(-4,dict(rt=False)),(-3,dict(present_s=0)),(-2,dict(status=5)),
                                         (-1,dict(reserved=4097)),(-4,dict(serial=61)),(-4,dict(library=3))]:
                        with mock.dict(ev[index],change):
                            reject(meta,ev)
                    with mock.dict(next(x for x in ev if x['event']=='ready')['lab'],content='f'*16):
                        reject(meta,ev)
                    if entry=='flight':
                        with mock.dict(next(x for x in ev if x['event']=='cut'),flight_frames=59):
                            reject(meta,ev)
                    args=MAP['launch_args']('fake',meta)
                    assert ('--fly' in args)==(entry=='flight') and ('--map' in args)==(entry=='cold')
                    assert not {'--duo','--experiment219'}.intersection(args)
    print('Synthetic cold/flight × 2 periods × 2 qualities × {1,3,60}: ordered cut, partial log, GPU, zero, wrong RT/arm/content/serial, missing callback, overflow and library guards OK')
    for kind in ('pass','invalid','exception','zero','gpu','truncated','timeout'):
        meta,ev=fixture(60,entry='flight')
        def fake(device,meta,dest):
            meta['console']=dict(end=ev[-1]['stop'],exit_code=0,detached=False)
            if kind=='exception':
                raise ValueError('mock launch failure')
            if kind=='zero':
                ev[-3]['present_s']=0.
            if kind=='gpu':
                ev[-2]['status']=5
            if kind=='invalid':
                ev[5].update(event='invalid',reason='left map')
            (dest/'launch.log').write_text(log(ev)[:-9] if kind=='truncated' else log(ev))
            return 'timeout' if kind=='timeout' else 'invalid' if kind=='invalid' else 'observed'
        helpers={'duo':lambda:('fake','mock'),'device_build':lambda _:221}
        with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp,mock.dict(MAP['collect'].__globals__,record=fake,pull_pair=lambda dev,m,d:device_pair(m,ev,d)):
            dest=Path(tmp)
            result=MAP['collect'](helpers,'fake','mock',meta,dest)
            assert (result['status']=='complete')==(kind=='pass')
            if kind in ('exception','truncated','timeout','invalid'):
                assert not (dest/'complete.json').exists()
                continue
            assert MAP['offline'](dest,entry='flight',build=221)==result
            assert json.loads((dest/'run.json').read_text())['stop']!='pending'
            if kind=='zero':
                assert result['zero_present']==['map-60'] and not result['callback_gaps']
            if kind=='gpu':
                assert 'map-60' in result['bad_frames']
            for name in ('run.json','first60.csv','load.csv','metrics.json','stream.csv'):
                path=dest/name
                raw=path.read_bytes()
                path.unlink()
                try:
                    MAP['offline'](dest)
                except (ValueError,OSError):
                    pass
                else:
                    raise AssertionError('Missing '+name+' accepted')
                path.write_bytes(raw)
    print('Synthetic collector and strict replay: failure tables retained, incomplete transport unsealed, missing exports rejected')


def paired_control():
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp:
        def make(entry,quality):
            meta,ev=fixture(3,q=quality,entry=entry)
            dest=Path(tmp)/(entry+str(quality))
            dest.mkdir()
            meta['run']='map-'+dest.name
            meta['unit_digest']='1'*64
            for row in ev:
                row['run']=meta['run']
            if entry=='cold':
                ev[2].update(phase='read',bytes=11)
                ev.insert(3,dict(ev[2],phase='decode'))
                for i,row in enumerate(ev):
                    row['seq']=i
                ev[-1]['reserved']=ev[-1]['seq']
            identity(ev)
            device_pair(meta,ev,dest)
            (dest/'run.json').write_text(json.dumps(meta))
            (dest/'launch.log').write_text(log(ev))
            MAP['write_results'](dest,*analyze(meta,ev))
            return dest
        flight=make('flight',1)
        cold=make('cold',1)
        wrong=make('cold',2)
        assert MAP['pair'](flight,cold)['full60'] is False
        import entry_diag
        analysis=entry_diag.pair(flight,cold)
        assert analysis['entry_gpu_cold_ms'] is None and analysis['dvfs_regime_flag']=='unknown'
        assert analysis['cold']['load']['texture_count']==1 and analysis['flight']['cut_gap_ms']>5
        for bad in (wrong,flight):
            try:
                MAP['pair'](flight,bad)
            except ValueError:
                pass
            else:
                raise AssertionError('Mismatched control accepted')
        cfg=json.loads((cold/'run.json').read_text())
        cfg['unit_digest']='2'*64
        (cold/'run.json').write_text(json.dumps(cfg))
        for name,raw in MAP['replay'](cold,cfg)[1].items():
            MAP['save'](cold,name,raw)
        (cold/'complete.json').unlink()
        MAP['seal_result'](cold,cfg)
        try:
            MAP['pair'](flight,cold)
        except ValueError as exc:
            assert 'unit' in str(exc)
        else:
            raise AssertionError('Different unit accepted')
        print('Read-only pair verifies entry, quality, library snapshot and map view. Short runs remain short.')


def assembly():
    i1=runpy.run_path(str(patch.D/'reviews/R5/01/input/I1/patch.py'))
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as temp:
        d=Path(temp)
        root=d/'work/fixture'
        prior=patch.D
        try:
            for k in (*patch.FILES,patch.RENDER,m.GEOMETRY,m.INPUTS,m.NOTES,m.WINDOW):
                if k==patch.METER: continue
                for base in (root,d/'baseline/src218'):
                    (base/k).parent.mkdir(parents=True,exist_ok=True)
                    (base/k).write_bytes((S/k).read_bytes())
            (root/patch.APPLE/'lab218.rs').write_text((patch.D/'reviews/R5/01/input/C03/src/lab218_tail.rs').read_text())
            patch.D=d
            m.D=d
            patch.apply(root)
            for name in patch.FILES:
                assert (root/name).read_bytes()==(HERE/'full'/name).read_bytes()
            patch.apply_hooks(root)
            patch.apply_hooks(root)
            file=root/patch.RENDER
            code=file.read_text()
            assert code==(HERE/'full'/patch.RENDER).read_text()
            both=i1['hooks_source']('render.rs',code,False)
            file.write_text(both)
            forward=runpy.run_path(str(prior/'jobs/02/R4/G1/host_hooks.py'))['forward']
            a,b=forward((root/patch.NORA).read_text(),(root/patch.FLIGHT).read_text())
            compile(a,'duo-nora.py','exec')
            compile(b,'duo-flight.py','exec')
            print('Independent G1 host forwarding parses and I1 hooks compose with I2')
            m.apply(root)
            for name in m.FILES[:-1]:
                code=(root/name).read_text()
                subprocess.run([FMT,'--edition','2021','--emit','stdout'],input=code,text=True,
                    stdout=subprocess.DEVNULL,check=True)
                if name==patch.RENDER:
                    assert code.count('cmd.commit();')==both.count('cmd.commit();')
                    assert code.count('cmd.wait_until_completed()')==both.count('cmd.wait_until_completed()')
                    assert code.count('cmd.present_drawable(drawable);')==1
            m.revert(root)
            assert file.read_text()==both
            file.write_text(i1['hooks_source']('render.rs',both,True))
            patch.revert_hooks(root)
            patch.revert_hooks(root)
            patch.revert(root)
            assert not (root/patch.METER).exists()
            for name in (*patch.FILES,patch.RENDER,m.GEOMETRY,m.INPUTS,m.NOTES,m.WINDOW):
                if name!=patch.METER:
                    assert (root/name).read_bytes()==(S/name).read_bytes()
            print('Private fixture I2 apply, double hooks, I1, map overlay, parse, reverse byte-for-byte OK')
        finally:
            patch.D=m.D=prior


if __name__=='__main__':
    traces()
    paired_control()
    assembly()
