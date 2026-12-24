from pathlib import Path
p=Path('reports/cycle01010/sandbox/make.py')
s=p.read_text().replace('import base64, csv, json, math, sys','import base64, csv, json, math, sys, struct, zlib, subprocess')
start=s.index('houses=[]')
s=s[:start]+'''# Render simplified massing from the same oriented reflection proxies as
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
''' + s[s.index('settings=json.'):s.index('images=[encode')]+'''# Include the real per-mode engine frames, numbered like the inspection set.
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
'''
p.write_text(s)
