from observe import *
import sys
def sheet(g,ns,x,y,w,h,cols=3,scale=1,mx=0,my=0):
 name=g+str(ns[0])+'-'+str(ns[-1])+'_'+str(x)+'_'+str(y)
 W,H=int(w*scale),int(h*scale)
 page=Image.new('RGB',(W*cols,(H+16)*((len(ns)+cols-1)//cols)*2));dr=ImageDraw.Draw(page)
 for j,n in enumerate(ns):
  for i,k in enumerate('KL'):
   a=im(g+k,n)
   dx=x+round(mx*(n-ns[0]));dy=y+round(my*(n-ns[0]))
   c=a.crop((dx,dy,dx+w,dy+h))
   if scale!=1:c=c.resize((W,H),Image.Resampling.NEAREST if scale>1 else Image.Resampling.LANCZOS)
   X=j%cols*W;Y=(j//cols*2+i)*(H+16)
   page.paste(c,(X,Y+16));dr.text((X,Y),f'{g+k} frame-{n:04d}  {dx},{dy}')
 page.save(name+'.png');print(name)
if __name__=='__main__':exec(sys.argv[1])
