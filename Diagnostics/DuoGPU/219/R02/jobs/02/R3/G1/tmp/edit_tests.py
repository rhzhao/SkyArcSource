from pathlib import Path
p=Path('verify.py')
s=p.read_text().replace('import patch\n','import patch\nimport copy\nfrom gc3_sources import IMAGES,SUN_BITS\n')
i=s.index('def sample_meta(')
s=s[:i]+'''def add_sources(stamp):
    t=stamp['trace']
    t.update(vehicle_triangles=5,proxy=stamp['aircraft'][2],indexed=False,
             pages=[[False,stamp['city'][0]],[True,stamp['land']]])
    image=[]
    for i,name,dim,fmt,stride in IMAGES:
        crc={1:3,4:4}.get(i,17)
        image.append([i,[name,dim,fmt,stride,dim[0]*dim[1]*stride,crc]])
    tex=dict(images=image,samplers=[[0,True],[1,False]],grid=[16,5])
    direct=stamp['period']<2
    ray=dict(generation=1,sizes20=[16,160,368],scene2=10,colors3=160,relief5=6,
             vehicle6=5,paint7=368,vehicle_input=[4,5])
    attachments=[[i,16,16,70,i==6 or (direct and i in (5,9))] for i in (5,6,7,9,10)]
    main=dict(globals=stamp['globals'],static=tex,attachments=attachments,ray=ray)
    marker=list(stamp['globals'])
    marker[119]=0x435b0000
    events=dict(main=main,probe=dict(main,globals=marker),mirror=dict(main,globals=stamp['mirror']['globals']),
                mirror_readers=2,shadow_ray=ray if direct else None)
    assets=dict(block_count=1,water=[1,6,7],cars=[[40,2,12,4]],lights=48,trees=44,
                sun_channels=[list(SUN_BITS[i][:3]) for i in (2,0,1)])
    page=[240,1,12,2,2,0]
    packed=dict(city=[page],aircraft=[page]*5,land=page,active=[[0,page]])
    obj=dict(trace=t,world=stamp['world'],city=[[stamp['city'][0],page]],land=[stamp['land'],page],
             aircraft=[[r,page] for r in stamp['aircraft']],assets=assets,
             images=dict(textures=[r for _,r in image],blocks=tex['grid']))
    stamp['sources']=dict(assets,packed=packed,bindings=events,
                         installed=dict(site='Renderer.pending.try_recv',serial=2,objects=copy.deepcopy(obj)))


'''+s[i:]
s=s.replace("resources=resources,planar='1',uploads='0',charged='0'","resources=resources,planar='1',uploads='0',charged='0',hidden_sea='0'")
s=s.replace("    g=[0.]*192","""    else:
        for j in range(690):
            tick=j-60
            tick_id=1+sum(2*tick>=a+b for a,b in zip(decode.SHOTS,decode.SHOTS[1:]))
            base={'id':f'{tick_id:02}','t':f'{tick/30:.5f}'}
            tables[root/'flight.csv'][j]=dict(row,**base)
            tables[root/'route218.csv'][j]=dict(arm,serial=str(j+1))
            tables[root/'nora.csv'][j]=dict(tele,**base,serial=str(j+1),shot=str(int(tick in decode.SHOTS)))
    g=[0.]*192
    g[173]=g[180]=1.
    g[183]=23. if period==2 else 0.
    for idx in (0,5,10,15,16,21,26,31): g[idx]=1.""")
s=s.replace('    town=5 if mixed else lib','    globals_bits[88:92]=SUN_BITS[period]\n    town=5 if mixed else lib')
s=s.replace('    reflected[87]=','    reflected[5]=reflected[21]=0xbf800000\n    reflected[87]=')
s=s.replace('    receipt=dict(schema=', '    add_sources(stamp)\n    receipt=dict(schema=')
s=s.replace("    lab['seal']=receipt", """    lab['libs']['nocturnal' if mixed else 'night'].update(loaded=False,origin='-',sha256='')
    lab['seal']=receipt""")
s=s.replace("app=dict(build='220',","app=dict(build='221',rows=690,interrupted=False,selectors=1,recovery=False,")
s=s.replace('(1,2,3,False))','(1,2,1,False),(2,2,1,False))').replace("files,'G' if variant=='GI' else 'GI'","files,'GI'").replace('(10,6)','(10,6,5)').replace('(2,0,7,65536),','(2,5,7,131072),(2,0,7,65536),').replace('nine equal-but-invalid','ten equal-but-invalid').replace('generic and gate-selected q2','q2 hardware-only')
s=s.replace("    p,m,line,tables,texts=sample_meta()","""    for period,q,lib,mix in ((1,2,3,False),(1,1,1,False),(3,1,1,False),(2,2,4,False)):
        p,m,line,tables,texts=sample_meta(period=period,quality=q,lib=lib,cold=True,mixed=mix)
        with fake(tables,texts,{p.with_suffix('.png'):prefix()}):
            rejects(decode.validate,p,m)
    p,m,line,tables,texts=sample_meta()""")
s=s.replace("        for obj,k,v in ((receipt", """        src=receipt['inputs']['sources']
        event=src['bindings']
        installed=src['installed']
        for obj,k,v in ((src,'water',[0,0,0]),(src['packed'],'active',[]),
                         (event,'mirror_readers',1),(event['probe'],'globals',[0]*192),
                         (event['main']['static']['images'][0][1],5,123),
                         (event['shadow_ray'],'vehicle6',6),(installed,'serial',1),
                         (installed['objects'],'assets',{}),(installed['objects'],'trace',{}),
                         (receipt['inputs']['mirror']['globals'],5,0x3f800000),
                         (tables[p.parent.parent/'route218.csv'][2],'serial','1'),
                         (tables[p.parent.parent/'flight.csv'][534],'low_power','1'),
                         (tables[p.parent.parent/'nora.csv'][5],'shot','1'),
                         (receipt""")
p.write_text(s)
