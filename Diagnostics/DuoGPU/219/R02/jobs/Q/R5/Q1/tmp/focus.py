from inspect05 import *
def s(d,t,i):return paths('Scene1/'+d+'/'+t)[i-1]
def group(name,bxs):
    img=Image.new('RGB',(4*372,len(bxs)*250))
    draw=ImageDraw.Draw(img)
    for k,(i,d,letters,x,y,w) in enumerate(bxs):
        for j,t in enumerate(letters):
            p=s(d,t,i)
            with Image.open(I/p) as im:
                a=im.crop((x,y,x+w,y+round(w*0.61))).convert('RGB').resize((372,227))
            img.paste(a,(j*372,k*250+23))
            draw.text((j*372+1,k*250+2),p,fill='white',font_size=14)
    img.save(name+'.png')
for d,keys in [('Day','KLON'),('Dusk','MQKR')]:
 group(d+'far',[(i,d,keys,x,y,180) for i,x,y in [(1,287,308),(2,2552,295),(3,451,305),(5,2390,322),(5,2610,315),(6,1640,297)]])
 group(d+'edge',[(1,d,keys,0,680,350),(1,d,keys,0,906,350),(4,d,keys,0,720,350),(4,d,keys,0,953,350),(3,d,keys,715,697,200),(5,d,keys,2500,330,350)])
 group(d+'win',[(i,d,'KLOR' if d=='Day' else 'KLMQ',x,y,300) for i,x,y in [(1,1110,907),(1,2425,903),(2,1540,1010),(2,208,1028),(4,0,831)]])
