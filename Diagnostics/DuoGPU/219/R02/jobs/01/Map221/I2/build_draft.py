"""Reproduce delivery files in this directory from the 221c proof, without touching the clone."""
import difflib
from pathlib import Path
import runpy

here=Path(__file__).resolve().parent
patch=runpy.run_path(str(here/'patch.py'))
src=patch['WORK'].parent/'packages/dev221c/proof/src'
render=patch['RENDER']
original=(src/render).read_bytes().decode()
assert patch['digest'](original)=='6d2d5ac34bb9e507fb451c28d076edc583367db720f6f832ce41a933dffc9ba5'
changed=patch['transform'](original)
assert patch['transform'](changed,True)==original
(here/'full'/render).write_text(changed)
(here/'map_cut219.rs').write_text(changed[changed.index(patch['NEW']):])
host='platform/Apple/map_replay.py'
replay=(here/'map_replay.py').read_text()
(here/'full'/host).write_text(replay)
for name,before,after,rel in [('changes.patch',original,changed,render),('host.patch','',replay,host)]:
    (here/name).write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
        'a/'+rel if before else '/dev/null','b/'+rel)))
