"""R6: local source assertions, command model and synthetic receipt/pixel negative controls."""
from pathlib import Path
import io
import json
import re
import csv
import sys
from contextlib import redirect_stdout
import struct
import pair
from tempfile import TemporaryDirectory
from contextlib import ExitStack
import zlib
from unittest.mock import patch as mock

import patch
import copy
from gc3_sources import IMAGES,SUN_BITS

import decode

HERE = Path(__file__).resolve().parent


def require(test, reason):
    if not test:
        raise AssertionError(reason)


def rejects(fn, *a):
    try:
        fn(*a)
    except ValueError:
        return
    raise AssertionError(f'{fn.__name__} accepted invalid data')


def add_sources(stamp):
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
    events['producers']=[dict(slot=x,globals=stamp['globals'],static=tex) for x in ([6,9] if direct else [6])]
    draw=dict(fine=[[0,[4,5,6],page,6]],water=[[0,6]],grid_bytes=24)
    events['draws']=[draw,copy.deepcopy(draw)]
    packed=dict(city=[page],aircraft=[page]*5,land=page,active=[[0,page]])
    obj=dict(trace=t,world=stamp['world'],city=[[stamp['city'][0],page]],land=[stamp['land'],page],
             aircraft=[[r,page] for r in stamp['aircraft']],assets=assets,
             images=dict(textures=[r for _,r in image],blocks=tex['grid']))
    stamp['sources']=dict(assets,packed=packed,bindings=events,
                         installed=dict(site='Renderer.pending.try_recv',serial=2,objects=copy.deepcopy(obj),
                                        content='e'*16,resources='abcdef0123456789'))


def sample_meta(plane='D',period=1,quality=1,lib=3,cold=False,mixed=False,variant='GC3'):
    nora=not cold
    serial=550 if nora else 1
    shot=4 if nora else 14*period+7
    t='16.30000' if nora else '0.00000'
    run='fixture-'+plane
    root=HERE/'tmp'/run/'data'
    entry=root/'GP-East'/'frame-0550.gp219' if nora else root/'warmup'/f'{shot:02}.gp219'
    w,h=decode.SIZES[quality]
    sha=decode.hash_for(plane,lib,variant)
    resources='abcdef0123456789'
    line=f'GP219v1 {w} {h} {serial} {shot} {period} {t} {lib} {sha} {resources} {int(nora)} {int(cold)} {run}\n'.encode()
    m=decode.parse_header(line,plane,variant)
    row=dict(id=str(shot),period=str(period),t=t,status='4',rt='1',interrupted='0',low_power='0',
             mist_test='0',full_mirror='0',weather='0',quality=str(quality),w=str(w),h=str(h),
             out_w='2853',out_h='2007',fx=str(int(quality==1)),streaming='0',skips='0',scene='fixture')
    row.update({k:'0' for k in ('x','y','z','speed','mach','bank','yaw','pitch')})
    arm=dict(serial=str(serial),arm='GP',requested='GP',actual='GP',library_origin='GP',
             library=str(lib),library_sha256=sha,resources=resources,planar='1',uploads='0',charged='0',hidden_sea='0')
    tele=dict(serial=str(serial),id='04',t=t,aircraft='Arc07',shot='0',cx='0',cy='0',cz='0',
              planar='1',gear='0',throttle='0',uploads='0',charged_bytes='0')
    folder=root if nora else root/'warmup'
    tables={folder/'flight.csv':[row]*(690 if nora else 1),folder/'route218.csv':[arm]*(690 if nora else 1),
            root/'nora.csv':[tele]*690}
    if cold:
        tables[root/'route218.csv']=[{**arm, 'library':'5','planar':'0'}]
    else:
        for j in range(690):
            tick=j-60
            tick_id=1+sum(2*tick>=a+b for a,b in zip(decode.SHOTS,decode.SHOTS[1:]))
            base={'id':f'{tick_id:02}','t':f'{tick/30:.5f}'}
            tables[root/'flight.csv'][j]=dict(row,**base)
            tables[root/'route218.csv'][j]=dict(arm,serial=str(j+1))
            tables[root/'nora.csv'][j]=dict(tele,**base,serial=str(j+1),shot=str(int(tick in decode.SHOTS)))
    g=[0.]*192
    g[173]=g[180]=1.
    g[177]=1. if period==2 else 0.
    g[183]=23. if period==2 else 0.
    for idx in (0,5,10,15,16,21,26,31): g[idx]=1.
    g[112],g[113],g[172]=w,h,1.
    globals_bits=list(struct.unpack('<192I',struct.pack('<192f',*g)))
    globals_bits[88:92]=SUN_BITS[period]
    town=5 if mixed else lib
    stamp=dict(selector_sha256=decode.policy.FROZEN,trace=dict(generation=1,vehicle=[4,5],terrain=[6,7,8],city=[[2,3,4]]*5),
               world=[1,2,3,4,5],city=[[2,3,4]],land=[1,2,3],active=[[0,[4,5,6]]],
               aircraft=[[1,2,3]]*5,globals=globals_bits,camera=0,quality=quality,
               period=period,library=lib,town=town,planar=True,uploads=[0,0],traffic=[1,1],
               selection=[lib in (2,3),lib==3,lib==4,mixed])
    reflected=globals_bits.copy()
    reflected[5]=reflected[21]=0xbf800000
    reflected[87]=0x3f800000
    stamp.update(shadow=dict(generation=1,globals=globals_bits.copy()) if period<2 else None,
                 mirror=dict(generation=1,globals=reflected),
                 foliage=dict(center=[0]*4,clear=lib==3,specialized=lib in (2,3),trees=2,
                              casters=[[0,[4,5,6]]]) if period<2 else None)
    add_sources(stamp)
    receipt=dict(schema='GP219-R2',variant=m['variant'],run=run,shot=shot,serial=serial,cold=cold,plane=plane,same_command=True,
                 seal='f'*16,resources=resources,library_sha256=sha,town_sha256=decode.hash_for(plane,town,variant),
                 payload_crc32=0,inputs=stamp)
    lab=dict(seal_version=2,content='e'*16,actual='GP',requested='GP',partial='',resources=resources,post=decode.POST,
             libs={name:dict(id=i,origin='GP' if i else 'A',loaded=True,note='',
                  sha256=decode.hash_for(plane,i,variant) if i else decode.RASTER)
                   for i,name in enumerate(decode.LIBS)})
    lab['libs']['nocturnal' if mixed else 'night'].update(loaded=False,origin='-',sha256='')
    lab['seal']=receipt['seal']=decode.seal(lab)
    receipt['lab']=lab
    app=dict(build='221',rows=690,end_low_power=0,interrupted=False,selectors=1,recovery=False,gpu='fixture',os='fixture',model='fixture',run=run,mode='nora-photos',quality=quality,
             period=period,lab=lab)
    texts={entry.with_suffix('.gp219.json'):receipt,root/'nora219.json':app}
    return entry,m,line,tables,texts


