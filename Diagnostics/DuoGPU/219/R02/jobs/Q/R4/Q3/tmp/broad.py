from observe import *
for j,g in enumerate(list(paths)[::4]):
 a=Image.new('RGB',(7*206,4*162))
 for i,k in enumerate([g[:-2]+t+side for t in 'au' for side in 'KL']):
  p=Image.open(k+'.png')
  for u,idx in enumerate([0,4,9,14,19,24,29]):
   x=idx%6*235;y=idx//6*185
   a.paste(p.crop((x,y,x+235,y+185)).resize((206,162)),(u*206,i*162))
 a.save(g[:-2]+'overall.png')
