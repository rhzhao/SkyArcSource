from pathlib import Path
M=Path(__file__).resolve().parents[1]
s=(M/'archive/run-v2.py').read_text()
s=s.replace(" if not seq and not read:assert warm>=2",''' if not seq and not read:assert warm>=2
 lineage=None
 if binary in ('native03','native04','native05'):
  from lineage_ops import seal
  lineage=seal(v,period)
  if tag.startswith('e_'):v['MAC_DEFER']='1'
  if seq:assert warm==0 and reps==1 and pts==list(range(pts[0],pts[-1]+1))''')
s=s.replace("env=v,start=", "env=v,lineage=lineage,start=")
s=s.replace(" if 'MAC_DIGEST' in v and 'MAC_MULTI' not in v:",''' if lineage:
  assert sha(v['MAC_LINEAGE'])==lineage
  assert 'MAC_PERIOD,' in z and lineage in z
 if 'MAC_MULTI' in v:
  manifest=Path(v['MAC_MULTI'])
  assert manifest.read_bytes()==(r/'multi-plan.tsv').read_bytes()
  assert all(x['shader']==sha(manifest) for x in b) and 'MAC_MULTI_LINK' in z
 if 'MAC_DIGEST' in v and 'MAC_MULTI' not in v:''')
s=s.replace('if not read:assert not list(r.rglob("*.bgra"))','''if not read:assert not list(r.rglob("*.bgra"))
 if 'heat_before' in a[0]:
  rec['peak_heat']=max(rec['peak_heat'],max(int(x['heat_before']) for x in a))
  assert all(int(x['read_blits'])==(0 if x['role']!='read' else 3 if taps else 1) for x in a)
 rec['taps']={str(s.relative_to(r)):sha(s) for s in r.glob('*/*.bgra')}
 if 'MAC_MULTI' in v:rec['manifest']=sha(v['MAC_MULTI'])''')
s=s.replace("if tag=='F':return {}","if tag in ('F','e_F'):return {}")
s=s.replace("if 'MAC_RULE' in v:assert", "if seq:assert not binary.startswith('x')\n if 'MAC_RULE' in v:assert")
s=s.replace("for trial in range(10):","for trial in range(24):")
(M/'tools/run3.py').write_text(s)
