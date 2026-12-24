from check import *
from PIL import ImageChops
import itertools
def compare(d,letters,i,box):
    patches={l:np.array(Image.open(I/paths('Scene1/'+d+'/'+l)[i-1]).crop(box),dtype=np.int16) for l in letters}
    a=letters[0]
    for b in letters[1:]:
        v=np.abs(patches[a]-patches[b])
        y,x,c=np.unravel_index(v.argmax(),v.shape)
        print(d,i,a+b,box,(v.max(axis=2)>0).sum(),v.max(),(int(x+box[0]),int(y+box[1])) if v.max() else '')
for d,keys in [('Day','LKONR'),('Dusk','QM KRL'.replace(' ',''))]:
 for i,box in enumerate([(1050,560,1810,1530),(1050,560,1810,1530),(1050,560,1810,1530),(1050,560,1810,1530),(1000,540,1830,2007),(1000,540,1830,2007)],1):
    compare(d,keys,i,box)
 for i,box in [(1,(0,685,77,1210)),(4,(0,685,77,1210)),(1,(2400,860,2853,1390)),(2,(0,830,380,1380)),(5,(2400,300,2853,520))]:
    compare(d,keys,i,box)