def word(code,*flags,win=0,n=0,weight=0.):
    bits=0xd0000000|code|(win<<19)|(n<<24)
    for flag in flags:
        bits |= 1<<flag
    return struct.pack('<If',bits,weight)


def payload(raw):
    return raw + struct.pack('<I',zlib.crc32(raw))


def check_decode():
    # Branch fixtures only. Never use these values as measured coverage.
    tracing=(10,11,12,13,15,16)
    cases=[
        word(32,9,*tracing,14,17,n=2,win=3,weight=.75),
        word(37,9,*tracing,17,n=15,win=2,weight=.125),
        word(63,9,10,11,18,win=1,weight=.25),
        word(1,8,9,22,10,11,12,13,n=1), # first hit failed material
        word(2,8,9,22,10,11,12,13,15,n=1), # valid but at limit
        word(3,8,22),word(4,8,21,22),word(5,8,9,22),word(49,8),
        word(7,8,*tracing,win=2,weight=.375),word(31,8),word(118,10,17,win=3),
        word(119,8,10),word(120,8),word(59,9),word(100),word(108,9),word(0),
        word(7,23,*tracing,win=2,weight=.5),word(32,23),
    ]
    c=decode.summarize(io.BytesIO(payload(b''.join(cases))),5,4)
    r={(x['group'],x['code']):x for x in decode.rows(c)}
    curtain=r['curtain','all']
    require([curtain[k] for k in ('visible','emitted','city_first_hit','rechecked','changed_id',
                                 'city_displaced','rechecks_ge_15','winner_terrain','winner_aircraft',
                                 'winner_city','weight_sum')]==[4,3,2,2,1,1,1,1,1,1,1.125],str(curtain))
    require(r['window_wall','all']['nested_sky']==3 and r['window_wall','all']['emitted']==2,'window')
    require(c[7]['weight_sum']==.875 and c[49]['sky_only_49']==1 and c[118]['zero_on_ray']==1,'water')
    for raw in (b'',bytes(8),word(32,9,10),word(37,9,10,11,12),word(7,8,weight=.5),
                word(49,8,10,11),word(32,9,10,11,17,win=3,weight=float('nan')),
                word(32,9,10,11,17,win=3,weight=1.5),word(0)+b'x'):
        rejects(decode.summarize,io.BytesIO(payload(raw)),1,1)
    other=decode.summarize(io.BytesIO(payload(word(100,23)+word(108,23)+word(121)+word(122))),2,2)
    require(other[100]['night_path']==other[108]['night_path']==1,'night receivers')
    for x in decode.rows(other):
        if x['code'] in (121,122):
            require(x['visible']==1 and x['emitted']=='','excluded ray counts')
    print('decoder: 24 synthetic lanes, exact weight, non-emission, first/valid/accepted differences, 9 invalid payloads OK')



