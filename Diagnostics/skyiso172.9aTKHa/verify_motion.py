import sys
sys.path.insert(0,'reports/isolation172/tools')
from images import *
for shot in ['35','41']:
 root=base/'images'/'move'
 a=pixels(base/'images'/'pic'/f'{shot}-01-A-00.png')
 for slot,arm in [(0,'A'),(1,'O'),(2,'A')]:
    b=pixels(root/f'{shot}-{slot:02d}-{arm}-00.png')
    print(shot,slot,metrics(b-a,edges(a)))
