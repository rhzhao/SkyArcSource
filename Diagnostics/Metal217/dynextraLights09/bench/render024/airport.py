"""Index the landing-only captures separately from the standard flight route."""
import json
import os
from pathlib import Path
import sys
root = Path(sys.argv[1])
for arm in (0, 3):
    [run] = (root/f'L{arm}').glob('photos-202-*/run.json')
    conf = json.loads(run.read_text())
    assert conf['landing'] and conf['arm'] == arm and conf['ids'] == [str(i) for i in range(15, 23)]
    out = root/f'airport-{arm}'
    out.mkdir(exist_ok=True)
    for i, n in enumerate(conf['ids'], 1):
        raw = run.parent/'data'/f'{n}.png'
        target = out/f'P{i:02d}.png'
        if not target.exists():
            os.link(raw, target)
        assert target.samefile(raw)
