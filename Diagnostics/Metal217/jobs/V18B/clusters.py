from inspect_frames import *
for index in [6,9]:
 out=Image.new('RGB',(8*140,8*120));j=0
 for i in range(1,5):
  d=runs[index]; a=Image.open(path(d,i))
  g=[]
  for r in csv.DictReader(open(f'{d.name}-{runs[index+1].name}-{i:02}.csv')):
   x,y,m=map(int,r.values())
   for l in g:
    if any(abs(x-X)<=4 and abs(y-Y)<=4 for X,Y,M in l): l.append((x,y,m));break
   else:g.append([(x,y,m)])
  for l in g:
   x,y,m=max(l,key=lambda p:p[-1]);L=j%8*140;T=j//8*120
   out.paste(a.crop((x-68,y-50,x+68,y+50)),(L,T+18))
   ImageDraw.Draw(out).text((L,T+1),f'{i:02} {x},{y} d{m}')
   j+=1
 out.crop((0,0,1120,((j+7)//8)*120)).save(f'Nora01-04{runs[index].name}.png')
