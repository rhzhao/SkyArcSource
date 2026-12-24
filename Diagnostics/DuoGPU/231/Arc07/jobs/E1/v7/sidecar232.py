"""Compile and exercise just the writer against isolated CPU-only dummy rows."""
from cpu232 import HERE, TOOLS, DEPS, extract, lib, subprocess, sys

def run(out):
    assert out.parent.samefile(HERE/'samples')
    compiled=(out/'trial.rs').read_text()
    writer=extract(compiled,'struct Run232 {','impl Trial {')
    (out/'run_generated.rs').write_text(writer)
    (out/'sidecar_cpu.rs').write_text((HERE/'sidecar_cpu.rs').read_text())
    cmd=[TOOLS/'rustc','--edition=2021','-C','embed-bitcode=yes','-C','lto=thin','--test',out/'sidecar_cpu.rs','-o',out/'sidecar_cpu',
         '--extern','serde_json='+str(lib('serde_json','a8f4f6344832b90c'))]
    for path in sorted(DEPS.glob('*/*/out')):
        if path.parent.parent.name not in ('serde_json','serde_core','itoa','memchr','zmij'):continue
        cmd+=['-L','dependency='+str(path)]
    subprocess.run(cmd,check=True)
    text=subprocess.check_output([out/'sidecar_cpu'],cwd=out,text=True)
    (out/'sidecar.log').write_text(text)
    print(text)
if __name__=='__main__':run(HERE/'samples'/sys.argv[1])
