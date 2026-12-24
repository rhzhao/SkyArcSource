"""Read archived Nora-04 only. No device access, execution of engine code or image synthesis."""
from pathlib import Path
from hashlib import sha256
from io import BytesIO, StringIO
import argparse, csv, json, zlib
import numpy as np
from PIL import Image

HOME = Path(__file__).resolve().parent
PINS = json.loads((HOME/'pins.json').read_bytes())
PLANES = ('A-E','G-E','A-C','G-C')
LIBS = ('apple','hardware','daylight','clear_dusk','nocturnal','night')
W,H,w,h = 2853,2007,1536,1081
PIC,RAW = 'Nora-04.png','Nora-04.gp219'
RES = 'b7223c8befd5f07a'
POST = '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'
LOCK = {221:'844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7',
        220:'32f02e8e6588f4ec15bffaa8c22e6fd4d52a9e8947c167d2bca74ef351449863'}
RADII = (0,1,2,3,4,6,8,12,16)

def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def fields(obj, **pairs):
    for key,val in pairs.items():
        check(key in obj and obj[key]==val, f'{key} mismatch (expected {str(val)[:60]})')

def sha(data):
    return sha256(data).hexdigest()

def fingerprint(data):
    return sha(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode())

def table(data):
    return list(csv.DictReader(StringIO(data.decode('utf-8-sig'))))

def seal(lab):
    parts = [lab['requested'],lab['actual']]
    for key in LIBS:
        parts.extend(lab['libs'][key][i] for i in ('origin','sha256','note'))
    parts.append(lab['resources'])
    if lab.get('content'):
        parts.append(lab['content'])
    v = 0xcbf29ce484222325
    for part in parts:
        for b in part.encode()+b'\xff':
            v = ((v^b)*0x100000001b3) & ((1<<64)-1)
    return f'{v:016x}'

def validate_lab(lab,b,p,arm,plane):
    fields(lab,actual=arm,requested=arm,resources=RES,post=POST,partial='',seal=seal(lab))
    if b==221:
        fields(lab,content='9000037dfb342b05',seal_version=2)
    if plane:
        sources = PINS['tables' if b==221 else 'old'][plane]
    else:
        sources = PINS.get(arm,{})  # 220 G checked against run, photograph and route receipt
    for i,key in enumerate(LIBS):
        lib = lab['libs'][key]
        fields(lib,id=i,note='')
        check(not lib.get('error'), 'library error')
        if lib['loaded']:
            fields(lib,origin=('A' if i==0 else arm))
            if i==0 or str(i) in sources:
                fields(lib,sha256=(PINS['A'] if i==0 else sources)[str(i)])
        else:
            check(i==5 and lib['origin']=='-' and not lib['sha256'],'unexpected library omission')
    return lab['libs'][LIBS[2+p]]['sha256']

def pose(read,p,arm,lib,sums):
    files=[]
    for name in ('flight.csv','route218.csv','nora.csv'):
        raw = read('data/'+name)
        check(sums[name]==f'{zlib.crc32(raw):08x}',name+' CRC')
        files.append(table(raw))
    check(all(len(t)==690 for t in files),'truncated route')
    f,r,n = [t[564] for t in files]
    fields(f,id='04',period=str(p),t='16.80000',quality='1',weather='0',rt='1',fx='1',
           w=str(w),h=str(h),out_w=str(W),out_h=str(H),status='4',low_power='0',
           interrupted='0',mist_test='0',full_mirror='0',x='2769.000',y='152.600',z='-3238.000',
           speed='245.442',bank='-0.00',yaw='81.90',pitch='-7.80')
    fields(r,serial='565',arm=arm,library=str(2+p),actual=arm,requested=arm,
           library_origin=arm,library_sha256=lib,resources=RES,planar='1',hidden_sea='0')
    fields(n,serial='565',id='04',t=f['t'],shot='1',aircraft='Arc07',
           cx='2739.083',cy='156.739',cz='-3233.744',planar='1',uploads=r['uploads'],charged_bytes=r['charged'])
    return {**{k:f[k] for k in 'id period scene t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather'.split()},
            **{k:n[k] for k in 'serial cx cy cz agl gear shot aircraft throttle planar'.split()}}

