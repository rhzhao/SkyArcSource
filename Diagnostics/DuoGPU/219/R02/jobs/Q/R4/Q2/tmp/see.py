from scan import *
import base64,sys
from PIL import ImageDraw
def show(im):
 out=io.BytesIO(); im.save(out,format='PNG'); print(base64.b64encode(out.getvalue()).decode())
def thumb(k,n):
 return np.load(f'{k}-frame-{n:04}.npz')['thumb']
def grid(rows,labels):
 w,h=rows[0][0].size
 out=Image.new('RGB',(len(rows[0])*w,len(rows)*(h+16)));d=ImageDraw.Draw(out)
 for j,row in enumerate(rows):
  for i,img in enumerate(row):
   out.paste(img,(i*w,j*(h+16)+16));d.text((i*w+4,j*(h+16)),labels[j][i])
 return out
def pair(k,ns=None,box=None,scale=1):
 if ns is None:ns=[min(groups[k])]
 rows=[];labels=[]
 for n in ns:
  imgs=[Image.fromarray(x) for x in thumb(k,n)] if not box else [read(k,n,l).crop(box) for l in 'KL']
  rows.append([x if scale==1 else x.resize(tuple(round(c*scale) for c in x.size)) for x in imgs])
  labels.append([f'{k}/{l} frame-{n:04} {box or ""}' for l in 'KL'])
 return grid(rows,labels)
if __name__=='__main__':show(eval(sys.argv[1]))
