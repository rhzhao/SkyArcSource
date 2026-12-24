"""231 optional single-target recording. Never performance evidence. Only with spare budget."""
from collect import *
import gate231 as gate, shutil
import xml.etree.ElementTree as ET

def verify_trace(folder,rc,pid):
    log=folder/'xctrace.log'
    require(rc==0 and (folder/'arc.trace').is_dir(),'no valid recording')
    toc=folder/'toc.xml'
    with toc.open('xb') as f, log.open('ab') as err:
        subprocess.run(['xcrun','xctrace','export','--input',str(folder/'arc.trace'),'--toc'],check=True,stdout=f,stderr=err,timeout=65)
    root=ET.parse(toc).getroot(); recordings=root.findall('.//run')
    require(len(recordings)==1,'recording count')
    targets=root.findall('.//info/target/process')
    require(len(targets)==1 and targets[0].get('pid')==str(pid) and targets[0].get('name') in ('SkyArcApple','SkyArc','SkyArc Apple'),'TOC target not proven')
    return sorted(set(t.get('schema','')for t in root.findall('.//table')if 'metal' in t.get('schema','').lower() or 'gpu' in t.get('schema','').lower()))
def single():
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require((P/'device/trace-decision.md').is_file() and time.time()+90<gate.cutoff(),'not scheduled')
        pair,folder,proof=gate.preflight('trace')
        ids=[load(x)['name'] for x in sorted((P/'device').glob('start-*.json'))]
        require(not any('trace' in name for name in ids),'no repeat trace')
        modes=[load(P/'runs'/k/'spec.json')['ablate'] for k in ids if (P/'runs'/k/'record.json').is_file()]
        require(modes[:6]==list(ABLATE[1:7]) and 'f' in modes[6:] and modes[-1]=='f','six plus final F required')
        d,u=host()['select_device'](tool('list','devices')['devices'])
        require(pair[0]==d and digest((d+u).encode())==load(BEFORE)['duo'],'pin')
        label='ArcF231-F-'+stamp()
        args=['--quality','1','--duo','nora','--run',label,'--only-period','0','--experiment219','F','--ablate','f']
        traceproc=None
        folder.mkdir()
        try:
            shutil.copyfile(proof,folder/'before.json')
            put(folder/'spec.json',dict(label=label,arm='F',build=231,period=0,kind='nora',args=args,ablate='f',at=now(),purpose='trace-only'))
            debit(folder)
            with (folder/'xctrace.log').open('xb') as log:
                with phone.launch(d,folder/'launch.log',args,150) as wait:
                    wait(r'^Duo231 selected=1$')
                    pid,sig=gate.app_pid(d)
                    put(folder/'target.json',dict(pid=pid,bundle=BUNDLE,executable_sha=sig,template='Metal System Trace',instrument='Metal GPU Counters',at=now(),duration=20))
                    traceproc=subprocess.Popen(['xcrun','xctrace','record','--device',u,'--attach',str(pid),'--template','Metal System Trace','--instrument','Metal GPU Counters','--time-limit','20s','--no-prompt','--output',str(folder/'arc.trace')],stdout=log,stderr=subprocess.STDOUT)
                    raw=wait(r'^Duo done rows=[1-9]\d* interrupted=false')
                    require('Duo aircraft=Arc07' in raw and 'SkyArc selected aircraft=Arc07' in raw,'aircraft')
                    phone.export(d,label,folder/'data')
                require(gate.thermal(folder) in (0,1),'thermal')
                rc=traceproc.wait(timeout=90)
            require(verify(folder/'after.json')==pair,'phone changed')
            identity=check(folder)
            schema=verify_trace(folder,rc,pid)
            require(bool(schema),'no Metal/GPU schemas')
            put(folder/'trace-only.json',dict(at=now(),returncode=rc,identity=identity,scored=False,hardware_claim=False,schemas=schema))
            print(now(),'TOC target verified',len(schema))
        except Exception as e:
            put(folder/'exception.json',dict(at=now(),reason=str(e)))
            raise
        finally:
            if traceproc is not None and traceproc.poll() is None:
                traceproc.terminate()
                try:traceproc.wait(timeout=12)
                except subprocess.TimeoutExpired:traceproc.kill();traceproc.wait()
            put(folder/'ended.json',dict(at=now(),epoch=time.time()))
            try:gate.thermal(folder)
            finally:put(P/'device'/(folder.name+'-seal.json'),dict(at=now(),files=tree(folder)))
if __name__=='__main__':single()