def inputs_ok(x,b,p,lab):
    t = x['trace']
    fields(x,period=p,quality=1,library=p+2,town=p+2,planar=True,camera=0)
    g = x['globals']
    check(bool(x['selection'][1])==bool(p) and not any(x['selection'][2:]), 'selected library')
    check(len(g)==192 and t['generation']>0 and len(t['city'])==5, 'trace/globals')
    fields(x['shadow'],generation=t['generation'],globals=g)
    fields(x['mirror'],generation=t['generation'])
    if b==220:
        return
    src = x['sources']
    inst = src['installed']
    fields(inst,content=lab['content'],resources=RES,site='Renderer.pending.try_recv')
    obj = inst['objects']
    packed = src['packed']
    check(inst['serial']>0 and obj['images'] and t['vehicle_triangles']>0,'scene installation')
    fields(obj,trace=t,world=x['world'],land=[x['land'],packed['land']])
    for k in ('city','aircraft'):
        check([a[0] for a in obj[k]]==x[k] and [a[1] for a in obj[k]]==packed[k],k)
    for k,v in obj['assets'].items():
        check(src[k]==v,'installed asset drift')
    check([a[0] for a in packed['active']]==[a[0] for a in x['active']], 'resident set')
    fields(t,pages=[[False,c] for c in x['city'][1:]+x['city'][:1]]+[[True,x['land']]],proxy=x['aircraft'][2])
    z = src['bindings']
    main = z['main']
    fields(main,globals=g)
    city = sum(v[0] for v in t['city'])
    vehicle = t['vehicle_triangles']
    fields(main['ray'],generation=t['generation'],vehicle_input=t['vehicle'],scene2=city,
           relief5=t['terrain'][0],vehicle6=vehicle,
           sizes20=[src['block_count']*16,city*16,(vehicle+18)*16])
    fields(main['static'],grid=obj['images']['blocks'])
    check([v[1] for v in main['static']['images']]==obj['images']['textures'],'texture bindings')
    check([v[0] for v in main['attachments']]==[5,6,7,9,10],'dynamic attachments')
    check([v[1] for v in main['static']['samplers']]==[True,False],'sampler bindings')
    fields(z,mirror_readers=2,shadow_ray=main['ray'])
    probe = g.copy()
    check(g[119]==0, 'direction.w')
    probe[119]=0x435b0000
    for role,constants in [('probe',probe),('mirror',x['mirror']['globals'])]:
        fields(z[role],globals=constants,static=main['static'],ray=main['ray'],attachments=main['attachments'])
    check(len(z['draws'])==2 and z['draws'][0]==z['draws'][1],'draws')
    for v in z['producers']:
        fields(v,globals=g,static=main['static'])
        check(v['slot'] in (6,9,10),'producer slot')

def unpack(data,p,run,lib,crc,plane):
    head,body = data.split(b'\n',1)
    expected = f'GP219v1 {w} {h} 565 4 {p} 16.80000 {2+p} {lib} {RES} 1 0 {run}'
    check(head==expected.encode() and len(body)==w*h*8+4,'GP header/size')
    payload = memoryview(body)[:-4]
    check(zlib.crc32(payload)==crc==int.from_bytes(body[-4:],'little'),'GP CRC')
    a = np.frombuffer(payload,'<u4').reshape(h,w,2)
    check(np.all((a[:,:,0]>>28)==int(plane[-1],16)),'plane sentinel')
    return a

