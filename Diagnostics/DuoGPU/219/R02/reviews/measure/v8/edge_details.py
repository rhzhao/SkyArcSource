"""Only original data and per-pixel comparisons. No new rendered assets."""
from quality import *
from verify_run import receipt
def calculate(label,output_folder):
 d=D/'images/b221'/output_folder
 d.mkdir()
 inp=D/'images/b221'/f'{label}.csv'
 vals=rows(inp);shots=[];pixels=[];masks={}
 for a in [r for r in vals if r['arm']=='V']:
  path=Path(a['path']);ref=next(r for r in vals if r['arm']=='A'and (r['period'],r['image'])==(a['period'],a['image']))
  ref_path=Path(ref['path']);u=path.parent.parent
  require(sha(path)==a['sha256'] and sha(ref_path)==ref['sha256'],'wrong original')
  t=rows(u/'data/route218.csv');tr=rows(u/'data/flight.csv')
  shot=path.stem
  j=next(i for i,r in enumerate(tr) if r['id']==shot)
  r=t[j]
  require(r['actual']==r['arm']=='V' and int(r['candidates'])<=int(r['batches']),'fallback')
  x=rgb(ref_path).astype(np.int16);b=rgb(path).astype(np.int16)
  delta=np.abs(x-b);changed=delta.max(2)
  k,p,where=peak(delta)
  require((k,p,where)==(int(a['beyond']),int(a['excess']),a['position']),'stale quality')
  key=(int(shot)-1)%14+1
  mask=set(zip(*(p.tolist()for p in np.nonzero(changed))))
  masks.setdefault(key,[]).append(mask)
  shots.append(dict(image=shot,period=a['period'],changed=k,peak=p,peak_at=where,over8=int((changed>8).sum()),pairs_x=sum((y,x0^1)in mask for y,x0 in mask),pairs_y=sum((y^1,x0)in mask for y,x0 in mask),batches=r['batches'],rejected=r['candidates'],tris=r['tris'],candidate_tris=r['candidate_tris'],original=ref['sha256'],candidate=a['sha256']))
  for y,x0 in sorted(mask):
   pixels.append(dict(image=shot,x=x0,y=y,peak=int(changed[y,x0]),a=' '.join(map(str,x[y,x0])),v=' '.join(map(str,b[y,x0])),paired_x=(y,x0^1)in mask,paired_y=(y^1,x0)in mask))
 sums=[dict(day=f'{k:02}',dusk=f'{k+14:02}',common=len(s&t),union=len(s|t))for k,(s,t) in masks.items()]
 output(d/'coverage.csv',shots)
 output(d/'coordinates.csv',pixels)
 output(d/'matched.csv',sums)
 print('over8',sum(x['over8']for x in shots),'same xy',[(r['day'],r['dusk'],r['common'])for r in sums if r['common']])
 put(d/'manifest.json',dict(at=now(),source=sha(inp),script=sha(Path(__file__)),files=tree(d)))
if __name__=='__main__':calculate('vFixed',slug(sys.argv[1]))
