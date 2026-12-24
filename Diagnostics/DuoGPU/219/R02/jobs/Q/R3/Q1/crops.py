from read import *
def grid(v,t,nums,rect,cols,tag,pair=False):
 x,y,r,b=rect; h=b-y+18; w=r-x
 entries=[(n,a) for j,n in enumerate(nums) for a in ('KL' if pair else 'KL'[j%2])]
 im=Image.new('RGB',(w*cols,h*((len(entries)+cols-1)//cols)))
 d=ImageDraw.Draw(im)
 for i,(n,a) in enumerate(entries):
  u=i%cols*w; z=i//cols*h
  d.text((u+3,z+2),f'{v}/{t}/{a}/frame-{n:04}.png  ({x},{y})',fill='white')
  im.paste(get(v,n,t,a).crop(rect),(u,z+18))
 im.save(f'tmp/{tag}-{nums[0]:04}-{nums[-1]:04}.png',compress_level=1)
grid('Port','Day',[188,189,190,191],(0,1660,530,2007),2,'Prail',True)
grid('Port','Dusk',[186,195,196,197,205,215],(0,1410,500,2007),3,'Pedge')
grid('Lake','Day',[442,443,446,447],(2300,830,2853,1190),2,'Lshore',True)
grid('Lake','Dusk',[448,450,452,454,456,458],(2360,750,2853,1320),3,'Ledge')
grid('East','Day',[514,515,516,517],(2400,1660,2853,2007),2,'Eedge',True)
grid('East','Dusk',[506,507,508,513,514,516],(2360,1100,2853,1600),3,'Ewall')
grid('Roof','Day',[542,543,544,545],(1070,1660,1780,2007),2,'Rroof',True)
grid('Roof','Dusk',[535,536,537,538,539,540],(130,1460,790,2007),2,'Rframe')
