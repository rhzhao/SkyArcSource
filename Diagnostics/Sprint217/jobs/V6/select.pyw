import csv, os, time, pathlib, collections, json, hashlib
from PIL import Image, ImageDraw,ImageChops
from pathlib import Path
keys=[8067,8083,8100]
with open('poses.csv','w') as f,open('peaks.csv','w') as p:
 wr=csv.writer(f)
 wp=csv.writer(p)
 wr.writerow(('id','ms','group','pair','n','gt8','gt32','peak','x','y','alpha','preview','source'))
 wp.writerow(('id','ms','group','pair','x','y','rgb','rgb_repeat','rgb_other','changed_bounds_RGB_halfopen','peak_calc','sizes','patch'))
 for i in ['14','28']:
  for g in ('C','X'):
   base=Path(os.environ[g])
   arr=[r for r in csv.DictReader((base/'diff.csv').open()) if r['id']==i]
   times=sorted({int(r['ms']) for r in arr if int(r['ms']) in keys or (int(r['n'])>0 and r['pair'] in ['AA','BB'])})
   for ms in times:
    rows={r['pair']:r for r in arr if int(r['ms'])==ms}
    name=f'{i}-{ms:05d}-0.png'
    prefix=f'{i}-{g}-{ms:05d}'
    ims={}
    targets=['A','B']+['repeat'+s for s in ['AA','BB'] if int(rows[s]['n'])]
    for arm in targets:
     path=base/arm/name
     with Image.open(path) as im:
      assert im.size==(2853,2007)
      ims[arm]=im.convert('RGB')
     time.sleep(.047)
    for arm in 'AB':
     row=rows[arm*2]
     if not int(row['n']):continue
     a=ims[arm]
     a2=ims['repeat'+arm*2]
     b=ims['B' if arm=='A' else 'A']
     x,y=int(row['x']),int(row['y'])
     d=ImageChops.difference(a,a2)
     bounds=d.getbbox()
     peak=max(s[1] for s in d.getextrema())
     crop=f'{prefix}-{arm}{arm}.png'
     w,h=240,148
     left=max(0,min(a.width-w,x-w//2))
     top=max(0,min(a.height-h,y-h//2))
     rect=left,top,left+w,top+h
     trio=Image.new('RGB',(3*w+4,h+22))
     txt=ImageDraw.Draw(trio)
     for k,(img,which) in enumerate([(a,arm),(a2,arm+' repeat'),(b,('B' if arm=='A' else 'A'))]):
      trio.paste(img.crop(rect),((w+2)*k,22))
      txt.text(((w+2)*k+3,4),f'{prefix} {which} ({x-left},{y-top})')
     trio.save(crop,compress_level=1)
     wp.writerow([i,ms,g,arm*2,x,y,a.getpixel((x,y)),a2.getpixel((x,y)),b.getpixel((x,y)),bounds,peak,a.size,crop])
    for pair,r in rows.items():
     wr.writerow([i,ms,g,pair,*[r[t] for t in ('n','gt8','gt32','peak','x','y','alpha')],prefix+'-AB.png',name])
    w=560 if ms in keys else 364
    h=round(w*2007/2853)
    both=Image.new('RGB',(2*w+2,h+19))
    for k,arm in enumerate('AB'):
     reduced=ims[arm].reduce(3 if w>500 else 5).resize((w,h),Image.Resampling.LANCZOS)
     both.paste(reduced,((w+2)*k,19))
     ImageDraw.Draw(both).text(((w+2)*k+3,2),f'{prefix} {arm}')
    both.save(prefix+'-AB.png',compress_level=1)
    f.flush()
    p.flush()
    del ims
