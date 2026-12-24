"""I1 lightweight static and CPU-only checks. Does not build the app, use a device or submit work."""
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import patch
import snapshot

HERE=Path(__file__).resolve().parent
RUST=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust')
BIN=RUST/'rustup/toolchains/stable-aarch64-apple-darwin/bin'

def check(condition,why):
    if not condition:
        raise AssertionError(why)

def rejected(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"unexpected success {fn.__name__}")

def static():
    i2=runpy.run_path(str(HERE.parent/'I2/patch.py'))
    c03=runpy.run_path(str(HERE.parent/'C03/patch.py'))
    overlay=runpy.run_path(str(HERE.parent/'I2/map_patch.py'))
    payload=patch.payload()
    check(snapshot.source().encode()==payload['meter/meter.metal'],'M01 O01 source drift')
    rejected(patch.private,patch.D/'baseline/src218')
    rejected(patch.private,HERE)
    print("Guards refuse baseline and job roots")
    earlier=patch.D/'baseline/src218'/patch.APPLE
    for name in patch.PIN:
        original=(earlier/name).read_text()
        patch.frozen(name,original)
        sources=[('218',original)]
        if name=="render.rs":
            integrated=i2['render'](original)
            check(all(integrated.count(m)==1 for m in ('// I2-219 submission','// I2-220 postcommit')),'I2 R2 required')
            sources.append(('I2 R2',integrated))
        if name!="ui.rs":
            sources.append(('disjoint change',sources[-1][1]+"\n// independently owned source\n"))
        for case,old in sources:
            if name=='ui.rs':
                new=patch.transform(name,old)
                check(patch.transform(name,new,True)==old,'reverse drift '+name)
            else:
                new=patch.hooks_source(name,old,False)
                check(patch.hooks_source(name,new,False)==new,'non-idempotent '+name)
                check(patch.hooks_source(name,new,True)==old,'reverse drift '+name)
                if len(patch.EDITS[name])>1:
                    first,repl=patch.EDITS[name][0]
                    rejected(patch.hooks_source,name,old.replace(first,repl),False)
            if case=='I2 R2':
                layer=overlay['transform'](overlay['RENDER'],new)
                check(overlay['transform'](overlay['RENDER'],layer,True)==new,'map overlay undo')
                print("I2 R2 opt-in map render overlay forward + reverse OK")
            rejected(patch.frozen,name,new)
            rejected(patch.frozen,name,old+"\n")
            for anchor,_ in patch.EDITS[name]:
                rejected(patch.transform,name,old.replace(anchor,'',1))
                rejected(patch.transform,name,old+anchor)
            subprocess.run([BIN/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout'],
                           input=new.encode(),stdout=subprocess.DEVNULL,check=True)
            for target,anchor,_ in c03['_edits']():
                if target==str(patch.APPLE/name):
                    check(new.count(anchor)==1, 'C03 anchor lost '+name)
            print("syntax, pinned inputs, anchors and reverse",name, case,patch.sha(new.encode()))
    for symbol in ('fn seal()', 'fn meta_json()', 'fn summary()'):
        check(symbol in (HERE.parent/'C03/src/lab218_tail.rs').read_text(), 'missing C03 '+symbol)
    for name in ['meter.rs','meter/panel.rs','cpu.rs','cpu_menu.rs','cpu_export.rs']:
        subprocess.run([BIN/'rustfmt','--edition','2021','--check',HERE/name],check=True)
    print("MSL byte-for-byte reconstruction, two SHA256 records, Rust syntax OK")

def run_cpu(tmp):
    out=tmp/'cpu-unit'
    subprocess.run([BIN/'rustc','--edition','2021','--test','-C','opt-level=1',HERE/'cpu.rs','-o',out],check=True)
    subprocess.run([out,'--test-threads','1'],check=True)

def main():
    os.chdir(HERE)
    os.environ.update(TMPDIR=str(HERE/'tmp'),PYTHONDONTWRITEBYTECODE='1',CLANG_MODULE_CACHE_PATH=str(HERE/'tmp/clang'))
    tmp=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='cpu-'))
    static()
    run_cpu(tmp)
    print("CPU-only output",tmp)

if __name__=='__main__':
    main()
