# Arc07 build 232 extension inserted before duo-nora.validate. It is offline
# only. A caller must also verify package/installation receipts and source pins.
CANDIDATE232 = "@CANDIDATE@"
TWO232 = tuple(range(228, 288)) + tuple(range(459, 519))
BLOCKED232 = (
    "internal per-sample object, surface, material sub-branch, coverage and depth",
    "valid hardware ray intersections and reflected source identities",
    "independent BLAS, material, instance and dynamic-object generations",
    "bidirectional reprojection, disocclusions and signed temporal residuals",
    "proof of unchanged pipeline and scheduling, blind reviews",
    "full aircraft, water, terrain, foliage and transparent draw identities",
    "shadow cache outcomes, mirror mask and terrain, textures, postprocess, AS and material generations",
)


HEADERS232 = {
    'flight.csv': 'id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather',
    'nora.csv': 'serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle,submit_s,in_flight,battery_state,footprint_bytes,process_peak_bytes,vm_age_ms,present_seen,displayed',
    'route218.csv': 'serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,requested,actual,library_sha256,resources,library_origin',
}

def strict232(text):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            require(key not in out, 'Duplicate JSON key ' + key)
            out[key] = value
        return out
    def reject(token):
        raise ValueError('Non-finite JSON ' + token)
    return json.loads(text, object_pairs_hook=unique, parse_constant=reject)


def int232(v, lower=0, upper=0xffffffff):
    return type(v) is int and lower <= v <= upper


