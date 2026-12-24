"""CPU-only failure injection. Private synthetic fixtures, no client or device commands."""
import csv, json, os, subprocess, zlib, hashlib
import frames
from pathlib import Path
from dependencies import deps
from chain import REAL
import patch

HERE=Path(__file__).resolve().parent


def stub_files(out,label,mode,case):
    # Use only headers from frozen 221. All rows below are fabricated CPU test inputs.
    ref=patch.D/'frames/b221/images/nora01/01-A-d1q1/data'
    sums={}
    for key in ('nora','flight','route218'):
        name=key+'.csv'
        header=(ref/name).open().readline().strip()
        fields=header.split(',')
        with (out/name).open('x') as f:
            print(header,file=f)
            for serial in range(1,691):
                if (case=='truncated' and key=='flight' and serial==690) or (case=='allocation' and serial>=211):
                    continue
                row=dict.fromkeys(fields,'0')
                row.update(serial=str(serial),arm='VS',actual='VS',requested='VS',library_origin='A',
                           tris='1',batches='1',status='4',present_seen='1',displayed=str(int(serial>4)),
                           present_s=str(serial*10+4 if serial>4 else 0),gpu_start_s=str(serial*10+1),
                           gpu_end_s=str(serial*10+3),submit_s=str(serial*10),aircraft='CPU-fake')
                if serial==690 or (serial==135 and case=='async-gpu'):
                    if case=='async-gpu' and serial==135: row['status']='5'
                    if case=='lost-present': row.update(present_s='-1',present_seen='0',displayed='0')
                    if case=='no-gpu': row.update(gpu_start_s='0',gpu_end_s='0',status='0')
                    if case=='late': row.update(present_s='1')
                    if case=='in-flight': row.update(status='3')
                    if case=='bad-time': row.update(gpu_end_s='NaN')
                    if case=='bad-submit': row.update(submit_s='0')
                    if case=='bad-route': row.update(tris='2')
                    if case=='bad-serial' and key=='route218': row.update(serial='689')
                    if case=='mismatch' and key=='nora': row.update(id='9')
                    if case=='row-interrupt': row.update(interrupted='1')
                print(','.join(row[k] for k in fields),file=f)
        sums[name]=f'{zlib.crc32((out/name).read_bytes()):08x}'
    if case=='crc': sums['flight.csv']='00000000'
    if case!='missing-marker':
        (out/'nora219.json').write_text(json.dumps(dict(
            run='wrong' if case=='foreign-run' else label,mode=mode,rows=690,
            interrupted=case in ('allocation','interrupted'),files_crc32=sums,
            lab=dict(actual='VS',requested='VS'))))
    if case=='foreign': (out/'v1.frames.csv').write_text('do not replace')
    if case=='no-write': (out/'v1.frames.csv.part').mkdir()


