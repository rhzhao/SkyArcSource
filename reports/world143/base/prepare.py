"""From engine root: python3 reports/world143/base/prepare.py (numpy, scipy, Rust).
The exported grids are included. No game or Studio draft files are written."""
import json, subprocess, zlib, io, tempfile
import numpy as np
from scipy.ndimage import label, distance_transform_edt
from pathlib import Path
out=Path(__file__).resolve().parent
root=out.parents[2]
src=json.loads((out/'Studio.json').read_text())
with tempfile.TemporaryDirectory() as d:
    subprocess.run(['bash','-ec','''
source tools/rust-env.sh
rustc --edition 2021 -O --crate-name sky_world --crate-type rlib crates/sky-world/src/lib.rs -o "$1/libsky_world.rlib"
rustc --edition 2021 -O --extern sky_world="$1/libsky_world.rlib" "$2/posts.rs" -o "$1/posts"
"$1/posts" "$1/after" "$1/newwater"
''','prepare',d,str(out)],cwd=root,check=True)
    a,w=[np.fromfile(Path(d)/f,'<f4').reshape(3073,3073) for f in ['after','newwater']]
layer=src['layer']
assert layer[3:6]==[292890,0,0] and len(layer)==6+2*layer[3]
pts=np.array(layer[6:]).reshape(-1,2)
a.flat[pts[:,0].astype(int)]=pts[:,1]
land,_=label(a>w)
assert np.all(land[450:2740,0]==land[1400,550]) and land[1400,550]
airport=land==land[1923,1599]
assert 15000 < airport.sum() < 16000
weight=np.clip(1-distance_transform_edt(~airport)/24,0,1)
assert not np.any(weight.flat[pts[:,0].astype(int)])
early=(a*(1-weight)-weight*24).astype('<f4')
early=a-(a-early)
assert (early[1811:2037,1563:1636]<0).all()
print('Reclamation km²',np.count_nonzero((a>w)&(early<=w))*.016**2)
f=zlib.decompress((root/'graphics/assets/district-runtime.bin').read_bytes())
v=np.frombuffer(f,'<f4',count=904*7,offset=24).reshape(452,2,7)
c=v.mean(1)[:,:3:2];t=np.clip((c[:,0]-1366)/75,0,1);c[:,1]=-2478+(c[:,1]+2478)*t*t*(3-2*t)
river=io.StringIO()
np.savetxt(river,c,delimiter=',',header='x,z',comments='',fmt='%.4f')
for name,data in [('river.csv',river.getvalue().encode()),('base',early.tobytes()),('modern',a.tobytes()),('water',w.tobytes())]:
    dest=out/name
    if dest.exists():assert data==dest.read_bytes(),name
    else:dest.write_bytes(data)
    print(name,'OK')
