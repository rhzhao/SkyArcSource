from audit import *
def main():
 o=[]
 for n in range(506,517):
  a=np.asarray(Image.open(b/'East/Dusk/K'/f'frame-{n:04d}.png').convert('L'))
  s=2440+32*(n-506)
  x=np.where((a[800:1100,s:]>160).sum(axis=0)>=90)[0]
  o.append([n,s,int(s+x[0]) if len(x) else '',(a[800:1100,s:]>160).sum()])
 write('edge.csv','frame searchStart firstBrightColumn brightPixels',o)
if __name__=='__main__':main()
