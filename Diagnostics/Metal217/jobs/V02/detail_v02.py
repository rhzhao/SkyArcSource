from inspect_v02 import *
import importlib.util
q=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render031/SUN07/decode.py')
spec=importlib.util.spec_from_file_location('decsun',q)
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
import numpy as np
for r in csv.DictReader(open('hill.csv')):
 if r['key']!='hillon' or not r['x'] or r['id'] not in ['06','07','13','20','21','27']:continue
 x,y=map(int,(r['x'],r['y']))
 a,b=[np.array(load(k+'-'+k+'-1-photo-diagnose',int(r['id'])).getpixel((x,y))[:3]) for k in ('Sunprobe','Sunprobe_inv')]
 ka,oka=mod.code(a);kb,okb=mod.code(255-b)
 print(r['id'],x,y,a,b,ka, kb,oka.all() and okb.all() and (ka==kb).all() and (abs(a+b-255)<=3).all())
for i in [186,264]:
 pair=[s.parent/'nora'/(k+'-1-1-photo-diagnose')/f'frame-{i:04}.png' for k in ['Sunprobe','Sunprobe_inv']]
 imgs=[('probe',Image.open(pair[0])),('inverse',Image.open(pair[1]))]
 sheet(i,imgs,'nora',440)
 a,per=mod.decode_pair(*pair)
 print(i,a,per['land_architectural'])
with open('repeat.csv','x') as f:
 out=csv.writer(f);out.writerow('id key n gt8 gt32 peak x y ref test bbox alpha'.split())
 compare(load('A-A-2-photo-hilloff',6),load('A-A-2-photo-hillon',6,'repeatAA'),'q2retry',6,out,True)
 compare(load('A-B-2-photo-vis0',16,'repeatAA'),load('A-B-2-photo-vis0',16,'B'),'q2retry',16,out)
