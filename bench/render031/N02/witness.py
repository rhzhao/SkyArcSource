"""Run using python3 -B. A two-triangle FP32 DDA witness and stale-generation control."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0, '/Volumes/SkyArcStorage/Diagnostics/Metal217/jobs/BOUND')
import mirror as b
F=np.float32
local=[(-1,-1,10),(1,-1,10),(0,1,10)]
far=[(-600000,0,10),(-599999,0,10),(-600000,1,10)]
o=(-3/128,0,0)
d=(0,0,1)
cap=500
for name,pts in [('local',local),('add_far',local+far),('stale',far)]:
    table=b.wrap(b.table(pts))
    ox=b.fw(table,4)
    x0=ox+F(32)*np.floor((F(o[0])-ox)/F(32))
    hit=b.may_hit(np.asarray(pts,dtype=np.float64).reshape((-1,3,3)),o,d,cap)
    empty=b.city_empty(table,o,d,cap)
    print(name, 'state',table['w'][1], 'orgX',ox,'x0',x0,'g2',b.fw(table,11)*b.G_FRACTION,'true_hit',hit,'city_empty',empty)
    assert hit==(name!='stale') and empty==(name!='local')
    if name=='add_far':
        # Distinct rays of a homogeneous block. All intersect the interior at t=10.
        for j in range(8):
            for i in range(8):
                p=(o[0]-i/2048,(j-4)/128,0)
                assert abs(p[0]) < (1-p[1])/2 and b.city_empty(table,p,d,cap)
        print('8x8, including its 4x4 subblocks: 64 false-empty lanes')
