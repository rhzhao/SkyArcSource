"""Reconcile the read-only per-source, fixture, tile and receiver ledgers."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import csv
import struct
from face_inventory import HERE, CORE, cell


def ledger(name):
    path = HERE / ('evidence' if name not in {'impact','lighting'} else '') / (name + '.csv')
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert rows and all(None not in r and None not in r.values() for r in rows)
    return rows


def main():
    a,b=ledger('impact'),ledger('lighting')
    assert len(a)==len({r['change'] for r in a})==36
    assert len(b)==len({r['id'] for r in b})==20
    lights,headers=ledger('lights'),ledger('light_sources')
    assert len(headers)==len({(h['stream'],h['source']) for h in headers})==18
    assert len(lights)==1887
    grouped=defaultdict(bytearray)
    grid=Counter()
    num=Counter()
    for row in lights:
        kind=row['stream']
        payload=grouped[(kind,row['source'])]
        assert int(row['global_0'])==num[kind] and int(row['local_0'])==len(payload)//16
        raw=bytes.fromhex(row['raw_le'])
        x,y,z,w=struct.unpack('<4f',raw)
        assert (x,y,z,w)==tuple(float(row[k]) for k in ('x','y','z','ground_or_phase'))
        payload.extend(raw)
        num[kind]+=1
        bins=list(map(int,row['grid_cells_0'].split()))
        if kind=='lights':
            assert not bins
        else:
            assert bins==[bz*768+bx for bz in range(cell(z-35),cell(z+35)+1)
                          for bx in range(cell(x-35),cell(x+35)+1)]
            grid.update(bins)
    assert num=={'lamps':1784,'lights':103} and sum(grid.values())==7935 and max(grid.values())==25
    for h in headers:
        raw=grouped.pop((h['stream'],h['source']),b'')
        assert sha256(raw).hexdigest()==h['payload_sha256'] and len(raw)==16*int(h['count'])
    assert not grouped
    print('PASS 18/18 lamp & beacon payloads reconstructed in source order',dict(num),
          'cells',len(grid),'registrations',sum(grid.values()),'max',max(grid.values()))
    marks=ledger('emissive')
    assert len(marks)==len({(a['source'],a['index_type'],a['ordinal_0']) for a in marks})==33756
    assert Counter(a['index_type'] for a in marks)=={'vertex':29016,'face':4740}
    fixtures=ledger('fixtures')
    assert len(fixtures)==len({(r['family'],r['local_key']) for r in fixtures})==1110
    aircraft,indices=ledger('parked_instances'),ledger('parked_lights')
    assert len(aircraft)==22 and len(indices)==480
    cnt=Counter(r['model'] for r in indices)
    assert sum(cnt[r['model']] for r in aircraft)==3360
    print('PASS emissive references',len(marks),'fixture placements',len(fixtures),'aircraft',len(aircraft),'placed k4 vertices 3360')
    faces,tiles=ledger('face_inventory'),ledger('tiles')
    assert sum(int(r['faces']) for r in faces)==4271111 and len(tiles)==455
    assert sum(int(r['faces']) for r in faces if r['k']=='33')==941454
    assert not {7,11,12,19,53,54,55,56,58}.intersection(int(r['k']) for r in faces)
    assert len({r['page_0'] for r in tiles})==22
    eligible=potential=short=runs=alltri=possible=0
    by_source=Counter()
    prev=None
    for r in tiles:
        page=r['page_0']
        mode=int(r['short_PSO'])
        tri,rem=divmod(int(r['end'])-int(r['first']),3)
        assert not rem and tri>0
        by_source[r['district']]+=tri
        alltri+=tri
        ok=set(map(int,r['materials'].split())) <= CORE
        assert not mode or ok
        if prev and prev[0] == page and prev[1] != mode and r['odd_u16_page']=='1':
            assert int(r['first'])%2==0
        possible+=ok
        potential+=ok*tri
        eligible+=mode*tri
        short+=mode
        runs+=int(prev!=(page,mode))
        prev=(page,mode)
    for r in faces:
        by_source[Path(r['source']).stem]-=int(r['triangles'])
    assert not any(by_source.values())
    assert (possible,potential,short,eligible,runs,alltri)==(259,4021377,259,4021377,117,8366240)
    print('PASS 8 districts',len(faces),'material groups',len(tiles),'tiles',alltri,'triangles')
    print('tag-only',possible,potential,'after UInt16 guard',short,eligible,'all-visible runs',runs)
    pairs=ledger('near_pairs')
    assert len(pairs)==42 and min(float(p['distance_m']) for p in pairs)>4
    mix=ledger('fused_seams')
    assert len({r['vertex_0'] for r in mix})==5892 and len({r['triangle_0'] for r in mix})==5562
    assert len({r['vertex_0'] for r in mix if r['box']=='gate'})==592
    print('PASS 5892 mixed west vertices, 5562 triangles, 592 gate vertices, 42 nearby mixed-to-compact candidates')
    print('PASS',len(a),'impact items',len(b),'lighting items. No validation of visibility, radiometry or rendered pixels.')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    main()