def check_words():
    def bits(x):
        return struct.unpack('<I',struct.pack('<f',x))[0]
    def words(kind,index=0):
        a=(kind<<24)|index
        d=bits(20.) if kind>1 else 0
        m=bits(1. if kind==6 else 131073.) if kind>1 else 0
        return [(a|0xe0000000,d)]*2+[(a|0xc0000000,m)]*2
    limits=(10,6,5)
    for kind in range(2,7):
        bound=limits[0 if kind==5 else 1 if kind==6 else 2]
        require(pair.inspect(words(kind,bound-1),limits)==kind,'last primitive')
        rejects(pair.inspect,words(kind,bound),limits)
    for lim in (None,(10,6),(10,6,0),(10,6,True),(10,6,2**24+1),(10,6,5.0)):
        rejects(pair.inspect,words(2),lim)
    for kind in range(7,16):
        rejects(pair.inspect,words(kind),limits)
    for plane,word in ((1,0),(1,1),(3,1)):
        x=words(2,1)
        v=list(x[plane]); v[word]^=1; x[plane]=tuple(v)
        rejects(pair.inspect,x,limits)
    rows=list(zip(*(words(k) for k in range(7))))
    raw=[b''.join(struct.pack('<II',*x) for x in plane) for plane in rows]
    crc=[zlib.crc32(s) for s in raw]
    consume=lambda data:pair.compare_rows([io.BytesIO(payload(s)) for s in data],7,1,crc,limits)
    require(consume(raw)==dict.fromkeys(pair.KINDS,1),'word rows')
    rejects(consume,raw[:-1]+[raw[-1][:-1]])
    rejects(consume,[x[:4]+b'\x01'+x[5:] for x in raw])
    corrupt=crc.copy(); corrupt[0]^=1
    rejects(pair.compare_rows,[io.BytesIO(payload(s)) for s in raw],7,1,corrupt,limits)
    hits=dict.fromkeys(pair.KINDS,0); hits['no_ray']=2
    for shot in (46,49):
        m=dict(period=3,nora=0,shot=shot,w=2,h=1)
        require(pair.observation(m,hits,True)==(0,'NIGHT_NEGATIVE_ONLY'),'night negative')
        rejects(pair.observation,m,hits)
        rejects(pair.observation,m,hits,1)
        for name in pair.KINDS[1:]:
            rejects(pair.observation,m,{**hits,'no_ray':1,name:1},True)
        for bad in (dict(shot=48),dict(nora=1),dict(period=4)):
            rejects(pair.observation,{**m,**bad},hits,True)
        rejects(pair.observation,m,dict(hits,miss=-1,no_ray=3),True)
    for shot,nora,period in ((7,0,0),(21,0,1),(4,1,1)):
        rejects(pair.observation,dict(m,shot=shot,nora=nora,period=period),hits,True)
    print('CPU integer edge bounds, 7..15 invalid, 1-bit ID/distance/material, CRC, truncation, night 46/49, east empty rejection OK')


def fixture(plane,period,q,lib,mix,key):
    p,m,line,tables,texts=sample_meta(plane,period,q,lib,True,mix)
    receipt=texts[p.with_suffix('.gp219.json')]
    receipt.update(capture_rev=5,failure_code=0,failure_reason='OK')
    receipt['inputs']['selector_sha256']=key
    launch=p.parents[2]/'run.json'
    args=['--quality',str(q),'--duo','photos','--experiment219','GP']
    if plane!='D':
        args+=['--gp219-plane',plane]
    texts[launch]=dict(mode='photos',run=m['run'],build=9999,quality=q,period=period,args=args)
    original,op,exists=Path.read_text,Path.open,Path.is_file
    prefix=b'\x89PNG\r\n\x1a\n'+bytes(8)+struct.pack('>II',*decode.SIZES[2])
    stack=ExitStack()
    stack.enter_context(mock.object(decode,'read_csv',lambda path:tables[path]))
    stack.enter_context(mock.object(Path,'read_text',lambda path,*a,**k: json.dumps(texts[path]) if path in texts else original(path,*a,**k)))
    stack.enter_context(mock.object(Path,'open',lambda path,*a,**k: io.BytesIO(prefix) if path==p.with_suffix('.png') else op(path,*a,**k)))
    stack.enter_context(mock.object(Path,'is_file',lambda path: path in texts or exists(path)))
    return stack,p,m,receipt,texts[launch],tables[p.parent/'flight.csv'][0]


