"""Run the exact isolated command changes against a CPU recording stub and genuine page 7."""
from common import *
from contract import snippets,fill
import subprocess,stat
def archive(p):
    assert p.resolve()==p and p.parent.parent==J and p.name=='probe' and p.stat().st_nlink==1
    b=p.read_bytes();home=os.fsencode(Path.home());key=b'@RUST_CACHE@'.ljust(len(home),b'_')
    assert len(home)==len(key) and key not in b and b[:4]==bytes.fromhex('cffaedfe')
    assert b.count(home)==b.count(home+b'/Library/Developer/SkyArc/Rust/cargo/registry/src/')
    if home in b:
        p.chmod(stat.S_IMODE(p.stat().st_mode)&0o666)
        with p.open('r+b') as f:
            for x in re.finditer(re.escape(home),b):
                f.seek(x.start());assert f.write(key)==len(key)
        assert p.read_bytes()==b.replace(home,key)
def run(tag):
    assert re.fullmatch('cpu[a-z0-9_]{1,20}',tag)
    out=J/tag;out.mkdir(exist_ok=False)
    parts=snippets()
    parts['GUARD']=parts['GUARD'].split('    let mut bindings = relocate.then(')[0]
    prefix=(R/'cpu/model.rs').read_text().split('#[derive(Clone, Copy)]\npub struct Pose {')[0]
    assert prefix.rstrip().endswith('assert!(city.done());\n}')
    parts['DECODE']=prefix.replace('#![allow(dead_code,unused_variables)]','#![allow(dead_code,unused_variables,unused_imports)]')
    code=fill((J/'probe.rs.in').read_text(),parts)
    assert 'extern crate metal' not in code and 'MTLDevice' not in code
    (out/'probe.rs').write_text(code)
    inputs=[J/n for n in ['selftest.py','patch.py','common.py','contract.py','probe.rs.in','expected_binding.csv','expected_draws.csv','D3RELOC.patch','index.rs.in']]
    inputs.extend([R/'cpu/model.rs',R/'cpu_inputs.sha256',R2/'expected_f.csv',R2/'expected_tile.csv',R2/'replay1/decoded_tiles.csv',
              R/'D3CUT.csv',L/'graphics/assets/atlas152/04.z'])
    args=[T/'rustc','--edition=2021','-O','--cfg','test','probe.rs','-o','probe']
    for p,h in manifest(R/'cpu_inputs.sha256',R).items():
        if p==T/'rustc' or p.suffix=='.rlib':
            assert sha(p.read_bytes())==h;inputs.append(p)
            if p.suffix=='.rlib':
                args.extend(['--extern',p.name[3:].split('-')[0]+'='+str(p)])
                dep=p.parents[3]
    for pkg in ['bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if']:
        for sub in sorted((dep/pkg).glob('*/out')):args.extend(['-L','dependency='+str(sub)])
    env=dict(os.environ,TMPDIR=str(out),CARGO_NET_OFFLINE='true',RUST_BACKTRACE='0')
    for k in ('ATLAS_CLAY','ATLAS_REFERENCE','ATLAS_DISTRICTS'):env.pop(k,None)
    res=subprocess.run(args,env=env,cwd=out)
    if res.returncode:raise SystemExit('record-only probe compile error')
    try:
        x=subprocess.run([out/'probe'],cwd=out,env=env,capture_output=True,text=True)
        print(x.stdout,end='');print(x.stderr[:900],end='')
        assert x.returncode==0 and x.stdout.count(' rejected')==29 and x.stdout.count(' accepted')==3 and not x.stderr
        print('CRC and byte checks on the actual suffix passed. A single scratch object was reused.')
        listed(inputs,'selftest_inputs.sha256')
    finally:
        archive(out/'probe')
if __name__=='__main__':run(sys.argv[1])
