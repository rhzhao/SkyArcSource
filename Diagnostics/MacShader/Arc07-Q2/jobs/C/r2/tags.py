"""Host settings for tools/run3.py: config(tag, period, binary), same shape as jobs/B/r2/tags.py. All tags use every facade page.
C2      main arm: sky + trim + wall + sea          C2n     its null control
C2sky   C2trim   C2wall   C2sea   one step alone   C2skyn ... C2sean   their null controls
C2pave  main arm + paving shortcut (up to 1 ULP)   C2paven its null control
C2lobe  main arm + small sun lobes left out        C2loben its null control
C2help  helper threads skip facade_glass only      C2helpn its null control
Take facade_fs from these files and nothing else. period: 0 daylight, 1 clear_dusk. Any other period is refused."""
import hashlib, json
from pathlib import Path
H = Path(__file__).resolve().parent
ARMS = {'C2': '', **{'C2' + k: k for k in ('sky', 'trim', 'wall', 'sea', 'pave', 'lobe', 'help')}}
NULL = {k + 'n': v for k, v in ARMS.items()}
LIBS = ('daylight', 'clear_dusk')


def config(tag, period, binary):
    if tag not in ARMS and tag not in NULL: raise ValueError(f'{tag}: not a C r2 tag')
    if type(period) is not int or period not in (0, 1): raise ValueError(f'period {period!r}: C r2 only covers daylight and clear dusk')
    if not binary.startswith('native'): raise ValueError(f'{binary}: C r2 replaces one PSO in the native host')
    lib, null = LIBS[period], tag in NULL; arm = NULL[tag] if null else ARMS[tag]
    rel = '/'.join(x for x in ('control' if null else ('split' if arm else ''), arm, lib + '.metal') if x)
    p = H / rel; b = p.read_bytes(); digest = hashlib.sha256(b).hexdigest()
    if json.loads((H / 'pins.json').read_text())[rel] != digest: raise ValueError(f'{rel}: differs from pins.json')
    if any((k in b) != (period == 0) for k in (b'g.sun.w', b'g.climate.x', b'g.atmosphere.x')): raise ValueError(f'{rel}: wrong period')
    return dict(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_SOURCE=str(p), MAC_DIGEST=digest, MAC_ENTRY='facade_fs',
                MAC_FUNC='none', MAC_RULE='set', MAC_ALLOW=f'{(1 << 128) - 1:x}', MAC_ANY='0')
