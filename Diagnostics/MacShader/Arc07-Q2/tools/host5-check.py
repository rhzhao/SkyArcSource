import hashlib,sys
from pathlib import Path
path=Path.cwd()/'selftest.py'
assert hashlib.sha256(path.read_bytes()).hexdigest()=='c0acf9016044095dec8702c890817103c50f60f34aba718e7640a116e14fc3fe'
s=path.read_text()
pat="d = T / f'out-{name}-{mode}-{defer}-{int(safe)}'"
assert s.count(pat)==1
s=s.replace(pat,"d = T / (f'out-{name}-{mode}-{defer}-{int(safe)}' + ('-reject-no-read' if extra.get('SKYARC_READ')=='0' else ''))")
print('E1/r3 adjustment for the last negative run only: separate out-harness-f-0-0-reject-no-read under fresh tmp/',flush=True)
sys.path.insert(0,str(path.parent))
exec(compile(s,str(path),'exec'),dict(__file__=str(path),__name__='__main__'))
