"""Evaluate physical shots with identical route, display resolution, geometry and pinned MSL."""
from check_pair import fixed,data,compare
from validate228 import extra
from collect import *
import climate, math
def name(k,per,a):
    return f'r{k}-'+('day' if per==0 else 'dusk')+'-'+a
def checked(k,per,a,prefix=''):
    label=prefix+name(k,per,a)
    m,f,n,path,b=fixed(label)
    v=extra(label)
    require(m['arm']==a and m['build']==224+k and m['period']==per,'package')
    require(b['routeN']==625 and len(list(path.glob('*.png')))==5,'photos')
    return dict(name=label,**m,gpu=b,exclude=v.get('exclude',[]),startup_ms=float(load(path/'nora219.json')['startup_ms']),peak=load(path/'nora219.json')['process_peak_bytes'],
      uploads=sum(int(x['uploads']) for x in n),charged=sum(int(x['charged_bytes']) for x in n))
def diff(left,right):
    x,y=left['name'],right['name']
    file=P/'results'/(x+'_'+y+'.json')
    if not file.exists():
        try:compare(x,y)
        except RuntimeError as e:
            if str(e)!='different images':raise
    r=load(file)
    require(r['a']==x and r['b']==y and r['left']==left['gpu'] and r['right']==right['gpu'],'source')
    for f,u,v,c in r['shots']:
        require(sha(P/'runs'/x/'data'/f)==u and sha(P/'runs'/y/'data'/f)==v,'png')
    issues=[i for i in ['uploads','charged','battery','heat','connection','period','build'] if left[i]!=right[i]]
    if not r['comparability']:issues.append('mixed conditions')
    for v in [left,right]:
        if max(v['heat'])>=2 or v['exclude']:issues.append('trial exclusion '+v['name']+' '+str(v['exclude']))
    bad=[item[3] for item in r['shots']]
    return dict(left=x,right=y,delta={key:round(left['gpu'][key]-right['gpu'][key],6) for key in ('town','dome','east','route')},same=not any(bad),diff=bad,identical_bytes=sum(u==v for f,u,v,c in r['shots']),issues=issues)
def photo(k,per,a,prefix=''):
    b=prov.current()
    require(k in (4,5,6) and b==224+k and per in (0,1),'round')
    label=slug(prefix+name(k,per,a))
    require(not (P/'runs'/label).exists(),'duplicate')
    climate.temperature('pre-'+label)
    capture(label,'nora-photos',a,per)
    v=checked(k,per,a,prefix)
    print(label,v['gpu'],v['exclude'],flush=True)
    if a=='F':
        if (P/'runs'/(prefix+name(k,per,'A'))/'record.json').exists():
            z=diff(checked(k,per,'A',prefix),v)
            require(z['same'],'F and A differ')
    elif a!='A':
        for ctrl in ['F','A']:
            if (P/'runs'/(prefix+name(k,per,ctrl))/'record.json').exists():
                z=diff(checked(k,per,ctrl,prefix),v)
                print(z,flush=True)
                if not z['same']:
                    print('ISOLATE',a,flush=True)
                    break
def screen(k,per,arms,prefix=''):
    items={a:checked(k,per,a,prefix) for a in arms}
    pairs=[diff(items['F'],items[a]) for a in arms if a!='F']
    for pair in pairs:print(pair['right'],pair['delta'],pair['diff'],pair['issues'])
    return dict(arms=items,pairs=pairs)
if __name__=='__main__':
    op,k,p,*arms=sys.argv[1:];k=int(k);p=int(p)
    tag=os.environ.get('REPEAT','')
    if op=='view':screen(k,p,arms,tag)
    elif op=='take':
        with (SCOPE/'exclusive.lock').open('r') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            require(len(arms)==len(set(arms)) and len(arms)<=4,'length')
            for a in arms:photo(k,p,a,tag)
    else:raise ValueError('operation')
