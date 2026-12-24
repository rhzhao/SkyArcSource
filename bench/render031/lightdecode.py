from SUN07.decode import decode_pair,main
from run import D
import sys,csv
n=Path=D/'nora';s=D/'survey';t=D/'solar';t.mkdir(exist_ok=True)
if __name__=='__main__':
 a,b=(s/(f"Sun{k}-Sun{k}-1-photo-diagnose") for k in ('probe','probe_inv'))
 fixed=[]
 for p in sorted((a/'A').glob('*.png')):
  head,per=decode_pair(p,b/'A'/p.name)
  for k,v in per.items():fixed.append(dict(id=p.stem,source=k,**head,**v))
 with (t/'static.csv').open('x') as f:
  w=csv.DictWriter(f,fieldnames=fixed[0]);w.writeheader();w.writerows(fixed)
 a,b=(n/f'Sun{k}-1-1-photo-diagnose' for k in ('probe','probe_inv'))
 main(a,b,t/'continuous.csv')
