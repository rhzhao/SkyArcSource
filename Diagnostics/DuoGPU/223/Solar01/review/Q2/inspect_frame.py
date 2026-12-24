from PIL import Image
import sys,io,os,base64
n,s,*region=sys.argv[1:]
with Image.open(os.path.join(os.environ['BLIND'],s,n+'.png')) as im:
 if len(region)==1:
  im.thumbnail((int(region[0]),2007))
 else: im=im.crop(tuple(map(int,region)))
 buf=io.BytesIO();im.save(buf,'PNG');print(base64.b64encode(buf.getvalue()).decode())
