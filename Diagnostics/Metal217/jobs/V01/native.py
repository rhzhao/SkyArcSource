from sample import *
import sys
tag=sys.argv[1]
assert (folder(2,tag)/'ok').exists()
rows=[]
with open(root/f'q2_{tag}.csv','w') as f:
 w=csv.writer(f)
 w.writerow(['id','pair','n','gt8','gt32','peak','x','y','alpha_diff','off_rgb','other_rgb','bbox_exclusive'])
 for n in ([5,9,11,23,25,27] if tag=='hillon' else [9,11,23,25,27]):
  a,b=[Image.open(path(n,2,t)) for t in ('hilloff',tag)]
  z=compare(a,b)
  w.writerow([f'{n:02}','A',*z])
  if any(path(n,2,t,'repeatAA').exists() for t in ('hilloff',tag)):
   aa,bb=[Image.open(path(n,2,t,'repeatAA')) if path(n,2,t,'repeatAA').exists() else x for t,x in [('hilloff',a),(tag,b)]]
   w.writerow([f'{n:02}','repeatAA',*compare(aa,bb)])
  x,y={9:(750,945),11:(1780,650),23:(1360,775),25:(980,1410)}.get(n,z[4:6])
  x=max(0,min(a.width-460,x-230));y=max(0,min(a.height-180,y-90))
  rows.append([(f'{n:02} q2 {t} ({x},{y})',im.crop((x,y,x+460,y+180))) for t,im in [('hilloff',a),(tag,b)]])
out=Image.new('RGB',(920,len(rows)*200))
d=ImageDraw.Draw(out)
for j,row in enumerate(rows):
 for i,(s,a) in enumerate(row):
  d.text((460*i,200*j+2),s,fill='white')
  out.paste(a,(460*i,200*j+20))
out.save(root/'tmp'/(('05-' if tag=='hillon' else '')+f'09-11-23-25-27-q2-{tag}.png'))
