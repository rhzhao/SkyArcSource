"""Run with python3 -B selftest.py. No app launch, renderer, device or build."""
import argparse
import csv
import hashlib
import io
import json
import re
import runpy
import subprocess
import unittest
import zlib
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch as mock
import patch

HERE = Path(__file__).resolve().parent
ARCHIVE = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/duo-now/runs')
S = patch.D/'baseline/src218'
FMT = '/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustfmt'
N = runpy.run_path(str(HERE/'duo-nora.py'))
M = runpy.run_path(str(HERE/'duo-meter-export.py'))
A1 = {s.split()[1]:s.split()[0] for s in (patch.D/'baseline/A1.sha256').read_text().splitlines()}


def csv_bytes(rows, keys=None):
    text=io.StringIO()
    w=csv.DictWriter(text,keys or list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    return text.getvalue().encode()


@contextmanager
def memory(files):
    with mock.object(Path,'open',lambda p,*a,**kw:io.StringIO(files[p.name].decode())), \
         mock.object(Path,'read_bytes',lambda p:files[p.name]), \
         mock.object(Path,'read_text',lambda p,*a,**kw:files[p.name].decode()), \
         mock.object(Path,'exists',lambda p:p.name in files), \
         mock.object(Path,'is_file',lambda p:p.name in files), \
         mock.object(Path,'glob',lambda p,g:[p/k for k in files if k.endswith('.png')]):
        yield


def fixture(mode='nora',period=1,q=1,arm='A'):
    root = ARCHIVE/('dSE11' if mode=='nora' else 'dSta11')/'data'
    f,t,x=[N['read'](root/name) for name in ('flight.csv','nora.csv','route218.csv')]
    lib=1 if q==2 else period+2
    origin='A' if arm in ('A','V','VS','VO') else arm
    key=('','hardware','daylight','clear_dusk')[lib]
    sha=A1[key+'.metal'] if origin=='A' else 'f'*64
    labs={k:dict(id=i,loaded=True,note='',origin='A' if i==0 else origin,
                 sha256=A1[k+'.metal'] if i==0 or origin=='A' else 'f'*64)
          for i,k in enumerate(N['LIBS'])}
    lab=dict(schema=1,actual=arm,requested=arm,libs=labs,post=A1['post.metal'],resources='a'*16,
             rt='name="Fixture" chip=unverified apple9=true rt=true rt_render=true requested=true active=true')
    meta=dict(run='fixture',mode=mode,arm=arm,quality=q,period=period,build=219,
              model='Arc07',ids=N['LABELS'],weather=0)
    app=dict(schema=1,run='fixture',mode=mode,selectors=1,quality=q,period=period,build='219',
             model='iPhone19,4',os='fixture',gpu='Fixture',lab=lab,rows=len(f),recovery=False,
             startup_ms=3,end_footprint_bytes=1000,process_peak_bytes=2000)
    for i,(r,v,w) in enumerate(zip(f,t,x)):
        if float(r['t'])>=17.55:
            r.update(id='05',scene='Nora-05 高楼越顶')
            v['id']='05'
        r.update(period=str(period),quality=str(q),fx=str(int(q==1)),w=str(N['SIZES'][q][0]),
                 h=str(N['SIZES'][q][1]),thermal='1')
        v.update(shot=str(int(mode=='nora-photos' and i-60 in N['SHOTS'])),
                 submit_s=f"{float(r['gpu_start_s'])-.001:.8f}",in_flight='2',
                 battery_state='2',footprint_bytes='1000',process_peak_bytes='2000',
                 vm_age_ms='42',present_seen='1')
        w.update(arm=arm,library=str(lib),actual=arm,requested=arm,library_sha256=sha,
                 resources=lab['resources'],library_origin=origin)
        if arm in ('V','VS','VO'):
            w.update(batches='2',tris='8')
    tables={'flight.csv':f,'nora.csv':t,'route218.csv':x}
    if mode=='nora-stages':
        st=N['read'](root/'stages.csv')
        for r in st:
            r['id']=f[int(r['repeat'])-1]['id']
        tables['stages.csv']=st
    return meta,app,tables


def virtual(meta,app,tables):
    files={k:csv_bytes(v) for k,v in tables.items()}
    if app['mode']=='nora-photos':
        # File markers only. No proxy photo is generated, renumbered or saved.
        files.update({'Nora-'+n+'.png':n.encode() for n in N['LABELS']})
    app['files_crc32']={k:f'{zlib.crc32(data):08x}' for k,data in files.items()}
    files['run.json']=json.dumps(meta).encode()
    files['nora219.json']=json.dumps(app).encode()
    return files


def validate(fixture,**opts):
    with memory(virtual(*fixture)):
        return N['validate'](HERE,**opts)


class Offline(unittest.TestCase):
    def test_anchors_and_parsers(self):
        for path in (*patch.FILES,patch.RENDER):
            old=(S/path).read_text() if path!=patch.METER else None
            src=patch.transform(path,old)
            if old is not None:
                with self.assertRaises(ValueError):
                    patch.transform(path,src)
            if path.endswith('.rs'):
                subprocess.run([FMT,'--edition','2021','--emit','stdout'],input=src,text=True,
                               stdout=subprocess.DEVNULL,check=True)
            else:
                compile(src,path,'exec')
            if path==patch.ROUTE:
                self.assertIn('150, 264, 429, 504, 549',src)
                self.assertEqual(src[src.index('pub fn frame_time'):],old[old.index('pub fn frame_time'):])
            elif path==patch.TRIAL:
                self.assertIn('Nora-{:02}.png',src)
                self.assertIn('nora219.json',src)
            elif path==patch.RENDER:
                self.assertRegex(src,r'cmd.present_drawable\(drawable\);[^;]*t.submitting\(&self.submitted\);\s*}\s*cmd.commit\(\);')
                self.assertEqual(src.count('cmd.commit()'),old.count('cmd.commit()'))
            print(path,hashlib.sha256(src.encode()).hexdigest())
        with self.assertRaises(ValueError):
            patch.apply(HERE)
        with self.assertRaises(ValueError):
            patch.apply_hooks(S)

    def test_peer_hooks(self):
        peer=runpy.run_path(str(HERE.parent/'I1/patch.py'))
        code=patch.transform(patch.RENDER,(S/patch.RENDER).read_text())
        peer['frozen']('render.rs',(S/patch.RENDER).read_text())
        combined=peer['transform']('render.rs',code)
        self.assertEqual(peer['transform']('render.rs',combined,True),code)
        self.assertEqual(combined.count('t.submitting(&self.submitted);'),1)
        subprocess.run([FMT,'--edition','2021','--emit','stdout'],input=combined,text=True,
                       stdout=subprocess.DEVNULL,check=True)
        api=(HERE.parent/'C03/src/lab218_tail.rs').read_text()
        for name in ('requested','actual','lib_sha','resources','lib_origin','meta_json'):
            self.assertIn('fn '+name+'(',api)
        print('Shared render hook round trip OK, C03 symbols present')

    def test_original_route(self):
        n=0
        for path in sorted(ARCHIVE.glob('*/data/nora.csv')):
            for r,t in zip(N['read'](path.parent/'flight.csv'),N['read'](path)):
                r.update(t)
                N['clock_pose'](r,float(r['t']))
                n+=1
        print('Archived pose checks:',n)
        self.assertGreater(n,15000)

    def test_matrix(self):
        old=json.loads((ARCHIVE/'dSE11/metrics.json').read_text())['all']
        for p in (0,1):
            for q in (1,2):
                for mode in N['MODES']:
                    with self.subTest(period=p,quality=q,mode=mode):
                        with mock.dict(N['validate'].__globals__,verify_photo=lambda path,size:path.name):
                            result=validate(fixture(mode,p,q))
                        self.assertEqual(result['size'],N['SIZES'][q])
                        if mode=='nora':
                            for k in ('fps','p95_ms','p99_ms','frames'):
                                self.assertEqual(old[k],result['all'][k])
                            self.assertEqual(old['worst_second']['frames'],len(result['all']['worst_second']['serials']))
                            self.assertEqual(len(result['usable_windows']),6)
                        elif mode=='nora-stages':
                            self.assertEqual(list(result['markers']),N['LABELS'])
                        else:
                            self.assertEqual(list(result['photos']),[f'Nora-{i:02}.png' for i in range(1,6)])

    def test_arm_and_failures(self):
        for arm in N['ARMS']:
            mode='nora' if arm!='GP' else 'nora-stages'
            self.assertEqual(validate(fixture(mode,0,2,arm))['arm'],arm)
        case=fixture()
        for name,field,val in [('flight','period','0'),('flight','rt','0'),('flight','fx','0'),
                                ('flight','quality','2'),('flight','w','1537'),('flight','out_w','2852'),
                                ('flight','low_power','1'),('flight','gpu_start_s','nan'),
                                ('flight','present_s','0'),('flight','status','5'),('flight','thermal','9'),
                                ('flight','x','0'),('flight','speed','0'),('flight','interrupted','1'),
                                ('nora','serial','4'),('nora','shot','1'),('nora','in_flight','4'),
                                ('nora','submit_s','0'),('nora','battery_state','8'),('nora','cx','0'),
                                ('nora','throttle','0.6'),('nora','gear','1'),('nora','present_seen','0'),
                                ('nora','footprint_bytes','0'),('route218','library','1'),
                                ('route218','requested','G'),('route218','resources','0'*16),
                                ('route218','library_sha256','1'*64),('route218','actual','A*')]:
            with self.subTest(field=field):
                with mock.dict(case[2][name+'.csv'][200],{field:val}):
                    with self.assertRaises(ValueError):
                        validate(case)
        for opts in [dict(period=0),dict(quality=2),dict(build=220),dict(arm='F')]:
            with self.assertRaises(ValueError):
                validate(case,**opts)
        with mock.dict(case[1]['lab'],actual='A*'):
            with self.assertRaises(ValueError):
                validate(case)
        with mock.dict(case[1],selectors=2):
            with self.assertRaises(ValueError):
                validate(case)
        with self.assertRaises(ValueError):
            validate(fixture('nora',0,2,'GP'))
        with mock.dict(case[2]['nora.csv'][200],battery_state='1'):
            self.assertEqual(validate(case)['usable_windows'],[])
        with mock.dict(case[2]['flight.csv'][200],thermal='2'):
            self.assertIn('thermal change',validate(case)['exclude'])
        files=virtual(*case)
        files['flight.csv']+=b'\n'
        with memory(files),self.assertRaisesRegex(ValueError,'Mixed or damaged'):
            N['validate'](HERE)
        st=fixture('nora-stages')
        st[2]['stages.csv'].append(st[2]['stages.csv'][0])
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            validate(st)
        self.assertEqual(N['window']([],618)['missing'],list(range(10)))

    def test_modern_and_partial(self):
        meta,app,tables=fixture(arm='F')
        meta['build']=220
        app.update(build='220',interrupted=False,end_thermal=1,end_battery_state=2,end_low_power=0)
        lab=app['lab']
        lab.update(actual='F*',partial='missing')
        for row in tables['route218.csv']:
            row['actual']='F*'
        for i in [1,2,4,5]:
            lab['libs'][N['LIBS'][i]].update(note='missing',origin='A',sha256=N['BASE'][i])
        lab['seal']=N['generation'](lab)
        result=validate((meta,app,tables))
        self.assertEqual(result['actual'],'F*')
        self.assertEqual(result['windows']['exit']['start_s'],19.6)
        self.assertIn('port_to_dome',result['segments'])
        self.assertEqual(result['targets']['old_town_fps']['target'],45)
        for key,changes in [('hardware',dict(note='compile')),('hardware',dict(note='')),
                ('hardware',dict(sha256='e'*64)),('clear_dusk',dict(note='missing')),
                ('clear_dusk',dict(origin='A')),('clear_dusk',dict(sha256=N['BASE'][3]))]:
            with mock.dict(lab['libs'][key],changes),mock.dict(lab,seal=N['generation'](lab)):
                with self.assertRaises(ValueError):
                    validate((meta,app,tables))
        with mock.dict(lab,seal='0'*16),self.assertRaises(ValueError):
            validate((meta,app,tables))
        with mock.dict(app,interrupted=True),self.assertRaises(ValueError):
            validate((meta,app,tables))
        with mock.dict(tables['route218.csv'][200],actual='F'),self.assertRaises(ValueError):
            validate((meta,app,tables))

    def test_v2_queued_and_displayed(self):
        case=meta,app,tables=fixture()
        meta['build']=221
        app.update(build='221',interrupted=False,end_thermal=1,end_battery_state=2,end_low_power=0)
        lab=app['lab']
        lab.update(partial='',seal_version=2,content='1'*16)
        lab['seal']=N['generation'](lab)
        for r,t in zip(tables['flight.csv'],tables['nora.csv']):
            t.update(displayed=str(int(float(r['present_s'])>0)),in_flight='3')
        res=validate(case,content=lab['content'])
        self.assertEqual(res['displayed'],sum(float(row['present_s'])>0 for row in tables['flight.csv']))
        self.assertEqual(res['zero_present']+res['displayed']+res['missing_callbacks'],len(tables['flight.csv']))
        initial_zeros=sum(float(row['present_s'])==0 for row in tables['flight.csv'][1:])
        self.assertEqual(res['vm_age_max_ms'],42)
        with self.assertRaises(ValueError):
            validate(case,content='2'*16)
        with mock.dict(lab,content='2'*16),self.assertRaises(ValueError):
            validate(case)
        for i in (0,len(tables['flight.csv'])-1):
            for shown,seen in [('0','1'),('-1','0')]:
                with mock.dict(tables['flight.csv'][i],present_s=shown),mock.dict(
                        tables['nora.csv'][i],present_seen=seen,displayed='0'):
                    if i==0:
                        result=validate(case)
                        self.assertEqual(result['zero_present'],initial_zeros+int(shown=='0'))
                        self.assertEqual(result['missing_callbacks'],int(shown=='-1'))
                    else:
                        with self.assertRaises(ValueError):
                            validate(case)
        with mock.dict(tables['nora.csv'][100],displayed='0'),self.assertRaises(ValueError):
            validate(case)
        with mock.dict(tables['nora.csv'][100],in_flight='4'),self.assertRaises(ValueError):
            validate(case)

    def test_drift_guard(self):
        lab=dict(content='a'*16,seal_version=2)
        device=dict(thermal0=0,thermal1=0,app_libraries=lab,rt=True)
        sample=dict(block='alu',block_n=262144,thermal0=0,thermal1=0,valid=False,ordinal=0,errors=0)
        warm=dict(sample,role='warmup',command=1)
        probe=dict(sample,role='dvfs_settle',command=2,test='writes',n=262144)
        before=dict(sample,role='before',command=3)
        seal=dict(lab,seal=['1'*16]*2)
        checks=dict(drift_version=3,dvfs_guard=True,settle_samples=[probe],samples=[warm,before],tests=[],
                submitted=3,completed=3,drift=False,mode='quick',status='passed',recovery_requested=False,content_bound=True,
                backgrounded=False,missing_callback=None,metal_error=None,metadata_stable=True,recovery_seal=seal,
                seal_before='1'*16,seal_after='1'*16)
        check=M['check_drift_v3']
        self.assertTrue(check(device,checks))
        for changes in [dict(thermal0=1,thermal1=1),dict(command=1),dict(ordinal=4),dict(valid=True),dict(test='alu')]:
            with mock.dict(probe,changes),self.assertRaises(ValueError):
                check(device,checks)
        for changes in [dict(recovery_requested=True),dict(mode='fail'),dict(dvfs_guard=False)]:
            with mock.dict(checks,changes),self.assertRaises(ValueError):
                check(device,checks)
        for changes in [dict(backgrounded=True),dict(metal_error={'code':7}),dict(missing_callback={'command':3})]:
            with mock.dict(checks,changes):
                self.assertFalse(check(device,checks))

    def test_recovery(self):
        meta,app,tables=fixture()
        lab=app['lab']
        lab.update(partial='',seal=N['generation'](lab))
        meta.update(build=220,run='fixture-nora',recovery=True)
        app.update(build='220',interrupted=False,end_thermal=1,end_battery_state=2,end_low_power=0,
             run='fixture-nora',recovery=True)
        h=app['meter_handoff']=dict(run='fixture',build='220',app_libraries=lab,mode='cancel',status='cancelled',
             reason='auto-cancel',submitted=7,completed=7,live=0,retired=True,recovery_safe=True,
             seal_before=lab['seal'],seal_after=lab['seal'])
        self.assertEqual(validate((meta,app,tables))['usable_windows'],[])
        for k,v in [('run','other'),('completed',6),('retired',False),('live',2),('seal_before','1'*16)]:
            with mock.dict(h,{k:v}),self.assertRaises(ValueError):
                validate((meta,app,tables))

    def test_219_exports(self):
        root=patch.D/'frames/b219/meter'
        for directory in ['quick01','quick02','full01','full02','fail01','cancel01','cancelRecovery']:
            result=M['validate'](root/directory/'data')
            self.assertTrue(result['expected'])
            print(directory,*(result[k] for k in ('build','status','valid','drift','submitted','completed')))
        result=N['validate'](root/'cancelRecovery/recovered')
        self.assertEqual(result['rows'],969)
        self.assertEqual(result['usable_windows'],[])
        print('219 recovery raw rows',result['rows'],'exclude',result['exclude'])
        checks=json.loads((root/'full01/data/checks.json').read_text())
        seen={(x['test'],x['n']) for x in checks['tests']}
        for label in ('checkTraceCoherent','checkTraceSpread'):
            row=next(t for t in checks['tests'] if t['test']==label)
            with mock.dict(row,checks=1),self.assertRaises(ValueError):
                M['passed_samples'](checks,seen)
            for role in ('before','check','after'):
                items=[s for s in checks['samples'] if not(s['block']==label and s['role']==role)]
                with mock.dict(checks,samples=items),self.assertRaises(ValueError):
                    M['passed_samples'](checks,seen)

    def test_parse_and_hooks(self):
        trial=patch.trial((S/patch.TRIAL).read_text())
        self.assertIn('!v.starts_with("--")',trial)
        self.assertEqual(trial.count('r.stamp.lock().unwrap()'),1)
        pre=trial.split('pub(super) fn submitting(')[1].split('pub(super) fn committed219')[0]
        for key in ['msg_send','memory219','status()', 'Instant::now','Vec::']:
            self.assertNotIn(key,pre)
        self.assertIn('self.frames.len() == probe.submissions.len() + 1',pre)
        self.assertIn('interrupted && e.kind() == io::ErrorKind::NotFound',trial)
        self.assertIn('pending.take()',trial)
        self.assertIn('pending.len() + 1',pre)
        self.assertNotIn('fetch_sub(',trial)
        self.assertNotIn('fetch_add(',trial)
        self.assertIn('t.committed219();',patch.render((S/patch.RENDER).read_text()))
        self.assertIn('zip(&stamps)',trial)
        self.assertIn('&self.frames, &stamps',trial)

    def test_png_format(self):
        first=ARCHIVE/'testD11/data/01.png'
        self.assertEqual(N['verify_photo'](first,(2853,2007)),hashlib.sha256(first.read_bytes()).hexdigest())
        with self.assertRaises(ValueError):
            N['verify_photo'](first,(1536,1081))
        with memory({'01.png':first.read_bytes()[:-20]}),self.assertRaises(ValueError):
            N['verify_photo'](first,(2853,2007))

    def test_launch_and_copy_argv_only(self):
        flight=patch.transform(patch.FLIGHT,(S/patch.FLIGHT).read_text())
        context=dict(__file__=str(HERE/'duo-flight.py'),__name__='only_mock')
        exec(compile(flight,'duo-flight.py','exec'),context)
        opts=argparse.Namespace(mode='nora',period=0,arm='G',quality=2,shot=None,
                                full_mirror=False,photo_weather=0,mist_test=None)
        with mock.object(Path,'open',side_effect=lambda *a,**kw:io.BytesIO()), \
             mock.object(Path,'read_text',return_value='Duo done rows=808 interrupted=false'), \
             mock.object(subprocess,'Popen') as start,mock.object(subprocess,'run') as copy, \
             mock('builtins.print'):
            context['record']('fake',HERE,'test',opts)
            args=start.call_args[0][0]
            for flag,value in [('--only-period','0'),('--quality','2'),('--experiment219','G')]:
                self.assertEqual(args[args.index(flag)+1],value)
            self.assertEqual(copy.call_count,1)
            opts.mode='nora-photos'
            opts.motion219='489-518'
            context['record']('fake',HERE,'test',opts)
            args=start.call_args[0][0]
            self.assertEqual(args[args.index('--motion219')+1],'489-518')
            opts.arm='GP'
            with self.assertRaises(ValueError):
                context['record']('fake',HERE,'test',opts)
        with mock.object(subprocess,'run') as copy,mock.object(Path,'is_file',return_value=True):
            for name in M['FILES']:
                M['copy_one']('fake','run',name,HERE/'tmp')
            self.assertEqual([a[0][0][a[0][0].index('--source')+1] for a in copy.call_args_list],
                             ['Documents/SkyTrials/run/'+s for s in M['FILES']])
            with self.assertRaises(ValueError):
                M['copy_one']('fake','../run','checks.json',HERE/'tmp')

    def test_interrupted_host_waits_for_flush(self):
        src=patch.transform(patch.FLIGHT,(S/patch.FLIGHT).read_text())
        ctx=dict(__file__=str(HERE/'duo-flight.py'),__name__='only_mock')
        exec(compile(src,'duo-flight.py','exec'),ctx)
        opts=argparse.Namespace(mode='nora-photos',period=1,arm='A',quality=1,shot=None,
                                full_mirror=False,photo_weather=0,mist_test=None)
        for first in ['Duo photo error io','Duo capture allocation failed']:
            with mock.object(Path,'open',side_effect=lambda *a,**kw:io.BytesIO()),mock.object(Path,'read_text',
                 side_effect=[first,first+'\nDuo done rows=210 interrupted=true']) as read, \
                 mock.object(subprocess,'Popen') as start,mock.object(subprocess,'run') as copy, \
                 mock('time.sleep'),mock('builtins.print'):
                start.return_value.poll.return_value=None
                ctx['record']('fake',HERE,'interrupted',opts)
                self.assertEqual(read.call_count,2)
                self.assertEqual(copy.call_count,1)

    def test_meter_exports(self):
        for mode in ('quick','full','cancel','fail'):
            status={'cancel':'cancelled','fail':'failed'}.get(mode,'passed')
            base=dict(schema=1,mode=mode,status=status,run='fixture',build='219',
                      cancelled=mode=='cancel',library_sha256='a'*64)
            device=dict(base,model='iPhone19,4',os='fixture',gpu='fixture',thermal0=1,thermal1=1,
                        peak_bytes=100,compile_ms=1,warmup_ms=1,rt=True)
            rows=[]
            samples=[]
            tests=[]
            if status=='passed':
                plan=[('empty',0),('nop1',1),('nop',262144),('alu',262144),('writes',262144)]
                plan+=[(k,262144) for k in ('anyCoherent','closestCoherent','narrowCoherent')]
                for size in ((65536,262144,4194304) if mode=='full' else (262144,)):
                    plan+=[(k,size) for k in ('contiguous','scattered','texlin','texrand')]
                if mode=='full':
                    plan+=[(k,262144) for k in ('anySpread','closestSpread','narrowSpread',
                           'checkTraceCoherent','checkTraceSpread','repeatWrites')]
                for label,n in plan:
                    total=16 if label=='repeatWrites' else 8 if mode=='full' else 4
                    if label.startswith('checkTrace'):
                        total=0
                    row=dict(test=label,n=n,loops=256 if label=='alu' else 1,valid=total,
                             gpu_median_ms=1 if total else None,gpu_p95_ms=1 if total else None,
                             hits=131072 if label in M['STANDARD'] else 0,errors=0,thermal0=1,
                             thermal1=1,peak_bytes=100,drift=False)
                    row['checks']=2 if label.startswith('checkTrace') else 0
                    tests.append(row)
                    rows.append(dict(row,run='fixture',mode=mode,drift='false',cancelled='false'))
                    for role,count in [('warmup',1),('before',3),('sample',total),('check',row['checks']),('after',3)]:
                        ref=role in ('before','after')
                        samples.extend(dict(role=role,valid=role=='sample',errors=0,gpu_ms=1,
                                            test='writes' if ref else label,n=262144 if ref else n,
                                            block=label,block_n=n,hits=row['hits'],ordinal=j) for j in range(count))
            checks=dict(base,valid=sum(s['valid'] for s in samples),tests=tests,samples=samples,drift=False,errors=int(mode=='fail'),
                        submitted=1+len(samples),completed=1+len(samples),injected=mode=='fail',
                        resources=dict(live=0),reason=dict(fail='injected writes',cancel='auto-cancel').get(mode,'ok'))
            files={'meter.csv':csv_bytes([{k:r[k] for k in M['FIELDS']} for r in rows],M['FIELDS']),'device.json':json.dumps(device).encode(),
                   'checks.json':json.dumps(checks).encode()}
            with memory(files):
                self.assertTrue(M['validate'](HERE,'fixture',219,mode)['expected'])
                with self.assertRaises(ValueError):
                    M['validate'](HERE,'wrong',219)
                files['device.json']=json.dumps(dict(device,run='other')).encode()
                with self.assertRaises(ValueError):
                    M['validate'](HERE)
                if mode=='quick':
                    files['device.json']=json.dumps(device).encode()
                    samples.pop()
                    files['checks.json']=json.dumps(checks).encode()
                    with self.assertRaisesRegex(ValueError,'sample count'):
                        M['validate'](HERE)


if __name__=='__main__':
    result=unittest.TestResult()
    with mock('time.monotonic',return_value=0),mock('time.sleep'):
        unittest.defaultTestLoader.loadTestsFromTestCase(Offline).run(result)
    for name,reason in result.errors+result.failures:
        print(name,reason)
    print('Offline cases',result.testsRun,'failures',len(result.failures),'errors',len(result.errors))
    if not result.wasSuccessful():
        raise SystemExit(1)
