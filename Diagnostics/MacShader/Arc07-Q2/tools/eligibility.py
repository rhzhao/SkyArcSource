"""Record the checker's original usable field unchanged, and separately require
a complete bracket for each deliberate control. A control is never a candidate.
This is also applied to all cached E2/r3 verification sidecars after SHA matching."""
from pathlib import Path
import csv,json,hashlib,sys
M=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(M/'jobs/E2/r4'))
from roles import classify,why
def labels(row):
 # Normalize the freshly generated int fields exactly like a roundtrip through csv.DictReader.
 # Reject flags outside canonical 0/1. Do not change the independent verifier verdict or references.
 row=dict(row)
 for k in ('seq','read','formal'):
  assert type(row[k]) in (str,int)
  row[k]=str(row[k])
 assert row['seq'] in ('0','1') and row['read'] in ('0','1') and row['formal'].isdecimal()
 path=M/'analysis/for-r3'/(row['name']+'.json')
 b=path.read_bytes()
 assert hashlib.sha256(b).hexdigest()==row['result']
 obj=json.loads(b)
 assert row['name']==obj['run'] and str(int(obj['usable_as_speed_pair']))==row['usable']
 assert obj['speed_pair_blockers']==json.loads(row['blocked']) and obj['fails']==json.loads(row['issues'])
 kind=classify(obj,row['tag'],row['read']=='1')
 assert kind in ('candidate','control','reference','image','blocked'),(row['name'],kind)
 real=kind in ('candidate','control')
 rec=obj.get('info',{}).get('bracket') or {}
 valid=False
 if real:
  valid=(obj['verdict']=='OK' and not obj['fails'] and row['read']=='0' and bool(rec.get('all')) and
         rec.get('before')==row['before'] and rec.get('after')==row['after'] and rec['before']!=rec['after'] and
         rec['all']['poses']==(400 if row['seq']=='1' else 19) and
         all(rec['tails'][k]['frames']==int(row['formal']) for k in ['before','run','after']))
  if kind=='candidate': assert obj['usable_as_speed_pair'] and not obj['speed_pair_blockers']
  if kind=='control': assert all('control' in v for v in obj['speed_pair_blockers'])
 intended={'image'} if row['read']=='1' else {'reference'} if row['tag'] in {'F','e_F','XF'} else {'control','candidate'}
 ok=kind in intended and int(valid)==int(row['expected']) and obj['verdict']=='OK' and not obj['fails']
 if not real: ok=ok and not obj['usable_as_speed_pair']
 return dict(row,role=kind,classification_detail=why(obj,row["tag"],row["read"]=="1")[1],eligible_candidate=str(int(kind=='candidate' and valid)),bracket_ok=str(int(valid)),classified=str(int(ok)),policy_hash=hashlib.sha256((M/'jobs/E2/r4/roles.py').read_bytes()).hexdigest())
