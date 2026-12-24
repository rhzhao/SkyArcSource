from audit import *
for sc in ['07','35']:
  seq=sorted(x.stem for x in Path('moveA/A').glob(sc+'*.bgra'))
  for k in 'NTZ':
   maxdiff,maxAvg,maxBoth,maxConsec=0,0,0,0
   totals=np.zeros((1081,1536),int)
   for j,n in enumerate(seq):
    b=frame(n)
    c=frame(n,k)
    d=c-b
    mask=np.abs(d).max(2)>8
    totals+=mask
    if j:
     maxdiff=max(maxdiff,np.abs(d-prev).mean())
     maxAvg=max(maxAvg,abs(np.abs(b-pb).mean()-np.abs(c-pc).mean()))
     maxBoth=max(maxBoth,(mask & pmask).sum())
    prev,pmask,pb,pc=d,mask,b,c
   print(sc,k,'delta MAD',maxdiff,'temporal MAD change',maxAvg,'repeat >8',maxBoth,'peak repeats',totals.max())
for i,(n,x,y) in enumerate([('35-3433',1145,548),('07-3333',869,425),('07-3700',1377,726),('06-2000',928,137),('49-3600',1469,639)]):
 m='move' if i<3 else 'still'
 sl=np.s_[y-70:y+70,x-100:x+100]
 seq=sorted(p.stem for p in Path(m+'A/A').glob(n[:2]+'*.bgra'))
 j=seq.index(n)
 print(n,[frame(n,k,m)[y,x].tolist() for k in 'ANTZ'])
 board([(s+' '+k,show(frame(s,k,m)[sl])) for s in seq[max(0,j-1):j+2] for k in 'ANTZ'],4,360,252,f'0{4+i}-{n}.png')
