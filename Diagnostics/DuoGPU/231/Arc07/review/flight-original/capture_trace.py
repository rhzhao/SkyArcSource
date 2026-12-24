"""231 non-timing, single app only. One launch deducted. Read individual timestamps separately."""
from collect import *
import ready
def single():
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require(ready.ready(),'preflight')
        b=prov.current()
        require(b==231 and (P/'device/trace-decision.md').exists(),'trace not scheduled')
        tries=sorted((P/'device').glob('start-*.json'))
        ids=[load(x)['name']for x in tries]
        require(len(tries)<19 and len(tries)>=6 and not any('trace' in x for x in ids),'reserve reset')
        require([load(P/'runs'/k/'spec.json')['ablate'] for k in ids if (P/'runs'/k/'record.json').exists()][:6]==list(ABLATE[1:7]),'six not finished')
        gate=load(prov.snap(b)/'allow.json')
        require(load(P/'device'/f'installed-{b}.json')['review']==sha(prov.snap(b)/'allow.json') and all(sha(P/p)==h for p,h in gate['tools'].items()),'review changed')
        name=f'{len(tries)+1:02d}-trace'
        folder=P/'runs'/name;folder.mkdir()
        pair=verify(folder/'before.json')
        d,u=host()['select_device'](tool('list','devices')['devices'])
        require(pair[0]==d and digest((d+u).encode())==load(BEFORE)['duo'],'wrong device')
        label='ArcF231-F-'+stamp();args=['--quality','1','--duo','nora','--run',label,'--only-period','0','--experiment219','F','--ablate','f']
        put(folder/'spec.json',dict(label=label,arm='F',build=b,period=0,kind='nora',args=args,ablate='f',at=now(),purpose='trace-only'))
        debit(folder)
        traceproc=None
        try:
            with (folder/'xctrace.log').open('xb') as log:
                with phone.launch(d,folder/'launch.log',args,150) as wait:
                    wait(r'^Duo231 selected=1$')
                    ps=tool('device','info','processes','--device',d)['runningProcesses']
                    apps=[x for x in ps if str(x['executable']).rsplit('/',1)[-1]=='SkyArcApple' and '.app/' in x['executable']]
                    require(len(apps)==1,'single app PID required')
                    pid=int(apps[0]['processIdentifier']); require(pid>1,'PID')
                    put(folder/'target.json',dict(pid=pid,bundle=BUNDLE,template='Metal System Trace',instrument='Metal GPU Counters',at=now(),duration=24))
                    traceproc=subprocess.Popen(['xcrun','xctrace','record','--device',u,'--attach',str(pid),'--template','Metal System Trace','--instrument','Metal GPU Counters','--time-limit','24s','--no-prompt','--output',str(folder/'arc.trace')],stdout=log,stderr=subprocess.STDOUT)
                    raw=wait(r'^Duo done rows=[1-9]\d* interrupted=false')
                    require('Duo aircraft=Arc07' in raw and 'SkyArc selected aircraft=Arc07' in raw,'wrong aircraft')
                    phone.export(d,label,folder/'data')
                    rc=traceproc.wait(timeout=95)
            require(verify(folder/'after.json')==pair,'phone changed')
            identity=check(folder)
            if max(identity['heat'])>=3:(P/'device/CRITICAL').touch()
            put(folder/'trace-only.json',dict(at=now(),returncode=rc,identity=identity,scored=False,log=sha(folder/'xctrace.log')))
            print(now(),'trace returncode',rc,'flight',identity)
        except Exception as e:
            put(folder/'exception.json',dict(at=now(),reason=str(e)))
            raise
        finally:
            if traceproc is not None and traceproc.poll() is None:
                traceproc.terminate()
                try: traceproc.wait(timeout=20)
                except subprocess.TimeoutExpired:traceproc.kill();traceproc.wait()
            put(folder/'ended.json',dict(at=now(),epoch=time.time()))
if __name__=='__main__':single()
