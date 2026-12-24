"""Declared 225 and 223 image pairing. All source bytes are preserved on the APFS volume."""
from verify import *
from functools import lru_cache
from PIL import Image
import numpy as np
import secrets
import shutil
def inventory():
    files={}
    def pair(number,build,group,left,right,file,other=None):
        def locate(folder,f):
            return H/f'runs/{build}'/folder/'data'/f
        assert number not in files
        files[number]=(build,group,locate(left,file),locate(right,other or file))
    ordinary=[('05-base-day','06-solar-day'),('08-base-dusk','07-solar-dusk')]
    probe=['01-proof-day','02-proof-dusk']
    neg=['03-negative-day','04-negative-dusk']
    for k in range(1,29):
        p=(k-1)//14
        a,s=ordinary[p]
        f=f'{k:02}.png'
        pair(k,225,'fixed',a,s,f)
        pair(138+k,225,'diagnostic',a,probe[p],f)
        pair(166+k,223,'previous-fixed',a,s,f)
        pair(194+k,223,'previous-diagnostic',a,probe[p],f)
    for j,(q,p,start,n,ms) in enumerate([(1,0,49,16,252),(1,1,65,16,487),(2,0,81,8,545),(2,1,89,8,252)]):
        a,s=[f'photo{q}{p}settled-{x}'for x in 'AS']
        for k in range(5):pair(29+5*j+k,225,'settled-station',a,s,f'Nora-{k+1:02}.png')
        for k in range(n):pair(start+k,225,'settled-motion',a,s,f'Motion/frame-{ms+k:04}.png')
    for p in (0,1):
        f=('06.png','20.png')[p]
        a,s=ordinary[p]
        x=probe[p]
        pair(97+p*2,225,'diagnostic-subset',a,x,f)
        pair(98+p*2,225,'diagnostic-inert',a,['12-inert-day','14-inert-dusk'][p],f)
        pair(129+p*2,225,'low-budget',a,['09-low-day','15-low-dusk'][p],f)
        pair(130+p*2,225,'opposite',a,['10-opposite-day','16-opposite-dusk'][p],f)
        pair(133+p*2,225,'diagnostic-disabled',x,neg[p],f)
        pair(134+p*2,225,'diagnostic-canary',x,['11-canary-day','13-canary-dusk'][p],f)
        pair(137+p,225,'fixed-warmup',a,s,['warmup/01.png','warmup/15.png'][p])
        pair(255+p,223,'previous-warmup',a,s,['warmup/01.png','warmup/15.png'][p])
        pair(257+p,223,'previous-disabled',x,neg[p],f)
        a,s=[f'photo1{p}live-{x}'for x in 'AS']
        for k in range(5):pair(103+13*p+k,225,'stream-station',a,s,f'Nora-{k+1:02}.png')
        for k in range(8):pair(108+13*p+k,225,'stream-motion',a,s,f'Motion/frame-{545+k:04}.png')
    for j,(a,s,start,n,ms) in enumerate([('11-nora-01-A','12-nora-01-S',223,16,252),('14-nora-01-A','13-nora-01-S',243,8,545)]):
        pair(101+j,223,'previous-stream-station',a,s,'Nora-05.png')
        for k in range(4):pair(start+k,223,'previous-stream-station',a,s,f'Nora-{k+1:02}.png')
        for k in range(n):pair(start+4+k,223,'previous-stream-motion',a,s,f'Motion/frame-{ms+k:04}.png')
    for i,h in enumerate(['09-low-day','10-opposite-day']):pair(259+i,223,'previous-fallback',ordinary[0][0],h,'06.png')
    cursor=261
    for build in [223,225]:
        for run in sorted((H/f'runs/{build}').glob('[0-9][0-9]-*')):
            for f in sorted((run/'data/warmup').glob('*.png')):
                if run.name in sum((list(x) for x in ordinary),[]):continue
                pair(cursor,build,'cold-repeat',run.name,run.name,'warmup/'+f.name,f.name)
                cursor+=1
    require(set(files)==set(range(1,cursor)) and cursor==279,'noncontiguous or changed plan')
    return dict(sorted(files.items()))
@lru_cache(None)
def facts(d):
    meta=load(d/'run.json')
    root=H/'results'/str(meta['build'])/(d.name+'.json')
    receipt=load(d/'acquisition.json')
    r=load(root)
    require(r['acquisition']==sha(d/'acquisition.json') and r['run']==receipt['run']==meta['run'],'bad receipt')
    return r,receipt['hashes']
@lru_cache(None)
def data(f):
    return rows(f)
