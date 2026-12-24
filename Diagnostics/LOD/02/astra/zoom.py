from PIL import Image
import numpy as np
def zoom(s,x,y):
 a=[np.array(Image.open(f'{p}/{s}-{k}.png'))[y-10:y+10,x-15:x+15] for p,k in [('runs/base','truth'),('runs/base','today'),('runs/base','1'),('../../01/runs/final03a','1'),('runs/soft','1'),('runs/gate','1')]]
 Image.fromarray(np.concatenate(a,1)).resize((1440,160),0).save('tmp/sh.png')
zoom(211,990,579)
