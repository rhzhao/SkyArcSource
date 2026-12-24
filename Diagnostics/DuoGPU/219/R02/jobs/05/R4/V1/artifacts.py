"""Collect review copies only under this delivery. The collector uses patch.apply."""
from pathlib import Path
import difflib
import hashlib
import importlib.util
import patch

HERE=Path(__file__).resolve().parent
B=patch.D/'baseline/src218'


def diff(old,new):
    result=[]
    for rel in new:
        prior=old.get(rel)
        result.extend(difflib.unified_diff((prior or '').splitlines(True),new[rel].splitlines(True),
            fromfile=('a/'+str(rel) if prior is not None else '/dev/null'),tofile='b/'+str(rel),n=3))
    return ''.join(result)


def publish():
    files=patch.plan(B)
    # Frozen previous version is an input only for the optional review diff.
    path=patch.D/'jobs/05/R3/V1/patch.py'
    spec=importlib.util.spec_from_file_location('previous_v1',path)
    previous=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
    assert previous.fingerprint()=='51d034220568d5fd0d6b4fa0567a86b4660411f79b9c14181aa35b8f8a80d883'
    old=previous.plan(B)
    original={rel:(B/rel).read_text() for rel in [patch.GEOM,patch.SCENE,patch.RENDER]}
    for rel,body in files.items():
        dst=HERE/'full'/rel
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.write_text(body)
        assert dst.read_text()==body
    (HERE/'minimal.patch').write_text(diff(original,files))
    mod=patch.APPLE/'mod.rs'
    standalone={mod:patch.finish_hook((B/mod).read_text())}
    path=HERE/'standalone'/mod
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(standalone[mod])
    (HERE/'standalone-close.patch').write_text(diff({mod:(B/mod).read_text()},standalone))
    (HERE/'from-r3.patch').write_text(diff(old,files))
    (HERE/'edge-only.patch').write_text(diff(files,{patch.CORE:patch._edges(files[patch.CORE])}))
    isolated={Path('mirror')/n:(HERE/'mirror'/n).read_text() for n in ('mirror_parent.rs','c04mirror219.rs')}
    (HERE/'mirror-independent.patch').write_text(diff({},isolated))
    for rel,a,b in [
        (patch.GEOM,'    pub fn draw(','    pub(super) fn has_trees('),
        (patch.SCENE,"fn subset<'a>(",'// Same uniforms, material functions'),
        (patch.GEOM,'        let (i, index_type) = if count <= 65536 {','        Ok(Self {'),
        (patch.SCENE,'        let clip = planes(v.vp);\n        let cutoff =','        let proxy = if quad'),
        (patch.SCENE,'        let detail = if v.preview {','        if super::lab218::arm().city()')]:
        source=original[rel]
        block=source[source.index(a):source.index(b,source.index(a))]
        assert block in files[rel]
        print(rel.name,a.strip(),hashlib.sha256(block.encode()).hexdigest(),'identical')
    print('Package',patch.fingerprint())
    print('C04 R4 delivery matches source',files[patch.CUTTER]==(HERE.parent/'C04/src/c04b219.rs').read_text())
    assert files[patch.CUTTER]==(HERE.parent/'C04/src/c04b219.rs').read_text()
    before=original[patch.RENDER]
    check=files[patch.RENDER]
    for begin,end in (('            scene.encode(', '        // Hold a scarce drawable'),('        let Some(drawable) = self.layer.next_drawable()', '        if let Some(t) = trial.as_mut().filter(|t| t.diagnostic) {')):
        start=before.index(begin)
        block=before[start:before.index(end,start)]
        if 'scene.encode' in block:
            block=block.split('        let fx =')[0]
        assert block in check
        print('render.rs',begin.strip(),hashlib.sha256(block.encode()).hexdigest(),'original ordering retained')
    city=original[patch.SCENE]
    ix=city.index('        for m in &self.city {',city.index('            // index bundling and primitive order'))
    # Skip the old statistics-only loop.
    ix=city.index('\n        for m in &self.city {',ix+1)
    end=city.index('        let traffic = if map',ix)
    a=''.join(city[ix:end].split())
    assert a in ''.join(files[patch.SCENE].split())
    print('A submission (stripped indent)',hashlib.sha256(a.encode()).hexdigest(),'identical')
    assert 'lab218::reject(' not in files[patch.SCENE]
    print('No legacy 218 reject call, no physical VS/VO path')


if __name__=='__main__':
    publish()
