import patch,json,difflib,hashlib,re
from pathlib import Path
data={}
for v in ('probe','strict','power','entry'):
  parts={m:patch.render(patch.baseline(),m,lambda a,m:patch._build(a,m,v)) for m in ('split','on')}
  data[v]={m:patch.fingerprints(d) for m,d in parts.items()}
  t=''
  for name,a in parts['split'].items():
    b=parts['on'][name]
    t+=''.join(difflib.unified_diff(a.decode().splitlines(True),b.decode().splitlines(True),'a/'+name,'b/'+name))
    assert b.count(b'{')==b.count(b'}')
  print(v,len(t),len(b),len(a))
  Path(('minimal' if v=='probe' else v)+'.patch').write_text(t)
p=Path('groups.json')
p.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
q=Path('patch.py')
q.write_text(re.sub(r'PIN = "[a-f0-9]{64}"','PIN = "'+hashlib.sha256(p.read_bytes()).hexdigest()+'"',q.read_text()))