def validate_fault_sites(src):
    # Match the predicate as well as the code. Swapping two live but unrelated
    # codes must fail even when all enum entries are referenced and unique.
    flat=''.join(src.split())
    for fragment in (
        'if!measured{returnself.fail(Fault::UnmeasuredWriter);}',
        'ifwriters.iter().any(|&(s,_)|s==slot){returnself.fail(Fault::DuplicateWriter);}',
        'd["water"].as_array_mut())else{returnself.fail(Fault::SeaBeforeFine);}',
        's==8&&id!=object(tex)){returnself.fail(Fault::MirrorTexture);}',
        'id!=object(tex)){returnself.fail(Fault::AttachmentTexture);}',
        'ifmirror{Fault::DuplicateMirror}else{Fault::DuplicateShadow}',
        'stamp["trace"]["generation"]!=main["trace"]["generation"]{returnself.fail(Fault::TraceGeneration);}',
        'ifstamp!=main{returnself.fail(Fault::SnapshotDrift);}',
        'bytemuck::cast_slice::<_,u8>(cars){returnself.fail(Fault::PoseBytes);}',
        'ifdraws.len()!=2{returnself.fail(Fault::DrawCount);}',
        'ifdraws[0]!=draws[1]{returnself.fail(Fault::DrawDrift);}',
        'elseifcmd.status()!=MTLCommandBufferStatus::Completed{Fault::CommandStatus}',
    ):
        decode.check(flat.count(fragment)==1,'fault site drift: '+fragment)


def check_static():
    src=(HERE/'gp219.rs').read_text()
    wire=(HERE/'patch.py').read_text()
    validate_fault_sites(src)
    for reason in ('UnmeasuredWriter','DuplicateWriter','SeaBeforeFine','MirrorTexture',
                   'AttachmentTexture','DuplicateShadow','TraceGeneration','SnapshotDrift',
                   'PoseBytes','DrawCount','DrawDrift','CommandStatus'):
        rejects(validate_fault_sites,src.replace('Fault::'+reason,'Fault::OutputIo'))
    print('STATIC 12 mislabelled fault-site mutations rejected')
    with (HERE/'faults.csv').open() as stream:
        ids={r['reason']:int(r['code']) for r in csv.DictReader(stream)}
    entries=re.findall(r'^    (\w+) = (\d+),$',src,re.M)
    require(len(entries)+1==len(ids)==len(set(ids.values())) and ids['OK']==0,'code uniqueness')
    require(all(0<int(v)<=255 and ids[k]==int(v) for k,v in entries),'code drift')
    require(set(re.findall(r'Fault::(\w+)',src))==set(ids)-{'OK'},'undelivered reason')
    require(src.count('self.poison.set(None)')==src.count('self.poison.set(Some(reason))')==
            src.count('self.command.set(0)')==1 and
            'if self.poison.get().is_none() {\n            self.poison.set(Some(reason));' in src,
            'first error overwritten')
    require('GP219 first failure {} {reason:?}' in src,'early failure log absent')
    request=src.split(' fn request(',1)[1].split(' fn fail(',1)[0]
    require('self.poison.set(None)' in request and 'self.verified.set(None)' in request,'stale receipt')
    failure=src.split(' fn fail(',1)[1].split(' fn reject(',1)[0]
    require(all(x in failure for x in ('requested.set(false)','command.set(0)','verified.set(None)')),'not invalidated')
    confirm=src.split(' fn confirm(',1)[1].split('pub(super) struct Frame',1)[0]
    reasons=re.findall(r'return self.fail\(Fault::(\w+)\);',confirm)
    require(len(reasons)==len(set(reasons))==36 and
            confirm.count('return;')==1 and 'if self.poison.get().is_some() { return; }' in confirm
            and len(re.findall(r'\breturn\b',confirm))==37,'unclassified confirm exit')
    require([ids[k] for k in reasons if k not in ('NoCloudWriter',)]==list(range(20,55)),'confirm code scope')
    preflight=src.split(' fn preflight',1)[1].split(' fn write(',1)[0]
    require(preflight.index('t.poison.get()')<preflight.index('if interrupted')<preflight.index('!t.requested.get()')
            and 'cmd.status()!=MTLCommandBufferStatus::Completed' in preflight,'preflight lost first error')
    require('File::create_new(file.with_extension("gp219.failure.json"))' in src
            and '"schema":"GP219-REJECT-R5", "accepted":false, "samples":0' in src
            and '"failure_code":code, "failure_reason":label' in src
            and 'GP219 failure {code} {reason:?}' in src
            and '"capture_rev":5, "failure_code":0, "failure_reason":"OK"' in src
            and src.index('Fault::SceneDigest')<src.index('File::create_new(file)?'),'receipt contract')
    require('measured && gp.capturing(cmd)' in wire and 'self.bind(e, &u, t, None);' in wire
            and sorted(re.findall(r'gp.produced\(cmd,measured,(\d+),',wire))==['10','5','6','8','9']
            and 'gp.produced(cmd,' not in wire.replace('gp.produced(cmd,measured,','') and
            'if !measured { return self.fail(Fault::UnmeasuredWriter); }' in src,'writer coverage')
    require(all(x not in wire for x in ('gp.before.set(','gp.poses.set(','gp.shadow_binding.set(')),'direct capture mutation')
    require('frame.write(cmd, gp219,' in wire and 'frame.write(cmd, Some(targets),' in wire,
            'missing east or photo handling')
    edits=[(old,new) for name,old,new in patch.host_edits() if name=='trial.rs' and
           ('frame.write(' in new or 'frame.preflight(' in new)]
    require(len(edits)==3,'expected three trial anchors')
    trial=(patch.D/'baseline/src218/graphics/src/apple/trial.rs').read_text()
    for old,new in edits:
        trial=patch.one(trial,old,new)
    require(trial.index('frame.preflight(')<trial.index('GPU readback failed')<
            trial.index('writer.finish()?;')<trial.index('frame.write(cmd, Some(targets)'), 'early error lost')
    print('STATIC',len(entries),'unique failure codes, 36 confirm guard codes, one reset/first latch, five writer sites OK')
    return ids


