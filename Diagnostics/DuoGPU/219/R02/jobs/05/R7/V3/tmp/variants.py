from pathlib import Path
p=Path('static_check.py')
s=p.read_text().replace("C03_5=D/", "OPS7=D/'jobs/01/R7'\nC03_5=D/")
s=s.replace('def plan(vb,merge=False,edge=False):','''def r7_base(vb,*,gp=True,g1_path=G1):
    # Original input strings only. No edited anchors or shadow replacements.
    return before(vb,c03_path=OPS7/'C03',ops=OPS7,peers=J,gp=gp,g1_path=g1_path)


def plan(vb,merge=False,edge=False,*,r7=False):''')
s=s.replace("    files=before(vb,edge)", "    if edge: raise ValueError('V sealed')\n    files=r7_base(vb) if r7 else before(vb,edge)")
p.write_text(s)
p=Path('package_patch.py')
s=p.read_text().replace('R5 C03/G1 GC3','C03 R5 or R7, G1 R3 GC3')
s=s.replace("def delta(vb,merge=False):\n    base=sc.before(vb)","""def delta(vb,merge=False,*,r7=False):
    base=sc.r7_base(vb) if r7 else sc.before(vb)
    dest=patch.HERE/'c03-r7' if r7 else patch.HERE
    dest.mkdir(exist_ok=True)""")
s=s.replace("(patch.HERE/('before-'","(dest/('before-'").replace("folder=patch.HERE/'full'","folder=dest/'full'").replace("    out=patch.HERE/('minimal","    out=dest/('minimal").replace('==sc.plan(vb,merge)','==sc.plan(vb,merge,r7=r7)')
s=s.replace("print(out.name,len(chunks)","print(out.relative_to(patch.HERE),len(chunks)")
s=s.replace("def collector_sources():","def collector_sources(*,c03):").replace("hh.after_flush(flight,c03=5)","hh.after_flush(flight,c03=c03)")
s=s.replace("def collector_patch():\n    before,after=collector_sources()", "def collector_patch(*,c03):\n    before,after=collector_sources(c03=c03)")
s=s.replace("    out=patch.HERE/'collector.patch'","    out=(patch.HERE if c03==5 else patch.HERE/'c03-r7')/'collector.patch'")
s=s.replace("    collector_patch()\n    delta(False)\n    delta(True)\n    delta(False,True)","""    for r7 in (False,True):
        delta(False,r7=r7)
        delta(True,r7=r7)
        delta(False,True,r7=r7)
        collector_patch(c03=6 if r7 else 5)""")
p.write_text(s)
p=Path('patch.py')
s=p.read_text().replace('def _fixture(root,variant,transform):','def _fixture(root,variant,transform,*,r7=False):')
s=s.replace("    apple=_target(root)","    apple=_target(root)\n    dest=HERE/'c03-r7' if r7 else HERE")
s=s.replace("(HERE/('before-'","(dest/('before-'").replace("    folder=HERE/'full'","    folder=dest/'full'")
s=s.replace('def apply(root:Path):\n    return _fixture(root,\'VA\',prepare)',"def apply(root:Path,*,r7=False):\n    return _fixture(root,'VA',prepare,r7=r7)").replace("def apply_vb(root:Path):\n    return _fixture(root,'VB',lambda read:prepare(read,True))","def apply_vb(root:Path,*,r7=False):\n    return _fixture(root,'VB',lambda read:prepare(read,True),r7=r7)")
p.write_text(s)
p=Path('merge_probe.py')
s=p.read_text().replace('def apply(root:Path):','def apply(root:Path,*,r7=False):').replace("_fixture(root,'VM',prepare)","_fixture(root,'VM',prepare,r7=r7)")
p.write_text(s)
p=Path('test_patch.py')
s=p.read_text().replace('def replay(vb,merge=False,edge=False):\n    base=sc.before(vb,edge)',"""def replay(vb,merge=False,edge=False,*,r7=False):
    dest=patch.HERE/'c03-r7' if r7 else patch.HERE
    base=sc.r7_base(vb) if r7 else sc.before(vb,edge)""")
s=s.replace("delta=patch.HERE/('minimal", "delta=dest/('minimal").replace("deliver(clone)","deliver(clone,r7=r7)")
s=s.replace("    # Exercise a separate scoped copy.","""    subprocess.run(['patch','-s','-R','-E','-p1','-i',str(delta)],cwd=root,check=True,stdin=subprocess.DEVNULL)
    assert {p.name:p.read_text() for p in folder.iterdir()}=={n:base[n] for n in changed}
    # Exercise a separate scoped copy.""")
s=s.replace("    print(delta.name,'edge' if edge else 'default','applies byte-for-byte, stale dependencies rejected')","    print(delta.relative_to(patch.HERE),'forward and reverse byte-for-byte, stale dependencies rejected')")
a=s.index('    before,after=collector_sources()')
b=s.index('    for f in [patch.apply',a)
s=s[:a]+'''    for r7 in (False,True):
        dest=patch.HERE/'c03-r7' if r7 else patch.HERE
        before,after=collector_sources(c03=6 if r7 else 5)
        root=Path(tempfile.mkdtemp(dir=sc.OUT,prefix='text-only-'))
        (root/'platform/Apple').mkdir(parents=True)
        for n,s in before.items():(root/n).write_text(s)
        for flags,expected in [([],after),(['-R'],before)]:
            subprocess.run(['patch','-s',*flags,'-p1','-i',str(dest/'collector.patch')],cwd=root,check=True,stdin=subprocess.DEVNULL)
            assert all((root/n).read_text()==s for n,s in expected.items())
        print('Collector text delta matches both I2 host strings in both directions, c03=',6 if r7 else 5)
        replay(False,r7=r7)
        replay(True,r7=r7)
        replay(False,True,r7=r7)
'''+s[b:]
p.write_text(s)