def item(file):
    d=next(p.parent for p in file.parents if p.name=='data')
    r,hashes=facts(d)
    f=file.relative_to(d/'data')
    flight='Nora-' in str(f) or 'Motion/' in str(f)
    warm='warmup/'in str(f)
    path=d/'data' if not warm else d/'data/warmup'
    frames=data(path/'flight.csv')
    if flight:
        ix=(na['SHOTS'][int(file.stem[-2:])-1] if f.name.startswith('Nora-') else int(file.stem[6:]))+60
        nora=data(path/'nora.csv')[ix]
    else:
        ix=next(i for i,v in enumerate(frames) if v['id']==file.stem)
        nora={}
    row=frames[ix];route=data(path/'route218.csv')[ix]
    digest=sha(file)
    require(hashes[str(file.relative_to(d))]==digest,'input file drift')
    keys='id period scene city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h mist_test full_mirror weather'.split()
    pose={k:row[k] for k in keys}
    if flight:pose.update({k:nora[k]for k in 'cx cy cz agl gear aircraft throttle planar'.split()})
    t=next((t for t in r.get('tiles',[])if t['t']==row['t'] and t['id']==row['id']),None) if not warm else None
    return dict(file=str(file.relative_to(H)),sha=digest,pose=pose,session=r['run'],mode=r['arm'],thermal=row['thermal'],source=route['library_origin'],serial=ix+1,tile_ids=t['ids'] if t else None,pending=int(row['streaming']),uploads=int(route['uploads']),charged=int(route['charged']))
def pixels(a,s):
    if a['sha']==s['sha']:return dict(bytes_equal=True,pixels=0,peak=0,mean=0,bbox='')
    def open_rgba(d):
        with Image.open(H/d['file']) as im:
            require(im.size==(2853,2007) and im.mode=='RGBA','pixel format')
            return np.asarray(im,dtype=np.int16)
    delta=np.abs(open_rgba(a)-open_rgba(s))
    ys,xs=np.where(delta.max(axis=2)>0)
    box=f'{xs.min()},{ys.min()}–{xs.max()},{ys.max()}' if xs.size else ''
    return dict(bytes_equal=False,pixels=xs.size,peak=int(delta.max()),mean=float(delta.mean()),bbox=box)
def inspect(case):
    build,group,left,right=case
    a,s=item(left),item(right)
    require(a['pose']==s['pose'],'mismatched pose '+str(left)+' '+str(right))
    tiles=None if None in [a['tile_ids'],s['tile_ids']]else a['tile_ids']==s['tile_ids']
    notcommon=['tile_ids','pose']
    pair=dict(build=build,group=group,**a['pose'],tiles_same=tiles,
        tiles_left=len(a['tile_ids']) if a['tile_ids']is not None else None,
        tiles_right=len(s['tile_ids']) if s['tile_ids']is not None else None,
        only_left=' '.join(map(str,sorted(set(a['tile_ids'] or [])-set(s['tile_ids']or[])))),
        only_right=' '.join(map(str,sorted(set(s['tile_ids'] or [])-set(a['tile_ids']or[])))),
        **pixels(a,s))
    for name,record in [('left',a),('right',s)]:
        pair.update({name+'_'+key:val for key,val in record.items()if key not in notcommon})
    return pair
def create():
    cases=inventory()
    observed={p for _,_,x,y in cases.values()for p in (x,y)}
    raw={p for n in (223,225) for p in (H/'runs'/str(n)).glob('*/data/**/*.png')}
    require(observed==raw,'unallocated or missing images')
    blind=H/'blind'
    stage=H/'work'/('blind-'+stamp())
    require(not blind.exists(),'sealed')
    for ch in 'ab':(stage/ch).mkdir(parents=True)
    table=[];key=[]
    orientations={}
    for i,case in cases.items():
        x=inspect(case)
        sequence=(x['left_session'],x['right_session'])
        flip=orientations.setdefault(sequence,secrets.randbits(1))
        number=f'{i:02}'
        for col,src in zip('ab',case[2:][::-1] if flip else case[2:]):
            dst=stage/col/(number+'.png')
            subprocess.run(['cp','-c',str(src),str(dst)],check=True)
            require(sha(dst)==sha(src),'copy mismatch')
        key.append(dict(number=number,a_side='right' if flip else 'left',**x))
        table.append(dict(number=number,sequence=f'U{list(orientations).index(sequence)+1:02}',**{k:x[k]for k in 'id period scene t x y z quality w h out_w out_h rt weather'.split()}))
    c.output(stage/'cases.csv',table)
    (stage/'manifest.sha256').write_text(manifest(stage))
    c.output(H/'results'/'blind-key.csv',key)
    stage.rename(blind)
    print('sealed',len(cases),'pairs, original files',len(observed),sha(blind/'manifest.sha256'))
if __name__=='__main__':
    if 'seal'in sys.argv:create()
    else:
        checks=0
        for i,case in inventory().items():
            if any(not (p.is_file() and (H/'results'/str(case[0])/(p.relative_to(H).parts[2]+'.json')).exists())for p in case[2:]):continue
            row=inspect(case)
            if row['pixels'] and not ('diagnostic' in row['group'] or 'cold' in row['group']):print('delta',i,row['pixels'],row['peak'],row['tiles_same'])
            checks+=1
        print('checked',checks)
