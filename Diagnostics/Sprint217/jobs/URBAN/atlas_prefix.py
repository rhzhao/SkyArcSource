"""Bounded KOVIK005 presence check. Counts in ordered prefixes are NOT coverage."""
from pathlib import Path
import re, struct, zlib, collections
D=Path(__file__).resolve().parents[2]
G=D/'frozen/graphics'
layers=re.findall(r'district!\("(atlas\d+)", "(\d\d)"\)',(G/'src/world/kovik.rs').read_text())
assert len(layers)==8
first={}
for label,key in layers:
    path=G/f'assets/{label}/{key}.z'
    with path.open('rb') as f:
        data=zlib.decompressobj().decompress(f.read(524288),655360)
    magic,total,nv,ni=struct.unpack_from('<8sIII',data)
    assert magic==b'KOVIK005'
    start=20
    counts=collections.Counter()
    for i in range(min(total,9000)):
        n,detail,k,r,g,b=struct.unpack_from('6B',data,start)
        assert n in (3,4) and detail<=3
        p=struct.unpack_from('<3f',data,start+6)
        first.setdefault(k,(f'{label}/{key}.z',i,detail,*p))
        counts[k]+=1
        start+=6+12*n+12*(24<=k<=27)
        assert start<=len(data)
    print(label,key,'first',sum(counts.values()),'of',total,'labels',sorted(counts))
print('material,file,face_index_0,detail,vertex0_x,vertex0_y,vertex0_z')
for k in sorted(first):print(k,*first[k],sep=',')
