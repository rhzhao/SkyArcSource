def sample_meta(plane='D',period=1,quality=1,lib=3,cold=False,mixed=False):
    nora=not cold
    serial=550 if nora else 1
    shot=4 if nora else 14*period+7
    t='16.30000' if nora else '0.00000'
    run='fixture-'+plane
    root=HERE/'tmp'/run/'data'
    entry=root/'GP-East'/'frame-0550.gp219' if nora else root/'warmup'/f'{shot:02}.gp219'
    w,h=decode.SIZES[quality]
    sha=decode.hash_for(plane,lib)
    resources='abcdef0123456789'
    line=f'GP219v1 {w} {h} {serial} {shot} {period} {t} {lib} {sha} {resources} {int(nora)} {int(cold)} {run}\n'.encode()
    m=decode.parse_header(line,plane)
    row=dict(id=str(shot),period=str(period),t=t,status='4',rt='1',interrupted='0',low_power='0',
             mist_test='0',full_mirror='0',weather='0',quality=str(quality),w=str(w),h=str(h),
             out_w='2853',out_h='2007',fx=str(int(quality==1)),streaming='0',scene='fixture')
    row.update({k:'0' for k in ('x','y','z','speed','mach','bank','yaw','pitch')})
    arm=dict(serial=str(serial),arm='GP',requested='GP',actual='GP',library_origin='GP',
             library=str(lib),library_sha256=sha,resources=resources,planar='1',uploads='0',charged='0')
    tele=dict(serial=str(serial),id='04',t=t,aircraft='Arc07',shot='0',cx='0',cy='0',cz='0',
              planar='1',gear='0',throttle='0',uploads='0',charged_bytes='0')
    folder=root if nora else root/'warmup'
    tables={folder/'flight.csv':[row]*(690 if nora else 1),folder/'route218.csv':[arm]*(690 if nora else 1),
            root/'nora.csv':[tele]*690}
    if cold:
        tables[root/'route218.csv']=[{**arm, 'library':'5','planar':'0'}]
    g=[0.]*192
    g[112],g[113],g[172]=w,h,1.
    globals_bits=list(struct.unpack('<192I',struct.pack('<192f',*g)))
    town=5 if mixed else lib
    stamp=dict(trace=dict(generation=1,vehicle=[4,5],terrain=[6,7,8],city=[[2,3,4]]*5),
               world=[1,2,3,4,5],city=[[2,3,4]],land=[1,2,3],active=[[0,[4,5,6]]],
               aircraft=[[1,2,3]]*5,globals=globals_bits,camera=0,quality=quality,
               period=period,library=lib,town=town,planar=True,uploads=[0,0],traffic=[1,1],
               selection=[lib in (2,3),lib==3,lib==4,mixed])
    receipt=dict(schema='GP219-R2',run=run,shot=shot,serial=serial,cold=cold,plane=plane,same_command=True,
                 seal='f'*16,resources=resources,library_sha256=sha,town_sha256=decode.hash_for(plane,town),
                 payload_crc32=0,inputs=stamp)
    app=dict(build='220',gpu='fixture',os='fixture',model='fixture',run=run,mode='nora-photos',quality=quality,
             period=period,lab=dict(resources=resources,actual='GP',partial='',seal=receipt['seal'],
                 libs={'selected':dict(id=lib,origin='GP',loaded=True,sha256=sha,note='')}))
    texts={entry.with_suffix('.gp219.json'):receipt,root/'nora219.json':app}
    return entry,m,line,tables,texts