def receive(root,path,b,p,arm,plane=None,ref=None):
    path = path.resolve()
    path.relative_to((root/f'frames/b{b}/images').resolve())
    receipt = (path/'complete.json').read_bytes()
    complete = json.loads(receipt)
    def read(rel):
        f = path/rel
        f.resolve().relative_to(path)
        data = f.read_bytes()
        check(sha(data)==complete['hashes'][rel], f'{path}/{rel} hash')
        return data
    run = json.loads(read('run.json'))
    name = run['run']
    fields(complete,run=name)
    fields(run,build=b,mode='nora-photos',period=p,quality=1,weather=0,model='Arc07',arm=arm,
           lock=LOCK[b],resources=RES,recovery=False,plane=plane,ids=['01','02','03','04','05'])
    if plane:
        args = run['args']
        for option,value in [('--gp219-plane',plane),('--experiment219','GP'),('--run',name),
                             ('--only-period',str(p)),('--quality','1'),('--duo','nora-photos')]:
            check(args.count(option)==1 and args[args.index(option)+1]==value,option)
    for k in ('before','after'):
        record = json.loads(read(k+'.json'))
        fields(record,devicePin=PINS['device'],os='27.3',osBuild='24C69',product='iPhone19,4')
        check(str(record['app']['bundleVersion'])==str(b),'build drift')
    n = json.loads(read('data/nora219.json'))
    fields(n,build=str(b),run=name,model='iPhone19,4',os='27.3',period=p,quality=1,rows=690,
           mode='nora-photos',end_low_power=0,interrupted=False,recovery=False)
    lab = n['lab']
    lib = validate_lab(lab,b,p,arm,plane)
    fields(run,library_sha256=lib,plane_sha=(lib if plane else None))
    shot = pose(read,p,arm,lib,n['files_crc32'])
    png = read('data/'+PIC)
    check(n['files_crc32'][PIC]==f'{zlib.crc32(png):08x}','PNG CRC')
    if ref:
        fields(ref,run=name,sha256=sha(png))
    with Image.open(BytesIO(png)) as im:
        check(im.mode=='RGBA' and im.size==(W,H) and im.format=='PNG','PNG layout')
        color = np.array(im)
    info = dict(run=name,arm=arm,plane=plane,path=str(path.relative_to(root)),library=lib,
                seal=lab['seal'],receipt=sha(receipt),png=sha(png),pose=shot)
    if not plane:
        return info,color
    meta = json.loads(read('data/'+RAW+'.json'))
    fields(meta,run=name,variant=('GC3' if b==221 else 'GI'),plane=plane,serial=565,shot=4,
           same_command=True,cold=False,resources=RES,lab=lab,seal=lab['seal'],library_sha256=lib,
           town_sha256=lib,schema='GP219-R2')
    x = meta['inputs']
    inputs_ok(x,b,p,lab)
    raw = read('data/'+RAW)
    a = unpack(raw,p,name,lib,meta['payload_crc32'],plane)
    info.update(raw=sha(raw),inputs=fingerprint(x),generation=x['trace']['generation'])
    return info,color,a,x

def rows(root,rel,p):
    buf = (root/rel).read_bytes()
    check(sha(buf)==PINS['sources'][rel],rel+' index changed')
    return [r for r in table(buf) if r['period']==str(p) and r.get('image',r.get('shot'))==PIC]

def count(a):
    return int(np.count_nonzero(a))

def residual(color,lo,hi):
    d = color.astype('<i2')
    d -= np.clip(color,lo,hi)
    return d

def colors(root,b,p):
    rel,arm = ('images/b221/splitG.csv','GS') if b==221 else ('images/b220/gi01.csv','G')
    selected = rows(root,rel,p)
    records = []
    lo = hi = target = None
    for r in selected:
        check(r['q']=='1' and r['arm'] in ('A',arm),'unexpected arm or resolution')
        base = Path(r['path'])
        check(base.parts[-2:]==('data',PIC),'picture number')
        path = root/Path(*base.parts[base.parts.index('frames'):-2])
        entry,rgba = receive(root,path,b,p,r['arm'],ref=r)
        records.append(entry)
        if r['arm']=='A':
            if lo is None:
                lo,hi = rgba.copy(),rgba.copy()
            else:
                np.minimum(lo,rgba,out=lo)
                np.maximum(hi,rgba,out=hi)
        else:
            check(target is None,'multiple color candidates')
            target,ref = rgba,r
    check(len(records)==len({i['run'] for i in records})==6 and target is not None,'need five A plus one candidate')
    check(all(i['pose']==records[0]['pose'] for i in records),'color pose drift')
    d = residual(target,lo,hi)
    err = np.abs(d).max(axis=2)
    y,x = np.nonzero(err)
    peak = int(err.max())
    digest = sha(memoryview(d))
    fields(ref,a_samples='5',beyond=str(len(x)),excess=str(peak),over8=str(count(err>8)))
    if b==221:
        gate, = rows(root,'images/b221/splitDiff1/maps.csv',p)
        fields(gate,file221=ref['path'],signed_map221=digest,signed_map219=digest,
               beyond221=str(len(x)),peak221=str(peak))
    summary = dict(build=b,period=p,shot='Nora-04',frame30=504,serial=565,comparison=arm+' vs A x5',
                   records=records,unstable_A=count(np.any(lo!=hi,axis=2)),signed_le_i16_rgba=digest,
                   outside=len(x),over8=count(err>8),peak=peak,within_observed_floor=not len(x),
                   error_min=d.min((0,1)).tolist(),error_max=d.max((0,1)).tolist(),
                   causal_count_bounds=[0,len(x)],release_authorized=False)
    if len(x):
        k = np.argmax(err[y,x])
        at = d[y[k],x[k]]
        summary.update(bbox_xyxy=[int(x.min()),int(y.min()),int(x.max()),int(y.max())],
                       peak_xy_rgba=[int(x[k]),int(y[k]),*at.tolist()])
    points = dict(x=x,y=y,d=d[y,x],lo=lo[y,x],hi=hi[y,x],color=target[y,x],peak=err[y,x])
    return summary,points,lo,hi

