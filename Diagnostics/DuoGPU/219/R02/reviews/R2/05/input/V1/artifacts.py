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
    path=patch.D/'jobs/05/R1/V1/patch.py'
    spec=importlib.util.spec_from_file_location('previous_v1',path)
    previous=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
    assert previous.fingerprint()=='ea9213454990aee9f8509d4c8281b61343768d7ea56e8d145239eea7861a6fdf'
    old=previous.plan(B)
    original={rel:(B/rel).read_text() for rel in [patch.GEOM,patch.SCENE]}
    for rel,body in files.items():
        dst=HERE/'full'/rel
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.write_text(body)
        assert dst.read_text()==body
    (HERE/'minimal.patch').write_text(diff(original,files))
    (HERE/'from-r1.patch').write_text(diff(old,files))
    (HERE/'edge-only.patch').write_text(diff(files,{patch.CORE:patch._edges(files[patch.CORE])}))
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
    print('C04 R2 delivery matches source',files[patch.CUTTER]==(HERE.parent/'C04/src/c04b219.rs').read_text())
    print('R1 control and R2 VS differ physically:', 'Mode::Split => draw(ix)' in old[patch.CORE]
          and 'Mode::Split => draw(ix)' not in files[patch.CORE])


if __name__=='__main__':
    publish()
