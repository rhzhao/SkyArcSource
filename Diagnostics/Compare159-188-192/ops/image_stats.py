"""Image data analysis, input arrays produced in fixed ID order by streams.cjs."""
from pathlib import Path
import os,sys,json,subprocess,math,itertools,csv
import numpy as np
root=Path(os.environ['D']);rt=Path(os.environ['RTB']);out=Path(os.environ['DEL'])/'data'
boxes=json.loads((root/'ops/roi.json').read_text())
versions=sys.argv[1:] or ['188','159','192']
keys=[v+'/'+m for m in ('native','balanced') for v in versions]
pairs=[(x,y) for x,y in itertools.combinations(keys,2) if x[:3]==y[:3] or x[4:]==y[4:]]
nbytes=2853*2007*3
def sharpness(a):
    # Median/mean edge energy is a property of captured colour, not a sharpness rating.
    luma=(a[:,:,0]*.2126+a[:,:,1]*.7152+a[:,:,2]*.0722)
    contrast=abs(luma[1:-1,:-2]+luma[1:-1,2:]+luma[:-2,1:-1]+luma[2:,1:-1]-4*luma[1:-1,1:-1])
    return dict(luma=luma.mean(),lap_mean=contrast.mean(),lap_p95=np.percentile(contrast,95))
def measure(a,b):
    c=np.abs(np.subtract(a,b,dtype=np.int16))
    peak=np.maximum(np.maximum(c[:,:,0],c[:,:,1]),c[:,:,2])
    k=np.argmax(peak); y,x=np.unravel_index(k,peak.shape)
    bins=np.bincount(peak.ravel(),minlength=256); cs=np.cumsum(bins)
    return dict(n=peak.size,mae=c.mean(),changed=peak.size-bins[0],gt2=peak.size-cs[2],gt8=peak.size-cs[8],gt32=peak.size-cs[32],p99=np.searchsorted(cs,peak.size*.99),peak=peak[y,x],x=x,y=y)
def write(name,table):
    with (out/(name+'.csv')).open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(table[0]));writer.writeheader()
        for row in table:writer.writerow({k:round(float(v),6) if isinstance(v,(np.floating,float)) else v for k,v in row.items()})
def main():
    ratios=[];detail=[];dif=[];regions=[]
    with subprocess.Popen([rt/'node/bin/node',root/'ops/streams.cjs',*keys],stdout=subprocess.PIPE) as p:
        for n in range(1,57):
            raw={k:np.frombuffer(p.stdout.read(nbytes),np.uint8).reshape(2007,2853,3) for k in keys}
            row=dict(id=f'{n:02d}',route=(n-1)%14+1,slot=(n-1)//14+1)
            for x,y in pairs:
                a=raw[x];b=raw[y]
                diff=measure(a,b)
                changed_time=29<=n<=42 and ('192' in x)!=('192' in y)
                flags=dict(left=x,right=y,resize=int('159/native' in (x,y)),sun_changed=int(changed_time))
                dif.append(dict(**row,**flags,**diff))
            for title,label,x,y in boxes[(n-1)%14]:
                l=math.floor(x*2853+.5)-207;t=math.floor(y*2007+.5)-139
                assert 0<=l<=2853-414 and 0<=t<=2007-278
                area=dict(**row,zone=title,subject=label,left_edge=l,top_edge=t,width=414,height=278)
                roi={k:a[t:t+278,l:l+414] for k,a in raw.items()}
                f={k:sharpness(a) for k,a in roi.items()}
                for k in keys:detail.append(dict(**area,variant=k,**f[k]))
                for k1,k2 in pairs:
                    regions.append(dict(**area,left=k1,right=k2,**measure(roi[k1],roi[k2])))
            if n%7==0:print(n,flush=True)
        assert not p.stdout.read(1) and p.wait()==0
    write('pixels',dif);write('details',detail);write('crops',regions)
    print('pairs',len(dif),'roi',len(regions))
if __name__=='__main__':main()
