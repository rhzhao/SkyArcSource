"""Independent fixed-pose 217 timing audit. Uses both physical slot assignments.
These data are within-process checks. No cross-process or arm release implied.
"""
import csv,hashlib,json,math,sys
from statistics import median
from pathlib import Path
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock')
BIN={'gate':'ce27a2430c5a9656c827bc8fbccf10e9669721a51caff55efb130ad03f8aa099','grid':'c656804950a8f4c645bc267a028af75771e3f92c265b9e983388a1a9033c9dfe'}
CAM={'gate':'24,10,23,09,27,21,20,28','grid':'27,20,21,28,13,06,07,14'}
TIME={k:str(ms) for ms,c in [(2500,'27,13,23,09'),(2000,'06,20,10,24'),(3600,'07,21'),(7850,'14,28')] for k in c.split(',')}
MASKS='00','01','10','11'
def req(check,*why):
 if not check:raise ValueError(why)
def rows(p):
 with p.open() as f:return list(csv.DictReader(f))
def save(p,r):
 with p.open('x') as f:
  w=csv.DictWriter(f,fieldnames=list(r[0]));w.writeheader();w.writerows(r)
def values(data,k):
 a=[float(x[k]) for x in data]
 req(all(math.isfinite(x) and x>0 for x in a),k)
 return a
def read(case,mask):
 name=case+mask+('time' if case=='grid' else '')
 p=D/'run'/('BBXvsXBB-time-2-'+name)
 meta=json.loads((p/'inputs.json').read_text())
 req(meta['spec']==f'BBXvsXBB:time:2:{CAM[case]}:{name}' and meta['base']=='BB' and meta['aircraft']=='Arc07',name)
 req(meta['binary']==BIN[case] and meta['left_sea']==meta['right_sea']==1,name)
 req(meta['sources']==meta['control']=={k:h for h,k in map(str.split,(D/'proof/M03stable/SHA256SUMS').read_text().splitlines())},name)
 log=(p/'log').read_text()
 req('test result: ok.' in log and ('FX11 modes A='+mask[0]+' B='+mask[1] if case=='gate' else 'FX08 M217_BOUND='+mask+' M211_SEA=11 aircraft=Arc07') in log,name)
 req((p/'ok').is_file() and not rows(p/'diff.csv'),name)
 cams=CAM[case].split(',')
 raw=rows(p/'raw.csv')
 req(len(raw)==128*len(cams),name)
 if case=='grid':
  table=rows(p/'bound217.csv')
  req(len(table)==16*len(cams) and (p/'verified.json').is_file(),name)
 blocks=[]
 for i,cam in enumerate(cams):
  for rep,order in enumerate(['ABBA','BAAB']*2):
   rec=raw[128*i+32*rep:128*i+32*(rep+1)]
   heat=sorted({x['heat'] for x in rec})
   for j,r in enumerate(rec):
    arm=order[j//8]
    idx=128*i+32*rep+j+1
    val=mask[int(arm=='B')]
    req([r[k] for k in 'id ms weather vis lib quality rep slot arm frame serial pending sea skip'.split()]==[cam,TIME[cam],'0','0','hardware','2',str(rep),str(j//8),arm,str(3+j%8),str(idx),'false','1',str(int(cam in ['10','24']))],name,cam,idx,r)
    if case=='gate':req(r['fx11']==val,name,idx)
    else:
     t=table[(idx-1)//8]
     req(t['selected']==val and t['mask']==mask and int(t['first_serial'])==idx-j%8 and int(t['last_serial'])==idx-j%8+7 and all(t[k]==r[k] for k in 'id ms rep slot arm sea skip'.split()),name,idx)
   vals={k:[median(values(rec[j:j+8],k)) for j in range(0,32,8)] for k in ('gpu_ms','encode_ms')}
   g=vals['gpu_ms']
   drift=max(abs(g[a]/min(g[a],g[b])-g[b]/min(g[a],g[b])) for a,b in [(0,3),(1,2)])
   old='B' if mask=='10' else 'A'
   out=dict(id=cam,mask=mask,rep=rep,order=order,heat='/'.join(heat),valid=int(len(heat)==1 and heat[0] in ('0','1','2','3') and drift<.10),drift=drift)
   for k,label in [('gpu_ms','gpu'),('encode_ms','cpu')]:
    a,b=[median(x for arm,x in zip(order,vals[k]) if (arm==old)==side) for side in (True,False)]
    out.update({label+'_base':a,label+'_trial':b,label+'_gain':a-b})
   blocks.append(out)
 return blocks
def balance(bs,k):
 if not bs or {x['order'] for x in bs}!={'ABBA','BAAB'}:return None
 return sum(median(x[k] for x in bs if x['order']==o) for o in ['ABBA','BAAB'])/2
def screen(blocks,case):
 report=[]
 for cam in CAM[case].split(','):
  for h in sorted({x['heat'] for x in blocks if x['id']==cam and x['valid']}):
   b={m:[x for x in blocks if x['id']==cam and x['heat']==h and x['valid'] and x['mask']==m] for m in MASKS}
   r=dict(id=cam,heat=h,**{'n'+m:len(b[m]) for m in MASKS})
   complete=all(len(b[m])>=3 and balance(b[m],'gpu_base')!=None for m in MASKS)
   for lab in ('gpu','cpu'):
    null=max([abs(x[lab+'_gain']) for m in ['00','11'] for x in b[m]], default=None)
    score=[balance(b[m],lab+'_gain') for m in ['01','10']]
    ref=[balance(b[m],lab+'_base') for m in ['01','10']]
    gain=sum(score)/2 if None not in score else None
    base=sum(ref)/2 if None not in ref else None
    floor=max(null,.5,.03*base) if lab=='gpu' and None not in (null,base) else null
    above=complete and min(score)>floor and all(median(x[lab+'_gain'] for x in b[m] if x['order']==o)>0 for m in ['01','10'] for o in ['ABBA','BAAB'])
    r.update({lab+'_'+k:v for k,v in dict(noise=null,base=base,forward=score[0],reverse=score[1],gain=gain,floor=floor,above=int(above)).items()})
   r['status']='incomplete' if not complete else 'recheck' if r['gpu_above'] else 'hold'
   report.append(r)
 return report
if __name__=='__main__':
 case=sys.argv[1]
 blocks=sum([read(case,m) for m in MASKS],[])
 report=screen(blocks,case)
 dest=D/'quad-check'/case
 dest.mkdir(parents=True,exist_ok=False)
 save(dest/'blocks.csv',blocks);save(dest/'scores.csv',report)
 for r in report:print(r['id'],r['heat'],r['status'],*(round(r[k],5) if r[k]!=None else '-' for k in ['gpu_gain','gpu_floor','cpu_gain','cpu_floor']))