def check(unit,render,rust):
    def part(text,start,end):
        one=text.index(start)
        return text[one:text.index(end,one)]
    i2=(REAL/'trial.rs').read_text()
    i2render=(REAL/'render.rs').read_text()
    hooks=part(i2,'    pub(super) fn submitting(', '\n}').replace('pub(super) ','').replace(
        'CommandBuffer>', 'Command>').replace('unsafe { CACurrentMediaTime() }','42.0')
    assert 'self.frames.len() == probe.submissions.len() + 1' in hooks
    assert 'let Some(tex) = self.picture.take() else {\n            return Ok(());' in i2
    chunks={
        "HANDOFF":part(render,"        // V1-219: ownership","        let fx ="),
        "DRAWABLE":part(render,"        let Some(drawable) = self.layer.next_drawable()", "        if let Some(t) = trial.as_mut()"),
        "SUBMIT":part(i2render,"        // I2-219 submission","        // Track only committed work"),
        "POSTCOMMIT":part(render,"        if let Some(t) = trial.as_mut().filter(|t| t.diagnostic) {\n            t.diagnostic_finished(cmd);","        if verify {"),
        "OBSERVE_FAILURE":part(i2,'                eprintln!("Duo capture allocation failed");','            };'),
        "MATCHED_PENDING":part(i2,'        let Some((time, in_flight)) = self.pending.take()','        let now = Instant::now();'),
        "I2_HOOKS":hooks
    }
    src=(HERE/'submission.rs').read_text()
    for name,body in chunks.items(): src=patch._once(src,'// '+name,body)
    body=(unit/'v219.rs').read_text()
    (unit/'v219.rs').write_text(body+'\n'+(HERE/'join221.rs').read_text())
    src=patch._once(src,"fn main() {", """fn main() {
        if let Some(dir)=std::env::var_os("CHECK_ARCHIVE") {
            v219::audit_archive(dir.into());
            return;
        }""")
    (unit/"submission.rs").write_text(src)
    subprocess.run([rust/"rustc","--edition=2021","submission.rs",*deps(),"-o","submit_test"],cwd=unit,check=True)
    (unit/'v219.rs').write_text(body)
    trial=unit/"Documents/SkyTrials"
    dirs=sorted((patch.D/'frames/b221/images/VS01').glob('*/data'))
    assert len(dirs)==2
    for directory in dirs:
        app=json.loads((directory/'nora219.json').read_text())
        done=json.loads((directory.parent/'complete.json').read_text())
        assert done['run']==app['run'] and app['build']=='221'
        assert app['run'].isalnum() or app['run'].replace('-','').isalnum()
        trial_dir=unit/'readback'/app['run']
        trial_dir.mkdir(parents=True)
        for name in ('v1.frames.csv','route218.csv','flight.csv','nora.csv','nora219.json'):
            data=(directory/name).read_bytes()
            assert hashlib.sha256(data).hexdigest()==done['hashes']['data/'+name]
            (trial_dir/name).write_bytes(data)
        summary=frames.check(frames.rows(directory/'v1.frames.csv',frames.HEADER),frames.rows(directory/'route218.csv'),'VS')
        trace=frames.rows(directory/'nora.csv')
        frames.callbacks(frames.rows(directory/'flight.csv'),trace)
        subprocess.run([unit/'submit_test'],cwd=unit,env=dict(os.environ,HOME=str(unit),CHECK_ARCHIVE=str(trial_dir)),check=True)
        print('221c VS historical I2 hash/CRC and callback join',directory.parent.name,summary,'seen but not displayed',sum(r['displayed']=='0' for r in trace),'mutated row 690 rejected PASS')
    def run(args,case,folder=None):
        env=dict(os.environ,HOME=str(unit),CASE=case,CASE_DIR=str(folder or unit))
        sub=subprocess.run([unit/"submit_test",*args.split()],cwd=unit,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        if sub.returncode: raise AssertionError((case,args,sub.stdout))
        return sub.stdout
    cases='ok early extra none interrupted row-interrupt missing-marker foreign-run bad-serial bad-route mismatch truncated crc async-gpu no-gpu in-flight lost-present late bad-time bad-submit foreign no-write'.split()
    for mode in ("nora-stages","nora-photos"):
        for case in cases+(['allocation','photo-error'] if mode=='nora-photos' else ['stage-error']):
            label='CPU-test-'+mode+'-'+case
            out=trial/label
            out.mkdir(parents=True)
            args='--duo '+mode+' --run '+label+' --experiment219 VS'
            stub_files(out,label,mode,case)
            result=run(args,case,out)
            path=out/'v1.frames.csv'
            if case=='ok':
                with path.open() as f: rows=list(csv.DictReader(f))
                assert [r['serial'] for r in rows]==list(map(str,range(1,691)))
                assert all(r['valid']=='1' and r['arm']=='VS' for r in rows)
            elif case=='foreign': assert path.read_text()=='do not replace'
            else: assert not path.exists(),case
            print('CPU synthetic',mode,case,'PASS',result.strip()[:95])
    fresh=trial/"Fresh"
    fresh.mkdir()
    for vals in ["--run Fresh --run Fresh","--run Fresh --duo nora-photos","--run","--run ../unsafe","--run "+"a"*49,"--run --run Fresh",""]:
        run("--duo nora-stages "+vals,"invalid")
    for mode in ['nora-photos','nora-stages','nora']:
        run("--duo "+mode+" --experiment219 V","plan")
    run("--duo nora --experiment219 VS","badrow")
    assert not list(fresh.iterdir())
    print("Three V invalidations before drawable, VS live bad receipt, seven malformed selectors rejected PASS")
