from pathlib import Path
p=Path('patch.py')
s=p.read_text().replace('Offline source-only transform. No installation entry.', 'Offline source transform. Writes only under this job’s tmp.')
p.write_text(s)
p=Path('package_patch.py')
s=p.read_text().replace('    base=sc.before(vb)','''    base=sc.before(vb)
    variant='VB' if vb else 'VM' if merge else 'VA'
    (patch.HERE/('before-'+variant+'.sha256')).write_text(''.join(
        f'{sha256(text.encode()).hexdigest()}  {name}\\n' for name,text in sorted(base.items())))''')
s=s.replace("if __name__=='__main__':",'''def offline_delta():
    source=sc.PEER/'V3'
    chunks=[]
    for name in sorted(['patch.py','merge_probe.py','host_hooks.py','verify.py','v3.rs','v3_close.rs',
                        'tail_io.rs','v3_merge.rs','v3_vb.rs','mirror/mod.rs','mirror/audit.rs',
                        'mirror/v1.rs','mirror/indices.rs']):
        old=(source/name).read_text() if (source/name).is_file() else ''
        new=(patch.HERE/name).read_text()
        assert old.endswith('\\n') or not old
        assert new.endswith('\\n')
        chunks.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),
                      fromfile='a/'+name if old else '/dev/null',tofile='b/'+name))
    out=patch.HERE/'from-r4.patch'
    out.write_text(''.join(chunks))
    print(out.name,len(chunks),'lines',sha256(out.read_bytes()).hexdigest())

if __name__=='__main__':
    offline_delta()''')
p.write_text(s)
p=Path('test_patch.py')
s=p.read_text().replace("    assert not hasattr(patch,'apply') and not hasattr(merge_probe,'apply')\n    print('No install or V entry')","""    for f in [patch.apply,patch.apply_vb,merge_probe.apply]:
        try:f(patch.HERE)
        except ValueError:pass
        else:raise AssertionError('write outside scratch')
    root=Path(tempfile.mkdtemp(dir=sc.OUT,prefix='delta-'))
    delta=patch.HERE/'from-r4.patch'
    names=[line.split(' b/',1)[1] for line in delta.read_text().splitlines() if line.startswith('+++ b/')]
    for n in names:
        src=sc.PEER/'V3'/n
        (root/n).parent.mkdir(exist_ok=True)
        if src.exists():(root/n).write_bytes(src.read_bytes())
    subprocess.run(['patch','-s','-p1','-i',str(delta)],cwd=root,check=True,stdin=subprocess.DEVNULL)
    assert all((root/n).read_bytes()==(patch.HERE/n).read_bytes() for n in names)
    print('R4 source delta matches',len(names),'files. All three entry points reject external writes.')""")
s=s.replace('    for changed_name,key in', '''    # Exercise a separate scoped copy. A conflicting final file must survive rollback.
    clone=Path(tempfile.mkdtemp(dir=sc.OUT,prefix='private-'))
    folder=clone/'graphics/src/apple'
    folder.mkdir(parents=True)
    for n in set(changed)|{'c04b219.rs','trial.rs'}:
        (folder/n).write_text(base[n])
    deliver=merge_probe.apply if merge else patch.apply_vb if vb else patch.apply
    conflict=folder/'v3_close.rs'
    conflict.write_text('untouched')
    try:deliver(clone)
    except FileExistsError:pass
    else:raise AssertionError('overwrite')
    assert conflict.read_text()=='untouched' and not (folder/'v3.rs').exists()
    conflict.unlink()
    assert set(deliver(clone))==set(added)|set(changed)
    assert all((folder/n).read_text()==text for n,text in {**changed,**added}.items())
    for changed_name,key in''')
p.write_text(s)
