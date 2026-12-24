from pathlib import Path
p=Path('host_hooks.py')
s=p.read_text().split('def barrier(')[0]
s=s.replace('def one(','''from hashlib import sha256
from pathlib import Path
import inspect
import runpy
from types import SimpleNamespace

I2=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/reviews/R5/01/input/I2')
PINS={
    'patch.py':'0f2f70fd256e0ed02706b32e532a55fbacd8a882667c44d6eea379a83513b5e3',
    'ledger_patch.py':'c829709b46cb5990e5ce60b496d8289bf419e8ddd96cf7ac7c936da249f9cc4f',
    'ledger_guard.py':'4346267252c4870e463addb17fc0ec9cd274060d1d8d027d5123911160b465b8',
    'duo-nora.py':'08d61f096fc3b4528642db1919589d4d3e4c874003ea90c0d0fd3eb74daa9fd1',
}


def pinned(name):
    p=I2/name
    if p.is_symlink() or sha256(p.read_bytes()).hexdigest()!=PINS[name]:
        raise ValueError('I2 drift '+name)
    return p


def one(''')
s=s.replace('def forward(nora_source, flight_source):','def forward(nora_source, flight_source, *, merge=False):')
s=s.replace("    if '--v3-proof' in nora_source",'''    if nora_source!=pinned('duo-nora.py').read_text() or type(merge) is not bool:
        raise ValueError('expected I2 R5 and explicit VM build choice')
    if '--v3-proof' in nora_source''')
s=s.replace('    select=', '''    # VM is a separate source variant. No new app switch.
    nora_source=one(nora_source,parse,parse+'\\n    opts.v3_merge='+str(merge)+' and opts.v3_proof')
    nora_source=one(nora_source,'            opts.recover_run or opts.offline):',
                    '            opts.recover_run or opts.offline or (opts.v3_merge and opts.v3_hiz)):')
    select=''')
p.write_text(s)
