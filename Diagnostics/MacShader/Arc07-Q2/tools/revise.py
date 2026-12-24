from pathlib import Path
M=Path(__file__).resolve().parents[1]
p=M/'tools/run.py';s=(M/'archive/run-v1.py').read_text()
s=s.replace("cwd=M/'work'/({'native01':'host','x01':'x1','x02':'x2'}.get(binary,'host2'))","cwd=M/'work'/({'native01':'host','x01':'x1','x01fix':'x1fix','x02':'x2','x03':'x3','native03':'host3','native04':'host4','native05':'host5'}.get(binary,'host2'))")
s=s.replace(" if taps:v",''' if 'MAC_RULE' in v:assert v['MAC_RULE'] in ('set','cleanfb')
 def check(p,digest):
  p=Path(p);src=p.read_text()
  assert sha(p)==digest and p.stem.startswith(['daylight','clear_dusk'][period]),str(p)
  assert all((k in src)==(period==0) for k in ('g.sun.w','g.climate.x','g.atmosphere.x')),(period,str(p))
  assert 'fragment facade_fsOutput facade_fs(' in src
 if 'MAC_SOURCE' in v:check(v['MAC_SOURCE'],v['MAC_DIGEST'])
 if 'MAC_MULTI' in v:
  for row in Path(v['MAC_MULTI']).read_text().splitlines():
   nm,a,b,h,entry,p=row.split('\\t')
   assert entry=='facade_fs';check(p,h)
 if not seq and not read:assert warm>=2
 if taps:v''')
s=s.replace('rec.update(complete=True);save()', '''if not read and not seq:assert not rec["uploads"] and all(not int(x["charged"]) for x in o)
 if not read:assert not list(r.rglob("*.bgra"))
 rec["guard"]=sha(qc.__file__)
 rec.update(complete=True);save()
 (r/"run_meta.json").write_text(file.read_text())''')
s=s.replace('launch.start=True\n   else:', 'launch.start=True\n   else:')
s=s.replace("rec['preflight']=qc.preclear(15 if launch.start else 2)","rec['preflight']=qc.preclear(15 if launch.start else 2)")
p.write_text(s)
