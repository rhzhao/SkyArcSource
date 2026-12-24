from PIL import Image,ImageDraw
import numpy as np,sys
def plate(name,rows,cols,z):
 w,h=rows[0][3:];im=Image.new('RGB',((w*z+4)*len(cols),len(rows)*(h*z+20)),(30,30,30));draw=ImageDraw.Draw(im)
 for j,(s,x,y,w,h) in enumerate(rows):
  for i,(a,d,k) in enumerate(cols):
   if d=='old':d='../../01/runs/final03'+('a' if s<400 else 'b')
   else:d='runs/'+d
   p=Image.open(f'{d}/{s}-{k}.png').crop((x,y,x+w,y+h)).resize((w*z,h*z),0)
   X=i*(w*z+4);Y=j*(h*z+20)
   draw.text((X+3,Y+2),f'{s}   {a}',fill='white');im.paste(p,(X,Y+20))
 im.save('images/'+name+'.png')
cols=[('truth 64','base','truth'),('today','base','today'),('1 px','base','1')]
end=[('dense gate','dense','1'),(sys.argv[1],sys.argv[1],'1')]
plate('01-gable',[(211,465,750,80,50)],cols+[('10 faces','isolate','1')]+end,4)
plate('02-shadows',[(211,417,652,56,40),(211,962,559,56,40),(325,1007,350,56,40),(490,492,491,56,40),(565,770,961,56,40)],cols+[('old ray test','old','1')]+end,4)
