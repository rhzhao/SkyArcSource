import hashlib,subprocess,pathlib,time,json,sys
from pathlib import Path
D=Path(__file__).resolve().parents[1]
E=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(2**20):h.update(b)
 return h.hexdigest()
def manifest(root):
 return {str(f.relative_to(root)):sha(f) for f in sorted(root.rglob('*')) if f.is_file() and '.local' not in f.parts}
base,final,review,replay=[manifest(D/sub) for sub in ['base','final2','work','replay2']]
owned=json.loads((D/'checks/final2.json').read_text())
assert {p for p in set(base)|set(final) if base.get(p)!=final.get(p)}==set(owned)
for f,q in owned.items():
 assert q['source']==base.get(f) and q['frozen']==final[f] and q['trial']==review[f]
 assert (sha(E/f) if (E/f).is_file() else None) in [q['source'],q['frozen']],f
assert review==replay,[f for f in set(review)|set(replay) if review.get(f)!=replay.get(f)]
for k,a in [('source',base),('production',final),('iPhone233',review)]:
 (D/'checks'/('manifest-'+k+'.sha256')).write_text(''.join(f'{v}  {p}\n' for p,v in sorted(a.items())))
print('exact source patch, production',len(final),'files. exact review',len(review), 'assets',sum(f.startswith('graphics/assets/') for f in final))
print('source base revision',subprocess.check_output(['git','rev-parse','HEAD'],cwd=E,text=True).strip(),'+ uncommitted base')
print('live project changed since base:',[f for f,dig in base.items() if not (E/f).is_file() or sha(E/f)!=dig][:30])