def check_metadata():
    from contextlib import ExitStack
    import pair
    def fake(tables,texts,raw):
        stack=ExitStack()
        stack.enter_context(mock.object(decode,'read_csv',lambda p:tables[p]))
        stack.enter_context(mock.object(Path,'read_text',lambda p,*a,**k: json.dumps(texts[p]) if p in texts else original(p,*a,**k)))
        stack.enter_context(mock.object(Path,'open',lambda p,*a,**k: io.BytesIO(raw[p]) if p in raw else op(p,*a,**k)))
        return stack
    original,op=Path.read_text,Path.open
    def prefix():
        return b'\x89PNG\r\n\x1a\n'+bytes(8)+struct.pack('>II',*decode.SIZES[2])
    # No picture is written. Only a 24-byte dimension header feeds the parser.
    for period,quality,lib,mixed in ((0,1,2,False),(1,1,3,False),(2,1,1,False),
              (3,1,4,False),(3,1,1,True),(3,2,1,False),(0,2,1,False),(1,2,3,False)):
        p,m,line,tables,texts=sample_meta(period=period,quality=quality,lib=lib,cold=True,mixed=mixed)
        with fake(tables,texts,{p.with_suffix('.png'):prefix()}):
            result=decode.validate(p,m)
            require(result['town']==(5 if mixed else lib),'wrong night PSO')
            receipt=texts[p.with_suffix('.gp219.json')]
            receipt['town_sha256']='c'*64
            rejects(decode.validate,p,m)
            receipt['town_sha256']=decode.hash_for('D',result['town'])
            receipt['inputs']['selection']=[True,False,False,False] if period!=0 else [False,False,True,False]
            rejects(decode.validate,p,m)
    p,m,line,tables,texts=sample_meta()
    receipt=texts[p.with_suffix('.gp219.json')]
    pixels=word(32,9,10,11,12,13,15,16,win=2,n=1,weight=.5)+word(0)*(1536*1081-1)
    receipt['payload_crc32']=zlib.crc32(pixels)
    with fake(tables,texts,{p:line+payload(pixels)}):
        meta,totals=decode.decode(p)
        require(totals[32]['winner_city']==1 and totals[32]['weight_sum']==.5
                and totals[0]['visible']==1536*1081-1,'full-resolution decode')
        for k,v in (('run','wrong'),('resources','a'*16),('serial',551),('period',0),('t','16.30001'),('library','1')):
            rejects(decode.validate,p,{**m,k:v})
        for obj,k,v in ((receipt,'same_command',False),(receipt['inputs']['trace'],'generation',0),
                         (receipt['inputs'],'active',[[1,[1,1,1]]]*2),
                         (tables[p.parent.parent/'nora.csv'][549],'cy','1'),
                         (receipt['inputs']['globals'],84,0x3f800000)):
            old=obj[k]; obj[k]=v
            rejects(decode.validate,p,m)
            obj[k]=old
        root=p.parent.parent
        ref=root/'paired'
        for k in ('flight.csv','nora.csv'):
            tables[ref/k]=tables[root/k]
        tables[ref/'route218.csv']=[dict(x,arm='A',actual='A',requested='A',library_origin='A',
                                            library_sha256=patch.DIGESTS[2]) for x in tables[root/'route218.csv']]
        texts[ref/'nora219.json']=texts[root/'nora219.json']
        require(decode.compare(p,meta,ref)=='pose_only','A pose check')
        tables[ref/'route218.csv'][549]['resources']='stale'
        rejects(decode.compare,p,meta,ref)
        files=decode.select(root,True)
        require(len(files)==30 and files[15].name=='Nora-04.gp219','east numbering')
    print('cold-only row, differing steady route, 4 periods, mixed night PSO, generic and gate-selected q2, 30 east poses OK')
    print('q1 1536x1081 synthetic payload+CRC, stale resource/command, camera, page and generation negative fixtures OK')
    files,raw,tables,texts=[],{},{},{}
    for plane in pair.PLANES:
        p,m,line,table,text=sample_meta(plane)
        files.append(p)
        tables.update(table); texts.update(text)
        code=0xe0000000 if plane[-1]=='E' else 0xc0000000
        row=struct.pack('<If',code|0x0500002d,8.25 if plane[-1]=='E' else 45.)+struct.pack('<II',code,0)*(1536*1081-1)
        raw[p]=line+payload(row)
        texts[p.with_suffix('.gp219.json')]['payload_crc32']=zlib.crc32(row)
        rejects(decode.parse_header,line)
    with fake(tables,texts,raw):
        report=pair.compare(files)
        require(report['pixels']['city']==1 and report['status']=='DIAGNOSTIC_ONLY','paired G3')
        state=texts[files[1].with_suffix('.gp219.json')]['inputs']
        for target,k in ((state['globals'],0),(state['trace'],'generation'),(state['world'],3)):
            target[k]+=1
            rejects(pair.compare,files)
            target[k]-=1
        rejects(pair.compare,files[::-1])
    good=[(0xe5000003,0x40c00000)]*2+[(0xc5000003,0x40400000)]*2
    for index,delta in ((1,(1,0)),(1,(0,1)),(3,(0,1)),(3,(1,0)),(2,(1<<28,0))):
        bad=list(good)
        bad[index]=tuple(a^b for a,b in zip(bad[index],delta))
        rejects(pair.inspect,bad)
    for value in (0,0x01000000):
        rejects(pair.inspect,[(0xe0000000|value|1,0)]*2+[(0xc0000000|value|1,0)]*2)
    rejects(decode.summarize,io.BytesIO(payload(word(0))),1,1,3)
    print('four full-size G3 planes and exact words; ID, 1-bit distance/material, dirty miss and stale pose rejected')


if __name__=='__main__':
    check_metal()
    check_hosts()
    check_decode()
    check_metadata()
