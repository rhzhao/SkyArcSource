from audit import *
from PIL import ImageChops
def read(name):
 with (out/name).open() as f:return list(csv.DictReader(f))
rows=read('pairs.csv')
assert len(rows)==294
data={(r['set'],r['file'],r['a'],r['b']):r for r in rows}
assert len(data)==len(rows)
allchecks=read('checks.csv')
assert len(allchecks)==324
assert all(r['alphaMin']==r['alphaMax']=='255' for r in allchecks)
for (g,f),letters in groups.items():
 if not g.startswith('Nora'):continue
 im={a:get(g,f,a).convert('RGB') for a in letters}
 for a,z in itertools.combinations(letters,2):
  r=data[g,f,a,z]
  cs=ImageChops.difference(im[a],im[z]).split()
  mx=ImageChops.lighter(ImageChops.lighter(cs[0],cs[1]),cs[2])
  hist=mx.histogram()
  assert int(r['pixels'])==sum(hist[1:]) and int(r['maxDelta'])==mx.getextrema()[1]
  for t in (2,4,8,16,32,64):assert int(r[f'nGE{t}'])==sum(hist[t:])
  if int(r['pixels']):
   assert mx.getpixel((int(r['peakX']),int(r['peakY'])))==int(r['maxDelta'])
   x0,y0,x1,y1=mx.getbbox()
   assert [int(r[k]) for k in ['boxX0','boxY0','boxX1','boxY1']]==[x0,y0,x1-1,y1-1]
print('OK: 324 checks, 294 indexed pairs. Independent Pillow max-channel counts, thresholds, peaks and boxes match for all 150 Nora pairs.')
