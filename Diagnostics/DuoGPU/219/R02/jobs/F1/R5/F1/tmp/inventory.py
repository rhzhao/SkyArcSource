def inventory():
    frozen=P/'evidence/inherited'
    copy=('lights.csv','light_sources.csv','face_inventory.csv','fused_seams.csv','near_pairs.csv',
          'tiles.csv','fused_inventory.csv','emissive.csv','fixtures.csv','fixtures.log','parked_instances.csv','parked_lights.csv','b219.csv')
    files=[]
    for name in copy:
        src=frozen/name
        assert text_hash(src)==PARENT[str(src.relative_to(P))]
        target=ROOT/'evidence/inherited'/name
        write(target,src.read_bytes().decode())
        assert text_hash(src)==text_hash(target)
        files.append((name,text_hash(src),str(src)))
    write(ROOT/'evidence/inherited.csv',table('file sha frozen_path',files))
    s=records(frozen/'lights.csv')
    streams=records(frozen/'light_sources.csv')
    assert len(streams)==18
    for name,count in [('lamps',1784),('lights',103)]:
        items=[x for x in s if x['stream']==name]
        assert [int(x['global_0']) for x in items]==list(range(count))
        if name=='lamps':
            assert all(len(set(x['grid_cells_0'].split())) in (4,6,9) for x in items)
    todo=defaultdict(list)
    for x in s:
        todo[x['source'],x['stream']].append(x)
    for row in streams:
        data=todo.pop((row['source'],row['stream']))
        assert [int(x['local_0']) for x in data]==list(range(int(row['count'])))
        assert digest(b''.join(bytes.fromhex(x['raw_le']) for x in data))==row['payload_sha256']
    assert not todo
    gates={x['vertex_0']:x['k'] for x in records(frozen/'fused_seams.csv') if x['box']=='gate'}
    counts=Counter(gates.values())
    assert (len(gates),counts['33.0'],counts['34.0'],counts['35.0'])==(592,4,92,0)
    print('Frozen gate region: 592 distinct IDs, tag 33/34/35 = 4/92/0, mixed shading always A')
    tiles=records(frozen/'tiles.csv')
    eligible=[r for r in tiles if int(r['short_PSO'])]
    assert len(tiles)==455 and len(eligible)==259
    for q in eligible:
        assert set(map(int,q['materials'].split()))<=set([0,33,34,35,*range(38,49),53,61,64,65,66,67])
    tri=lambda rows:sum((int(q['end'])-int(q['first']))//3 for q in rows)
    assert (tri(tiles),tri(eligible))==(8366240,4021377)
    print('Frozen candidate upper counts only: 259/455 tiles, 4021377/8366240 triangles')
    lamp_count=sum(len(x['grid_cells_0'].split()) for x in s)
    assert lamp_count==7935
    page_totals(tiles,tri)
    assert len(records(frozen/'fixtures.csv'))==1110
    models=Counter(r['model'] for r in records(frozen/'parked_lights.csv'))
    fleet=records(frozen/'parked_instances.csv')
    assert len(fleet)==22 and sum(models[x['model']] for x in fleet)==3360
    old=records(frozen/'b219.csv')
    assert len(old)==20 and all(x['a_samples']=='5' for x in old)
    assert [sum(int(x['beyond']) for x in old if x['period']==p and x['arm']==arm)
            for arm in ('FS','F') for p in ('0','1')]==[0,0,205,14]
    assert max(int(x['peak']) for x in old)==5
    print('R4 inherited evidence only: 18 source streams, 1784 lamps,',lamp_count,
          'lamp-cell memberships, 103 beacons, 1110 fixture sites, 22 planes, 3360 placed k4 vertices')
    print('219 historical FS 0/0, F 205/14 outside A, peak 5, no new images')

