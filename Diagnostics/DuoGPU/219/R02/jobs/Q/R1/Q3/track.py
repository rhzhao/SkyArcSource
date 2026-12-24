from audit import *
def main():
 out=[]
 for n in range(251,281):
  d=Image.open(b/'Dome/Dusk/K'/f'frame-{n:04d}.png')
  a=np.asarray(d.convert('L'))
  # Landmark on the orange tower, first sustained bright scan line of its crown
  row=460+np.where(((a[460:520,1540:1617]>140).sum(1)>=21))[0][0]
  col=1540+np.where(((a[row:row+15,1540:1617]>140).sum(0)>=6))[0][0]
  for h in ('Day','Dusk'):
   im=Image.open(b/f'Dome/{h}/K'/f'frame-{n:04d}.png') if h=='Day' else d
   y=np.asarray(im.convert('L'))
   w=y[row+2:row+15,col+3:col+36]
   ref=y[row+33:row+68,col+3:col+25]
   beacon=np.asarray(im.crop((390,500,690,595))).astype(np.int16)
   red=beacon[:,:,0]-beacon[:,:,1]
   out.append([h,n,col,row,round(w.mean(),2),round(ref.mean(),2),round(w.std(),2),red.max(),(red>100).sum()])
 write('tower.csv','time frame left top crownY facadeY crownStd beaconPeak beaconCount',out)
if __name__=='__main__':main()
