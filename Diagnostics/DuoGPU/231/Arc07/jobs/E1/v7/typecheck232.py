from cpu232 import *
import os

def typecheck(out, real=True):
    source=(HERE/'observer_cpu.rs').read_text()
    uniforms=extract((A/'frame.rs').read_text(),'#[repr(C)]','/// Cabin camera index')
    if real:
        source=source.replace('pub(super) type Uniforms = [[u32;4];48];',
            'use bytemuck::{Pod,Zeroable};\n'+uniforms+'\nconst _:()=assert!(std::mem::size_of::<Uniforms>()==768);')
    source=source.replace('include!("observe232.rs");',(HERE/'observe232.rs').read_text())
    target=out/'observer_cpu.rs'
    target.write_text(source)
    dependencies={'serde':'72831374f1e13ebe','serde_json':'a8f4f6344832b90c',
                  'bytemuck':'65172d6a0498580e','metal':'8e6e26bc5c85ea1e'}
    cmd=[TOOLS/'rustc','--edition=2021','--crate-type=lib','--emit=metadata',target,'-o',out/'observer_cpu.rmeta']
    for key,value in dependencies.items():
        cmd+=['--extern', key+'='+str(lib(key,value))]
    for path in sorted(DEPS.glob('*/*/out')):
        if path.parent.parent.name.startswith('sky'):continue
        cmd+=['-L','dependency='+str(path)]
    external=DEPS/'foreign-types/71707a0a009250ab/out/libforeign_types-71707a0a009250ab.rlib'
    cmd+=['--extern','foreign_types='+str(external)]
    proc=subprocess.run(cmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(proc.stdout)
    label='f230 Uniforms 768 bytes and mock app state' if real else 'mocks only'
    (out/'observer_typecheck.txt').write_text('rustc --emit=metadata, '+label+'\n'+proc.stdout+'exit '+str(proc.returncode)+'\n')
    proc.check_returncode()

if __name__=='__main__':
    assert sys.argv[1].isalnum()
    root=HERE/'samples'/sys.argv[1]
    typecheck(root,real=False)
    out=root/'real-uniforms'
    out.mkdir()
    (out/'guard_generated.rs').write_bytes((root/'guard_generated.rs').read_bytes())
    typecheck(out)
