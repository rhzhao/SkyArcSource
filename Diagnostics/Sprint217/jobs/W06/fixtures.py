"""Independent synthetic records. No measured values from the app."""
from pathlib import Path
import csv, json, subprocess, sys
here=Path(__file__).resolve().parent
def fixture(nora):
    a,b,c=[],[],[]
    rid='fixture-Nora' if nora else 'fixture-28'
    for j,t in enumerate(range(-60,630 if nora else 360)):
        common=dict(run_id=rid,serial=j+1,pending=0)
        raw=dict(**common,advance_seq=j,encode_ms=1,gpu_ms=10,heat=0,quality=2,lib='hardware')
        if nora:
            i='01' if t<207 else '02' if t<347 else '03' if t<461 else '04'
            raw.update(id=i,t=t/30,period=1,gear=0,proof=0,frame=t,x=t,y=20,z=30,cx=t-1,cy=21,cz=29)
            c.append(dict(run_id=rid,id=i,repeat=j+1,stage='Survey and flight',v_ms=1,f_ms=4))
        else:
            raw.update(id='28',ms=round(t*1000/30),weather=0,vis=0,rep=0,slot=0,frame=0,arm='A',sea=0)
        a.append(raw)
        b.append(dict(**common,seq=j,t_ms=j*15,settle=0,steps=1,advance_us=100,wait_us=1,gen_worker=0,gen_worker_us=0,gen_inline=0,stale=0,stale_gen_us=0,uploads=0,upload_us=0,upload_charged_bytes=0,upload_failed=0,upload_skipped=0,evicted=0,evicted_bytes=0,requested=0,jobs_in_flight=0,active=0,charged_bytes=0,limit_bytes=117440512,stopped=0))
    meta=dict(run_id=rid,spec='A:1:2:stages:fixture' if nora else 'AA:stream:2:28:fixture',flight_arm='A',left_sea=0,right_sea=0)
    return a,b,c,meta

def run(name,nora=False,mutate=None,reason=None):
    d=here/'fixtures'/name
    d.mkdir(parents=True,exist_ok=True)
    a,b,c,meta=fixture(nora)
    if mutate: mutate(a,b,c,meta)
    for filename,rows in [('raw',a),('stream',b),('stages',c)]:
        if rows:
            with (d/(filename+'.csv')).open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=rows[0].keys())
                w.writeheader()
                w.writerows(rows)
    (d/('run.json' if nora else 'inputs.json')).write_text(json.dumps(meta))
    (d/'ok').write_text('fixture')
    p=subprocess.run([sys.executable,'-B',str(here/'join.py'),str(d)],capture_output=True,text=True)
    if reason:
        if p.returncode!=1 or p.stdout or 'REJECT '+reason not in p.stderr:
            raise RuntimeError(name+' '+p.stderr)
    else:
        out=[json.loads(x) for x in p.stdout.splitlines()]
        if p.returncode or len(out)!=len(a) or any(r['tick30']!=k-60 or r['stream']['seq']!=str(k) for k,r in enumerate(out)):
            raise RuntimeError(name+' '+p.stderr)
        if not nora:
            window=[i for i in out if 234<=i['tick30']<=273]
            if len(window)!=40: raise RuntimeError(name)
            (here/'example-28.jsonl').write_text(''.join(json.dumps(i)+'\n' for i in window))
    print(name,p.stderr.strip().replace('\n',' / '))
run('ok28')
run('okNora',True)
run('gap',False,lambda a,b,c,m:b.pop(294),'lengths')
run('bothTruncated',False,lambda a,b,c,m:(a.pop(),b.pop()),'lengths')
run('duplicate',False,lambda a,b,c,m:b[295].update(seq=294),'seq gap')
run('sameLengthShift',False,lambda a,b,c,m:[s.update(serial=(i+1)%len(b)+1) for i,s in enumerate(b)],'unbound/mismatched')
run('foreignRun',False,lambda a,b,c,m:[s.update(run_id='other') for s in b],'unbound/mismatched')
run('noKey',False,lambda a,b,c,m:[s.pop('serial') for s in b],'unbound/mismatched')
run('pending',False,lambda a,b,c,m:a[296].update(pending=1),'pending mismatch')
run('settle',False,lambda a,b,c,m:b[0].update(settle=1),'not continuous')
run('wrongClock',False,lambda a,b,c,m:b[110].update(t_ms=1620),'serial GPU bound')
run('wrongPose',False,lambda a,b,c,m:a[295].update(ms=7800),'replay pose')
run('wrongMarker',True,lambda a,b,c,m:a[267].update(id='01'),'stage ID')
run('duplicateStage',True,lambda a,b,c,m:c.append(c[1]),'duplicate stage')
run('unboundStage',True,lambda a,b,c,m:c[1].update(run_id='other'),'unbound stage')