class Request:
    """CPU model of the first-failure rule. Never issues commands."""
    def __init__(self,ids):
        self.ids=ids
        self.request()

    def request(self,capture=True):
        self.requested=capture
        self.cmd='cmd' if capture else None
        self.verified=False
        self.code=0
        self.slots=set()

    def fail(self,cause):
        if not self.code:
            self.code=self.ids[cause]
        self.requested=False
        self.cmd=None
        self.verified=False

    def capture(self,cmd):
        if not self.requested:
            return False
        if cmd!=self.cmd:
            self.fail('CaptureCommand')
            return False
        return True

    def produce(self,cmd,measured,slot):
        if not self.requested:
            return
        if not measured:
            self.fail('UnmeasuredWriter')
        elif self.cmd!=cmd:
            self.fail('WriterCommand')
        elif slot in self.slots:
            self.fail('DuplicateWriter')
        else:
            self.slots.add(slot)


def trace_case(revision,ids,mac=False,request=True,wrong=False,duplicate=False,settle_leak=False):
    gp=Request(ids)
    gp.request(request)
    warm=[]
    for cmd in (['before','settle'] if mac else ['before'])+['other' if wrong else 'cmd']:
        measured=cmd in ('cmd','other')
        if (revision==3 and not measured) or (settle_leak and cmd=='settle') or (measured and gp.capture(cmd)):
            gp.produce(cmd,measured,6)
            if duplicate:
                gp.produce(cmd,measured,6)
        if not measured:
            warm.append((cmd,len(gp.slots),gp.code))
    if request and gp.cmd is None:
        gp.fail('NoRequest')
    elif request and 6 not in gp.slots:
        gp.fail('NoCloudWriter')
    elif request:
        gp.verified=True
    return gp,warm


def first_city(ids):
    for mac in (False,True):
        for revision in (3,4,5):
            gp,h=trace_case(revision,ids,mac)
            require(gp.code==(1 if revision==3 else 0) and gp.verified==(revision!=3),'warm regression')
            require(all(n==0 for _,n,_ in h),'warm mutation')
            print('MODEL',('iOS','macOS')[mac],f'R{revision}',h,'first_code',gp.code,'eligible',gp.verified)
        gp,_=trace_case(5,ids,mac,request=False)
        require(not gp.verified and gp.code==0 and not gp.slots,'Nora lead sampled')
        require(trace_case(5,ids,mac,wrong=True)[0].code==2,'wrong measured')
        require(trace_case(5,ids,mac,duplicate=True)[0].code==4,'duplicate writer')
    require(trace_case(5,ids,True,settle_leak=True)[0].code==1,'settle contamination')
    gp=Request(ids)
    gp.produce('other',True,6)
    require(gp.code==3,'writer command')
    causes=set(ids)-{'OK'}
    for first in causes:
        for second in causes:
            gp.request()
            gp.verified=True
            gp.fail(first)
            gp.fail(second)
            require(gp.code==ids[first] and not gp.requested and not gp.verified and gp.cmd is None,
                    'lost cause '+first)
        gp.request()
        require(gp.code==0 and not gp.verified and gp.cmd=='cmd','stale request')
    print('MODEL',len(causes)**2,'ordered fault pairs, request reset, settle, wrong command, duplicate, Nora lead OK')


