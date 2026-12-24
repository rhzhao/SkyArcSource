"""Offline asset-domain check. Any future asset change invalidates the proof."""
from pathlib import Path
from hashlib import sha256
from struct import unpack_from, iter_unpack

BASE = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline')


def main():
    manifest = (BASE / '218.sha256').read_bytes()
    assert sha256(manifest).hexdigest() == '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'
    hashes = {n:h for h,n in (line.split('  ',1) for line in manifest.decode().splitlines())}

    def read(name):
        k = 'graphics/'+name
        data = (BASE/'src218'/k).read_bytes()
        assert sha256(data).hexdigest() == hashes[k]
        print(name,hashes[k])
        return data

    session = read('src/session.rs')
    assert b'pub fn is_arc49(&self) -> bool' in session and b'self.flight.arc49()' in session
    drone = read('src/session/quad.rs')
    assert b'pub fn is_quad(&self) -> bool' in drone and b'self.quad.is_some()' in drone
    world = read('src/world.rs')
    assert b'arc09.mesh' in world and b'external-aircraft.mesh' in world
    air = read('shaders/air.wgsl')
    assert b'select(v.part,1.,v.part==0.)' in air and b'select(v.part,0.,v.part==15.)' in air
    for name in ('arc09','arc09-lod1','arc49','arc49-lod1'):
        is49 = name.startswith('arc49')
        data = read('assets/'+name+'.mesh')
        assert data[:8] == b'ARC09M01' and unpack_from('<I',data,8)[0]==9
        pos = 12
        for chunk in range(9):
            index,nv,ni = unpack_from('<3I',data,pos)
            assert index==chunk and ni%3==0
            pos+=12
            if chunk<2:
                seen=set()
                for tag,part in iter_unpack('<36xff',memoryview(data)[pos:pos+44*nv]):
                    assert (tag>=100)==is49 and (tag-100 if is49 else tag)<9.75
                    if is49:
                        assert part in (0,1)
                        seen.add(1)
                    else:
                        assert part in (0,1,15)
                        seen.add(0 if part==15 else part)
                # Chunk-local u32 references must all index this chunk.
                offset = pos + 44*nv
                assert ni and all(i < nv for (i,) in iter_unpack('<I',memoryview(data)[offset:offset+ni*4]))
                assert seen
                print('chunk',chunk,'vertices',nv,'triangles',ni//3,'post-articulate part',sorted(seen))
            pos+=44*nv+ni*4
        assert pos==len(data)
    quad = read('src/world/quad.rs')
    assert b'const BODY: f32 = 20.;' in quad and b'm.cut = m.indices.len() as u32;' in quad
    assert b'21.,' in quad.split(b'm.cut =')[1]
    print('generator anchors checked here; actual CPU index ranges in asset_test.py; real GPU bindings unverified')


if __name__=='__main__':
    main()
