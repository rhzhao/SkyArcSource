exec(open('tmp/edit.py').read().split('change("patch.py"')[0])
change("test_receipt.py",("import json","import json, subprocess, os, shutil"),("    with replace.dict(sys.modules,dict(patch=static_check.module(verify.i2_path().parent))):\n        fixture=runpy.run_path(str(verify.i2_path().with_name('selftest.py')))","""    i2=static_check.D/'jobs/01/R3/I2'
    with replace.dict(sys.modules,dict(patch=static_check.module(i2))):
        fixture=runpy.run_path(str(i2/'selftest.py'))"""),("    src=Audit()",'''    real=runpy.run_path(str(verify.i2_path()))
    meta['build']=221
    app.update(build='221',interrupted=False,end_thermal=1,end_battery_state=2,end_low_power=0)
    lab=app['lab']
    lab.update(partial='',seal_version=2,content='1'*16)
    lab['seal']=real['generation'](lab)
    for r,t in zip(tables['flight.csv'],tables['nora.csv']):
        t.update(displayed=str(int(float(r['present_s'])>0)),in_flight='3')
    src=Audit()'''),('    for name,blob in fixture', '''    for row in tables['route218.csv']:
        row.update({k:row.pop(k) for k in ('requested','actual','library_sha256','resources','library_origin')})
    for name,blob in fixture'''),("""    if merge:
        write_rows(data/'v3.merge.csv',verify.MERGE,(
            [i,0,1,2,0]+([0,1,2,6,101,0,3,0] if i<=651 else [0]*8)
            for i in range(1,691)))""","""    write_rows(data/'v3.controls.csv',verify.CONTROLS,src.controls(vb,merge))
    if merge:
        rows=[[i,0,1,2,0]+([0,1,2,6,101,0,3,0] if i<=651 else [0]*8) for i in range(1,691)]
        rows[250:250]=[[250,0,1,2,1,1,2,2,6,101,3,6,5],[250,0,1,2,2,2,3,2,6,101,6,12,8]]
        write_rows(data/'v3.merge.csv',verify.MERGE,rows)"""),("    marker=data/'v3.invalid'",'''    if not vb and not merge:
        test_close(data,root,fixture,meta,app,tables,real)
    marker=data/'v3.invalid\''''),("if __name__=='__main__':",'''def test_close(data,root,fixture,meta,app,tables,real):
    from test_lifecycle import source
    code=source(False,False).split('fn main(){')[0].rstrip()[:-1]
    main="""pub(super) fn exercise(){
        let mut probe=Probe::open(&DeviceRef).unwrap();
        let scenario=std::env::args().nth(1).unwrap();
        std::fs::copy("saved.csv","v3.frames.csv").unwrap();
        probe.serial=if scenario=="early"{689}else{690};
        if scenario=="pending" {probe.pending=Some(Ok(()));}
        let result=probe.publish(scenario!="v1failed");
        if let Err(why)=result {probe.fail(&why);}
    }
}
fn main(){
 let args:Vec<_>=std::env::args().collect();
 assert!(v3::init(&args,true));
 let source=std::path::Path::new(&args[2]);
 for name in ["nora.csv","flight.csv","route218.csv","nora219.json","v1.frames.csv","saved.csv"] {
    let p=source.join(if name=="saved.csv"{"v3.frames.csv"}else{name});
    if p.exists(){std::fs::copy(p,name).unwrap();}
 }
 v3::exercise();
}
"""
    src=static_check.plan(False)['v3.rs']
    publish=src[src.index('    pub(super) fn publish('):src.index('    pub(super) fn fail(')]
    code=code.replace('    pub(super) fn fail(',publish+'    pub(super) fn fail(')
    code=code.replace('mod audit{pub type Evidence=bool;}',
           'mod audit{#[derive(Default)] pub struct Evidence; impl Evidence{pub fn complete(&self)->bool{true}}} #[path="'+str(static_check.J/'V3/v3_close.rs')+'"] mod close;')
    code=code.replace('String::from("unit")','String::from("'+app['lab']['seal']+'")')
    (root/'test.rs').write_text(code+main)
    build=next((static_check.D/'target').glob('native-*/release/build'))
    cmd=['rustc','--edition','2021','test.rs','--extern','serde_json='+str(sorted((build/'serde_json').glob('*/out/lib*.rlib'))[0])]
    for dep in build.glob('*/*/out'):cmd+=['-L','dependency='+str(dep)]
    subprocess.run(cmd,cwd=root,check=True)
    def run(case,success=False):
        home=root/case
        out=home/'Documents/SkyTrials/fixture'
        out.mkdir(parents=True)
        subprocess.run([root/'test',case,data,'--run','fixture','--duo','nora-stages','--experiment219','VO','--v3-proof'],
            cwd=out,env=dict(os.environ,HOME=str(home)),check=True,capture_output=True)
        assert (out/'v3.invalid').exists()!=success,case
        assert (out/'v3.seal').exists()==success,case
        if success: assert (out/'v3.seal').read_text()=='VO,690,fixture\\n'
    run('complete',True)
    for case in ('pending','early','v1failed'):run(case)
    for name in ('v1.frames.csv','v3.frames.csv'):
        f=data/name
        before=f.read_bytes()
        f.write_bytes(b''.join(before.splitlines(True)[:-1]))
        run('missing-'+name)
        f.write_bytes(before)
    def rewrite():
        for name,blob in fixture['virtual'](meta,app,tables).items():
            ((root if name=='run.json' else data)/name).write_bytes(blob)
        receipt={str(p.relative_to(root)):verify.digest(p) for p in [root/'run.json',*data.iterdir()]}
        (root/'complete.json').write_text(json.dumps(dict(run=meta['run'],hashes=receipt)))
    for case,key,values in [('gpu','flight.csv',dict(status='5')),('sentinel','route218.csv',dict(candidates='4294967295')),
           ('serial','nora.csv',dict(serial='689')),('submit','nora.csv',dict(submit_s='0'))]:
        with replace.dict(tables[key][-1],values):
            rewrite()
            try:real['validate'](root)
            except ValueError as e:print('221c I2 rejects',case,e)
            else:raise AssertionError(case)
            run(case)
    for at in (0,-1):
        for shown,seen in [('-1','0'),('0','1')]:
            with replace.dict(tables['flight.csv'][at],present_s=shown),replace.dict(tables['nora.csv'][at],present_seen=seen,displayed='0'):
                rewrite()
                real['validate'](root)
                run(f'callback-{at}-{seen}',seen=='1')
                if seen=='0':
                    try:verify.verify(root)
                    except ValueError as e:assert 'presentation callback' in str(e)
                    else:raise AssertionError('absent callback')
                else:verify.verify(root)
    with replace.dict(app,interrupted=True):
        rewrite()
        try:real['validate'](root)
        except ValueError as e:print('221c I2 rejects interrupted',e)
        else:raise AssertionError('interrupted')
        run('interrupted')
    rewrite()
    print('221c I2 stages permits missing callback, V3 rejects it. Seen zero accepted only as undisplayed. Production finalization CPU cases passed.')


if __name__=='__main__\':'''.replace("__main__':","__main__':").replace("__main__\\':","__main__':")))
