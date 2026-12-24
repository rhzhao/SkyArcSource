"""Offline cross-check of the upload, scene installation and encoder observations.
No object addresses, publication assertions, GPU access or file-system dependencies.
"""
import struct

# name, dimensions, MTLPixelFormat, texel stride (Inputs::new in 218).
IMAGES=(
    (0,'noise',[256,256],30,2),
    (1,'height',[3073,3073],55,4),
    (2,'Instrument atlas',[512,288],10,1),
    (3,'grove',[1024,1024],70,4),
    (4,'ridge mask',[1537,1537],70,4),
    (11,'Map-fixed twilight clouds',[3072,3072],30,2),
    (12,'Arc 49 paint',[2048,2048],70,4),
)
SUN_BITS=((1057446787,1061530166,1052015108,1065353216),
          (3201544180,1041570300,3211139148,1047904911),
          (3196861662,3172341686,3212183547,0),
          (3201544180,1041570300,3211139148,0))


def check(ok,msg):
    if not ok:
        raise ValueError(msg)


def uint(x):
    return type(x) is int and 0<=x<2**32


def group(a,length):
    return type(a) is list and len(a)==length and all(map(uint,a))


def validate_sources(state):
    g=state['globals']
    p=state['period']
    raw=state['trace']
    city,air,land=state['city'],state['aircraft'],state['land']
    expected=[[False,page] for page in city[1:]+city[:1]]+[[True,land]]
    check(raw['pages']==expected and all(type(r[0]) is bool for r in raw['pages']) and
          raw['proxy']==air[2] and type(raw['indexed']) is bool,'trace object inputs or page order')
    src=state['sources']
    assets={k:src[k] for k in ('water','cars','lights','trees','block_count','sun_channels')}
    check(group(src['water'],3) and min(src['water'][:2])>0 and src['cars']
          and all(group(r,4) and r[0]>0 and r[0]%40==0 and r[2]>0 for r in src['cars'])
          and all(uint(src[k]) for k in ('lights','trees','block_count')),'missing scene assets')
    n=src['block_count']
    check(n>0 and g[180]==struct.unpack('<I',struct.pack('<f',n))[0],'grid vs canopy count')
    check(src['sun_channels']==[list(SUN_BITS[i][:3]) for i in (2,0,1)]
          and src['sun_channels'][(1,2,0,2)[p]]==g[88:91],'ridge sun channels')
    packed=src['packed']
    check(len(packed['city'])==len(city) and len(packed['aircraft'])==len(air)
          and [k for k,_ in packed['active']]==[k for k,_ in state['active']], 'missing resident page')
    for r in packed['city']+packed['aircraft']+[packed['land']]+[v for k,v in packed['active']]:
        check(group(r,6) and r[0]>0 and r[2]>0 and r[4] in (2,4) and r[2]%r[4]==0 and r[5]<=1,
              'packed vertex/index input')
    bindings=src['bindings']
    main=bindings['main']
    tex=main['static']
    images=tex['images']
    check(tex['samplers']==[[0,True],[1,False]] and all(type(r[1]) is bool for r in tex['samplers'])
          and len(images) in (6,7),'samplers or texture count')
    for (slot,d),(i,name,dim,fmt,stride) in zip(images,IMAGES):
        check(slot==i and d[:5]==[name,dim,fmt,stride,dim[0]*dim[1]*stride] and len(d)==6 and uint(d[5]),
              'image upload or binding '+name)
    grid=tex['grid']
    check(group(grid,2) and grid[0]==16*n and grid[0]%16==0 and
          [images[1][1][-1],images[4][1][-1],grid[1]]==state['world'][2:],'world vs texture upload')
    installed=src['installed']
    def pairs(rows,packs):
        return [[r,b] for r,b in zip(rows,packs)]
    check(installed['site']=='Renderer.pending.try_recv' and type(installed['serial']) is int
          and installed['serial']>raw['generation'] and installed['objects']==dict(
              trace=raw,world=state['world'],city=pairs(city,packed['city']),land=[land,packed['land']],
              aircraft=pairs(air,packed['aircraft']),assets=assets,
              images=dict(textures=[d for _,d in images],blocks=grid)), 'scene installation vs consumption')
    count=sum(r[0] for r in raw['city'])
    plane=raw.get('vehicle_triangles')
    check(uint(plane) and uint(installed['objects']['trace'].get('vehicle_triangles')),
          'missing aircraft triangle count')
    for key in ('main','probe','mirror','shadow_ray'):
        event=bindings[key]
        if event is not None:
            bound=event if key=='shadow_ray' else event['ray']
            check(uint(bound.get('vehicle6')) and uint(bound.get('paint7')),
                  'invalid aircraft AS or paint binding')
    check(all(uint(v) and 0<v<=2**24 for v in (count,plane,raw['terrain'][0])),'AS addressable range')
    ray=dict(generation=raw['generation'],sizes20=[n*16,count*16,(plane+18)*16],
             scene2=count,colors3=count*16,relief5=raw['terrain'][0],vehicle6=plane,
             paint7=(plane+18)*16,vehicle_input=raw['vehicle'])
    check(main['ray']==ray and main['globals']==g and bindings['shadow_ray']==(ray if p<2 else None),
          'AS, material, shadow or lengths')
    att=main['attachments']
    check([v[0] for v in att]==[5,6,7,9,10] and all(len(v)==5 and group(v[:4],4) and min(v[1:4])>0
          and type(v[4]) is bool for v in att) and att[0][4]==(p<2) and att[1][4] and not att[2][4]
          and (p<2 or not att[3][4]),'dynamic attachment producer')
    probe=list(g)
    probe[119]=struct.unpack('<I',struct.pack('<f',219.))[0]
    check(bindings['mirror_readers']==2 and bindings['probe']==dict(main,globals=probe)
          and bindings['mirror']==(dict(main,globals=state['mirror']['globals']) if state['planar'] else None),
          'main vs replay or mirror encoder')
    written={v[0] for v in att if v[4]}
    expected=[dict(slot=i,globals=g,static=tex) for i in (10,6,9) if i in written]
    check(bindings['producers']==expected,'cloud, condensation or foliage binding mismatch')
    a,b=bindings['draws']
    check(a==b and a['grid_bytes']==4*src['water'][1],'visible pages, water grid or replay ranges')
    pages,uploads=dict(state['active']),dict(packed['active'])
    check(len({r[0] for r in a['fine']})==len(a['fine']) and
          all(k in pages and pages[k]==r and uploads[k]==v and uint(last) and last*v[4]<=v[2]
              for k,r,v,last in a['fine']),'foreign fine page')
    stop=0
    for lo,hi in a['water']:
        check(uint(lo) and uint(hi) and stop<=lo<hi<=src['water'][1] and lo%3==hi%3==0,
              'invalid water range')
        stop=hi
