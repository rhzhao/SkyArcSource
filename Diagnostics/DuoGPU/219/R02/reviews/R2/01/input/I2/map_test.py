"""In-memory map trace tests and parse-only checks, without a device."""
import json
import runpy
import subprocess
import tempfile
from pathlib import Path
import map_patch as m
import patch
from selftest import N,A1,S,HERE,FMT

MAP=runpy.run_path(str(HERE/'duo-map-cut.py'))


def fixture(n=3,q=1,p=1):
    meta=dict(run='map-fixture',schema=1,build=220,quality=q,period=p,mode='cold-map',stop='idle')
    libs={name:dict(id=i,loaded=True,note='',origin='A',sha256=A1[name+'.metal'])
          for i,name in enumerate(N['LIBS'])}
    lab=dict(libs=libs,actual='A',requested='A',schema=1,resources='b'*16,partial='',post=A1['post.metal'])
    lab['seal']=N['generation'](lab)
    events=[]
    def add(kind,t,**kw):
        events.append(dict(run=meta['run'],event=kind,s=t,**kw))
    add('renderer',1.)
    add('shell',1.5,start_s=1.4,period=p,quality=q)
    add('ready',2.,lab=lab)
    phases=[dict(phase=k,ms=i,extra='') for i,k in enumerate(
            ('init','scene_build_start','rt_gate','lib_apple','lib_hardware','scene_build_end'))]
    add('load',2.01,detail=dict(enabled=True,schema=1,phases=phases))
    add('request',2.02,tile=5)
    add('stream',2.03,start_s=2.02,pending=True,missing=[5],jobs=1,wanted=1,
        stopped=False,settle=False,uploads=0,charged_bytes=0,resident_bytes=0)
    add('expand',2.04,start_s=2.03,tile=5,charged_bytes=100)
    add('upload',2.05,start_s=2.04,tile=5,charged_bytes=100,ok=True)
    add('stream',2.07,start_s=2.05,pending=False,missing=[],jobs=0,wanted=1,
        stopped=False,settle=False,uploads=1,charged_bytes=100,resident_bytes=100)
    for i in range(1,n+1):
        t=3+i
        w,h,x,y=N['SIZES'][q]
        add('frame',t+.1,serial=i,start_s=t,submit_s=t+.05,quality=q,period=p,rt=True,preview=False,
            fx=q==1,library=1,w=w,h=h,out_w=x,out_h=y,encode_ms=.5,drawable_ms=.1,allocated_bytes=100)
        add('present',t+.3,serial=i,present_s=t+.27)
        add('complete',t+.4,serial=i,gpu_start_s=t+.12,gpu_end_s=t+.16,status=4)
    return meta,events


def analyze(meta,events):
    return MAP['analyze'](meta,''.join('DuoMap219 '+json.dumps(row)+'\n' for row in events))


def reject(meta,events):
    try:
        analyze(meta,events)
    except ValueError:
        return
    raise AssertionError('Invalid map trace accepted')


def traces():
    for q in [1,2]:
        for p in [0,1]:
            for n in [1,3,60]:
                meta,ev=fixture(n,q,p)
                result,tables,lab=analyze(meta,ev)
                assert len(tables['first60.csv'])==n and result['flight_eligible'] is False
                assert result['status']==('complete' if n==60 else 'settled_short')
                assert result['missing_frames']==60-n and result['charged_bytes']==100
                assert result['read_ms'] is None and result['decode_ms'] is None
                assert analyze(meta,ev[:-1])[0]['status']=='incomplete'
                reject(meta,ev+[ev[-1]])
                reject(meta,ev[:3]+ev[4:])
                reject(meta,ev[:-3]+[dict(ev[-3],rt=False)]+ev[-2:])
                reject(meta,[dict(ev[0],run='map-other')]+ev[1:])
    args=MAP['launch_args']('fake',meta)
    assert '--map' in args and '--map-cut219' in args and '--diag219' in args
    assert not {'--duo','--fly','--experiment219'}.intersection(args)
    print('Map fixtures: 2 periods × 2 qualities × {1,3,60}, missing callback, duplicate, stale, missing load and RT cases OK')


def assembly():
    i1=runpy.run_path(str(HERE.parent/'I1/patch.py'))
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as temp:
        d=Path(temp)
        root=d/'work/fixture'
        prior=patch.D
        try:
            for k in (*patch.FILES,patch.RENDER,m.GEOMETRY,m.INPUTS):
                if k==patch.METER: continue
                for base in (root,d/'baseline/src218'):
                    (base/k).parent.mkdir(parents=True,exist_ok=True)
                    (base/k).write_bytes((S/k).read_bytes())
            (root/patch.APPLE/'lab218.rs').write_text((HERE.parent/'C03/src/lab218_tail.rs').read_text())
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
            forward=runpy.run_path(str(prior/'jobs/02/R2/G1/host_hooks.py'))['forward']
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
            for name in (*patch.FILES,patch.RENDER,m.GEOMETRY,m.INPUTS):
                if name!=patch.METER:
                    assert (root/name).read_bytes()==(S/name).read_bytes()
            print('Private fixture I2 apply, double hooks, I1, map overlay, parse, reverse byte-for-byte OK')
        finally:
            patch.D=m.D=prior


if __name__=='__main__':
    traces()
    assembly()
