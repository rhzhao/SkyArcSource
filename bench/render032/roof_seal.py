"""Supplement to the frozen F motion gate. 534..563 cover 17.8..18.8 seconds."""
from shotgate import *
from motion221 import pairs
def confirm():
 q=BatchProof(221)
 q.compare('aRoofMotion',REFERENCES,['aRoofMotion'],'A',repeat=6)
 q.compare('fRoofMotion2',REFERENCES,['fRoofMotion2'],'F')
 records=pairs(q,'aRoofMotion','fRoofMotion2')
 table=q.image/'vsfRoofMotion2.csv'
 require([{k:str(v) for k,v in r.items()}for r in records]==rows(table),'changed report')
 q.pin(table)
 require(len(records)==60 and {(v['period'],v['index'])for v in records}=={(p,i) for p in (0,1) for i in range(534,564)},'coverage')
 require(all(not v['changed'] and v['a']==v['b'] and v['upload_match'] and v['stream_match'] and v['arm']=='F' for v in records),'roof or upload mismatch')
 rejected=q.frame/'fRoofMotion'
 require(not(rejected/'finished.json').exists() and load(rejected/'park.json')['arguments']==[],'rejected retained')
 fail=rejected/'02-F-d1q1'
 require(not (fail/'complete.json').exists(),'originally rejected')
 f=rows(fail/'data/flight.csv')[53]
 require(0<float(f['present_s'])<float(f['gpu_end_s']) and float(f['t'])<0,'unexpected exclusion')
 for file in ['run.json','launch.log','data/flight.csv','data/nora.csv','data/route218.csv']:q.pin(fail/file)
 q.pin(rejected/'park.json')
 for p in (0,1):
  seal=SCOPE/f'photo-gate-221-F-{p}-1-deepen.json'
  require(load(seal)['approved'] and load(seal)['lock']==q.receipt['attest'],'frozen candidate')
  q.pin(seal)
 print('Both periods, exact 60 of 60. Rejected group',load(fail/'run.json')['run'],f['present_s'],f['gpu_end_s'])
 return dict(at=now(),evidence=q.audit,callback_audit=q.callback_audit,excluded='fRoofMotion',reason='present before GPU end at preroll 54. No partial use.',comparison='aRoofMotion vs fRoofMotion2',verified_count=60)
if __name__=='__main__':put(SCOPE/'motion-roof-221.json',confirm())
