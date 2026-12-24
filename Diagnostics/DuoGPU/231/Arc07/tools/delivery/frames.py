"""Verify display exports by decoding them and comparing with the original BGRA and signed differences."""
from prepare import *
M='e1fe5fc49e9cc2969fcd023fbdf1d86779f2be7a86908f5978c90165de926366'
def run():
 extra=rows(read(E/'display-map.csv',M))
 normal=rows(read(E/'images.csv','cba37a074cb39484494f87f70b81726bd44e3f0e3a27dc27cc1317b394cf127b'))
 blind=rows(read(E/'blind.csv','64c14c7cd7bffddbae573da1a6edb4a76594550502651626180bed00f00785a0'))
 points=rows(read(E/'signed.csv','960b546a14f2a9099b9a5389e1eaef4ae4773131e0778662007bdce95fd52ff2'))
 wt=rows(read(D/'analysis/w5final-repeat/changes.csv','b2e8c1985bc73dd00b1b2ca4516de3c5a6581f8090d1909ea99ab855af2ecd4f'))
 target=collections.defaultdict(list)
 def put(n,r):
  target[n].append([int(r[k])for k in ('x','y','dR','dG','dB','dA')])
 for r in points:put(int(r['id']),r)
 for r in rows(read(E/'f-points.csv')):put({('575','main'):271,('575','post'):272,('322','main'):273,('322','post'):274}[r['serial'],r['layer']],r)
 for r in wt:
  if (r['kind'],r['serial'],r['left'],r['right'],r['channel'])==('obs4-W','558','obs4-W_0','obs4-W_3','main'):put(275,r)
 assert [len(target[n])for n in range(271,276)]==[333,1216,1,9,8]
 table=[];extended=[];allkeys=set()
 for n in range(1,276):
  num=f'{n:03d}';cc=[];width=height=None
  t=blind[n-1]if n<=270 else extra[2*(n-31)]
  assert t['id']==num
  for m,side in enumerate('LR'):
   fn=num+'-'+side+'.png'
   i=2*(n-1)+m
   p=I/fn
   assert p.name==fn and fn not in allkeys
   allkeys.add(fn)
   b=read(p)
   with Image.open(io.BytesIO(b))as im:
    if m==0:width,height=im.size
    assert im.format=='PNG'and im.size==(width,height)
    im.load()
    u=np.asarray(im.convert('RGBA'));cc.append(u)
   digest=h(u.tobytes())
   if n<=270:
    a=normal[i]
    assert (a['id'],a['side'],a['width'],a['height'],a['rgba_sha256'])==(num,side,str(width),str(height),digest)
   if n<=30:
    assert a['path']=='originals/'+fn and h(b)==a['sha256']
    src=a['path'];orig=a['sha256'];rep=''
   else:
    d=extra[i-60];src=d['raw'];orig=d['sha'];rep=d['rep']
    assert (d['id'],d['side'],d['png'],d['source'],d['serial'])==(num,side,fn,t['source'],t['serial'])
    if n<=270:assert d['raw']==a['path'] and d['sha']==a['sha256']
    arr=read(Path(src),orig)
    assert (width,height)==(1536,1081) and len(arr)==width*height*4
    inbgra=np.frombuffer(arr,'u1').reshape(height,width,4)
    assert np.array_equal(inbgra[:,:,0],u[:,:,2])and np.array_equal(inbgra[:,:,2],u[:,:,0])and np.array_equal(inbgra[:,:,1::2],u[:,:,1::2])
   table.append(dict(id=num,side=side,png='originals/'+fn,width=width,height=height,png_sha256=h(b),rgba_sha256=digest,source=t['source'],serial=t['serial'],layer=t.get('layer','blind'),rep=rep,original=src,original_sha256=orig))
  test=t.get('challenge','L')
  if table[-2]['rgba_sha256']==table[-1]['rgba_sha256']:coords=[]
  else:
   delta=(cc[0].astype('i2')-cc[1])*(1 if test=='L' else -1)
   ys,xs=np.nonzero(np.any(delta,axis=2))
   coords=[[int(x),int(y),*map(int,delta[y,x])] for y,x in zip(ys,xs)]
  assert coords==sorted(target[n],key=lambda a:(a[1],a[0])),n
  if n<=270:assert len(coords)==int(t['pixels'])
  if n>30:
   extended.append(dict(id=num,source=t['source'],serial=int(t['serial']),test=test,width=width,height=height,count=len(coords),peak=max([abs(x)for r in coords for x in r[2:]]+[0]),points=coords,duplicate=t.get('repeat_content')=='1',shaL=table[-2]['png_sha256'],shaR=table[-1]['png_sha256'],layer=t.get('layer','blind'),reps=[r['rep']for r in table[-2:]]))
 assert len(extended)==245 and len(table)==550
 assert allkeys==set(p.name for p in I.glob('*.png'))
 csvout(E/'display-files.csv',table)
 output(E/'display.json',json.dumps(extended,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode())
 print('550 decodes, 490 BGRA roundtrips, 275 pair checks OK. Blind points',sum(len(target[k])for k in range(1,271)), 'separate examples',sum(len(target[k])for k in range(271,276)))
if __name__=='__main__':run()