def decode(e,c,t):
    ident = e[:,:,0] & 0xfffffff
    check(np.array_equal(ident,c[:,:,0] & 0xfffffff),'E/C identity mismatch')
    kind = ident>>24
    prim = ident&0xffffff
    dist,tag = e[:,:,1],c[:,:,1]
    df,tf = dist.view('<f4'),tag.view('<f4')
    win,city,land,air = kind>=2,kind==5,kind==6,(kind>=2)&(kind<=4)
    check(kind.max()<=6 and not np.any((prim|dist|tag)[~win]),'invalid winner or dirty no-hit')
    check(np.all((df[win]>0)&(df[win]<=12600)),'distance')
    check(np.all((tf[win]>=1)&(tf[win]<2**24)&(np.floor(tf[win])==tf[win])),'tag')
    check(np.all(tf[air|city]>=65536) and np.all((tf[air].astype(int)>>16)==2),'packed material')
    check(np.all((tf[land]<=3)&(df[land]>=6)&(prim[land]<t['terrain'][0])),'terrain')
    check(np.all((df[city]<1100)&(prim[city]<sum(v[0] for v in t['city']))),'city')
    if 'vehicle_triangles' in t:
        check(np.all(prim[air]<t['vehicle_triangles']),'aircraft')
    return ident,dist,tag

def masks(a,g):
    ka,kg = a[0]>>24,g[0]>>24
    si,sd,sm = [u==v for u,v in zip(a,g)]
    sw = si&sd&sm
    return {'emit_A':ka!=0,'emit_G':kg!=0,'emit_union':(ka|kg)!=0,
            'miss_A':ka==1,'miss_G':kg==1,'hit_A':ka>=2,'hit_G':kg>=2,
            'both_hit':(ka>=2)&(kg>=2),'same_id_hit':si&(ka>=2),
            'same_all_hit':sw&(ka>=2),'identity_diff':~si,'distance_diff':~sd,
            'material_diff':~sm,'same_id_distance_diff':si&~sd,'same_id_material_diff':si&~sm,
            'any_word_diff':~sw,'city_A':ka==5,'city_G':kg==5,
            'terrain_A':ka==6,'terrain_G':kg==6,'air_A':(ka>=2)&(ka<=4),'air_G':(kg>=2)&(kg<=4)}

def probes(root,b,p,paths,summary,lo,hi):
    records,arrays,photos = {},{},{}
    reference = None
    check(len(paths)==4,'four paths required')
    for plane,path in zip(PLANES,paths):
        entry,photo,a,x = receive(root,path,b,p,'GP',plane)
        check(entry['pose']==summary['records'][0]['pose'],'GP vs color pose')
        if reference is None:
            reference = x
        check(x==reference and entry['inputs']==fingerprint(reference),'four different input snapshots')
        records[plane],arrays[plane],photos[plane] = entry,a,photo
    check(len({r['run'] for r in records.values()})==4,'four independent runs required')
    t = reference['trace']
    pair = tuple(decode(arrays[arm+'-E'],arrays[arm+'-C'],t) for arm in ('A','G'))
    metric = masks(*pair)
    detail = dict(build=b,variant='GC3' if b==221 else 'GI',planes=records,
                  grid_wh=[w,h],pixels=w*h,counts={k:count(v) for k,v in metric.items()},
                  kind_histograms=[np.bincount((i[0]>>24).ravel(),minlength=7).tolist() for i in pair],
                  companion_png_outside_A={},companion_pixel_differences={})
    # These pictures accompany the diagnostic draws. Never replace the actual GS sample.
    for key,c in photos.items():
        detail['companion_png_outside_A'][key]=count(np.any(residual(c,lo,hi),axis=2))
    for a,c in [('A-E','G-E'),('A-C','G-C'),('A-E','A-C'),('G-E','G-C')]:
        err = np.abs(photos[a].astype(np.int16)-photos[c]).max(axis=2)
        yy,xx = np.nonzero(err)
        gx,gy = grid(xx,w,W),grid(yy,h,H)
        match = metric['same_id_hit'][gy[0],gx[0]]
        exact = metric['same_all_hit'][gy[0],gx[0]]
        detail['companion_pixel_differences'][a+'/'+c]=dict(
            n=len(xx),peak=int(err.max()),center_same_id_hit=count(match),center_same_all_hit=count(exact),
            same_id_peak=int(err[yy[match],xx[match]].max(initial=0)))
    return detail,pair,metric

