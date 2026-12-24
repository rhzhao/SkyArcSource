"""Build a private, source-only 218 fixture. No references to any live clone."""
from pathlib import Path
from check import HERE, BASE
from patch import FIXED, LIBS

def fixture():
    local = HERE/'tmp/test'
    root = local/'work/app'
    def copy(source, target):
        target.parent.mkdir(exist_ok=True, parents=True)
        if not target.exists():
            target.write_bytes(source.read_bytes())
        assert target.read_bytes()==source.read_bytes()
    for rel in FIXED + ('graphics/src/apple/scene.rs','graphics/src/apple/pipeline.rs'):
        copy(BASE/'src218'/rel,root/rel)
        if rel.endswith(('scene.rs','trace.rs')):
            copy(BASE/'src218'/rel,local/'baseline/src218'/rel)
    for rel in ['218.sha256','A1.sha256'] + ['A1/'+n+'.metal' for n in LIBS]:
        copy(BASE/rel,local/'baseline'/rel)
    return root

if __name__ == '__main__':
    print(fixture())
