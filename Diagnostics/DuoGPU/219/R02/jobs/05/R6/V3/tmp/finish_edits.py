from pathlib import Path
p=Path('test_receipt.py')
s=p.read_text().replace('        let result=probe.publish(scenario!="v1failed");','''        if scenario=="callback-0-0" || scenario=="callback--1-0" {
            let meta=serde_json::from_slice(&std::fs::read("nora219.json").unwrap()).unwrap();
            let why=close::join(&probe.dir,&meta).unwrap_err();
            assert_eq!(why,if scenario=="callback-0-0" {"missing presentation callback 1"}
                        else {"missing final presentation callback 690"});
        }
        let result=probe.publish(scenario!="v1failed");''')
s=s.replace('    print(\'Synthetic V1 + V3 closure', '''    print('Independent V3 Rust join distinguishes callback 1 and final callback 690')
    print('Synthetic V1 + V3 closure''')
p.write_text(s)
p=Path('test_joint.py')
s=p.read_text().replace('    # G1 still pins','    # G1 still pins')
s=s.replace("    b=sc.before(False,c03_path=NEXT,gp=False)\n    exercise", """    from hashlib import sha256
    for p in [NEXT/'patch.py',NEXT/'src/lab218_tail.rs',*sorted((NEXT/'src/edits').iterdir())]:
        print('compat-only',sha256(p.read_bytes()).hexdigest(),str(p.relative_to(sc.D)))
    b=sc.before(False,c03_path=NEXT,gp=False)
    exercise""")
p.write_text(s)
p=Path('package_patch.py')
s=p.read_text().replace("if __name__=='__main__':",'''def collector_sources():
    # Return text only. No recorder code is executed or installed.
    import host_hooks as hh
    i2=sc.module(sc.OPS/'I2')
    files=(i2.NORA,i2.FLIGHT)
    before={n:i2.transform(n,(sc.D/'baseline/src218'/n).read_text()) for n in files}
    nora,flight=hh.forward(*(before[n] for n in files))
    return before,{i2.NORA:nora,i2.FLIGHT:hh.after_flush(flight,c03=5)}


def collector_patch():
    before,after=collector_sources()
    chunks=[]
    for n in sorted(after):
        chunks.extend(difflib.unified_diff(before[n].splitlines(True),after[n].splitlines(True),
                                          fromfile='a/'+n,tofile='b/'+n))
        print(n,'before',sha256(before[n].encode()).hexdigest(),'after',sha256(after[n].encode()).hexdigest())
    out=patch.HERE/'collector.patch'
    out.write_text(''.join(chunks))
    print(out.name,len(chunks),'lines',sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':''').replace('    offline_delta()\n','    offline_delta()\n    collector_patch()\n')
p.write_text(s)
p=Path('test_patch.py')
s=p.read_text().replace('    replay(False)\n','''    from package_patch import collector_sources
    before,after=collector_sources()
    root=Path(tempfile.mkdtemp(dir=sc.OUT,prefix='text-only-'))
    (root/'platform/Apple').mkdir(parents=True)
    for n,s in before.items():(root/n).write_text(s)
    subprocess.run(['patch','-s','-p1','-i',str(patch.HERE/'collector.patch')],cwd=root,check=True,stdin=subprocess.DEVNULL)
    assert all((root/n).read_text()==s for n,s in after.items())
    print('Collector text delta matches both I2 host strings. No collector executed.')
    replay(False)
''')
p.write_text(s)
