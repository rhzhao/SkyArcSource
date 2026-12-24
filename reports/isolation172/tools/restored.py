"""Check all 56 numbered original and restored MetalFX readbacks, offline."""
from analyze import base, read, write
from images import pixels, edges, metrics
from hashlib import sha256
from pathlib import Path
import os

def compare():
    pair=[]
    for i in range(1,57):
        name=f'{i:02d}.png'
        left=base.parent/'duo170'/'images'/name
        right=base/'images'/'174'/name
        sha=lambda f:sha256(f.read_bytes()).hexdigest()
        a,b=sha(left),sha(right)
        if a==b:
            row=dict(pixels=2853*2007,changed=0,mae=0.,max=0,p99=0,gt2=0,gt8=0,gt32=0)
        else:
            x=pixels(left)
            m=metrics(pixels(right)-x,edges(x))
            row={k:m[k] for k in ('pixels','changed','mae','max','p99','gt2','gt8','gt32')}
        pair.append(dict(id=f'{i:02d}',build172=os.path.relpath(left,base),build174=os.path.relpath(right,base),sha172=a,sha174=b,**row))
    write('restored.csv',pair)
    print('172 v 174',len(pair),'identical RGB',sum(r['changed']==0 for r in pair),'equal bytes',sum(r['sha172']==r['sha174'] for r in pair))
    print('Differences, by shot, changed, gt8, max',[(r['id'],r['changed'],r['gt8'],r['max']) for r in pair if r['changed']])
if __name__=='__main__':compare()
