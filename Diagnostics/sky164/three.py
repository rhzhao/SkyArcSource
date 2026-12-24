from PIL import Image
import numpy as np,sys
a,b=[np.asarray(Image.open('/tmp/sky164/'+k+'/03.png'),np.int16) for k in ['first-163',sys.argv[1]]]
diff=np.abs(a-b).max(axis=-1)
print('max',diff.max(),(diff>0).sum(),'location',np.unravel_index(diff.argmax(),diff.shape),'mean RGB',a[diff>5].mean(axis=0),b[diff>5].mean(axis=0))
for r in (diff>0).astype(int).reshape(10,64,16,64).sum((1,3)):print(*r)
for i,j in list(zip(*np.where(diff>60)))[:10]:print(i,j,a[i,j],b[i,j])
