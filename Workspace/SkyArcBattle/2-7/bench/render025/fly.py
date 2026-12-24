"""Full route samples at 30 Hz simulation ticks, never infer display times."""
from run import D,digest,T
import os,sys,fcntl,subprocess,json,csv
def launch(spec):
    label,ids=spec.split(':')
    assert label.isalnum()
    ids=list(map(int,ids.split(',')))
    assert ids and all(1<=x<=56 for x in ids)
    exe=D/'replay5'
    job=D/('city_flight' if ids==[20,21] else 'checked_flight')/label
    job.mkdir(parents=True)
    env={k:v for k,v in os.environ.items() if not k.startswith(('SKYARC_','M211_'))}
    src=D/'proof/M03stable'
    meta={'order':label,'ids':ids,'source':digest(src/'hardware.metal'),'binary':digest(exe)}
    (job/'inputs.json').write_text(json.dumps(meta))
    print('start',label,flush=True)
    for i,arm in enumerate(label):
        assert arm in 'AB'
        dst=job/f'{i}{arm}'
        dst.mkdir()
        env.update(TMPDIR=str(T),SKYARC_MOBILE_BUDGET='1',M211_SRC=str(src),M211_DST=str(dst),M211_QUALITY='2',M211_IDS=','.join(map(str,ids)),M211_MODE='stream',M211_FLIGHT=arm,M211_SEA='1')
        with (dst/'log').open('w') as log:
            subprocess.run([exe,'apple::review::flight_211','--exact','--ignored','--nocapture','--test-threads=1'],env=env,cwd=D/'lab/graphics',stdout=log,stderr=subprocess.STDOUT,check=True)
        rows=list(csv.DictReader((dst/'raw.csv').open()))
        assert all(r['arm']==arm and r['lib']=='hardware' and r['quality']=='2' and float(r['gpu_ms'])>0 and int(r['serial'])==n+1 for n,r in enumerate(rows))
        assert {int(r['id']) for r in rows}==set(ids)
        print('done',label,i,arm,len(rows),flush=True)
    (job/'ok').touch()
with (D/'serial.lock').open('a') as lock:
    for spec in sys.argv[1:]:
        fcntl.flock(lock,fcntl.LOCK_EX)
        launch(spec)
        fcntl.flock(lock,fcntl.LOCK_UN)
