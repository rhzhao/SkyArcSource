from pathlib import Path
p=Path('check_joint.py')
s=p.read_text().replace('R5 peer sources','R6 peer sources').replace("I2_SRC=R3/'01/input/I2'","OPS=D/'reviews/R5/01/input'\nI2_SRC=OPS/'I2'\nC03=OPS/'C03'")
s=s.replace('def before():','def before(c03_path=C03,gp=True):').replace("""    i2,i1,c03,g1=[load(R3/group/'input'/name) for group,name in
                   (('01','I2'),('01','I1'),('01','C03'),('02','G1'))]""","""    i2,i1,c03,g1=map(load,[I2_SRC,OPS/'I1',c03_path,R3/'02/input/G1'])""")
s=s.replace("names={'trial.rs'","names={'lab218.rs','trial.rs'").replace("i2.trial(src['trial.rs'])","i2.transform(i2.TRIAL,src['trial.rs'])")
s=s.replace("    return g1.host_sources(src,g3=True,gc3=True)",'''    for rel,body in c03._appends():
        src[Path(rel).name]+=body
    assert src['lab218.rs'].count('pub(super) fn close_part(')==1
    assert src['lab218.rs'].count('pub(super) fn trial_closed(')==1
    assert src['mod.rs'].count('lab218::trial_closed();')==1
    assert patch.check_grace(src['trial.rs'])==800
    return g1.host_sources(src,g3=True,gc3=True) if gp else src''')
start=s.index('def check():')
end=s.index("    motion=runpy",start)
s=s[:start]+'''def check(c03_path=C03,compare=True):
    v3=load(V3)
    prior=before(c03_path)
    mod0=prior['mod.rs']
    trial=prior['trial.rs']
    alone=patch.finish_hook(mod0,trial)
    one='lab218::close_part("V1", v1_ok);'
    three='lab218::close_part("V3", valid);'
    end='lab218::trial_closed();'
    gate='Duration::from_millis(800)'
    assert alone.count(one)==alone.count(end)==1 and three not in alone
    ordered(alone,'if t.finished(now)','geometry::v219::finish();',one,'V219 closed valid={v1_ok}',end,'self.action(Action::Home);')
    for mutant in (mod0.replace(end,''),mod0.replace(end,end+end),mod0.replace(end,one+end),alone):
        reject(patch.finish_hook,mutant,trial)
        reject(v3.prepare,(prior|{'mod.rs':mutant}).__getitem__)
    for mutant in (trial.replace(gate,'Duration::from_millis(799)'),trial.replace(gate,'Duration::from_secs(1)'),
                   trial.replace('match self.flush() {','self.flush().unwrap(); match self.flush() {'),
                   trial.replace('if now.duration_since(*self.end.get_or_insert(now))','if false && now.duration_since(*self.end.get_or_insert(now))')):
        reject(patch.finish_hook,mod0,mutant)
        reject(v3.prepare,(prior|{'trial.rs':mutant}).__getitem__)
    assert patch.check_grace(trial.replace(gate,'Duration::from_millis(950)'))==950
    print(c03_path,'standalone and joint reject 4 endpoint and 4 grace mutants, V1 accepts 950')
    additions,edits=v3.prepare(prior.__getitem__)
    out=prior|additions|edits
    assert 'v3_vb.rs' not in out and 'v3_merge.rs' not in out
    reject(patch.finish_hook,out['mod.rs'],trial)
    reject(v3.hooks,out['mod.rs'],out['scene.rs'],out['render.rs'])
    if compare:
        for name,text in (edits|additions).items():
            path=V3/'full/VA'/patch.APPLE/name
            assert text==path.read_text(),name
        print('I2/I1 -> V1 -> C03 hooks -> G1 -> V3 source equal to R6 V3/VA',len(edits|additions),'files')
''' +s[end:]
s=s.replace("    ordered(mod,'if t.finished(now)','geometry::v219::finish();','self.gpu.finalize_v3(v1_ok);','self.trial = None;')","""    assert (mod+render).count(one)==(mod+render).count(three)==mod.count(end)==1
    ordered(mod,'if t.finished(now)','geometry::v219::finish();',one,'self.gpu.finalize_v3(v1_ok);','self.trial = None;',end,'self.action(Action::Home);')""")
s=s.replace("'probe.publish(v1_ok)','V219 closed valid={valid}')","'probe.publish(v1_ok)','V219 closed valid={valid}',three)")
s=s.replace("    vb=(V3/'full/VB'/patch.APPLE/'v3.rs').read_text()","    vb=(V3/'patch.py').read_text()")
s=s.replace("    check()\n","""    check()
    check(D/'jobs/01/R6/C03',False)
""")
p.write_text(s)
p=Path('assemble.py')
s=p.read_text().replace('R4','R5').replace('r4.patch','r5.patch').replace('16d671a17930d69f496d478615f7c25c0344f050cedea7b8b539193e7075414b','c0a3cb9ddfce2aa13625fe55ba2db627fff36fb510462067daba7a86525344a8').replace('177','179')
s=s.replace("    mod=(A/MOD).read_text()\n    close=patch.finish_hook(mod)", """    from check_joint import before
    src=before(gp=False)
    mod=src['mod.rs']
    close=patch.finish_hook(mod,src['trial.rs'])
    reject(patch.finish_hook,(A/MOD).read_text(),src['trial.rs'])""")
s=s.replace("{patch.CORE,patch.RENDER}","{patch.CORE}").replace('Only core and render differ.','Only core callback diagnosis differs.').replace('    for rel in patch.INPUTS:',"    for rel in (*patch.INPUTS,patch.APPLE/'trial.rs'):")
s=s.replace('    delta(\'collector.patch\'', "    record(Path('standalone')/HOST,hook)\n    delta('collector.patch'")
p.write_text(s)
p=Path('check_cpu.py')
s=p.read_text().replace('reviews/R3/01','reviews/R5/01')
s=s.replace("            if i==162 and case=='async-gpu': row['status']=5","""            if i==162 and case=='async-gpu': row['status']=5
            if i==162 and case=='lost-early': row.update(present_seen=0,present_s=-1,displayed=0)""")
s=s.replace('early-stop lost bad-time','early-stop lost lost-early bad-time').replace("        dst=path/'v1.frames.csv'","""        if case=='lost': assert 'missing final presentation callback at 690' in msg
        if case=='lost-early': assert 'missing presentation callback at 162' in msg
        dst=path/'v1.frames.csv'""")
p.write_text(s)
p=Path('check_collect.py')
p.write_text(p.read_text().replace('reviews/R3/01','reviews/R5/01'))
