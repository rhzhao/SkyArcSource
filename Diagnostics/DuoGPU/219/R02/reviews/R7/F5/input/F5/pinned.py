"""Offline tools only. Run exactly the bytes that were checked, without pyc lookup."""
from hashlib import sha256
from pathlib import Path
from types import ModuleType

PINS = {
    'M1':'2f66be5db56961524b82194e76ee609011aa066a3eaf8aa38483d4bedd66773b',
    'M3':'96e544bd2934b63b813849a297841d0a60de433424aec8d008f09b744bfcbf05',
}


def load(role, path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    digest = sha256(data).hexdigest()
    if digest != PINS[role]:
        raise ValueError('F5 wrong '+role+' source: '+digest)
    mod = ModuleType('f5_checked_'+role)
    mod.__file__ = str(path)
    exec(compile(data, str(path), 'exec'), mod.__dict__)
    print(role, digest, flush=True)
    return mod
