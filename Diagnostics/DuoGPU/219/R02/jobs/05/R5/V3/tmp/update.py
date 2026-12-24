from pathlib import Path
def edit(name, changes):
    p=Path(name); s=p.read_text()
    for old,new in changes:
        assert s.count(old)==1,old
        s=s.replace(old,new)
    p.write_text(s)
edit('verify.py',[
("GROUP = 8189", """I2_SHA='f81ba750c7e517772c2874348963ab57232bdafc346926764ee2da2c5b833399'
barrier=runpy.run_path(str(HERE/'host_hooks.py'))['barrier']
GROUP = 8189"""),
("i_head,i_tail'", "i_head,i_tail,bound_slot,byte_offset,full_count,full_instances,full_first,full_base,full_instance,proposal_executed'"),
("""    if serial==250:
        require(any(p[-1]>0 for p in positive),'missing VM port geometry')
""",""),
('    va_positive = vb_positive = 0','    va_positive = vb_positive = vm_positive = 0'),
('serial==250 and not plane and len(positive)<16','window and not plane'),
('a,d,h1,t1,h2,t2=map(int,b[17:])',"""require(len(b)==31 and tuple(map(int,b[23:]))==(i,i*20,length,1,first,0,0,0),
                    'VB binding or unissued proposal '+loc)
            a,d,h1,t1,h2,t2=map(int,b[17:23])"""),
('            check_merge(merged,serial,spans,positive,controls)',"""            size=min(len(positive),16)
            positive=[positive[(2*j+1)*len(positive)//(2*size)] for j in range(size)]
            check_merge(merged,serial,spans,positive,controls)
            vm_positive+=sum(x[-1]>0 for x in positive)"""),
('    return dict(frames=COUNT',"""    if merged is not None:
        require(vm_positive>0,'missing VM port geometry')
    return dict(v_allowed=False, image_equivalence_proven=False, vb_static_full_only=vb is not None,
                vb_proposal_executed=False, vm_visible=vm_positive if merged is not None else None,
                frames=COUNT"""),
("""    run=Path(run)
    data=run/'data'
    require(not (data/'v3.invalid').exists(),'probe invalidated')
    # No launch. Reuse I2’s exact route, frozen shader, timing callbacks and status checks.
    runpy.run_path(str(i2_path(i2)))['validate'](run, mode='nora-stages',arm='VO')
    meta=json.loads((run/'run.json').read_text())
    receipt=json.loads((run/'complete.json').read_text())
    require(meta['build']>=221,'need callback-aware I2')""","""    run=Path(run).absolute()
    data=run/'data'
    require(run.resolve(strict=True)==run and data.is_dir() and not data.is_symlink(),'linked run')
    require(not (data/'v3.invalid').exists(),'probe invalidated')
    require(all(p.is_file() and not p.is_symlink() and not p.name.endswith('.part')
                for p in data.iterdir()),'partial or linked data')
    small=[run/k for k in ('run.json','complete.json','launch.log')]
    small.extend(data/k for k in ('nora219.json','flight.csv','route218.csv','nora.csv',
                                 'v1.frames.csv','v3.frames.csv','v3.seal'))
    require(all(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=4194304 for p in small),
            'missing, linked or oversized record')
    require(all(p.read_bytes().endswith(b'\\n') for p in small if p.suffix=='.csv'),'partial row')
    validator=i2_path(i2)
    require(digest(validator)==I2_SHA,'unfrozen I2 validator')
    meta=json.loads((run/'run.json').read_text())
    receipt=json.loads((run/'complete.json').read_text())
    require(meta['build']>=221 and not meta.get('recovery'),'need fresh callback-aware I2')
    console=run/'launch.log'
    require(receipt['hashes'].get('launch.log')==digest(console),'unsealed console')
    text=console.read_text()
    require(text.endswith('\\n') and barrier(text.splitlines(),'nora-stages',meta['run'],0)[0],
            'missing successful V219 closure')
    lab=json.loads((data/'nora219.json').read_text())['lab']
    require(lab['requested']==lab['actual']=='VO' and lab['partial']=='','partial VO')
    # Pure validation on recorded files only. The diagnostic gate adds stricter callbacks.
    runpy.run_path(str(validator))['validate'](run, mode='nora-stages',arm='VO')"""),
("    require(len(callbacks)==COUNT and all(r['present_seen']=='1' for r in callbacks),'missing presentation callback')","""    require(len(callbacks)==COUNT and all(r['present_seen']=='1' and r['serial']==str(i)
            for i,r in enumerate(callbacks,1)),'missing presentation callback')"""),
("        return scan(route,read('v3.rows.csv',ROWS)", """        require(all(r['requested']==r['actual']=='VO' and r['library_origin']=='A' for r in route),
                'route drift')
        require(all(c['displayed']==str(int(float(f['present_s'])>0)) and float(f['present_s'])>=0
                for c,f in zip(callbacks,flight)), 'wrong presentation status')
        return scan(route,read('v3.rows.csv',ROWS)""")])
