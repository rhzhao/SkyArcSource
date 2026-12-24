"""Build the offline Three.js study from exported survey posts and the renderer's light table."""
from pathlib import Path
import base64, csv, json, math, sys, struct, zlib, subprocess
import numpy as np
from scipy.ndimage import gaussian_filter, shift

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CACHE = Path(sys.argv[1])
THREE = Path(sys.argv[2])
def encode(binary):
    return base64.b64encode(binary).decode('ascii')

with (HERE.parent/'looks.csv').open() as f:
    table=list(csv.DictReader(f))
assert [row["time"] for row in table]==["day","dusk","sunset","night"]
looks=[dict(sun=[float(row["sun_"+a]) for a in "xyz"],intensity=float(row["intensity"]),
            sky=int(row['purple_sky']),waves=int(row['strong_waves']),spray=int(row['coast_spray']),
            water=int(row['lit_water'])) for row in table]
g,w = [np.fromfile(CACHE/name,'<f4').reshape((3073,3073)) for name in ['grid','water']]
top = np.maximum(g,w)
def area(row,col,n,k):
    sl=np.s_[row:row+n*k+1:k,col:col+n*k+1:k]
    H=top[sl]
    wet=w[sl]>g[sl]
    Z=np.where(wet,H,gaussian_filter(H,.43))
    # Quantise the water flag alongside each post. Keep lake elevations.
    code=np.rint(Z*4).astype('int16')
    raw=np.where(wet,-1-code,code).astype('<i2')
    occlusion=[]
    for look in looks[:3]:
        x,y,z=look['sun']
        den=math.hypot(x,z)
        block=np.zeros_like(H)
        for run in np.unique(np.round(np.geomspace(1,220,55),1)):
            dist=16*k*run
            if dist*y/den>3400: break
            d=shift(H,(-z/den*run,-x/den*run),order=1,mode='constant',cval=0)-H-dist*y/den
            block=np.maximum(block,d/(16+dist*.009))
        occlusion.append(encode((255*gaussian_filter(np.minimum(block,1),.6)).round().astype('u1').tobytes()))
    return dict(n=n,x=(col-1536)*.016,z=(row-1536)*.016,step=k*.016,
                H=encode(raw.tobytes()),occ=occlusion)
data=[area(0,0,256,12),area(1056,1200,256,4)]
# Render simplified massing from the same oriented reflection proxies as
# world/kovik.rs. Include the retained pre-merger buildings and the 8 patches.
assets=ROOT/'graphics/assets'
def proxies():
    blob=zlib.decompress((assets/'atlas152/fused.z').read_bytes())
    offset=0
    for width in (44,4): # Vertex and u32 index
        offset+=4+struct.unpack_from('<I',blob,offset)[0]*width
    yield from read_shells(blob,offset)
    del blob
    for i,version in enumerate((150,150,152,152,150,152,150,154),1):
        blob=zlib.decompress((assets/f'atlas{version}/{i:02}.z').read_bytes())
        magic,n,verts,indices=struct.unpack_from('<8sIII',blob)
        assert magic==b'KOVIK005' and 3*(verts-n*2)==indices
        offset=20
        for _ in range(n):
            offset+=6+blob[offset]*12+12*(24<=blob[offset+2]<=27)
        yield from read_shells(blob,offset)

def read_shells(blob,offset):
    count,=struct.unpack_from('<I',blob,offset)
    yield from struct.iter_unpack('<12f',memoryview(blob)[offset+4:offset+4+48*count])

houses=[]
for x,y,z,rx,ry,rz,ax,az,*_ in proxies():
    if ry<1.5 or min(rx,rz)<1.25 or max(rx,rz)>180:continue
    if not (-5376<x<11008 and -7680<z<8704):continue
    r,c=[round(q/16)+1536 for q in (z,x)]
    if w[r,c]>g[r,c] or y+ry<=top[r,c]+1:continue
    houses.append([round(x),round(z),round(y+ry),round(2*rx),round(2*rz),round(math.atan2(az,ax),3)])
settings=json.dumps(dict(looks=looks,tiles=data,buildings=houses),separators=(',',':'))
# The distribution's first line is a UMD deprecation warning with a comma operator.
bundle=(THREE/'build/three.min.js').read_text().split('\n',1)[1]
lib='/*\n'+(THREE/'LICENSE').read_text()+'\n*/\n!'+bundle.replace('</script','<\\/script')
page=(HERE/'table.html.in').read_text().replace('/*lib*/',lib).replace('/*config*/',settings)
# Include the real per-mode engine frames, numbered like the inspection set.
ids=[1,4,*range(19,23),*range(29,37)]
images={}
for i in ids:
    src=HERE.parent/'checks'/f'{i:02}.png'
    out=CACHE/f'{i:02}.jpg'
    subprocess.run(['sips','-s','format','jpeg','-s','formatOptions','88',str(src),'--out',str(out)],
                   check=True,stdout=subprocess.DEVNULL)
    images[i]=encode(out.read_bytes())
page=page.replace('/*photos*/',json.dumps(images)).replace('/*script*/',(HERE/'table.js').read_text())
(HERE/'index.html').write_text(page)
print('included',len(houses),'urban proxy volumes,',len(page),'characters')
