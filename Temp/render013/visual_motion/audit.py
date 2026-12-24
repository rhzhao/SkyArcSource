import numpy as np, os
from PIL import Image,ImageDraw
from pathlib import Path
tmp=Path(os.environ["TMPDIR"])
def frame(n,k='A',m='move'):
 return np.fromfile(f'{m}{k}/{k}/{n}.bgra',dtype='u1').reshape(1081,1536,4)[:,:,2::-1].astype(np.int16)
def show(a):
 return Image.fromarray(a.astype('u1'))
def board(names,cols,w,h,file):
 a=Image.new('RGB',(w*cols,(h+18)*((len(names)+cols-1)//cols)))
 for j,(n,img) in enumerate(names):
  x,y=j%cols*w,j//cols*(h+18)
  ImageDraw.Draw(a).text((x,y),n)
  a.paste(img.resize((w,h)),(x,y+18))
 a.save(tmp/file)
if __name__=='__main__':
 names=sorted(x.stem for x in Path('stillA/A').glob('*.bgra'))
 board([(n+' '+k,show(frame(n,k,'still'))) for n in names for k in 'ANTZ'],4,320,225,'01-still.png')
 for i,sc in enumerate(['07','35']):
  seq=sorted(x.stem for x in Path('moveA/A').glob(sc+'*.bgra'))
  board([(n+' '+k,show(frame(n,k))) for n in seq[::3] for k in 'ANTZ'],4,320,225,f'0{i+2}-{sc}.png')
 for m in ('still','move'):
  for f in sorted(Path(m+'A/A').glob('*.bgra')):
   n=f.stem
   base=frame(n,'A',m)
   ds=[]
   for k in 'NTZ':
    d=frame(n,k,m)-base
    ds.append(d)
    err=np.abs(d).max(2)
    y,x=np.unravel_index(err.argmax(),err.shape)
    if err[y,x]>20: print(m,n,k,int(x),int(y),err[y,x],(err>8).sum())
   if n in ('35-3433','07-3333'):
    same=((ds[0]==ds[1])&(ds[0]==ds[2])).all(2)
    print(n,'all >8 same',same[err>8].sum(),'out of',(err>8).sum())
    from collections import Counter
    print(Counter(zip(*(x.tolist() for x in np.where(err>8)[::-1]//np.array(1)))) if False else Counter((int(x//64*64),int(y//64*64)) for y,x in zip(*np.where(err>8))).most_common(14))
