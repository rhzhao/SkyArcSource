"""Allow timing *only in the fixed, isolated Mac lab*. No client setting changes.
Fail on empty audits, version mixups, data loss, changed shader, or fallback.
The independent failure injections explicitly verify that missing resources retain RT.
"""
from SS07.reconcile31 import evidence,inspect,fields
from SS07 import robust,gate
from data31 import *
def libs(name):
 x={f.name:digest(f) for f in (D/'proof'/name).glob('*.metal')}
 assert len(x)==7
 return x
def checks(full=False,partial=False):
 assert __debug__
 assert not (D/'NO_SUN_SKIP').exists()
 token='ss2_mac' if full else 'ss2'
 suffix='dsobs1' if full else 'ssvalid'
 exe='skyLight3' if full else 'skyLight2'
 h=digest(ROOT/exe)
 assert any(v.split()[0]==h and v.split()[-1]==str(ROOT/exe) for v in (ROOT/'INDEX').read_text().splitlines())
 for k in ['use','audit','dark','lit','gate']:assert len(libs('Ss2'+k))==7
 robust.grow('Ss2');gate.make()
 a=libs('Ss2audit');b=libs('AA')
 out=[];items=[];rescue=[]
 for q in [1,2]:
  for p in [1,0,None]:
   path=D/'nora'/f'Ss2audit-{p}-{q}-time-{suffix}'if p is not None else D/'survey'/f'Ss2audit-Ss2audit-{q}-photo-{suffix}'
   if not (path/'ok').is_file()and partial:continue
   v=json.loads((path/'run.json').read_text())
   if p is not None:
    assert v['aircraft']=='Arc07' and v['exe_name']==exe and v['exe']==h and v['libs']==a and v['route']==digest(D/'lab/graphics/src/apple/route/nora.rs')
    assert v['sea']=='0' and v['spec'].replace(':','-')==path.name
   else:
    assert v['sha256']==h and v['exe']==exe and v['libs']=={'Ss2audit':a} and v['ids']==list(range(1,57))
    assert v['profiles']==['offscreen','Arc07','hardware-rt',('desktop' if full else 'mobile_budget')]
   rs=read(path/'raw.csv')
   assert len(rs)==(690 if p is not None else 224)
   for row in rs:
    per=p if p is not None else (int(row['id'])-1)//14
    lib='hardware'if q==2 or full and per==3 else ('daylight','clear_dusk','hardware','nocturnal')[per]
    assert row['lib']==lib and int(row['quality'])==q,(path,row,lib)
   record,windows=evidence(path,False)
   assert record['desktop']==int(full) and record['casters']==(4865239 if full else 3720158)
   assert record['spatial']==int(full and q==1)
   totals=inspect(path)
   assert totals['bad_lit']==totals['bad_dark']==0
   out.extend(windows)
   items.append(dict(record,raw=digest(path/'raw.csv'),src=digest(path/'run.json'),log=digest(path/'log')))
 for k in ('prepare','upload','audit'):
  path=D/'survey'/f'A-Ss2audit-1-photo-fail{k}'
  assert (path/'ok').is_file()
  v=json.loads((path/'run.json').read_text());l=(path/'log').read_text()
  assert v['env']['SS07_FAIL']==k and v['libs']=={'A':b,'Ss2audit':a}
  assert v['exe']=='skyLight2' and v['sha256']==digest(ROOT/'skyLight2') and 'hardware RT' in l
  assert l.count('SS07 bypass')==2 and 'SS07 ready=true'not in l
  rs=read(path/'ss07.csv')
  assert len(rs)==len(read(path/'raw.csv'))==24 and all(not int(r[t]) for r in rs for t in fields)
  js=read(path/'diff.csv');assert len(js)==24
  for i in ['06','07','13','20','21','27']:
   by={r['pair']:r for r in js if r['id']==i}
   assert len(by)==4 and not int(by['AB2']['n']) and not int(by['BB']['n'])
   assert all(by['AA'][z]==by['AB'][z] for z in ('n','peak','gt8','gt32','x','y','alpha'))
  rescue.append(dict(host='skyLight2',mode=k,sha=digest(path/'log'),table=digest(path/'ss07.csv'),diff=digest(path/'diff.csv')))
 print('seen',len(items),'injections',len(rescue),'partial',partial)
 if partial:return
 assert len(items)==6 and len(rescue)==3 and not (D/'NO_SUN_SKIP').exists()
 record=dict(purpose='static Mac lab only, no runtime or dynamic approval',exe=exe,sha=h,variant={k:libs(k)for k in ['AA','Ss2audit','Ss2use','Ss2gate','Ss2lit','Ss2dark']},inputs=items,fallback=rescue)
 path=D/'tickets'/token
 if path.exists():assert json.loads(path.read_text())==record
 else:
  with path.open('x')as f:json.dump(record,f,indent=2)
 save('07-'+token+'-eligibility.csv',out)
 print('isolated static lab only',path)
if __name__=='__main__':checks(sys.argv[1]=='desk','--partial'in sys.argv)