def grid(axis,src,dst):
    # Half-open pixel cells. Exact integer math even on a shared cell boundary.
    return (2*axis+1)*src//(2*dst),axis*src//dst,((axis+1)*src-1)//dst

def support(mask,gx,gy,radii=RADII):
    height,width = mask.shape
    cx,l,r = gx
    cy,t,b = gy
    s = np.zeros((height+1,width+1),dtype=np.int32)
    np.cumsum(mask,axis=1,dtype=np.int32,out=s[1:,1:])
    np.cumsum(s,axis=0,dtype=np.int32,out=s)
    for rad in radii:
        x0,x1 = np.maximum(l-rad,0),np.minimum(r+rad+1,width)
        y0,y1 = np.maximum(t-rad,0),np.minimum(b+rad+1,height)
        n = s[y1,x1]-s[y0,x1]-s[y1,x0]+s[y0,x0]
        yield rad,n==(x1-x0)*(y1-y0),n>0

def write_table(path,header,columns):
    with path.open('x',newline='') as f:
        out = csv.writer(f,lineterminator='\n')
        out.writerow(header)
        out.writerows(zip(*columns))

def export(prefix,scope,pts,pair=None,metric=None):
    x,y,peak = pts['x'],pts['y'],pts['peak']
    gx,gy = grid(x,w,W),grid(y,h,H)
    sx,sy = gx[0],gy[0]
    columns = dict(x=x,y=y,sx=sx,sy=sy,source_left=gx[1],source_right=gx[2],
                   source_top=gy[1],source_bottom=gy[2],max_abs=peak)
    for name,data in [('color',pts['color']),('floor',pts['lo']),('ceiling',pts['hi']),
                      ('delta_min',pts['color'].astype(int)-pts['hi']),
                      ('delta_max',pts['color'].astype(int)-pts['lo']),('excess',pts['d'])]:
        for ch,v in zip('RGBA',data.T):
            columns[name+'_'+ch]=v
    if pair is not None:
        for arm,(code,d,m) in zip('AG',pair):
            columns[arm+'_kind']=code[sy,sx]>>24
            columns[arm+'_primitive']=code[sy,sx]&0xffffff
            columns[arm+'_distance_bits']=d[sy,sx]
            columns[arm+'_material_bits']=m[sy,sx]
        with Path(str(prefix)+'-coverage.csv').open('x',newline='') as f:
            out = csv.writer(f,lineterminator='\n')
            out.writerow('scope mask src_pixels r n center all any outside_any partial over8_center over8_all over8_any max_inside_any max_outside_any'.split())
            hot = peak>8
            for key,mask in metric.items():
                center = mask[sy,sx]
                total = count(mask)
                for rad,inside,touch in support(mask,gx,gy):
                    check(np.all(~inside|center) and np.all(~center|touch),'bad coverage bounds')
                    out.writerow([scope,key,total,rad,len(x),count(center),count(inside),count(touch),
                                  count(~touch),count(touch&~inside),count(hot&center),count(hot&inside),
                                  count(hot&touch),peak[touch].max(initial=0),peak[~touch].max(initial=0)])
                    if key in ('emit_union','same_id_hit','same_all_hit','any_word_diff') and rad in (0,3,4,8,16):
                        columns[f'{key}_r{rad}']=inside.astype('u1')+touch.astype('u1')
    write_table(Path(str(prefix)+'-points.csv'),columns.keys(),columns.values())