def check_receipts(ids):
    for q,lib in ((1,3),(2,1)):
        for plane in ('D',*pair.PLANES):
            stack,path,meta,r,launch,row=fixture(plane,1,q,lib,False,decode.policy.FROZEN)
            with stack:
                out=decode.validate(path,meta)
                require(out['failure_code']==0 and out['capture_rev']==5 and out['failure_reason']=='OK','bad success')
                for code in ids.values():
                    if code:
                        r['failure_code']=code
                        rejects(decode.validate,path,meta)
                r['failure_code']=0
                for key,bad in (('failure_code',False),('failure_code',0.0),('failure_code',None),
                                ('failure_reason','NoConfirmation'),('capture_rev',True),('capture_rev',5.0)):
                    value=r[key]
                    r[key]=bad
                    rejects(decode.validate,path,meta)
                    r[key]=value
                for key in ('capture_rev','failure_code','failure_reason'):
                    value=r.pop(key)
                    rejects(decode.validate,path,meta)
                    r[key]=value
                for key,bad in (('samples',0),('accepted',False)):
                    r[key]=bad
                    rejects(decode.validate,path,meta)
                    del r[key]
                for key in ('capture_rev','failure_code','failure_reason'):
                    del r[key]
                rejects(decode.validate,path,meta)
                del r['inputs']['selector_sha256']
                rejects(decode.validate,path,meta)
                launch['build']=221
                old=decode.validate(path,meta)
                require(old['failure_code'] is None,'legacy code fabricated')
    print('CPU 2 qualities x 5 planes; all nonzero, bool, omitted, malformed and rejected receipts blocked; synthetic 221 has no fabricated code')


