import sys,os
sys.path.insert(0,'reports/isolation172/tools')
from images import *
s=Path(os.environ['t'])/'test_mac/Documents/SkyTrials/sanity2'
for n in ['07','21','35','49']:
 a=pixels(s/f'{n}-00-A-00.png'); mask=edges(a)
 for f in sorted(s.glob(f'{n}-*.png'))[1:]:
    row=metrics(pixels(f)-a,mask)
    print(f.stem,row['changed'],round(row['mae'],6),row['gt8'],row['max'],row['max_x'],row['max_y'])
