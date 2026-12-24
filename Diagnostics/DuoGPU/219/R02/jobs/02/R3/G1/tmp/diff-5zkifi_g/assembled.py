"""Read-only optional check of the integrator's current diagnostic clone."""
from hashlib import sha256
from pathlib import Path
import patch


def main():
    root=patch.D/'work/app/graphics/src/apple'
    patch.reject_foreign_arms(root/'bench219')
    gp=Path(__file__).with_name('gp219.rs').read_text()
    gp=patch.one(gp,'const EXTRA: &[Plane] = &[];',patch.extra_planes('GC3'))
    gp=patch.one(gp,'const VARIANT: &str = "D";','const VARIANT: &str = "GC3";')
    if gp.encode()!=(root/'gp219.rs').read_bytes():
        raise ValueError('GC3 host and 20 SHA-pinned sources do not match this diagnostic clone')
    print('read-only D/work/app: gp219.rs matches GC3 exactly',sha256(gp.encode()).hexdigest())
    for name in patch.LIBS:
        a=(patch.D/'baseline/A1'/(name+'.metal')).read_text()
        if patch.transform(a).encode()!=(root/'bench219/GP'/(name+'.metal')).read_bytes():
            raise ValueError('classification source mismatch: '+name)
    print('read-only D/work/app: D five sources exact, no earlier G/GS shaders in their slots')
    marks={"inputs.rs":"gp219_uploaded","gp219.rs":"mirror_readers",'mod.rs':'mod gp219;','trial.rs':'warmup/route218.csv','trace.rs':'gp219_stamp',
           'geometry.rs':'super::gp219::mesh(&m)','pipeline.rs':'super::gp219::pick(lib, lab::pick(lib, a))',
           'render.rs':'gp.request(cmd,','scene.rs':'gp.confirm(cmd, self.gp219_snapshot('}
    for name,mark in marks.items():
        if mark not in (root/name).read_text():
            raise ValueError('host anchor missing: '+name)
    print('read-only D/work/app: nine GP wiring anchors present (not a build check)')


if __name__=='__main__':
    main()
