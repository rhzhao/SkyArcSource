"""Host settings for tools/run.py and run3.py: same call shape as extra.config(tag, period, binary).
period 0 daylight, 1 clear dusk. No page id, place, camera, time or frame.
DR ray only     DN noise only     DB both        DW witness (use --read only)
DR0 DN0 DB0     matching null control
suffix g        draw F on uploads that hold no 32/37/59/63 (e.g. DBg with DB0g). Weak filter, see report.
"""
import hashlib
from pathlib import Path
H = Path(__file__).resolve().parent
ALL = (1 << 128) - 1
GLASS = sum(1 << k for k in (32, 37, 59, 63))
DIR = {'DR': 'ray', 'DN': 'noise', 'DB': '', 'DR0': 'null/ray', 'DN0': 'null/noise', 'DB0': 'null/both', 'DW': 'witness'}
TAGS = tuple(DIR) + tuple(k + 'g' for k in DIR if k != 'DW')
def config(tag, period, binary):
    if tag not in TAGS: raise KeyError(tag)
    if str(binary).startswith('x'): raise ValueError('D r2 replaces the facade pipeline of a native host only')
    p = H / DIR[tag.removesuffix('g')] / (('daylight', 'clear_dusk')[period] + '.metal')
    return dict(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_SOURCE=str(p), MAC_DIGEST=hashlib.sha256(p.read_bytes()).hexdigest(),
                MAC_ENTRY='facade_fs', MAC_FUNC='none', MAC_RULE='set', MAC_ALLOW=f'{ALL:x}', MAC_ANY=f'{GLASS if tag.endswith("g") else 0:x}')