edit('test_proof.py',[
('    def controls(self,vb=False,merge=False):',"""        for slot,b in zip(self.rows,self.vb):
            b.extend([slot[1],slot[1]*20,slot[7],1,slot[6],0,0,0])

    def test_zero_zero_cannot_hide_bad_binding(self):
        good=self.check()
        self.assertTrue(good['vb_static_full_only'])
        self.assertFalse(good['vb_proposal_executed'] or good['v_allowed'] or good['image_equivalence_proven'])
        for col in range(23,31):
            self.vb[1][col]+=1
            with self.assertRaisesRegex(ValueError,'VB binding'):self.check()
            self.vb[1][col]-=1

    def controls(self,vb=False,merge=False):"""),
("3 if s==250 else int(n>0)","3 if 247<=s<=276 and n else int(n>0)"),
("                self.vb[i][5:15]","                self.vb[i][27]=s[6]\n                self.vb[i][5:15]"),
("        merged[250:250]=[[250,0,1,2,1,1,2,2,6,101,3,6,5],[250,0,1,2,2,2,3,2,6,101,6,12,8]]","""        for k in range(276,246,-1):
            merged[k:k]=[[k,0,1,2,1,1,2,2,6,101,3,6,5],[k,0,1,2,2,2,3,2,6,101,6,12,8]]"""),
("        self.assertEqual(run()['frames'],690)","""        self.assertEqual(run()['vm_visible'],60)
        for col in (1,2):
            self.rows[3*249+col][9]=0
            merged[246+3*3+col][12]=0
        self.assertEqual(run()['vm_visible'],58)""")])
edit('test_receipt.py',[
("        rows[250:250]=[[250,0,1,2,1,1,2,2,6,101,3,6,5],[250,0,1,2,2,2,3,2,6,101,6,12,8]]","""        for k in range(276,246,-1):
            rows[k:k]=[[k,0,1,2,1,1,2,2,6,101,3,6,5],[k,0,1,2,2,2,3,2,6,101,6,12,8]]"""),
("    receipt={str(p.relative_to(root)):verify.digest(p) for p in root.rglob", """    (root/'launch.log').write_text(f'Duo start mode=nora-stages run={meta["run"]} legs=1\\nDuo done rows=690 interrupted=false\\nV219 closed valid=true\\n')
    receipt={str(p.relative_to(root)):verify.digest(p) for p in root.rglob"""),
("[root/'run.json',*data.iterdir()]", "[root/'run.json',root/'launch.log',*data.iterdir()]"),
("    for dep in build.glob", """    cmd+=['--extern','flate2='+str(sorted((build/'flate2').glob('*/out/lib*.rlib'))[0])]
    for dep in build.glob"""),
("    code=code.replace('String::from", """    # V1's own verifier has a separate fixture. Exercise V3 independently.
    call='super::geometry::v219::verify_final219(&self.dir,"nora-stages","VO")?;'
    assert code.count(call)==1
    code=code.replace(call,'')
    code=code.replace('String::from"""),
("    run('complete',True)", """    run('complete',True)
    f=data/'nora219.json'
    old=f.read_bytes()
    for key in ('crc','requested','partial'):
        broken=json.loads(old)
        if key=='crc':broken['files_crc32']['flight.csv']='bad'
        else:broken['lab'][key]='A'
        f.write_text(json.dumps(broken))
        run(key)
    f.write_bytes(old)""")])
edit('test_lifecycle.py',[
("mod audit{pub type Evidence=bool;}", """mod audit{pub type Evidence=bool;}
mod close {#[path="'''+str(static_check.J/'V3/tail_io.rs')+'''"] pub(super) mod tail;}""")])
edit('test_receipt.py',[("    code=code.replace('mod audit{pub type Evidence=bool;}',","""    code=code.replace('mod close {#[path="'+str(static_check.J/'V3/tail_io.rs')+'"] pub(super) mod tail;}','')
    code=code.replace('mod audit{pub type Evidence=bool;}',""")])
edit('host_hooks.py',[('"Metal render target allocation failed","V3 INVALID","V1 invalid"', '''"Metal render target allocation failed","V3 INVALID","V1 invalid",
                         "V1 staging rejected","V1 receipt unavailable","V1 plan rejected",
                         "Duo capture allocation failed"''')])
