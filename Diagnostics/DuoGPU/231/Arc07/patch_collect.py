from pathlib import Path
t=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/collect.py').read_text()
t=t.replace("def check(folder):",'''ABLATE=("", "f","facade-color","half-blocks","wall-constant","facade-no-rt","no-planar")
def diagcheck(spec,bundle,n,r,raw):
    code=ABLATE.index(spec['ablate'])
    require(spec['build']==231 and code>0 and spec['arm']=='F' and spec['period']==0 and spec['kind']=='nora','mode')
    require(spec['args']==['--quality','1','--duo','nora','--run',spec['label'],'--only-period','0','--experiment219','F','--ablate',spec['ablate']],'switches')
    require(re.findall(r'^Duo231 selected=(.*)$',raw,re.M)==[str(code)] and "Duo231 declined" not in raw,'requested selector')
    links=re.findall(r'^Duo231 linked=(.*)$',raw,re.M)
    if code in (2,4,5):
        h=bundle['diag'][{2:'FK',4:'FTW',5:'FRQ'}[code]]
        require(links and all(x==f'{code} sha256={h}' for x in links),'PSO compilation')
    else:require(not links,'unexpected diagnostic PSO')
    for i,(y,z) in enumerate(zip(n,r)):
        require(z['used231']==str(code) and z['planar']==y['planar'] and z['skipped231'] in ('0','1') and z['hidden_sea']=='0',f'wrong switch {i}')
        require(z['planar' if code==6 else 'skipped231']=='0' and y['shot']=='0','planar/photo')
        require(z['uploads']==y['uploads'] and z['charged']==y['charged_bytes'],'upload xcheck')
        for k in ['base_tiles','base_draws','base_tris','face_tiles','face_draws','face_tris']:
            require(0<=int(z['half_'+k]) and int(z[k])>=0,'counts')
            if not k.endswith('draws'):require(int(z[k])>=int(z['half_'+k]),'tiles or tris')
    town=[z for y,z in zip(n,r) if 7.37<=float(y['t'])<9.60]
    require(len(town)>0 and all(int(z['face_tris'])>int(z['half_face_tris'])>0 and int(z['face_draws'])>0 for z in town),'town coverage')
    if code==6:require(any(z['skipped231']=='1' for z in r),'planar not exercised')
def check(folder):''')
t=t.replace("    heat=sorted","    if spec['build']==231:diagcheck(spec,bundle,n,r,raw)\n    heat=sorted")
t=t.replace('def capture(name,kind,arm,period):','def capture(name,kind,arm,period,ablate):').replace("    folder=P/'runs'/slug(name)","""    require(b==231 and arm=='F' and kind=='nora' and period==0 and ablate in ABLATE[1:],'diagnostic only')
    gate=load(prov.snap(b)/'allow.json')
    require(load(P/'device'/f'installed-{b}.json')['review']==sha(prov.snap(b)/'allow.json') and all(sha(P/p)==h for p,h in gate['tools'].items()),'review changed')
    folder=P/'runs'/slug(name)""")
t=t.replace("    if kind=='nora-photos':args+=['--settle-photos225']","    args+=['--ablate',ablate]").replace("kind=kind,args=args,at=now()", "kind=kind,args=args,ablate=ablate,at=now()")
t=t.replace("    with phone.launch(", """    debit(folder)
    with phone.launch(""").replace("    require(verify(folder/'after.json')", """    put(folder/'ended.json',dict(at=now(),epoch=time.time()))
    require(verify(folder/'after.json')""")
t=t.split("if __name__=='__main__':")[0]
t+="""
def debit(folder):
    attempts=sorted((P/'device').glob('start-*.json'))
    require(len(attempts)<20,'20 launch limit')
    require(time.time()<datetime.datetime.fromisoformat('2026-12-21T03:04:15-08:00').timestamp(),'window closed')
    if attempts:
        prior=P/'runs'/load(attempts[-1])['name']
        require(time.time()>=load(prior/'ended.json')['epoch']+180,'cooldown')
    require(not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'stopped')
    put(P/'device'/f'start-{len(attempts)+1:02d}.json',dict(name=folder.name,spec=sha(folder/'spec.json'),at=now()))
def once(key):
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        attempts=sorted((P/'device').glob('start-*.json'))
        order=[]
        for p in attempts:
            d=P/'runs'/load(p)['name']
            if (d/'record.json').exists():
                order.append(load(d/'spec.json')['ablate'])
        require(order==list(ABLATE[1:1+len(order)]),'invalid order')
        if len(order)==6:
            require(key=='f' and (P/'device/drift231.md').is_file(),'extra slot')
        else:require(len(order)<6 and key==ABLATE[1+len(order)],'scope or order')
        name=f'{len(attempts)+1:02d}-{key}'
        try:capture(name,'nora','F',0,key)
        except Exception as e:
            d=P/'runs'/name
            if d.exists():
                if not (d/'ended.json').exists():put(d/'ended.json',dict(at=now(),epoch=time.time()))
                put(d/'exception.json',dict(at=now(),reason=str(e),files=tree(d)))
            raise
if __name__=='__main__':once(sys.argv[1])
"""
Path('collect.py').write_text(t)
