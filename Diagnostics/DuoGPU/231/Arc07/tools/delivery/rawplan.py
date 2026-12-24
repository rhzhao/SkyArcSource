"""Existing, numbered render targets only. No generating new frames. Declare order before export."""
from prepare import *
def plan():
 sources=rows(read(E/'images.csv','cba37a074cb39484494f87f70b81726bd44e3f0e3a27dc27cc1317b394cf127b'))
 blind=rows(read(E/'blind.csv','64c14c7cd7bffddbae573da1a6edb4a76594550502651626180bed00f00785a0'))
 assert len(blind)==270 and len(sources)==540
 sequence=[]
 for n,r in enumerate(sources,0):
  i=n//2+1;side='LR'[n%2]
  assert r['id']==f'{i:03d}'and side==r['side']and blind[i-1]['id']==r['id']
  if i<=30:continue
  assert Path(r['path'])==D/'maclab/blind'/f'{i:03d}-{side}.bgra'
  assert (r['width'],r['height'])==('1536','1081')
  a=blind[i-1]
  sequence.append(dict(id=r['id'],side=side,source=a['source'],serial=a['serial'],layer='blind',rep='',raw=r['path'],sha=r['sha256'],rgba=r['rgba_sha256']))
 z=rows(read(D/'analysis/n6final-formal/fields.csv','a67345a8d3df7c71e92d6be3f821da9d6f7e8db3f7036569f32f318f7d5130e4'))
 y=rows(read(D/'analysis/w5final-repeat/fields.csv','53254b4bd1706e7496b7bf8e125b43a043b4302af4e397b776860d545ea1bc70'))
 for i,serial,layer,run,r1,r2 in (
  (271,575,'main','n61-F',0,1),(272,575,'post','n61-F',0,1),
  (273,322,'main','n61-F',1,0),(274,322,'post','n61-F',1,0),
  (275,558,'main','obs4-W',3,0)):
  for side,rep in zip('LR',[r1,r2]):
   f,=filt(z if run=='n61-F' else y,serial=str(serial),rep=str(rep),run=run,tag=layer)
   assert int(f['bytes'])==6641664 and f['path'].startswith('maclab/'+run+'/')
   sequence.append(dict(id=str(i),side=side,source=run,serial=str(serial),layer=layer,rep=rep,raw=str(D/f['path']),sha=f['sha'],rgba=''))
 assert len(sequence)==490
 for n,r in enumerate(sequence,60):
  assert r['id']==f'{n//2+1:03d}' and 'LR'[n%2]==r['side']
  r['png']=r['id']+'-'+r['side']+'.png'
 csvout(E/'display-map.csv',sequence)
if __name__=='__main__':plan()