def f32bits232(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def floats232(bits, n):
    require(type(bits) is list and len(bits)==n and all(int232(b) for b in bits), 'Malformed f32 field')
    result=struct.unpack('<%df' % n, struct.pack('<%dI' % n, *bits))
    require(all(map(math.isfinite, result)), 'Non-finite f32 field')
    return result


def f32232(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def digest232(value):
    data=json.dumps(value, sort_keys=True, separators=(',',':'), allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def expected232(period):
    for i in sorted(set(SHOTS) | (set(TWO232) if period == 0 else set())):
        marker = 1 + sum(2*i>=a+b for a,b in zip(SHOTS,SHOTS[1:]))
        files=[]
        if i in SHOTS:
            files.append(f'Nora-{SHOTS.index(i)+1:02}.png')
        if i not in SHOTS or (period==0 and i in TWO232):
            files.append(f'Motion/frame-{i:04}.png')
        yield i, i+61, marker, files


def spec232(run_dir):
    manifest=run_dir/'spec.json'
    require(manifest.is_file() and not manifest.is_symlink(), 'Missing 232 spec')
    spec=strict232(manifest.read_text())
    arm,kind,period,label=(spec[k] for k in ('arm','kind','period','label'))
    require(int232(spec['build'],232,232) and int232(period,0,1) and
            arm in ('F', CANDIDATE232) and kind in ('nora','nora-photos') and
            (kind=='nora-photos' or period==0) and
            len(label)<=48 and re.fullmatch(r'ArcF232-'+arm+r'-[a-zA-Z0-9-]+',label),'Bad 232 arm, period or run label')
    args=['--quality','1','--duo',kind,'--run',label,'--only-period',str(period),'--experiment219',arm]
    meta=dict(build=232,arm=arm,mode=kind,period=period,quality=1,ids=LABELS,
              model='Arc07',weather=0,run=label)
    if kind=='nora-photos':
        meta['capture232']=('two60','fixed')[period]
        args+=['--settle-photos225','--capture232',meta['capture232']]
    require(spec['args']==args and not ({'motion219','capture232','recovery','ablate','diag231'}&set(spec)),
            'Unapproved or conflicting 232 arguments')
    return meta


def regular232(path):
    return path.is_file() and not path.is_symlink() and path.stat().st_nlink==1


def layout232(run_dir,meta):
    # Inspect the path tree before opening the app metadata or computing hashes.
    path=run_dir/'data'
    require(path.is_dir() and not path.is_symlink(), 'Linked or missing data')
    capture=meta.get('capture232')
    names={'nora.csv','route218.csv','flight.csv'}
    if capture:
        names.add('capture232.jsonl')
        names.update(f for _,_,_,files in expected232(meta['period']) for f in files)
    top={n.split('/')[0] for n in names}|{'nora219.json'}
    require({p.name for p in path.iterdir()}==top,'Unexpected 232 file or directory')
    if 'Motion' in top:
        motion=path/'Motion'
        require(motion.is_dir() and not motion.is_symlink() and
                {'Motion/'+x.name for x in motion.iterdir()}=={f for f in names if '/' in f},
                'Missing, linked or unexpected Motion entries')
    items=[path/f for f in names|{'nora219.json'}]
    require(all(regular232(p) for p in items), 'Linked or missing 232 files')
    require(all(0<p.stat().st_size<=(128 if p.name=='capture232.jsonl' else 32)*1024*1024 for p in items),
            'Invalid 232 file size')
    for name,header in HEADERS232.items():
        with (path/name).open() as stream:
            require(stream.readline()==header+'\n','Unexpected 232 CSV header '+name)
    app=strict232((path/'nora219.json').read_text())
    lab=app['lab']
    allowed=set('build end_battery_state end_footprint_bytes end_low_power end_thermal files_crc32 gpu '
                'interrupted lab mode model os period process_peak_bytes quality recovery rows run schema '
                'selectors startup_ms'.split())
    if 'synthetic' in app:
        allowed.add('synthetic')
    if capture:
        allowed.update(('capture232','files_sha256'))
    require(app.get('capture232')==capture and set(app)==allowed and ('capture232' in app)==bool(capture)
            and ('files_sha256' in app)==bool(capture) and app.get('recovery') is False and 'diag231' not in app
            and app['gpu']=='Apple A20 Pro GPU' and int232(app['quality'],1,1) and int232(app['selectors'],1,1)
            and int232(app['period'],0,1) and int232(app['rows'],101,28000)
            and int232(app['end_low_power'],0,0) and int232(app['end_thermal'],0,3)
            and int232(app['end_battery_state'],0,3)
            and app['interrupted'] is False and lab['content']=='9000037dfb342b05'
            and lab['resources']=='b7223c8befd5f07a' and lab['table']=='on'
            and lab['actual']==lab['requested']==meta['arm'] and not lab['partial']
            and lab['seal']==generation(lab), 'Unapproved 232 profile, stale generation or fallback')
    for required in ('apple','hardware',('daylight','clear_dusk')[meta['period']]):
        require(lab['libs'][required]['loaded'] is True, 'Required library inactive '+required)
    require(set(app['files_crc32'])==names, 'Incomplete 232 CRC list')
    if capture:
        require(set(app['files_sha256'])==names, 'Incomplete 232 SHA list')
        for name in sorted(names):
            require(hashlib.sha256((path/name).read_bytes()).hexdigest()==app['files_sha256'][name],
                    'Device SHA mismatch '+name)
    log=run_dir/'launch.log'
    require(regular232(log), 'Missing launch evidence')
    lines=log.read_text().splitlines()
    forbidden=('Duo save error','Duo photo error','Metal submission error','Duo219 stale',
               'panicked at','S07Library','S07GPU','Duo meter rejected','GP219 error',
               'Duo231','Duo capture allocation failed','Duo Nora mismatch','initialization failed',
               'SkyArc A1 RT OFF','Arc49')
    require(not any(word in line for word in forbidden for line in lines),'Runtime error in launch log')
    run=meta['run']
    mode=meta['mode']
    arm=meta['arm']
    for prefix,expected in [
        ('Duo start ',f'Duo start mode={mode} run={run} legs=1'),
        ('Metal [','Metal [1536, 1081] → [2853, 2007] MetalFX available=true'),
        ('SkyArc A1 Metal hardware RT','SkyArc A1 Metal hardware RT • 5038538 triangles'),
        ('A1 RT detail levels ','A1 RT detail levels [3486334, 142482, 91342, 0, 0] · relief 1318380 · target 5800000'),
        ('Duo219 arm=',f'Duo219 arm={arm} requested={arm} libraries={arm} table=on'),
        ('Duo done ',f"Duo done rows={app['rows']} interrupted=false"),
        ('SkyArc selected aircraft=','SkyArc selected aircraft=Arc07'),
        ('Duo aircraft=','Duo aircraft=Arc07'),
        ('SkyArc219 device ','SkyArc219 device '+lab['rt']),
    ]:
        require([x for x in lines if x.startswith(prefix)]==[expected], 'Bad 232 launch evidence '+prefix)
    builds=[x for x in lines if x.startswith('SkyArc A1 •')]
    require(len(builds)==1 and builds[0].startswith('SkyArc A1 • 23 city pages, 12659018 city triangles, '
                                                    '4315648 land triangles, '),'Wrong scene page or mesh count')
    require(len([x for x in lines if x.startswith('Scene initialization Completed ')])==1,'Scene not initialized')
    summary=[x for x in lines if x.startswith('Duo219 requested=')]
    require(len(summary)==1 and summary[0].startswith(f'Duo219 requested={arm} actual={arm} ') and
            all(f" {k}={v['origin']}:{v['sha256'] or '-'} " in summary[0]
                for k,v in lab['libs'].items() if k!='apple') and
            f"apple={lab['libs']['apple']['sha256']} post={lab['post']} res={lab['resources']} table=on" in summary[0],
            'Wrong runtime library summary')
    tiles=[x for x in lines if x.startswith('S07Tiles')]
    require(len(tiles)==({'two60':123,'fixed':5,None:0}[capture]),'S07Tiles count')
    return app, tiles


def camera232(u,rev,i,row):
    # Columns as uploaded. Recover the view independently from the route.
    p=pose((i+LEAD)*4)
    pos=tuple(p[k] for k in ('x','y','z'))
    eye=tuple(p[c]-p[k] for c,k in zip(('cx','cy','cz'),('x','y','z')))
    require(all(abs(a-b)<.002 for a,b in zip(pos,u[84:87])) and
            all(abs(a-b)<.0001 for a,b in zip(eye,u[80:83])), f'Wrong bound pose {i}')
    require(all(abs(number(row[k])-(u[84+j]+u[80+j]))<.001 for j,k in enumerate(('cx','cy','cz'))),
            f'Camera and telemetry differ {i}')
    require(u[83]==f32232(((i+60)*4+2)/120), f'Wrong simulation tick {i}')
    z=tuple(x/30.5 for x in eye)
    l=math.hypot(z[0],z[2])
    right=(z[2]/l,0.,-z[0]/l)
    up=(z[1]*right[2], z[2]*right[0]-z[0]*right[2],-z[1]*right[0])
    fy=1/math.tan(math.radians(39)/2)
    fx=fy*2007/2853
    expected=[k for j in range(3) for k in (fx*right[j],fy*up[j],0.,-z[j])]+[0.,0.,.55,30.5]
    require(max(abs(a-b) for a,b in zip(expected,u[:16]))<.0001, f'Wrong bound VP {i}')
    reflected=list(u[:16])
    reflected[4:8]=[-x for x in u[4:8]]
    reflected[12:16]=[a-2*u[85]*b for a,b in zip(u[12:16],u[4:8])]
    require(max(abs(a-b) for a,b in zip(reflected,rev[:16]))<.0004 and
            abs(rev[81]+2*u[85]+u[81])<.0001 and rev[87]==1 and u[87]==0,
            f'Wrong planar transform {i}')
    require(all(u[j]==rev[j] for j in range(32,len(u)) if j not in (81,87)), f'Main/mirror globals {i}')
    for g in (u,rev):
        for r in range(4):
            for c in range(4):
                value=sum(g[k*4+r]*g[16+c*4+k] for k in range(4))
                # Float32 inverse of a translated mirror can involve cancellation.
                require(abs(value-int(r==c))<.003, f'Inconsistent inverse VP {i}')


def lighting232(u,period,i):
    # Recover velocity independently from the old immutable Hermite path.
    # Selected indices are all interior to the route. Differentiate in tick space.
    tick=(i+LEAD)*4
    lo,hi=pose(tick-.01),pose(tick+.01)
    v=[hi[k]-lo[k] for k in ('x','y','z')]
    direction=[x/math.hypot(*v) for x in v]
    yaw=-math.atan2(v[0],-v[2])
    pitch=math.asin(direction[1])
    roll=-math.radians(pose(tick)['bank'])
    cy,sy=math.cos(yaw),math.sin(yaw)
    cp,sp=math.cos(pitch),math.sin(pitch)
    cr,sr=math.cos(roll),math.sin(roll)
    # Ry(yaw) Rx(pitch) Rz(roll), column-major.
    body=[cy*cr+sy*sp*sr,cp*sr,-sy*cr+cy*sp*sr,0.,
          -cy*sr+sy*sp*cr,cp*cr,sy*sr+cy*sp*cr,0.,
          sy*cp,-sp,cy*cp,0.,0.,0.,0.,1.]
    require(max(abs(a-b) for a,b in zip(body,u[32:48]))<2e-6 and
            max(abs(a-b) for a,b in zip(direction+[0.],u[116:120]))<2e-6,
            f'Wrong body or velocity {i}')
    require(u[112:116]==(1536.,1081.,1.,0.) and u[103]==0.
            and u[144:148]==(0.,f32232(1.26),f32232(-3.51),0.)
            and u[168:184]==(0.,0.,0.,0.,1.,1.,0.,0.,0.,0.,0.,1.,663106.,0.,0.,0.),
            f'Wrong model, weather, mirror mix or look bits {i}')
    # Frozen CPU references generated from the exact f230 functions. All 272
    # historical GP bindings match these fields bit for bit at their own indices.
    sun=([1057446787,1061530166,1052015108,1065353216],
         [3201544180,1041570300,3211139148,1047904911])[period]
    require([f32bits232(x) for x in u[88:92]]==sun, f'Wrong sun {i}')
    if (i,period) in LIGHT232:
        require(digest232([f32bits232(x) for x in u[48:80]+u[88:92]+u[188:192]])==LIGHT232[i,period],
                f'Wrong light, district or leaf center {i}')


def draws232(draws, mirror, i):
    require(isinstance(draws,list), f'Missing city submission list {i}')
    pages=[]
    for page,label,width,a,b,limit in draws:
        require(all(int232(x) for x in (page,width,a,b,limit)) and page<len(WIDTHS232)
                and width==WIDTHS232[page] and limit==LENGTHS232[page]
                and a<b<=limit and a%3==b%3==0, f'Invalid city draw {i}')
        valid=['facade_vs + facade_fs'] if page else ['settlement_vs + land_fs']
        if mirror:
            valid+=['facade_vs + facade_clip_fs' if page else 'settlement_vs + mirror_land_fs']
        require(label in valid, f'Wrong city pipeline {i}')
        if pages:
            p,_,end=pages[-1]
            require(page>p or (page==p and a>=end), f'Reordered city draws {i}')
        pages.append([page,a,b])
    require(pages and pages[0][0]==0, f'Missing base city draws {i} mirror={mirror}')
    base=digest232([d for d in draws if not d[0]])
    require(base==(MIRROR_BASE232 if mirror else MAIN_BASE232)[i],
            f'Off base schedule {i} mirror={mirror}')
    if mirror:
        require(digest232([d for d in draws if d[0]])==MIRROR232[i],f'Off mirror facade schedule {i}')
    else:
        require(digest232([d for d in pages if d[0]])==PARENTS232[i],f'Off L0 facade schedule {i}')
    return {'base_draws':sum(p==0 for p,a,b in pages),
            'base_sha256':base,'draws':len(pages),'triangles':sum((b-a)//3 for _,a,b in pages),'sha256':digest232(draws),
            'offset2mod4':sum((a*w)%4==2 for _,_,w,a,_,_ in draws)}


def catalog232(pages,i):
    require(type(pages) is list and len(pages)==len(WIDTHS232),f'Missing 232 city pages {i}')
    for k,(p,nv,ni,w,facade) in enumerate(pages):
        require(int232(p,k,k) and int232(nv,1) and int232(ni,1) and int232(w,2,4) and
                w==WIDTHS232[k] and ni==w*LENGTHS232[k] and facade is bool(k)
                and (nv==CITY_V_BYTES232[k] if k else nv==140194460),
                f'Wrong 232 city buffer at page {k} frame {i}')
    return digest232(pages)


class CapturedDrop232(ValueError):
    pass


def binding232(binding,meta,app,i,serial,row,tiles,baseline):
    arm=meta['arm']
    period=meta['period']
    lib=period+2
    sha=app['lab']['libs'][LIBS[lib]]['sha256']
    require(set(binding)=={'serial','main','mirror','draws_main','draws_mirror','vehicles','fine','active'}
            and int232(binding['serial'],serial,serial),f'Wrong bound serial {i}')
    g=[]
    for name,size in [('main',[1536,1081]),('mirror',[768,541])]:
        v=binding[name]
        require(isinstance(v,dict) and set(v)==set('epoch lib origin sha sizes20 hw view size camera map preview '
                                                'period quality arc49 globals pages'.split())
                and v['origin']==arm and v['sha']==sha and int232(v['lib'],lib,lib)
                and int232(v['epoch'],1,2**64-1) and v['hw'] is True and v['view']==name
                and int232(v['camera'],0,0) and v['map'] is v['preview'] is v['arc49'] is False
                and int232(v['period'],period,period) and int232(v['quality'],1,1) and v['size']==size, f'Wrong bound view {i} {name}')
        u=floats232(v['globals'],192)
        require(u[112:114]==(1536.,1081.) and u[115]==u[119]==u[103]==u[168]==u[176]==u[182]==0
                and u[146]>-5.0 and u[147]==0 and u[172]==1 and u[91]==f32232((1.,.24)[period]),
                f'Bound quality, model, time or weather {i}')
        sizes=v['sizes20']
        require(sizes==[10609696,59522528,331376] and all(int232(k,16) and k%16==0 for k in sizes)
                and sizes[0]==16*u[180] and sizes[1]==16*(3486334+142482+91342), f'RT sizes {i}')
        stable=(v['epoch'],sizes,catalog232(v['pages'],i))
        require(stable==baseline.setdefault('stable',stable),f'Scene or RT binding changed {i}')
        g.append(u)
    camera232(g[0],g[1],i,row)
    lighting232(g[0],period,i)
    if row['displayed']!='1' or number(row['present_s'])<=0 or int(row['skips'])!=0:
        raise CapturedDrop232(f'Undisplayed or retried captured frame {i}')
    require(row['planar']=='1' and row['streaming']=='0' and row['present_seen']=='1',f'Invalid captured frame {i}')
    active=binding['active']
    fine=binding['fine']
    require(isinstance(active,list) and 1<len(active)<=168 and all(int232(k,0,2303) for k in active)
            and sorted(set(active))==active and isinstance(fine,list) and fine and all(int232(k,0,2303) for k in fine)
            and len(set(fine))==len(fine) and set(fine)<=set(active), f'Wrong terrain tiles {i}')
    require(digest232([active,fine])==TERRAIN232[i],f'Off settled terrain schedule {i}')
    expected=(f"S07Tiles shot={row['id']} cold=false t={row['t']} settled=true pending=false "
              f"uploads={row['uploads']} charged={row['charged_bytes']} active={active}")
    require(expected==tiles, f'Wrong tile log or order {i}')
    vehicles=binding['vehicles']
    require(isinstance(vehicles,list),f'Unknown vehicle poses {i}')
    for bits in vehicles:
        values=floats232(bits,11)
        require(abs(sum(x*x for x in values[3:7])-1)<.002,f'Bad vehicle transform {i}')
    require([len(vehicles),digest232(vehicles)]==TRAFFIC232[i],f'Off CPU vehicle schedule {i}')
    scope={k:v for k,v in binding.items() if k not in ('main','mirror')}
    for name in ('main','mirror'):
        # Process-local epochs and the arm change between launches.
        scope[name]={k:v for k,v in binding[name].items() if k not in ('epoch','origin','sha')}
    return dict(binding_sha256=digest232(scope), main=draws232(binding['draws_main'],False,i),
                mirror=draws232(binding['draws_mirror'],True,i), epoch=baseline['stable'][0],
                sizes20=baseline['stable'][1],city_catalog_sha256=baseline['stable'][2],vehicles=len(vehicles),active=len(active),fine=len(fine))


def image232(path, app, rec, names, raw_seen, i):
    from PIL import Image
    file=path/names[0]
    digest=verify_photo(file,(2853,2007))
    require(digest==app['files_sha256'][names[0]], f'Stale image SHA {i}')
    # The original 0.17 RGBA writer emits no palette, colour profile or animation.
    blob=file.read_bytes()
    offset=8
    kinds=[]
    while offset<len(blob):
        n,kind=struct.unpack_from('>I4s',blob,offset)
        kinds.append(kind)
        offset+=12+n
    require(kinds[:1]==[b'IHDR'] and kinds[-1:]==[b'IEND'] and set(kinds[1:-1])=={b'IDAT'},
            f'Unexpected PNG profile {i}')
    if len(names)==2:
        require(blob==(path/names[1]).read_bytes(),f'Overlapping image differs {i}')
    with Image.open(file) as image:
        require(image.mode=='RGBA' and image.size==(2853,2007) and image.format=='PNG',f'Wrong RGBA profile {i}')
        raw=image.tobytes()
    crc=f'{zlib.crc32(raw):08x}'
    require(rec['rgba_crc32']==crc and len(raw)==2853*2007*4,f'Wrong raw capture CRC {i}')
    sha=hashlib.sha256(raw).hexdigest()
    require(sha not in raw_seen, f'Repeated image at another index {i}')
    raw_seen.add(sha)
    return dict(encoded_sha256=digest,decoded_sha256=sha,rgba_crc32=crc,bytes=len(blob))


def capture_check232(path,meta,app,rows,tiles):
    require(len(rows)==690 and len(tiles)==(123 if meta['period']==0 else 5),'Bad 232 telemetry count')
    for k,row in enumerate(rows):
        i=k-60
        require(row['t']==f'{f32232(i/30):.5f}' and
                row['id']==f'{1+sum(2*i>=a+b for a,b in zip(SHOTS,SHOTS[1:])):02}',
                f'FP32 clock or marker mismatch {i}')
    require(all(r['streaming']=='0' for r in rows) and
            digest232([[int(r['uploads']),int(r['charged_bytes'])] for r in rows])==UPLOADS232,
            'Off settled upload schedule')
    raw=(path/'capture232.jsonl').read_text()
    records=[strict232(x) for x in raw.splitlines()]
    require(raw.endswith('\n') and len(records)==len(tiles),'Missing or incomplete capture232 records')
    expected=list(expected232(meta['period']))
    frames=[]
    baseline={}
    for rec,(i,serial,marker,files),line in zip(records,expected,tiles):
        row=rows[serial-1]
        require(set(rec)==set('run index id clock_bits files rgba_crc32 gpu content resources seal arm binding '
                              'same_city_buffers'.split())
                and rec['same_city_buffers'] is True and rec['run']==meta['run']
                and int232(rec['index'],i,i) and int232(rec['id'],marker,marker)
                and int232(rec['clock_bits']) and rec['clock_bits']==f32bits232(i/30) and rec['files']==files
                and int232(rec['gpu'],4,4)
                and row['serial']==str(serial) and row['id']==f'{marker:02}'
                and rec['arm']==meta['arm'] and all(rec[k]==app['lab'][k] for k in ('seal','resources','content')),
                f'Stale, foreign or unordered capture232 row {i}')
        evidence=binding232(rec['binding'],meta,app,i,serial,row,line,baseline)
        frames.append(dict(index=i,serial=serial,marker=marker,files=files,**evidence))
    raw_seen=set()
    for rec,frame in zip(records,frames):
        frame.update(image232(path,app,rec,frame['files'],raw_seen,frame['index']))
    return dict(profile=meta['capture232'],readbacks=len(frames),image_files=sum(len(f['files']) for f in frames),
                windows=[[228,287],[459,518]] if meta['period']==0 else [],
                files_sha256=app['files_sha256'],ordered_sha256=digest232(frames),frames=frames,
                source="MetalFX color before HUD, BGRA8Unorm_sRGB converted to RGBA8",
                identity_verified=False,grant_timing=False,blocked=list(BLOCKED232))
