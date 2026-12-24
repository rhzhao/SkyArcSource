from cpu232 import *
import os

def typecheck(out):
    source=(HERE/'observer_cpu.rs').read_text()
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
    proc=subprocess.run(cmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(proc.stdout)
    (out/'observer_typecheck.txt').write_text('rustc --emit=metadata, mocks only\n'+proc.stdout+'exit '+str(proc.returncode)+'\n')
    proc.check_returncode()

if __name__=='__main__':typecheck(HERE/'samples'/sys.argv[1])
