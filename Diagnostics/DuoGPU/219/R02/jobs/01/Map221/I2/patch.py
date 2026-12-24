"""Optional diagnostic overlay for a private 221c or R3 map-enabled clone only."""
import hashlib
import os
from pathlib import Path
import tempfile

HERE = Path(__file__).resolve().parent
WORK = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work')
RENDER = 'graphics/src/apple/render.rs'
MARK = '// I2 optional A-only diagnostic. No new draw, command queue, fence or user file.'
NEW = '// I2 Map221: diagnostic files on the export worker only, after capture.'
BASE = {'a5285b7e3be05e9b3f4565ef83e7cf9570cbee95a773142d5898e71ed5485b09':'221c',
        '07e5fe398608b2ebed7dd2c4b24be102596d5d09e07d472726ef7df36285e8da':'R3'}
VP = [('        camera: u8,\n        x: f32,','        camera: u8,\n        vp: [f32; 16],\n        x: f32,'),
      ('            camera: v.camera,\n            x: v.pose.p.x,',
       '            camera: v.camera,\n            vp: v.vp.to_cols_array(),\n            x: v.pose.p.x,')]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def change(text, before, after):
    if text.count(before)!=1 or after in text:
        raise ValueError('unexpected or repeated diagnostic anchor')
    return text.replace(before,after,1)


def transform(text, reverse=False):
    marker = NEW if reverse else MARK
    if text.count(marker)!=1 or text.count('pub(super) mod map_cut219 {')!=1:
        raise ValueError('missing, repeated or already changed map module')
    prefix, module = text.split(marker)
    module = marker + module
    old,new = [(HERE/f).read_bytes().decode() for f in ('legacy_tail.rs','export_tail.rs')]
    for flavor in ('221c','R3'):
        ops = [(MARK,NEW),(old,new)] + (VP if flavor=='221c' else [])
        part=module
        if reverse:
            try:
                for before,after in reversed(ops):
                    part=change(part,after,before)
            except ValueError:
                continue
        if BASE.get(digest(part))!=flavor:
            continue
        if not reverse:
            for before,after in ops:
                part=change(part,before,after)
        return prefix+part
    raise ValueError('unsupported, edited or partially installed map module')


def target(root):
    root=Path(root).absolute()
    if WORK not in root.parents or root.relative_to(WORK).parts[0].casefold()=='app':
        raise ValueError('private clone under D/work only, never app')
    dst=root/RENDER
    if dst.resolve(strict=True)!=dst or not dst.is_file() or dst.stat().st_nlink!=1:
        raise ValueError('unsafe clone target')
    return dst


def install(root,reverse):
    dst=target(root)
    raw=dst.read_bytes()
    changed=transform(raw.decode(),reverse).encode()
    if transform(changed.decode(),not reverse).encode()!=raw:
        raise ValueError('non-reversible overlay')
    with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(changed)
            f.flush()
            os.fchmod(f.fileno(),dst.stat().st_mode & 0o777)
            if target(root)!=dst or dst.read_bytes()!=raw:
                raise ValueError('source changed during assembly')
            os.replace(tmp,dst)
        finally:
            tmp.unlink(missing_ok=True)
    return [('restore ' if reverse else 'patch ')+RENDER+' '+hashlib.sha256(changed).hexdigest()]


def apply(root):
    return install(root,False)


def apply_hooks(root):
    target(root)
    return []


def revert(root):
    return install(root,True)
