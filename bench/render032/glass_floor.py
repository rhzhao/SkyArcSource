"""Cross-build comparison of the spatial pattern only, never performance."""
from quality import *
from verify_run import receipt
def get(d,num,p,img):
 r=next(x for x in d if x['arm']=='GS' and int(x['period'])==p and x['image']==img)
 path=Path(r['path'])
 original=[x for x in d if x['arm']=='A' and int(x['period'])==p and x['image']==img]
 require(len(original)==5 and all(sha(Path(x['path']))==x['sha256']for x in original+[r]),'image integrity')
 images=[rgb(Path(x['path'])) for x in original]
 lo=np.minimum.reduce(images).astype(np.int16);hi=np.maximum.reduce(images).astype(np.int16)
 a=rgb(path).astype(np.int16)
 e=np.maximum(0,np.maximum(lo-a,a-hi));signed=np.where(a<lo,a-lo,np.where(a>hi,a-hi,0))
 require(peak(e)==(int(r['beyond']),int(r['excess']),r['position']),'envelope mismatch')
 require(len(original)==5 and load(path.parent/'nora219.json')['build']==str(num),'wrong build')
 return signed.astype('<i2'),r
if __name__=='__main__':
 ref,cand=[rows(D/'images'/f)for f in ('b219/splitGlass.csv','b221/splitG.csv')]
 target=D/'images/b221'/slug(sys.argv[1]);target.mkdir()
 by_image=[]
 for p in (0,1):
  for n in range(1,6):
   img=f'Nora-{n:02}.png'
   a,ar=get(ref,219,p,img);b,br=get(cand,221,p,img)
   idx=(np.any(a!=b,axis=2)).sum()
   by_image.append(dict(period=p,shot=img,beyond219=ar['beyond'],beyond221=br['beyond'],peak221=br['excess'],difference=int(idx),signed_map219=digest(a.tobytes()),signed_map221=digest(b.tobytes()),identical_image=ar['sha256']==br['sha256'],file219=ar['path'],file221=br['path']))
 output(target/'maps.csv',by_image)
 put(target/'verify.json',dict(at=now(),script=sha(Path(__file__)),files=tree(target)))
 print('pixels with different signed excess',sum(x['difference']for x in by_image))
