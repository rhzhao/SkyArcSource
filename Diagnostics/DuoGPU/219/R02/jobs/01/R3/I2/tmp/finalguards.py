from pathlib import Path
p=Path('patch.py')
s=p.read_text().replace('def flight(src):','''# Require the ordered block as well as its four independently counted markers.
HOOK_MARKERS[RENDER].append(render('        cmd.present_drawable(drawable);\\n        cmd.commit();'))


def flight(src):''')
p.write_text(s)
p=Path('duo-nora.py')
s=p.read_text().replace("    for k,v in [('library_sha256',sha),('resources',lab['resources'])]:", """    for k,v in [('library_sha256',sha),('resources',lab['resources']),('content',lab.get('content'))]:""")
s=s.replace("    frozen = check_identity(meta,app)", """    frozen = check_identity(meta,app)
    content=expected.pop('content',None)
    if content is not None:
        require(app['lab'].get('content')==content,'Wrong expected scene content')""")
s=s.replace("    parser.add_argument('--resources')", """    parser.add_argument('--resources')
    parser.add_argument('--content',help='Expected 16-digit scene content stamp (seal v2)')""")
s=s.replace("    if opts.offline:\n", """    if opts.content is not None and not re.fullmatch('[0-9a-f]{16}',opts.content):
        parser.error('Invalid content stamp')
    if opts.offline:
""")
s=s.replace('resources=opts.resources,motion219=opts.motion219)', 'resources=opts.resources,motion219=opts.motion219,content=opts.content)')
s=s.replace('              resources=opts.resources)','              resources=opts.resources,content=opts.content)')
p.write_text(s)
p=Path('motion/check.py')
s=p.read_text().replace("    parser.add_argument('--build',type=int)", "    parser.add_argument('--build',type=int)\n    parser.add_argument('--content')").replace('build=opts.build)','build=opts.build,content=opts.content)')
p.write_text(s)
p=Path('motion/cpu.rs')
s=p.read_text().replace('static READS:', 'static FAIL_FLUSH: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);\nstatic READS:')
s=s.replace('fn flush(&mut self)->io::Result<()>{Ok(())}', '''fn flush(&mut self)->io::Result<()>{
            if super::FAIL_FLUSH.swap(false,super::Relaxed){return Err(io::Error::other("simulated flush error"));}
            Ok(())
        }''')
s=s.replace('    println!("CPU stub only:', '''    fs::FILES.with(|f|f.borrow_mut().clear());
    let mut t=Trial{photos:true,nora:Some(1),motion219:Some((150,150)),frames:vec![();211],
        picture:Some(FakeImage(210)),path:PathBuf::from("test"),cold_photo:None,cursor:0,id:1,interrupted:false};
    FAIL_FLUSH.store(true,Relaxed);
    assert!(t.save_photo(&CommandBufferRef).is_err());
    fs::FILES.with(|f|assert!(!f.borrow().contains_key(&PathBuf::from("test/Motion/frame-0150.png"))));
    println!("Forced flush error stopped overlap copy");
    println!("CPU stub only:''')
p.write_text(s)
p=Path('selftest.py')
s=p.read_text().replace("        self.assertIn('pending.take()',trial)", """        self.assertIn('pending.take()',trial)
        self.assertIn('pending.len() + 1',pre)
        self.assertNotIn('fetch_sub(',trial)
        self.assertNotIn('fetch_add(',trial)""")
s=s.replace("            self.assertEqual(copy.call_count,1)\n        with mock.object(subprocess,'run')", """            self.assertEqual(copy.call_count,1)
            opts.mode='nora-photos'
            opts.motion219='489-518'
            context['record']('fake',HERE,'test',opts)
            args=start.call_args[0][0]
            self.assertEqual(args[args.index('--motion219')+1],'489-518')
            opts.arm='GP'
            with self.assertRaises(ValueError):
                context['record']('fake',HERE,'test',opts)
        with mock.object(subprocess,'run')""")
s=s.replace('    def test_recovery(self):','''    def test_v2_queued_and_displayed(self):
        case=meta,app,tables=fixture()
        meta['build']=221
        app.update(build='221',interrupted=False,end_thermal=1,end_battery_state=2,end_low_power=0)
        lab=app['lab']
        lab.update(partial='',seal_version=2,content='1'*16)
        lab['seal']=N['generation'](lab)
        for r,t in zip(tables['flight.csv'],tables['nora.csv']):
            t.update(displayed=str(int(float(r['present_s'])>0)),in_flight='3')
        res=validate(case,content=lab['content'])
        self.assertEqual(res['displayed'],len(tables['flight.csv']))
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
                        self.assertEqual(result['zero_present'],int(shown=='0'))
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
                submitted=3,drift=False,mode='quick',status='passed',recovery_requested=False,content_bound=True,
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

    def test_recovery(self):''')
p.write_text(s)
