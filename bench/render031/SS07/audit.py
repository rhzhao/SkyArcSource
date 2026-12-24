from pathlib import Path
import csv,sys,json,re
from collections import Counter
def inspect(path,mode='1',permit_none=False):
 meta=json.loads((path/'run.json').read_text()); o=meta.get('env',meta.get('options'))
 assert (path/'ok').is_file()and o['SS07_AUDIT']=='1'and o['SS07']==mode
 s=(path/'log').read_text()
 assert 'hardware RT' in s and 'ready=false'not in s and 'SS07 invalid'not in s
 m=re.search(r'SS07 ready=true mode='+mode+r' bytes=(\d+) ms=([0-9.]+) casters=(\d+)',s); assert m
 rows=list(csv.DictReader((path/'ss07.csv').open()))
 totals=Counter()
 for v in rows:
  r={k:int(v[k])for k in 'queries certain_lit certain_dark bad_lit bad_dark any_dark uncovered fade'.split()}
  assert r['bad_lit']==r['bad_dark']==0 and all(v>=0 for v in r.values())
  assert r['certain_dark']<=r['any_dark']<=r['queries'] and r['certain_lit']+r['certain_dark']+r['uncovered']<=r['queries']
  totals.update(r)
 if path.parent.name=='nora':
  assert [int(v['frame_or_ms'])for v in rows]==list(range(-60,630))
 else:
  assert {int(x['id'])for x in rows}=={int(x['id'])for x in csv.DictReader((path/'raw.csv').open())}
 if not permit_none:assert min(totals[k]for k in ['queries','certain_lit','certain_dark'])>0
 print(path.name, len(rows),m.groups(),dict(totals),flush=True)
 return totals
if __name__=='__main__':inspect(Path(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else'1')
