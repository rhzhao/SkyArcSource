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
    c03=runpy.run_path(str(patch.D/'reviews/R5/01/input/C03/patch.py'))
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
            check(all(integrated.count(m)==1 for m in ('// I2-219 submission','// I2-220 postcommit')),'I2 R6 required')
            sources.append(('I2 R6',integrated))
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
            for marker in patch.HOOK_MARKERS.get(str(patch.APPLE/name),[]):
                check(marker not in old and new.count(marker)==1,"bad C03 marker "+marker)
            if case=='I2 R6':
                layer=overlay['transform'](overlay['RENDER'],new)
                check(overlay['transform'](overlay['RENDER'],layer,True)==new,'map overlay undo')
                print("I2 R6 opt-in map render overlay forward + reverse OK")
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
    raw={rel:(patch.D/'baseline/src218'/rel).read_text() for rel in patch.HOOK_MARKERS}
    applied={rel:patch.hooks_source(Path(rel).name,t,False) for rel,t in raw.items()}
    check(not patch.check_hook_set(raw,False) and patch.check_hook_set(applied,True),"marker set")
    rejected(patch.check_hook_set,raw,True)
    check(c03['_hook_state'](HERE/'full',patch.HOOK_MARKERS)=='all','C03 marker mismatch')
    check(c03['_hook_state'](patch.D/'baseline/src218',patch.HOOK_MARKERS)=='none','C03 baseline markers')
    for rel,tokens in patch.HOOK_MARKERS.items():
        rejected(patch.check_hook_set,{**applied,rel:raw[rel]},False)
        for token in tokens:
            rejected(patch.check_hook_set,{**applied,rel:applied[rel].replace(token,"")},False)
            rejected(patch.check_hook_set,{**applied,rel:applied[rel]+token},False)
    check(sum(map(len,patch.HOOK_MARKERS.values()))==17, 'missing R5 shell guard')
    render=str(patch.APPLE/'render.rs')
    stale=applied[render].replace(patch.HOOK_MARKERS[render][-1],"meter_notice")
    rejected(patch.check_hook_set,{**applied,render:stale},True)
    rejected(patch.hooks_source,"render.rs",stale,False)
    print("Missing 3D guard (old 16-marker state) rejected, both hook checks")
    print("17 I1 tokens, 3 partial files, 17 omissions, 17 duplicates and C03 all/none OK")
    for symbol in ('fn seal()', 'fn meta_json()', 'fn announce()', 'fn content()'):
        check(symbol in (patch.D/'reviews/R5/01/input/C03/src/lab218_tail.rs').read_text(), 'missing C03 '+symbol)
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