def check_failure_sidecars(ids):
    counts=dict(verified_cause=0,source=0,codebook=0)
    def expect(label,fn,*args):
        try:
            fn(*args)
        except ValueError as err:
            message=str(err)
            if label in ('source','codebook'):
                require(message==f'invalid GP rejection {label} (cause unverified)',message)
                counts[label]+=1
            else:
                require('GP219 failure '+label+' ' in message and
                        all(f'{k}={v}' in message for k,v in identity.items()),message)
                counts['verified_cause']+=1
            return
        raise AssertionError('accepted GP failure')

    require(len(ids)==72 and ids['OK']==0,'incomplete code matrix')
    cases=[
        ('21','D',21,7,1,['--only-period','1'],range(15,29)),
        ('warmup/21','A-E',21,1,1,['--only-shot','21'],[21]),
        ('Nora-04','G-E',4,565,1,['--only-period','1'],range(1,6)),
        ('GP-East/frame-0550','A-C',4,550,0,['--gp219-east-window','--only-period','0'],range(1,6)),
        ('56','G-C',56,56,None,[],range(1,57)),
    ]
    for rel,plane,shot,serial,period,flags,sequence in cases:
        nora=rel.startswith(('Nora-','GP-East/'))
        cold=rel.startswith('warmup/')
        mode='nora-photos' if nora else 'photos'
        q=2 if nora else 1
        run=mode+'-fixture-'+plane
        args=['--quality',str(q),'--duo',mode,'--run',run,'--experiment219','GP']
        if plane!='D':
            args+=['--gp219-plane',plane]
        args+=flags
        plan=dict(run=run,arm='GP',mode=mode,quality=q,period=period,args=args,
                  ids=[f'{i:02}' for i in sequence])
        identity=dict(run=run,plane=plane,shot=shot,serial=serial,cold=cold,nora=nora,
                      period=period if nora else (shot-1)//14)
        record=dict(identity,schema='GP219-REJECT-R5',accepted=False,samples=0,
                    failure_code=1,failure_reason='UnmeasuredWriter')
        with TemporaryDirectory(dir=HERE/'tmp') as tmp:
            root=Path(tmp)/run
            path=root/'data'/(rel+'.gp219')
            path.parent.mkdir(parents=True)
            launch=root/'run.json'
            failed=path.with_suffix('.gp219.failure.json')
            def show(doc,kind='source',candidate=path):
                candidate.parent.mkdir(exist_ok=True,parents=True)
                candidate.with_suffix('.gp219.failure.json').write_text(
                    doc if type(doc) is str else json.dumps(doc))
                expect(kind,decode.reject_failure,candidate,plane)
            launch.write_text(json.dumps(plan))
            decode.reject_failure(path,plane)
            expect('source',decode.reject_failure,failed,plane)
            for reason,code in ids.items():
                if code:
                    show(dict(record,failure_code=code,failure_reason=reason),f'{code} {reason}')
            trusted='1 UnmeasuredWriter'
            show(record,trusted)
            path.write_bytes(b'stale')
            for entry in (root,root/'data',path,failed):
                expect(trusted,decode.select,entry,False,plane)
            expect(trusted if plane=='D' else 'source',decode.decode,path)
            paths=[root/other/path.name if other!=plane else path for other in pair.PLANES]
            if plane!='D':
                expect(trusted,pair.compare,paths,'GC3')
                expect('source',pair.compare,paths[1:]+paths[:1],'GC3')
            header=dict(identity,cold=int(cold),nora=int(nora))
            expect(trusted,decode.validate,path,header)
            expect(trusted,decode.check_receipt,path,header,{}, {})
            for k in header:
                expect('source',decode.check_receipt,path,dict(header,**{k:None}),{}, {})
            for k in record:
                show({n:v for n,v in record.items() if n!=k},
                     'codebook' if k in ('failure_code','failure_reason') else 'source')
            for k,v in dict(run='other',plane='G-C' if plane=='D' else 'D',
                            shot=shot+1,serial=serial+1,period=1-identity['period'],
                            nora=not nora,cold=not cold,accepted=0,samples=False,schema='GP219-R2').items():
                show(dict(record,**{k:v}))
            for k in ('cold','nora','shot','serial','period'):
                show(dict(record,**{k:float(record[k])}))
            for bad in (0,True,-1,18,19,56,57,58,59,78,255,256,'1',1.0,None):
                show(dict(record,failure_code=bad),'codebook')
            for reason in ('DuplicateWriter','OK','unmeasuredwriter','UnmeasuredWriter ',None):
                show(dict(record,failure_reason=reason),'codebook')
            for raw in ('{','[]',json.dumps(record)[:-1]+', "shot": 1}'):
                show(raw)
            failed.write_text(json.dumps(record))
            with mock.object(Path,'read_bytes',return_value=b'code,reason'):
                expect('codebook',decode.reject_failure,path)
            for target in (path,failed,launch):
                with mock.object(Path,'is_symlink',lambda p:p==target):
                    expect('source',decode.reject_failure,path)
            for corrupt in (dict(run='other'),dict(arm='A'),dict(ids=[]),dict(period=False),
                            dict(run='other',args=['other' if a==run else a for a in args]),
                            dict(args=args+['--run',run]),dict(args=args+['--gp219-plane','A-E']),
                            dict(args=args+['--meter-recover']),dict(args=args[:-1]),dict(recovery=True),
                            dict(args=['other' if a==run else a for a in args])):
                launch.write_text(json.dumps(dict(plan,**corrupt)))
                expect('source',decode.reject_failure,path)
            launch.rename(root/'missing-plan')
            expect('source',decode.reject_failure,path)
            launch.write_text(json.dumps(plan))
            if rel.startswith('GP-East/'):
                for n in range(550,580):
                    if n==565:
                        continue
                    identity['serial']=n
                    show(dict(record,serial=n),trusted,path.with_name(f'frame-{n:04}.gp219'))
                identity['serial']=serial
                for n in (549,565,580):
                    show(dict(record,serial=n),'source',path.with_name(f'frame-{n:04}.gp219'))
                show(dict(record,serial=579),'source',path.with_name('frame-579.gp219'))
                launch.write_text(json.dumps(dict(plan,args=[a for a in args if a!='--gp219-east-window'])))
                expect('source',decode.reject_failure,path)
            elif nora:
                for i,n in enumerate((211,325,490,565,610),1):
                    identity.update(shot=i,serial=n)
                    show(dict(record,shot=i,serial=n),trusted,path.with_name(f'Nora-{i:02}.gp219'))
                identity.update(shot=shot,serial=serial)
            elif plane=='D':
                show(dict(record,cold=True,serial=1),'source',path.parent/'warmup'/path.name)
            elif cold:
                show(record,'source',path.parent.parent/path.name)
                identity['cold']=False
                show(dict(record,cold=False),trusted,path.parent.parent/path.name)
                identity['cold']=True
            print('CPU attribution',rel,plane,'71 exact names at',identity)
    print('CPU all rejection paths',counts,'every check rejected, attribution only on verified identity + code')


def check_intervals():
    def bits(x):
        return struct.unpack('<I',struct.pack('<f',x))[0]
    def words(kind,d):
        prim=13 if kind==5 else 1
        m=bits(1. if kind==6 else 131073.)
        return [(0xe0000000|(kind<<24)|prim,d)]*2+[(0xc0000000|(kind<<24)|prim,m)]*2
    limits=(20,6,5)
    def consume(d):
        rows=[struct.pack('<II',*w) for w in words(5,d)]
        return pair.compare_rows([io.BytesIO(payload(r)) for r in rows],1,1,
                                 [zlib.crc32(r) for r in rows],limits)
    lo,hi=0x3de147ae,bits(1100.)
    require(pair.CITY_BIAS_WORD==lo and pair.value(lo)<.11,'incorrect FP32 city bias')
    for d in (0,bits(.0625),lo-1,hi,hi+1):
        rejects(consume,d)
    for d in (lo,lo+1,hi-1):
        require(consume(d)['city']==1,'valid city endpoint lost')
    def receiver(kind,issued):
        flags={1:(18,),2:(12,13,15,16),3:()}[kind]
        return struct.unpack_from('<I',word(32,9,10,11,*flags,*((17,) if issued else ()),win=kind))[0]
    edge=bits(6.)
    for k in (2,3,4,5):
        w=2 if k==5 else 1
        for d in (edge-1,edge):
            rejects(pair.inspect,words(k,d),limits,receiver(w,True))
            require(pair.inspect(words(k,d),limits,receiver(w,False))==k,'false near rejection')
        require(pair.inspect(words(k,edge+1),limits,receiver(w,True))==k,'valid near successor lost')
    require(pair.inspect(words(6,edge),limits,receiver(3,True))==6,'terrain winner excluded')
    rejects(pair.inspect,words(5,edge+1),limits,receiver(1,True))
    rejects(pair.inspect,words(5,bits(.0625)),limits,receiver(2,False))
    print('CPU four equal planes, valid CRC, city primitive 13, [0x3de147ae,1100) OK')
    print('CPU optional D, 3 aircraft parts + city: terrain issued at 6 and predecessor rejected, successor and terrain winner at 6 retained')


def check_samples():
    meta=dict(shot=21,nora=0,period=1,w=1,h=1)
    for tag in pair.KINDS:
        hits=dict.fromkeys(pair.KINDS,0)
        hits[tag]=1
        if tag=='city':
            require(pair.observation(meta,hits)==(1,'DIAGNOSTIC_ONLY'),'city baseline')
        else:
            for shot,nora in ((21,0),(7,0),(4,1),(1,1)):
                rejects(pair.observation,dict(meta,shot=shot,nora=nora),hits)
    rejects(pair.observation,meta,dict.fromkeys(pair.KINDS,0))
    for size in ((0,1),(1,0),(-1,1),(True,1)):
        rejects(pair.compare_rows,[io.BytesIO(payload(b'')) for _ in range(4)],*size,[0]*4,(1,1,1))
        rejects(decode.summarize,io.BytesIO(payload(b'')),*size)
    for raw in (word(0),word(32,9,10,11),word(32,9,10,11,18,win=1),
                word(32,9,10,11,17,win=3),word(7,8,10,11,12,13,15,16,win=2)):
        totals=decode.summarize(io.BytesIO(payload(raw)),1,1)
        rejects(decode.sample_counts,meta,totals)
    raw=word(32,9,10,11,12,13,15,16,win=2,weight=.5)
    totals=decode.summarize(io.BytesIO(payload(raw)),1,1)
    require(decode.sample_counts(meta,totals)==dict(winners=1,glass_city_winners=1),'curtain city control')
    require(decode.sample_counts(dict(meta,nora=1,shot=3),
            decode.summarize(io.BytesIO(payload(word(7,8,10,11,12,13,15,16,win=2))),1,1))
            ==dict(winners=1,glass_city_winners=0),'water counted as glass')
    # Explicit night controls have valid diagnostic contents but never exit 0.
    args=['pair.py','--variant','GC3','--allow-empty-night','a','b','c','d']
    report=dict(planes=[dict(seal='x',library_sha256='y',town_sha256='z')]*4,
                status='NIGHT_NEGATIVE_ONLY',city_samples=0,winners=0)
    for k in 'runs build device quality resources content period library town trace_generation install_serial path_sha256'.split():
        report[k]=1
    with mock.object(sys,'argv',args), mock.object(decode,'select',return_value=[]):
        rejects(pair.main)
    with mock.object(sys,'argv',args),mock.object(decode,'select',return_value=[Path('46.gp219')]), \
         mock.object(pair,'compare',return_value=report),redirect_stdout(io.StringIO()) as buf:
        try:
            pair.main()
        except SystemExit as ex:
            require(ex.code==2 and 'NIGHT_NEGATIVE_ONLY' in buf.getvalue(),'night status')
        else:
            raise AssertionError('night control passed positive gate')
    print('CPU zero frames/extents/winners, miss, only-air/terrain and water-only east blocked; explicit night-only CLI exit 2')


if __name__=='__main__':
    codes=check_static()
    first_city(codes)
    check_receipts(codes)
    check_failure_sidecars(codes)
    check_samples()
    check_words()
    check_intervals()
    check_decode()
