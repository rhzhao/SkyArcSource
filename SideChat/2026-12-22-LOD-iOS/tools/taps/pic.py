import sys
from PIL import Image
a=[Image.open(p).convert('RGB') for p in sys.argv[2:]]
a=[i.rotate(90,expand=True) if i.size[0]<i.size[1] else i for i in a]; a=[i.resize((i.width//2,i.height//2)) for i in a]
n=len(a); w,h=a[0].size; o=Image.new('RGB',(w*min(n,2),h*((n+1)//2))); [o.paste(x,(k%2*w,k//2*h)) for k,x in enumerate(a)]; o.save(sys.argv[1])
