from screen import *
import pandas as pd
data=out/'data'
f=pd.read_csv('fall-points.csv')
sub=f[f.x.between(163,197)&f.y.between(1489,1615)].copy()
p=sub.query("surface=='water'")
assert len(p)==76 and (p.land_m>=p.front_m).all()
sub.to_csv(data/'waterfall-rays.csv',index=False)
print(p.groupby('surface').size(),p.land_m.sub(p.front_m).median(),p.y.nunique())
results=[]
for j in ['09','23','37','51']:
 for mode in ['native','balanced']:
    for v in [188,159,192]:
      src='matched' if v==159 and mode=='native' else 'originals'
      path=out/f'{src}/{v}/{mode}/{j}.png'
      a=np.array(Image.open(path))[:,:,:3].astype(float).mean(2)
      brightness=a[p.y,p.x]
      contrast=brightness-(a[p.y,p.x-5]+a[p.y,p.x+5])/2
      results.append(dict(id=j,build=v,mode='matched' if src=='matched' else mode,samples=len(p),median_rgb=round(np.median(brightness),3),
        median_delta=round(np.median(contrast),3),delta_gt15=np.sum(contrast>15),path=path.relative_to(out)))
pd.DataFrame(results).to_csv(data/'waterfall.csv',index=False)
