"""Reproduce the two R7 failures entirely in R8/tmp. Requires the pinned input."""
from host_check import RUST, ROOT, B, P, read, between, cpu, os, tempfile, subprocess, Path

def main():
    assert __debug__ and ROOT != P
    bins=Path(tempfile.mkdtemp(dir=ROOT/'tmp',prefix='parent-'))
    env=dict(os.environ,TMPDIR=str(bins),CLANG_MODULE_CACHE_PATH=str(bins/'clang'))
    run=between(read(B/'world/survey.rs'),'pub(crate) fn mirror_runs(', '#[cfg(test)]')
    base=read(P/'caps_check.rs').replace('// ORIGINAL_MIRROR_RUNS',run)
    assert read(P/'host.py')==read(ROOT/'host.py')
    assert read(P/'page/pairs.csv')==read(ROOT/'page/pairs.csv')
    base=base.replace('fn main() {','fn unused_caps() {')
    driver=base+'\n'+cpu(read(B/'apple/scene.rs'),read(B/'apple/pipeline.rs'),P)+'''
fn main() {
    route::parent_witness(std::env::args().nth(1).unwrap().parse().unwrap());
}
'''
    (bins/'jf1_caps.rs').write_text(read(P/'jf1_caps.rs'))
    (bins/'cpu.rs').write_text('#![allow(dead_code)]\n'+driver)
    subprocess.run([RUST/'rustc','--edition=2021','--cfg','test','cpu.rs','-o','witness'],cwd=bins,env=env,check=True)
    for case in (24,25,26,31,32):
        proc=subprocess.run([bins/'witness',str(case)],cwd=bins,env=env,capture_output=True,text=True)
        if proc.returncode: raise RuntimeError(proc.stdout+proc.stderr)
        print(proc.stdout,end='')

if __name__=='__main__': main()
