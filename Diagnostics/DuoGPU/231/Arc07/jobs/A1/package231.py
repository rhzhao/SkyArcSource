"""Static checks of the already existing Build 231 packages, strictly read-only.
Never import orchestration/device code or execute the app. Binary presence is not
a runtime binding receipt. Same inputs are required before reusing old poses."""
from p1 import *
from policy import PACK
import mmap,plistlib
D=ROOT.parent.parent
snap=D/'snapshots/b231'
work=D/'work/f231'
def pinned():
    audit=json.loads((snap/'audit.json').read_text())
    spec=json.loads((snap/'spec.json').read_text())
    assert audit['build']==spec['build']==231 and audit['version']==spec['version']=='0.10.38'
    assert sha((snap/'source.sha256').read_bytes())==audit['source']
    assert sha((snap/'spec.json').read_bytes())==audit['spec']
    manifest={p:h for h,p in (l.split('  ',1) for l in (snap/'source.sha256').read_text().splitlines())}
    embedded={str(f.relative_to(B)):f for f in list(PACK.values())+[G/f'bench219/F/{n}.metal' for n in SHADERS]}
    src=list(embedded)+['graphics/src/'+p for p in ('world.rs','world/kovik.rs','world/survey.rs',
        'apple/geometry.rs','apple/scene.rs','apple/pipeline.rs','apple/route/nora.rs')]
    trace=[]
    for f in src:
        before=sha((B/f).read_bytes()); after=sha((work/f).read_bytes())
        assert manifest[f]==after
        if not f.endswith(('/scene.rs','/pipeline.rs')): assert before==after,f
        trace.append(dict(name=f,old_hash=before,package_source_hash=after,manifest_match=1,byte_identical=int(before==after)))
    emit('package_sources.csv',trace)
    scene=(G/'scene.rs').read_text();updated=(work/'graphics/src/apple/scene.rs').read_text()
    for a,b in [("fn subset<'a>",'// Same uniforms'),('        let visible = |sides:', '        let proxy = if quad'),
                ('        let detail = if v.preview','        let town = &pipes.town;')]:
        piece=scene[scene.index(a):scene.index(b,scene.index(a))]
        assert piece in updated
    for fragment in ['let main231=if matches!(act231,2|4|5|7)', 'let half231=matches!(act231,3|7)',
                    'if !visible(&clip, t) || !range(t, detail)', 'let keep231 = ((t.id ^ (t.id >> 3)) & 1) == 0;',
                    'e.set_render_pipeline_state(if m.facade { main231 } else { town });',
                    '!applied231 || keep231','if act231!=0 && mode219.is_none()']:
        assert updated.count(fragment)==1,fragment
    assert 'id: self.scenery.len(),' in (work/'graphics/src/world.rs').read_text()
    assert set(spec['diag'])=={'FK','FTW','FRQ'} and not spec['arms']
    hits=[]
    for target,sub in [('ios','iPhoneOS'),('mac','MacOSX')]:
        log=f'manifest-{target}-b231.txt'
        assert sha((D/'logs'/log).read_bytes())==audit['logs'][log]
        metadata=audit[target]
        app=Path(metadata['app'])
        assert app.parent==D/'packages/b231'/sub
        box=app if target=='ios' else app/'Contents'
        plist=plistlib.loads((box/'Info.plist').read_bytes())
        assert str(plist['CFBundleVersion'])=='231'
        exe=(box if target=='ios' else box/'MacOS')/plist['CFBundleExecutable']
        assert exe.name=='SkyArcApple' and exe.stat().st_size==metadata['size']
        with exe.open('rb') as fp, mmap.mmap(fp.fileno(),0,access=mmap.ACCESS_READ) as binary:
            actual=sha(binary)
            assert actual==metadata['exe']
            for f,source in embedded.items():
                content=source.read_bytes()
                if f.endswith('metal'):
                    name=source.stem
                    assert spec['libs'][name]['F']==SHADERS[name]==manifest[f]
                    assert f'accept F {name} {SHADERS[name]}' in (D/'logs'/log).read_text().splitlines()
                pos=binary.find(content[:64])
                while pos>=0 and memoryview(binary)[pos:pos+len(content)]!=content:
                    pos=binary.find(content[:64],pos+1)
                assert pos>=0,f
                hits.append(dict(target=target,build=231,version=spec['version'],exe_sha256=actual,source=f,
                            bytes=len(content),payload_sha256=manifest[f],embedded_exact=1,runtime_selected=''))
            print('b231',target,actual,len(embedded),'exact payloads',flush=True)
    emit('package_payloads.csv',hits)
def expected_face_counts():
    # Expectations under the archived visibility mask, not package telemetry.
    out=[]
    for s in poses:
        draws,_=subset(s)
        nf=nh=tf=th=dh=0
        active=None
        for p,a,b in draws:
            for tile in span(p,a,b):
                j=int(tile['tile'])
                lo=int(tile['first_index']);hi=int(tile['end_index'])
                nf+=1;tf+=(hi-lo)//3
                if (j^(j>>3))&1: continue
                nh+=1;th+=(hi-lo)//3
                dh+=int(active!=(p,lo))
                active=(p,hi)
        assert tf==sum((b-a)//3 for _,a,b in draws)
        out.append(dict(serial=s,t=poses[s][0],shot=poses[s][1],face_tiles=nf,face_tris=tf,face_draws=len(draws),
                        half_face_tiles=nh,half_face_tris=th,half_face_draws=dh,
                        provenance='b231_cpu_source_with_archived_parent_mask',actual_arm='',actual_frame=''))
    emit('package_reference.csv',out)
    print('F/half expected counts at',len(out),'archived serials, measured = blank')
if __name__=='__main__': pinned();expected_face_counts()
