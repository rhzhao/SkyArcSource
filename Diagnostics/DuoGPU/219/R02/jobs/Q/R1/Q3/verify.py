from audit import *
def main():
 files=list(csv.DictReader(open('verified.csv')))
 pairs=list(csv.DictReader(open('pairs.csv')))
 assert len(files)==324 and len(pairs)==294
 assert all(int(r['different'])==0 for r in pairs if not r['group'].startswith('Nora'))
 assert len(list(csv.DictReader(open('adjacent.csv'))))==174
 assert len(list(csv.DictReader(open('return.csv'))))==168
 assert len(list(csv.DictReader(open('motion.csv'))))==112
 for lab,rr in itertools.groupby(files,key=lambda r:r['label']):
  if lab.startswith(('East','Dome')): assert len({r['rgba_sha256'] for r in rr})==30
 out=[]
 for t in ('Day','Dusk'):
  for group,n,nr in [('Dome',264,2),('East',504,4)]:
   movie=next(r for r in files if r['label']==f'{group}/{t}/K' and r['file']==f'frame-{n:04d}.png')
   stills=[r for r in files if r['label'].startswith('Nora/'+t+'/') and r['file']==f'Nora-{nr:02d}.png']
   matches=[r['label'][-1] for r in stills if r['rgba_sha256']==movie['rgba_sha256']]
   for r in stills:
    label=r['label'][-1]
    if label in matches: stats=[0,0,0,'','']
    else:
     q=next(p for p in pairs if p['group']=='Nora/'+t and p['file']==r['file'] and set([p['left'],p['right']])==set([matches[0],label]))
     stats=[q[k] for k in ('different','gt8','max','x','y')]
    out.append([movie['label'],n,r['label'],r['file'],*stats])
 write('anchors.csv','motion frame still file different gt8 max x y',out)
 band=[]; zones=[]
 for t in ('Day','Dusk'):
  for n in range(264,273):
   im=Image.open(b/f'Dome/{t}/K'/f'frame-{n:04d}.png').convert('L')
   for bb in [(1688,496,1708,586),(1688,496,1708,525),(1688,525,1708,555),(1688,555,1708,586)]:
    a=np.asarray(im.crop(bb))
    band.append([t,n,bb,round(a.mean(),2),round(a.std(),2)])
  prev=None
  for n in range(505,519):
   im=Image.open(b/f'East/{t}/K'/f'frame-{n:04d}.png').convert('L')
   y=np.asarray(im,dtype=np.int16)
   if prev is not None:
    d=y-prev
    # partition into mutually exclusive vertical strips
    zones.append([t,n-1,n,round(d.mean(),5),*[round(v.sum()/d.size,5) for v in np.split(d,[713,1426,2139],axis=1)]])
   prev=y
 write('band.csv','time frame box mean std',band)
 write('zones.csv','time start end shiftY x0_712 x713_1425 x1426_2138 x2139_2852',zones)
if __name__=='__main__':main()