def discover(root,p,explicit):
    base = root/'frames/b221/images'
    if explicit:
        return [(root/a).resolve() for a in explicit],None
    found = {k:[] for k in PLANES}
    for path in sorted(base.glob('*/*/data/'+RAW)):
        run = path.parents[1]
        run.resolve().relative_to(base.resolve())
        if not (run/'complete.json').is_file():
            continue
        r = json.loads((run/'run.json').read_bytes())
        if r.get('period')==p and r.get('quality')==1 and r.get('plane') in found:
            found[r['plane']].append(run)
    counts = {k:len(v) for k,v in found.items()}
    if any(n!=1 for n in counts.values()):
        return None,counts
    return [found[k][0] for k in PLANES],counts

def save(path,item):
    with path.open('x') as f:
        json.dump(item,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write('\n')

def analyze(root,out,p,explicit=None):
    prefix = out/f'Nora-04-d{p}'
    summary,pts,lo,hi = colors(root,221,p)
    paths,counts = discover(root,p,explicit)
    summary.update(complete_runs_by_label=counts,probe=None,coverage=None,
                   probe_status='UNAVAILABLE_OR_AMBIGUOUS',comparison_scope='221 GS vs A only')
    pair = metric = None
    if paths:
        gp,pair,metric = probes(root,221,p,paths,summary,lo,hi)
        summary.update(probe=gp,probe_status='FOUR_RECEIPTS',coverage=prefix.name+'-coverage.csv',
                       comparison_scope='221 A/GC3 probe vs 221 A/GS color, geometric overlap only')
    export(prefix,'221_GC3_probe_vs_GS_color',pts,pair,metric)
    save(Path(str(prefix)+'.json'),summary)
    print(prefix.name,summary['outside'],summary['peak'],summary['probe_status'])
    return summary,pts

def old_check(root,out,p,real,pts):
    old,_,lo,hi = colors(root,220,p)
    check(not old['outside'] and real['outside']>0,'unexpected control colors')
    paths = [root/'frames/b220/images'/('ep'+k.replace('-',''))/('01-GP-d1q1' if p else '02-GP-d0q1') for k in PLANES]
    gp,pair,metric = probes(root,220,p,paths,old,lo,hi)
    check(gp['counts']['any_word_diff']==0 and gp['counts']['same_all_hit']>0,'old control')
    check(real['records'][0]['pose']==old['records'][0]['pose'],'old coordinate exercise')
    old.update(probe=gp,scope='220_GI_ONLY_SELFTEST')
    save(out/f'Nora-04-d{p}-b220.json',old)
    # Exercise nonempty coordinates only. No route from this fixture into analyze().
    export(out/f'Nora-04-d{p}-TEST_ONLY','CROSS_BUILD_GEOMETRY_TEST_ONLY',pts,pair,metric)
    check(not real['within_observed_floor'] and not real['release_authorized'],'equal IDs must not clear color')
    print('220 self-test',p,gp['counts']['same_all_hit'],'equal winners, 221 color gate still closed')

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root',type=Path,default=Path.cwd(),help='received R02 archive')
    cli.add_argument('--out',required=True,help='new directory name next to this script')
    cli.add_argument('--period',type=int,choices=(0,1))
    cli.add_argument('--planes',nargs=4,metavar=PLANES,help='four completed b221 run directories, in order')
    cli.add_argument('--selftest',action='store_true',help='also exercise old b220 files in a separate directory')
    args = cli.parse_args()
    if args.planes and args.period is None:
        cli.error('--planes requires --period')
    check(args.out not in ('','.','..') and Path(args.out).name==args.out,'bad output name')
    out = HOME/args.out
    out.mkdir()
    root = args.root.resolve()
    if args.selftest:
        (out/'TEST_ONLY').mkdir()
    for p in ((0,1) if args.period is None else (args.period,)):
        summary,pts = analyze(root,out,p,args.planes)
        if args.selftest:
            old_check(root,out/'TEST_ONLY',p,summary,pts)
    save(out/'complete.json', {str(f.relative_to(out)):sha(f.read_bytes()) for f in sorted(out.rglob('*')) if f.is_file()})

if __name__=='__main__':
    main()
