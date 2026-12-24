from check import *
from PIL import ImageDraw
def board(name,images,n,w=480,box=None):
    h=round(w*((2007/2853) if box is None else ((box[3]-box[1])/(box[2]-box[0]))))
    dest=Image.new('RGB',(n*w,((len(images)+n-1)//n)*(h+20)))
    draw=ImageDraw.Draw(dest)
    for k,p in enumerate(images):
        x=(k%n)*w;y=(k//n)*(h+20)
        draw.text((x+2,y+2),p,fill="white",font_size=14)
        with Image.open(I/p) as im:
            if box: im=im.crop(box)
            dest.paste(im.convert('RGB').resize((w,h),Image.Resampling.LANCZOS),(x,y+20))
    dest.save(name+'.png')
if __name__=='__main__':
    for a in range(0,32,8):
        board('Survey%02d'%(a+1),list(files)[a:a+8],2,680)
    for a in range(4,len(labels),4):
        board(labels[a].replace('/','_'),[p for l in labels[a:a+4] for p in paths(l)],6,326)
