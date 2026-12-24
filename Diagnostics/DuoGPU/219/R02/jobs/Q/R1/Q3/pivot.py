from inspect_roi import *
def main():
 results=[]
 for h in ['Day','Dusk']:
  for scene,i,j,box,boxes in [
     ('Dome',264,272,(1390,400,1760,745),[(1566,481,1587,492),(1566,510,1581,545)]),
     ('East',506,514,(2040,570,2853,1960),[(2120,1050,2180,1090),(2200,1040,2240,1120)])]:
   g=scene+'/'+h+'/K'
   a=[]
   for n in range(i,j+1):
    im=Image.open(b/g/f'frame-{n:04d}.png').crop(box)
    if scene=='East':im=im.resize((255,436))
    a.append((g+f' {n:04d}',im))
   assemble(scene+'-'+h+f'-{i:04d}-{j:04d}-pivot',a,3)
   for n in (range(275,281) if scene=='Dome' else range(503,519)):
    im=Image.open(b/g/f'frame-{n:04d}.png').convert('L')
    for bb in boxes:
     v=np.asarray(im.crop(bb))
     results.append([g,n,bb,round(v.mean(),2),int((v>120).sum()),v.size])
 write('fixed.csv','group frame box mean gt120 total',results)
if __name__=='__main__':main()
