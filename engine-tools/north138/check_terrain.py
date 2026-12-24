"""Confirm the two historical terrain variants keep the same land away from the interventions."""
from pathlib import Path
import numpy as np
from scipy.ndimage import label
import json
root=Path(__file__).resolve().parent
def grid(path):
    a=np.fromfile(path,dtype='<f4').reshape(3073,3073)
    assert np.isfinite(a).all()
    return a
base,modern,water=[grid(root/n) for n in ['base','modern','water']]
raw=grid(root.parent/'r138/base')
assert np.array_equal(water,grid(root.parent/'r138/water'))
assert np.array_equal(modern[:,440:],raw[:,440:])
labels,_=label(base>water)
assert (labels[450:2740,0]==labels[1400,550]).all()
assert (base[1811:2037,1563:1636]<water[1811:2037,1563:1636]).all()
assert not np.any((modern<=water)&(base>water))
assert np.allclose(base[1100:1580,1400:2000],raw[1100:1580,1400:2000])
assert not np.any(base[:1780]!=modern[:1780])
river=np.loadtxt(root/'river.csv',delimiter=',',skiprows=1)
assert river.shape==(452,2) and (np.diff(river[:,0])>0).all()
area=.016**2
prior=int(np.sum(base>water))
last=int(np.sum(modern>water))
data={'map_width_km':(len(base)-1)*.016,'height_spacing_m':16,'land_km2_approx':[round(i*area,2) for i in [prior,last]],'land_added_km2_approx':round((last-prior)*area,2),'west_land_on_frame_km_approx':round((base[:,0]>water[:,0]).sum()*.016,2),'river_samples':len(river),'river_m_approx':round(np.linalg.norm(np.diff(river,axis=0),axis=1).sum()),'river_ends_m':river[[0,-1]].tolist()}
print(json.dumps(data,ensure_ascii=False))
(root/'terrain.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
