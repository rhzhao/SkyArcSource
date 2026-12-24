from audit import *
for t in ['Day','Dusk']:
 for p,q in ['KM','OQ']:
  out=Image.new('RGB',(1515,752))
  for i,c in enumerate((p,q)):
   key=f'Scene2-{t}-{c}-DYN-01.png'
   im=Image.open(key)
   im=im.resize((756,752))
   out.paste(im,(i*757,0))
  out.save(f'Scene2-{t}-{p}-{q}-DYN-01-06.png')
