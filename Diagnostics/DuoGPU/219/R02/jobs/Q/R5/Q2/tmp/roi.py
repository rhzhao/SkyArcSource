from audit import *
def get(t,c,i):
 return f'Scene1/{t}/{c}/DYN-{i:02}.png'
def make(name,items,w,ht,col):
 out=Image.new('RGB',(col*w,(ht+23)*((len(items)+col-1)//col)))
 draw=ImageDraw.Draw(out)
 for j,(k,x,y) in enumerate(items):
  a,b=j%col*w,j//col*(ht+23)
  im=Image.open(B/k)
  assert x+w<=im.width and y+ht<=im.height
  draw.text((a+2,b+2),f'{k} ({x},{y})',fill='white',font_size=15)
  out.paste(im.crop((x,y,x+w,y+ht)),(a,b+23))
 out.save(name+'.png')
if __name__=='__main__':
 make('DYN-01-02-glass',[(get(t,c,i),1080,850) for t,cc in [('Day','KR'),('Dusk','LM')] for i in (1,2) for c in cc],690,305,2)
 make('DYN-03-water',[(get('Dusk',c,3),x,y) for x,y in [(700,718),(2070,690)] for c in 'MQ'],780,520,2)
 make('DYN-03-04-edge',[(get(t,c,i),1010,1290) for t,c in [('Day','O'),('Dusk','K')] for i in (3,4)],925,640,2)
 make('DYN-05-06-base',[(get(t,c,i),990,1250) for t,c in [('Day','N'),('Dusk','R')] for i in (5,6)],860,750,2)
 make('DYN-01-04-fringe',[(get(t,c,i),0,740) for t,c,i in [('Day','L',1),('Day','O',1),('Dusk','Q',1),('Dusk','K',1),('Day','K',4),('Day','L',4),('Dusk','M',4),('Dusk','Q',4)]],198,1070,8)
 make('DYN-01-06-far',[(get(t,c,i),x,y) for t,cc,i,x,y in [('Day','LN',1,250,280),('Day','LN',2,2500,250),('Day','KL',3,730,703),('Day','KL',5,2550,265),('Day','KL',6,1560,261),('Dusk','KQ',5,2550,310)] for c in cc],300,199,2)
