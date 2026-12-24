"""Audit independent assembly, release locks, and whole-group rollback."""
from pathlib import Path
import importlib.util
import json
import sys

import check
import group
import patch

HERE=Path(__file__).resolve().parent

def module(file):
    spec=importlib.util.spec_from_file_location('airframe',file)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def audit(root, write=False):
    tables={}
    instances={}
    for branch in ('main','profile','zero','lifetime','rough'):
        directory=HERE if branch=='main' else HERE/branch
        code=module(directory/'patch.py')
        sources=['patch.py','anchors.json','group.py']
        if branch=='main':
            sources.extend(sorted(p.name for p in HERE.glob('*.msl')))
        else:
            sources.extend([branch+'/patch.py','profile/selector.rs' if branch=='profile' else 'trial.py'])
        inputs={n:group.digest((HERE/n).read_bytes()) for n in sources}
        assembled=code.apply(root)
        for mode in ('split','on'):
            tag=branch+'/'+mode
            dest=directory/'libraries'
            if branch!='profile':
                dest=dest/mode
            by_name={p.name:p.read_bytes() for p in dest.glob('*.metal')}
            assert by_name=={n:t.encode() for n,t in assembled[mode].items()}
            path='profile_on' if branch=='profile' else branch+'_'+mode
            proof=json.loads((HERE/'evidence'/(path+'.json')).read_text())
            assert proof['written'] and proof['patch_sha256']==group.digest((directory/'patch.py').read_bytes())
            hashes={k:group.digest(v) for k,v in by_name.items()}
            assert hashes=={n+'.metal':h for n,h in proof['out_sha256'].items()}
            assert proof['night_policy']=='a1'
            assert by_name['night.metal']==(check.BASE/'A1/night.metal').read_bytes()
            assert all((b'function_constant(' in data)==(branch=='profile' and n!='night.metal') for n,data in by_name.items())
            tables[tag]=dict(sources=inputs,libraries=hashes)
            instances[tag]=by_name
            if branch!='rough':
                for n, data in by_name.items():
                    if n=='night.metal':
                        continue
                    old=(check.D/'reviews/R4/F6/input/F6'/dest.relative_to(HERE)/n).read_bytes()
                    if branch=='profile':
                        assert data==old
                        continue
                    text=data.decode()
                    if branch=='main' and mode=='on':
                        surface='s'
                    else:
                        surface='s_2'
                    for x in ('x','y'):
                        ident='f6_d'+x
                        expr='metal::dfd'+x+'(s_2.p)'
                        text=text.replace('\n    const metal::float3 '+ident+' = '+expr+';','')
                        text=text.replace(',\n    const metal::float3 '+ident,'')
                        text=text.replace(', '+ident,'')
                        text=text.replace(ident,'metal::dfd'+x+'('+surface+'.p)')
                    assert text.encode()==old,(branch,mode,n)
    raw=(json.dumps(tables,sort_keys=True,indent=2)+'\n').encode()
    path=HERE/'groups.json'
    if write and not path.exists():
        path.write_bytes(raw)
    assert path.read_bytes()==raw
    lock=group.digest(raw)
    print('groups.json', lock)
    from unittest.mock import patch as mock
    for platform in ('macos','ios','test'):
        active=set(group.NAMES[:3] if platform=='macos' else group.NAMES)
        a1=active|{'apple','post'}
        snap=group.Snapshot(2,platform,True,1,False,False)
        def pick(tag='off',b=None,r=(),g=2,d=lock,f=snap,ag=2,ar=a1):
            return group.select(check.BASE,d,tag,b,generation=g,frame=f,ready=r,
                                a1_generation=ag,a1_ready=ar)
        off=pick()
        orig=dict(off.primary_libraries)
        assert set(orig)=={n+'.metal' for n in a1} and not off.dedicated_libraries
        def hold(**kw):
            try:
                pick(**kw)
            except group.HoldPrevious:
                return
            raise AssertionError('invalid A1 accepted')
        for tag in ('off','profile/on','main/on'):
            hold(tag=tag,ag=1)
            hold(tag=tag,ar=a1-{'post'})
            hold(tag=tag,f=snap._replace(platform='unknown'))
            read=Path.read_bytes
            for fixed in ('apple.metal','post.metal','A1.sha256'):
                with mock.object(Path,'read_bytes',lambda p: read(p)+(b'!' if p.name==fixed else b'')):
                    hold(tag=tag)
        rt_off=snap._replace(hardware=False)
        assert set(dict(pick('main/on',f=rt_off,ar=group.FIXED).primary_libraries))=={'apple.metal','post.metal'}
        hold(f=rt_off,ar={'post'})
        for tag,blobs in instances.items():
            profile=tag.startswith('profile/')
            cabin=tag.startswith('lifetime/')
            f=snap._replace(camera=7) if cabin else snap
            air=active-{'night'}
            values=(0,) if tag.endswith('/split') else (1,2,3)
            ready={(n,i) for n in air for i in values} if profile else air
            def trial(b=blobs,r=ready,**kw):
                return pick(tag,b,r,f=kw.pop('f',f),**kw)
            ok=trial()
            assert ok.branch==tag and not hasattr(ok,'libraries')
            assert dict(ok.primary_libraries)==(orig if profile else {n:blobs.get(n,orig[n]) for n in orig})
            minimal={n+'.metal':blobs[n+'.metal'] for n in air}
            assert trial(minimal)==ok
            assert trial(dict(blobs,**{'night.metal':b'ignored'}))==ok
            if 'night' in active:
                assert dict(ok.primary_libraries)['night.metal']==orig['night.metal']
                hold(tag=tag,b=blobs,r=ready,f=f,ar=a1-{'night'})
            if profile:
                assert dict(ok.dedicated_libraries)=={n+'.metal':blobs[n+'.metal'] for n in air}
                assert set(ok.required_constants)==ready
            else:
                assert not ok.dedicated_libraries and not ok.required_constants
            mixed=dict(blobs)
            mixed['daylight.metal']=orig['daylight.metal']
            bad=[trial(mixed),trial({n:v for n,v in blobs.items() if n!='hardware.metal'}),trial(d='wrong'),trial(g=1),
                 trial(dict(blobs,extra=b'x')),trial(r=[])]
            bad.extend(trial(r=ready-{k}) for k in ready)
            with mock.object(Path,'read_bytes',lambda p: read(p)+(b'!' if p==HERE/'patch.py' else b'')):
                bad.append(trial())
            if profile:
                bad.extend([trial(r=active),trial(r=ready|{('night',0)}),
                            trial(r=list(ready-{('hardware',values[0])})+[('hardware',bool(values[0]))])])
                if tag=='profile/split':
                    assert {v for n,v in ready}=={0}
                else:
                    assert {v for n,v in ready}=={1,2,3}
                    assert trial(r=ready-{('hardware',2)}).branch=='A'
            if cabin:
                bad.extend([trial(f=snap),trial(f=f._replace(quad=True)),trial(f=f._replace(map_or_preview=True))])
            for fail in bad:
                assert fail.branch=='A' and fail.primary_libraries==off.primary_libraries
                assert not fail.dedicated_libraries and not fail.required_constants
            print(platform,tag,len(ready),'required ready,',len(bad),'whole-group negatives -> A, night original / candidate optional, constants',values if profile else ())
        print(platform,'off, RT disabled, damaged apple/post, manifest, stale/unready A1 -> hold checked')
    for name in ['scene','pipeline','trace','frame']:
        rel='graphics/src/apple/'+name+'.rs'
        print('clone',rel,group.digest((root/rel).read_bytes()))
    print('A1, R4 four active sources per existing set identical after restoring two derivative locals; all night=A1. All M1 disk and regenerated groups match')


if __name__=='__main__':
    audit(Path(sys.argv[1]), '--freeze' in sys.argv[2:])
