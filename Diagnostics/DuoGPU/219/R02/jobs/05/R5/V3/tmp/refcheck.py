from pathlib import Path
p=Path('test_mirror.py')
s=p.read_text()
s=s[:s.index("    (root/'mirror.rs')")]+s[s.index("    check=(sc.OUT"):]
pos=s.index('    cmd=[')
s=s[:pos]+'''    cpu=check.split("mod lab218")[0]+'\\n#[path="'+str(peer/'mirror_parent.rs')+'"] mod mirror_parent;\\n'
    cpu+='mod mirror {\\n'
    for name in ('audit','v1','ledger_test'):
        cpu+='# [path="'+str(p/(name+'.rs'))+'"] mod '+name+';\\n'
    (root/'mirror.rs').write_text(cpu+'}\\n')
    flags=['--extern','glam='+str(sorted((build/'glam').glob('*/out/lib*.rlib'))[0])]
    for dep in build.glob('*/*/out'):flags+=['-L','dependency='+str(dep)]
    subprocess.run(['rustc','--edition','2021','--test','mirror.rs','-o','test']+flags,cwd=root,check=True)
    subprocess.run([str(root/'test'),'mirror::'],cwd=root,check=True)
''' + s[pos:]
p.write_text(s)
