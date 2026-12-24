from pathlib import Path
p=Path('patch.py')
s=p.read_text()
a=s.index('    frozen()\n',s.index('def _install('))
b=s.index('    for name in additions:',a)
logic=s[a:b]
s=s[:a]+'''    additions,changed=prepare(read,vb)
'''+s[b:]
i=s.index('def _install(root, vb):')
s=s[:i]+'''def prepare(read,vb=False):
    """Run the same preflight and pure edits in static assembly and installation."""
'''+logic+'''    return additions,changed


'''+s[i:]
s=s.replace('    publish(apple,additions,changed)','    _publish(apple,additions,changed)').replace('def publish(apple,additions,changed):','def _publish(apple,additions,changed):\n    if _target(apple.parents[2])!=apple:\n        raise ValueError("V3 target changed")')
s=s.replace("    if 'Mode::Split => draw(ix)' in read('v219.rs'):", """    v1=read('v219.rs')
    if 'Mode::Split => draw(ix)' in v1 or 'V1 A submission sequence' not in v1 or 'v1.frames.csv' not in v1:""")
s=s.replace("    trial = read(\"trial.rs\")", """    if 'compact_parents' not in v1 or 'self.experiment218.batches == 0' in scene:
        raise ValueError('V3 requires V1 verified empty selection support')
    trial = read("trial.rs")""")
s=s.replace("    if 'facade: pipe", """    # The original draw body and subset implementation are immutable.
    base=WORK.parent/'baseline/src218/graphics/src/apple'
    for name,text,begin,end in [('geometry.rs',geometry,'    pub fn draw(', '    pub(super) fn has_trees'),
                                ('scene.rs',scene,"fn subset<'a>(", '// Same uniforms, material functions')]:
        original=(base/name).read_text()
        if original[original.index(begin):original.index(end)] not in text:
            raise ValueError('V3 requires 218 original draw and subset')
    if 'facade: pipe""")
p.write_text(s)
p=Path('static_check.py')
s=p.read_text()
a=s.index('    patch.frozen()')
b=s.index("    assert original[",a)
s=s[:a]+'''    original=files['scene.rs']
    geom=files['geometry.rs']
    additions,changed=patch.prepare(files.__getitem__,vb)
    files.update(changed)
    if not vb:
        assert files['geometry.rs'].replace('\\n        super::v3::observe_draw(self,width,&ix);','')==geom
    else:
        assert 'let (ty,buf)=self.witness_indices219();' in files['geometry.rs']
'''+s[b:]
a=s.index('    additions={n:')
b=s.index('    files.update(additions)',a)
s=s[:a]+s[b:]
s=s.replace("    print('V-B' if vb else", """    # Negative control, an ambiguous empty array must fail in this context.
    if not vb:
        fail=(path/'v3_core.rs').read_text().replace('assert!(controls(&[1, 2], 0).unwrap().is_empty());','assert_eq!(controls(&[1, 2], 0).unwrap(), &[]);')
        (path/'old_core.rs').write_text(fail)
        (path/'old_test.rs').write_text('extern crate serde_json;\\nmod old_core;\\n')
        old=subprocess.run(['rustc','--edition','2021','--test','--emit=metadata','old_test.rs']+cmd[6:],cwd=path,capture_output=True,text=True)
        (path/'E0283.expected.txt').write_text(old.stderr)
        assert old.returncode!=0 and 'E0283' in old.stderr and 'serde_json' in old.stderr
        print('E0283 negative control reproduced, corrected test metadata passed')
    print('V-B' if vb else""")
p.write_text(s)
