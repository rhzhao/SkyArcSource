import sys
from PIL import Image
P='/Volumes/SkyArcStorage/Deliveries/Sprint217/Duo/Photos/%s.png'
H='/Volumes/SkyArcStorage/Deliveries/Economy210/DuoPhone/images/%s/%s.png'
def crop(n,box,out,scale=4,arms=('B','R')):
    ims=[Image.open(P%n).convert('RGB').crop(box)]
    for a in arms: ims.append(Image.open(H%(a,n)).convert('RGB').crop(box))
    w,h=ims[0].size; W=w*scale;Hh=h*scale
    o=Image.new('RGB',(W*len(ims)+8*(len(ims)-1),Hh),(255,0,255))
    for i,im in enumerate(ims): o.paste(im.resize((W,Hh),Image.NEAREST),(i*(W+8),0))
    o.save(out)
if __name__=='__main__':
    n=sys.argv[1];box=tuple(map(int,sys.argv[2].split(',')));crop(n,box,sys.argv[3],int(sys.argv[4]) if len(sys.argv)>4 else 4)
