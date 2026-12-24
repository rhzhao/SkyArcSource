"""Frozen release assets only. Bounded streaming, no renderer or test assets."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import csv
import math
import re
import struct
import zlib

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[3] / "baseline"
PACKED = struct.Struct("<6B3f")
VEC = struct.Struct("<4f")
FP = struct.Struct("<f")
CORE = {0, 33, 34, 35, *range(38, 49), 53, 61, 64, 65, 66, 67}
EMISSIVE = {13, 20, 21, 47, 51, 52, 53}


def f32(v):
    return FP.unpack(FP.pack(v))[0]


def zone(x, z):
    # Witness boxes apply to the first corner, not a visibility test.
    if 550 <= x <= 1150 and -3050 <= z <= -2650:
        return 'gate'
    if 1434 <= x <= 1534 and -3025 <= z <= -2925:
        return 'dome'
    return ''


class Stream:
    def __init__(self, blob):
        self.decoder = zlib.decompressobj()
        self.blob, self.buf, self.pos = blob, b'', 0

    def ready(self, n):
        if self.pos + n > len(self.buf):
            tail = self.buf[self.pos:]
            self.buf = tail + self.decoder.decompress(self.blob, max(n, 2**20))
            self.blob = self.decoder.unconsumed_tail
            self.pos = 0
        assert self.pos + n <= len(self.buf)

    def take(self, n):
        self.ready(n)
        self.pos += n
        return self.buf[self.pos-n:self.pos]

    def count(self):
        return struct.unpack("<I", self.take(4))[0]

    def slab(self, stride):
        return self.take(stride * self.count())

    def skip(self, size):
        while size:
            n = min(size, 2**20)
            self.take(n)
            size -= n

    def done(self):
        assert self.pos == len(self.buf)
        assert not self.decoder.decompress(self.blob)
        assert self.decoder.eof and not self.decoder.unused_data


def cell(v):
    return min(767, max(0, int(f32(f32(v) + 24576.) / 64.)))


def write(name, keys, rows):
    with (HERE / 'evidence' / (name + '.csv')).open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(keys.split())
        writer.writerows(rows)


def aligned(entries, narrow):
    # An odd element boundary connects its two adjacent tiles. Conservatively
    # use A for that whole component if one tile requires the full path.
    flags = [tags <= CORE for _,tags,_ in entries]
    end = first = 0
    for i,(num,_,_) in enumerate(entries,1):
        end += 3*num
        if not narrow or end % 2 == 0 or i == len(entries):
            flags[first:i] = [all(flags[first:i])]*(i-first)
            first = i
    return flags


def main():
    pin = BASE / '218.sha256'
    assert sha256(pin.read_bytes()).hexdigest() == '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'
    hashes = {name: value for value, name in (s.split(None, 1) for s in pin.read_text().splitlines())}

    def frozen(path):
        b = (BASE / 'src218' / path).read_bytes()
        assert sha256(b).hexdigest() == hashes[path], path
        return b

    src = frozen('graphics/src/world/kovik.rs').decode()
    layers = re.findall(r'district!\("(atlas\d+)", "(\d+)"\)', src)
    assert [int(k) for _, k in layers] == list(range(1, 9))
    ref = frozen('graphics/src/world/reflection.rs').decode()
    assert 'for &light in &self.lamps' in ref and 'bin(light.x - 35.)..=bin(light.x + 35.)' in ref
    assert 'bin(light.z - 35.)..=bin(light.z + 35.)' in ref
    lights, sources, materials, faces, tiles, mixed = [], [], [], [], [], []
    totals, light_counts, cells = Counter(), Counter(), Counter()
    # The two streams have independent indices. Preserve duplicates in asset
    # order; beacon phase is distinct from a lamp's ground height.
    def observe(path, kind, slab):
        assert len(slab) % 16 == 0
        sources.append([path, hashes[path], kind, len(slab)//16, sha256(slab).hexdigest()])
        for i, (x,y,z,w) in enumerate(VEC.iter_unpack(slab)):
            assert all(map(math.isfinite, (x,y,z,w)))
            bins = []
            if kind == 'lamps':
                bins = [bz*768+bx for bz in range(cell(z-35), cell(z+35)+1)
                        for bx in range(cell(x-35), cell(x+35)+1)]
                cells.update(bins)
            lights.append([kind, light_counts[kind], path, i, x,y,z,w,zone(x,z),
                           slab[16*i:16*i+16].hex(), ' '.join(map(str,bins))])
            light_counts[kind] += 1

    path = 'graphics/assets/atlas152/fused.z'
    stream = Stream(frozen(path))
    nv = stream.count()
    verts, grid, close, tags = {}, {}, {}, Counter()
    compact_tags = {f32(pt) for pt in (3.5,3.51,3.52,3.53)}
    vr = struct.Struct("<3f24x2f")
    for off in range(0, nv, 16384):
        buf = stream.take(min(16384,nv-off) * 44)
        for j,(x,y,z,k,part) in enumerate(vr.iter_unpack(buf)):
            if part in compact_tags:
                tags[(round(part,2),k)] += 1
                if 500 <= x <= 1600 and -3600 <= z <= -2450:
                    verts[off+j] = (x,y,z,k,part)
                    if k == 0:
                        grid.setdefault((math.floor(x/16),math.floor(z/16)),[]).append(off+j)
            if part == 4.0 or (part in compact_tags and k in EMISSIVE):
                materials.append([path, "vertex", off+j, part, k,x,y,z,zone(x,z)])
    ni = stream.count()
    assert ni % 3 == 0
    for off in range(0, ni//3, 16384):
        buf = stream.take(min(16384,ni//3-off)*12)
        for j, ids in enumerate(struct.iter_unpack("<3I",buf)):
            for idx in ids:
                if idx in verts:
                    x,y,z,k,part = verts[idx]
                    mixed.append([off+j, idx, k,x,y,z,zone(x,z),part])
    for stride in [48,48]:
        stream.skip(stream.count()*stride)
    observe(path, 'lamps', stream.slab(16))
    stream.skip(stream.count()*44)
    observe(path, 'lights', stream.slab(16))
    stream.done()
    print('fused.z',nv,'vertices',ni//3,'triangles',len(verts),'3.5 after cluster in extended west box',len(set(i[0] for i in mixed)),'related triangles')
    print('fused tags', sorted(Counter(x[3] for x in verts.values()).items()))
    print('fused buckets', sorted(Counter(zone(x,y) for x,_,y,_,_ in verts.values()).items()))
    write('fused_seams','triangle_0 vertex_0 k x y z box source_part',mixed)
    write('fused_inventory','source_part k vertices',[[*k,n] for k,n in sorted(tags.items())])
    assert {m[1] for m in mixed} == set(verts)
    page = 0
    zones = Counter()
    for layer, key in layers:
        path = f'graphics/assets/{layer}/{key}.z'
        stream = Stream(frozen(path))
        magic,nf,nv,ni = struct.unpack("<8s3I",stream.take(20))
        assert magic == b'KOVIK005'
        table = {}
        bins = {}
        n_v = n_i = in_page = 0
        start = page
        def flush():
            nonlocal page,in_page
            cursor = hits = runs = 0
            prev = None
            short = in_page <= 65536
            unaligned = short and any(g[0]%2 for g in [v for _,v in sorted(bins.items())][:-1])
            flags = aligned([v for _,v in sorted(bins.items())],short)
            for idx,((detail,bx,bz),(num,tags,witness)) in enumerate(sorted(bins.items())):
                eligible = flags[idx]
                hits += num if eligible else 0
                runs += int(eligible != prev)
                prev = eligible
                tiles.append([key,page,idx,detail,bx,bz,cursor,cursor+3*num,witness,
                              ' '.join(map(str,sorted(tags))),int(eligible),int(unaligned)])
                cursor += 3*num
                totals['eligible_tiles'] += eligible
            totals['eligible'] += hits
            totals['runs'] += runs
            totals[key+'_eligible'] += hits
            totals[key+'_tris'] += cursor//3
            totals['tiles'] += len(bins)
            totals['pages'] += 1
            bins.clear()
            in_page = 0
            page += 1
        for i in range(nf):
            if in_page >= 1000000:
                flush()
            # Minimum available record includes any road payload; the last
            # short record may be adjacent to empty metadata slabs.
            stream.ready(42)
            n,detail,k,_,_,_,x,y,z = PACKED.unpack_from(stream.buf,stream.pos)
            assert n in (3,4) and detail <= 3 and k <= 127
            size = 6+12*n+(12 if 24 <= k <= 27 else 0)
            stream.ready(size)
            if k in CORE:
                for j in range(1,n):
                    assert all(map(math.isfinite,struct.unpack_from("<3f",stream.buf,stream.pos+6+12*j)))
            stream.pos += size
            n_v += n
            in_page += n
            n_i += (n-2)*3
            assert math.isfinite(x+y+z)
            cell_key = (detail, math.floor(f32(x/448)), math.floor(f32(z/448)))
            if cell_key not in bins:
                bins[cell_key] = [0,set(),i]
            info = bins[cell_key]
            info[0] += n-2
            info[1].add(k)
            area = zone(x,z)
            if k not in table:
                table[k] = [0,0,i,detail,x,y,z,0,'',0,'']
            row = table[k]
            row[0] += 1
            row[1] += n-2
            if area:
                at = 7 if area == 'gate' else 9
                row[at] += 1
                if row[at+1] == '':
                    row[at+1] = i
                zones[(key,area,k)] += 1
            if key == '06' and k == 0 and 484 <= x <= 1616 and -3616 <= z <= -2434:
                ix,iz = math.floor(x/16),math.floor(z/16)
                for xf in range(ix-1,ix+2):
                    for zf in range(iz-1,iz+2):
                        for idx in grid.get((xf,zf),()):
                            xf0,yf0,zf0,_,_ = verts[idx]
                            d2 = (xf0-x)**2 + (yf0-y)**2 + (zf0-z)**2
                            if d2 <= 256 and (idx not in close or d2 < close[idx][0]):
                                close[idx] = (d2,i,x,y,z)
            if k in EMISSIVE:
                materials.append([path,'face',i,3.5,k,x,y,z,area])
        flush()
        assert (nv,ni) == (n_v,n_i)
        totals['faces'] += nf
        totals['triangles'] += ni//3
        for k,row in sorted(table.items()):
            faces.append([path,hashes[path],k,int(k in CORE),*row])
        stream.skip(stream.count()*48)
        observe(path, 'lamps', stream.slab(16))
        stream.skip(stream.count()*36)
        stream.done()
        light_path = path[:-2]+'.lights'
        observe(light_path,'lights',frozen(light_path))
        print(key,nf,'faces',page-start,'pages',totals[key+'_eligible'],'core triangles /',ni//3,
              'gate33',zones[(key,'gate',33)],'dome33',zones[(key,'dome',33)])
    assert totals['triangles'] == sum((t[7]-t[6])//3 for t in tiles)
    assert sum(light_counts.values()) == len(lights) == sum(s[3] for s in sources)
    assert max(cells.values()) < 256 and len(sources) == 18
    print('totals',dict(totals))
    print('lamps and beacons',dict(light_counts),'receiver grid registrations',sum(cells.values()),
          'max lamps/cell',max(cells.values()),'emissive witnesses',len(materials))
    pairs = sorted([math.sqrt(d2),idx,i,*verts[idx][:3],x,y,z] for idx,(d2,i,x,y,z) in close.items())
    print('paired west-box k=0 vertices and 06 first corners within 16 m',len(pairs),pairs[:1])
    print('pairs <= 4 m',sum(r[0]<=4 for r in pairs))
    write('near_pairs','distance_m fused_vertex_0 district06_face_0 fx fy fz x y z',pairs)
    write('light_sources','source sha256 stream count payload_sha256',sources)
    write('lights','stream global_0 source local_0 x y z ground_or_phase box raw_le grid_cells_0',lights)
    write('emissive','source index_type ordinal_0 part k x y z box',materials)
    write('face_inventory','source sha256 k allowed faces triangles witness_0 lod x y z gate_count gate_witness_0 dome_count dome_witness_0',faces)
    write('tiles','district page_0 tile_0 lod bx bz first end first_face_0 materials short_PSO odd_u16_page',tiles)


if __name__ == "__main__":
    assert __debug__
    main()
