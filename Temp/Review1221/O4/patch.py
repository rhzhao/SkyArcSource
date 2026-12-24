from n575 import *
a0,a1=img('n61-F',575,0),img('n61-F',575,1)
Z=np.fromfile(f'{M}n61-F/data/575-0000-mainZ.bin',np.float32).reshape(H,W)
k=aux('n62-N',575,0)['key']
def show(x,y,r=3):
    print('==',x,y,'quad x',x&~1,'y',y&~1)
    for j in range(y-2,y+3):
        print('  '.join(('*' if (a0[j,i]!=a1[j,i]).any() else ' ')+','.join(f'{v:3d}' for v in a0[j,i,:3])+'|'+','.join(f'{v:3d}' for v in a1[j,i,:3]) for i in range(x-r,x+r+1)))
    for j in range(y-2,y+3): print('   z*1e6',' '.join(f'{Z[j,i]*1e6:10.4f}' for i in range(x-r,x+r+1)), ' fac',''.join('F' if k[j,i] else '.' for i in range(x-r,x+r+1)))
for c in ((456,665),(1167,817),(994,723),(1119,679),(1484,587),(1090,657),(429,713)): show(*c)
