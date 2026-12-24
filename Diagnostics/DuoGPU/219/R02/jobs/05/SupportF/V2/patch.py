"""Optional one-file CPU source overlay. No renderer hook, flag or runtime."""
from pathlib import Path
import hashlib
HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
TARGET = Path('graphics/src/apple/upload_admission.rs')

def apply(root: Path):
    root = root.absolute()
    if not (D/'work' in root.parents and root.resolve(strict=True)==root):
        raise ValueError('private clone required')
    if (root.relative_to(D/'work').parts[0]=='app'
        or (root/TARGET.parent).resolve(strict=True)!=root/TARGET.parent):
        raise ValueError('no shared or linked target')
    parent=(root/TARGET.parent/'geometry.rs')
    expected='f7f42a2071d7574ecc823dbbbc2f8bc456231610118cd7bf47a84d9bccdf5922'
    if parent.is_symlink() or hashlib.sha256(parent.read_bytes()).hexdigest()!=expected:
        raise ValueError('requires locked dev221c geometry')
    data=(HERE/'admission.rs').read_bytes()
    target=root/TARGET
    with target.open('xb') as out:
        try:
            if out.write(data)!=len(data):
                raise IOError('short write')
            out.flush()
        except BaseException:
            target.unlink()
            raise
    return hashlib.sha256(data).hexdigest()
