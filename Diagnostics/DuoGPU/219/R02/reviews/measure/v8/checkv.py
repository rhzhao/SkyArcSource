"""Audit VS and VO on actual 220 inputs, separate from eligibility for omission."""
from common import *
from collections import defaultdict

def gatev(b,tag):
 rc=load(SCOPE/f'build-{b}'/'receipt.json')
 proof=D/'packages'/rc['tag']/'proof'
 require(sha(proof/'valid.json')==rc['attest'],'package moved')
 mix=load(D/'work'/('mix-'+rc['tag'])/'mix.json')
 src=Path(mix['patches']['V1']['path'])
 v3=Path(mix['patches']['V3']['path'])
 mod=runpy.run_path(str(src/'frames.py'))
 i2=proof/'src/platform/Apple/duo-nora.py'
 out=D/'images'/f'b{b}';dest=out/tag;dest.mkdir()
 base=D/'frames'/f'b{b}'/'images'
 evidence={}
 for name,size in [('vsFixed',28),('VS01',10)]:
  file=out/(name+'.csv')
  z=[x for x in rows(file) if x['arm']=='VS']
  require(len(z)==size and len(set((x['period'],x['image']) for x in z))==size,'missing VS')
  for row in z:
   require(sha(Path(row['path']))==row['sha256'] and int(row['beyond'])==0,'VS mismatch')
   if size==28:require(row['sha256']==row['base_sha'],'survey mismatch')
   else:require(int(row['a_samples'])>=5,'AA5')
  evidence[name]=sha(file)
 stats=[]
 for period in (1,0):
  vs,vo=[next((base/g).glob(f'*-d{period}q1')) for g in ('VS01','voProof')]
  for d in (vs,vo):
   require(load(d/'run.json')['lock']==rc['attest'],'input mismatch')
   require((d.parent/'finished.json').is_file() and (d.parent/'park.json').is_file(),'incomplete')
   evidence[str(d.relative_to(base))]=sha(d/'complete.json')
  result=[mod['verify'](p,i2,v3) for p in [vs,vo]]
  mod['compare'](*result)
  verdict=load(vo/'vo-verdict.json')
  require(result[1][0]['proposals']==verdict['va_candidates'] and verdict['va_port']>0,'proposal accounting')
  for label,start,end in [('port',6.18,7.18),('dome',8.6,9.6),('lake',14.3,15.3),('east',16.3,17.3),('roof',17.8,18.8),('all',0.,21.),('lead',-2.,0.)]:
   v=[row for row in result[1][1] if start<=(int(row['serial'])-61)/30<end]
   totals={k:sum(int(r[k]) for r in v) for k in ('batches','candidates','tris','candidate_tris','draws')}
   stats.append(dict(period=period,scope=label,frames=len(v),**totals,
          tri_fraction=totals['candidate_tris']/max(1,totals['tris'])))
  print(period,stats[-7],stats[-2],flush=True)
 output(dest/'stats.csv',stats)
 put(dest/'verify.json',dict(at=now(),build=b,source=mix['manifest'],lock=rc['attest'],evidence=evidence,stats=sha(dest/'stats.csv'),v3=sha(v3/'verify.py'),v1=sha(src/'frames.py'),VS='identical or within reference',VO='no winning samples among proposed edges',V='not eligible for timing'))
if __name__=='__main__':gatev(int(sys.argv[1]),slug(sys.argv[2]))
