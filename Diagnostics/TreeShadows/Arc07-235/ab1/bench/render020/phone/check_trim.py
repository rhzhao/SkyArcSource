"""Read the original and masked river reflection and quantify all unintended changes."""
from pathlib import Path
import sys,csv,hashlib
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from measure import write, require
from conditions import delta,read
from collections import Counter
p=Path(sys.argv[1])
results=[]
report=[]
for n in range(1,7):
    d=p/f'trim{n}'
    require(len(list(d.glob('*.bgra')))==210,'missing file')
    for i in range(43,57):
        for weather in range(3):
            def snap(j):return d/f'{i}-{10*weather+j:04}.bgra'
            a,b,c,e=[snap(j).read_bytes() for j in (1,2,3,4)]
            same=a==b
            def diff(a,b):
                if a==b:return dict(changed=0,gt8=0,peak=0)
                v=[np.frombuffer(buf,dtype='u1').reshape(1081,1536,4)[:,:,:3].astype('i2') for buf in (a,b)]
                return delta(*v,'')
            for label,first,second in [('AB',a,b),('AA',a,e),('BB',b,c)]:
                results.append(dict(build=n,id=i,weather=weather,pair=label,**diff(first,second)))
            if i==49 and weather in [1,2]:
                x,y={1:(1349,942),2:(1348,949)}[weather]
                def rgb(b):
                    j=(1536*y+x)*4
                    return tuple(b[j:j+3][::-1])
                report.append(dict(run=n,weather=weather,x=x,y=y,orig=rgb(a),candidate=rgb(b),repeat=(rgb(a)==rgb(e) and rgb(b)==rgb(c))))
write(p/'trim-results',{'pixels':results,'targets':report})
for label in ('AB','AA','BB'):
    rows=[q for q in results if q['pair']==label]
    print(label,len(rows),sum(q['changed'] for q in rows),sum(q['gt8'] for q in rows),max(q['peak'] for q in rows),Counter(q['id'] for q in rows if q['gt8']>0))
print(Counter((q['weather'],q['orig'],q['candidate'],q['repeat']) for q in report))
