"""Independent full-block census on 9 archived E085 poses. Check all integer grid origins.
Usage: python3 -B offsets.py DIRECTORY_CONTAINING_blocks.csv [ABSOLUTE_STORAGE_ROOT].
Output rows are alternative layouts, never additive.
"""
from pathlib import Path
import csv, hashlib, sys
import numpy as np
from PIL import Image

def table(f):
    with open(f,newline='') as h:
        return list(csv.DictReader(h))

def sum_windows(binary,side):
    integral=np.pad(binary.astype(np.int32), ((1,0),(1,0)))
    integral.cumsum(axis=0,dtype=np.int32,out=integral)
    integral.cumsum(axis=1,dtype=np.int32,out=integral)
    area=integral[side:,side:]-integral[:-side,side:]
    area-=integral[side:,:-side]
    area+=integral[:-side,:-side]
    return area

def offset_hist(yes,s):
    y,x=yes.nonzero()
    return np.bincount((y%s)*s+x%s,minlength=s*s)

def main():
    out=Path(sys.argv[1]); root=Path(sys.argv[2] if len(sys.argv)>2 else '/Volumes/SkyArcStorage')
    expected={(int(r['frame']),int(r['side_px'])):r for r in table(out/'blocks.csv') if 489<=int(r['frame'])<=518}
    ids=sorted(set(i for i,s in expected))
    assert ids==[494,495,496,503,504,505,513,514,515]
    signatures={int(r['frame']):r for r in table(out/'pairs.csv')}
    sizes=[4,8,16]
    sums={s:np.zeros((4,s*s),dtype='int64') for s in sizes}
    denom=0
    for f in ids:
        ds=[]
        for schema,lab in [('MixCBD2','positive'),('MixCBD2R','inverse')]:
            p=root/'Diagnostics/Sprint217/stock/nora'/(schema+'-1-1-strip-mask')/('frame-%04d.png'%f)
            assert hashlib.sha256(p.read_bytes()).hexdigest()==signatures[f][lab]
            with Image.open(p) as im:
                ds.append(np.array(im,dtype=np.int16)[:,:,:3])
        a,b=ds
        # Independent lookup for accepted sRGB bins and eligible fragment kinds.
        look=np.full(256,-1,np.int16)
        for code in range(16):
            look[22+code*14-2:22+code*14+3]=code
        family,k,flag=look[a].transpose(2,0,1)
        eligible=(np.max(np.abs((255-b)-a),axis=2)<=3)&np.isin(k,[1,2,3,4,7,8,9])&(flag>=0)
        x=eligible&(family==3)
        y=eligible&(family==4)
        n=int(x.sum()+y.sum())
        assert n==int(expected[f,8]['samples'])
        denom+=n
        for s in sizes:
            full=(sum_windows(x,s)==s*s)|(sum_windows(y,s)==s*s)
            sky=full&(sum_windows(k==1,s)==s*s)
            no_city=full&(sum_windows((flag&1)!=0,s)==0)
            no_terrain=full&(sum_windows(((flag&8)!=0)&(k%5!=4),s)==s*s)
            assert not np.any(sky&~no_city)
            for j,(pred,label) in enumerate([(full,'full_blocks'),(sky,'miss_full_blocks'),(no_city,'no_opaque_city_full_blocks'),(no_terrain,'terrain_test_miss_full_blocks')]):
                v=offset_hist(pred,s)
                assert v[0]==int(expected[f,s][label]),(f,s,label,v[0],expected[f,s][label])
                sums[s][j]+=v
    keys=['full','miss','no_opaque_city','terrain_test_miss']
    with (out/'east_offsets.csv').open('x',newline='') as h:
        w=csv.writer(h); w.writerow(['side_px','x0','y0','frames','samples']+[k+'_blocks' for k in keys])
        for s in sizes:
            for j,entry in enumerate(sums[s].T):
                w.writerow([s,j%s,j//s,len(ids),denom,*entry])
            print(s, 'screen-grid phases',s*s)
            for label,x in zip(keys,sums[s]):
                p=x.astype(float)*(100*s*s/denom)
                print(label, 'blocks', x.min(),x.max(),'pct',p.min(),p.mean(),p.max())
if __name__=='__main__':
    main()
