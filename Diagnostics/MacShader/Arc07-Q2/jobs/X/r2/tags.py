"""Host settings for tools/run3.py: config(tag, period, binary), reached through tools/cd_ops.py. Every facade page, entry facade_fs.
XI   forward F + the R1 simplification only: inline landscape and four explicit level 0 compares. No deferral.
XI2  XI + the R2 simplification: one fog and tone-map exit, one window sky. No deferral.
XI0  null control: F text in a separate library and pipeline.
Period 0 is daylight, 1 is clear dusk. Every library is checked against pins.json."""
import hashlib, json
from pathlib import Path
H = Path(__file__).resolve().parent
ARM = {'XI': 'r1', 'XI2': 'r2', 'XI0': 'null'}
LIVE = (b'g.sun.w', b'g.climate.x', b'g.atmosphere.x')
def config(tag, period, binary):
    if tag not in ARM: raise ValueError(f'{tag}: not an X r2 forward tag')
    if type(period) is not int or period not in (0, 1): raise ValueError(f'period {period!r}: daylight 0 or clear dusk 1 only')
    if binary not in ('native03', 'native04'): raise ValueError(f'{binary}: forward controls run in native03 or native04')
    rel = f'forward/{ARM[tag]}/{("daylight", "clear_dusk")[period]}.metal'
    b = (H/rel).read_bytes(); digest = hashlib.sha256(b).hexdigest()
    if json.loads((H/'pins.json').read_text())['output'][rel] != digest: raise ValueError(f'{rel}: differs from pins.json')
    if any((k in b) != (period == 0) for k in LIVE): raise ValueError(f'{rel}: wrong period')
    return dict(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_SOURCE=str(H/rel), MAC_DIGEST=digest, MAC_ENTRY='facade_fs',
                MAC_FUNC='none', MAC_RULE='set', MAC_ALLOW=f'{(1 << 128) - 1:x}', MAC_ANY='0')
