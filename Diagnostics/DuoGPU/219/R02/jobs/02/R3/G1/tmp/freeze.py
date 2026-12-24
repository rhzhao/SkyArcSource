import hashlib,json,os
from pathlib import Path
src=Path(os.environ['T'])
sha = dict(line.split() for line in (src/'freeze.log').read_text().splitlines())
assert sha == {
 'patch.py':'a8d0bdc563be49d842976eba214eb89d2ebdbc89d834718cb3a935012917f9c2',
 'gc3_production.json':'6051415c853f9450020ff33f1b0b50eeff86a43e77433033720fccdd48c1f9b6',
 'probe.py':'8cceaeb3cdcbb1e464d8523fc5ff75eb90eee4103bbdcb37ea2d7528789d1a2b',
 'gc3_deltas.json':'c02e8899795e97b255f583152d7596518fd1f6bf71960be585e17cbdc837c234',
 'gc3.json':'0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a'}
for name,h in sha.items():
    data=(src/name).read_bytes()
    assert hashlib.sha256(data).hexdigest()==h
    if name.endswith('.json'): Path(name).write_bytes(data)
p=Path('patch.py')
s=p.read_text().replace('GC3_HASH',sha['gc3.json']).replace('GC3_DELTA_HASH',sha['gc3_deltas.json']).replace('GC3_PROBE_HASH',sha['probe.py'])
prod=json.loads(Path('gc3_production.json').read_text())['production']
arms={a:tuple(prod[k][str(i)] for i in range(1,6)) for a,k in [('G','GC3'),('GS','GCS3')]}
s=s.replace('GC3_FORMAL = {}','GC3_FORMAL = '+repr(arms)).replace('value.count(\'g3_encode(obs,\')!=24',"""value.count('g3_encode(obs,')!=24 or value.count('g3_commit(obs, winner, _e41.d);')!=1 or
                   value.count('= scene_ray(')!=2 or 'g3Unused' in value or
                   ('// duo219 R02 GC3 glass local' in value)!=(plane[0]=='G')""")
s=s.replace('    stem, h1, h2 = DIAGNOSTICS[variant]',"""    if variant!='GC3':
        raise ValueError('R3 only supports GC3')
    stem, h1, h2 = DIAGNOSTICS[variant]""")
p.write_text(s)
p=Path('decode.py')
s=p.read_text()
s=s[:s.index("    'G': ('g3.json'")]+f"    'GC3': ('gc3.json','{sha['gc3.json']}'),\n"+s[s.index('}\nLIBS='):]
s=s.replace("variant='G'", "variant='GC3'").replace('    return manifest(variant)[plane][str(lib)]',"""    check(variant=='GC3','R3 requires GC3')
    return manifest(variant)[plane][str(lib)]""")
p.write_text(s)
