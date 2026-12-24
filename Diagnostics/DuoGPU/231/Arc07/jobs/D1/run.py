#!/usr/bin/env python3
"""Reproduce D1 with a fresh child directory. No network, engine build, device or GPU."""
import csv, hashlib, json, os, pathlib, re, subprocess, sys, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent
BASE = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
O = BASE/'228/F406'
OLD = O/'jobs/D1'
B = O/'work/f230/graphics'
R = O/'runs/r6-day-F'
TOOL = Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust')
RUST = TOOL/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'
PREBUILT = TOOL/'target/release/build'
PINS = {
    OLD/'frozen.sha256': '00aceb0aa788f46b72b4f0724c1bf11a9e1128ad828e45eec45e89e9c2c72522',
    OLD/'frozen.rs': '4e7ac39225bf335f4a2ffb12587f795de158e6f580fc397bc45fde8102360ce6',
    OLD/'parent.csv': '487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b',
    OLD/'poses.csv': '8ac7cf29fd759f6cf54bebe88b0d020850c915fb63f83e065119b9f99621fdad',
    OLD/'whole.csv': 'c4822ad6db419789c1dba48d02c353f9ac3062ec5a0c3a3209f8f69ae3d1dfd2',
    R/'record.json': '0b9d5eeeb34c76a2b65789206e46551a4f9c1e605172e79e0ec757be9530f106',
    B/'src/apple/pipeline.rs': '90c74fe92d9791d5054c0b27033b6a1687dc92f4294eb38661926cdea48a8132',
    B/'src/apple/bench219/F/daylight.metal': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
}
def require(x, what):
    if not x: raise ValueError(what)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def verify():
    result = {}
    def check(p, h):
        actual = sha(p)
        require(actual == h, (p,actual,h))
        result[str(p)] = actual
    for p, h in PINS.items(): check(p,h)
    # The archived reader uses the older atlas paths. Pin those sources AND
    # verify Build 230 geometry, host and assets against exactly the same hashes.
    for line in (OLD/'frozen.sha256').read_text().splitlines():
        h,p = line.split('  ',1)
        if '/work/solar225/graphics/' in p:
            check(Path(p),h)
            check(B/p.split('/work/solar225/graphics/')[1],h)
        elif p.endswith('.rlib'): check(Path(p),h)
    rec = json.loads((R/'record.json').read_text())
    require((rec['build'],rec['mode'],rec['period'],rec['arm'],rec['rows'])==(230,'nora-photos',0,'F',690), 'run')
    for name in ('nora219.json','flight.csv','nora.csv','route218.csv'):
        check(R/'data'/name,rec['hashes']['data/'+name])
    meta=json.loads((R/'data/nora219.json').read_text())
    shader=PINS[B/'src/apple/bench219/F/daylight.metal']
    require(meta['build']=='230' and meta['lab']['libs']['daylight']['sha256']==rec['sha']==shader
            and meta['lab']['actual']=='F' and not meta['interrupted'],'lab')
    def rows(name):
        p=R/'data'/name
        require(f"{zlib.crc32(p.read_bytes()):08x}"==meta['files_crc32'][name], name+' bytes')
        with p.open() as f: return list(csv.DictReader(f))
    nora,flight,route=map(rows,('nora.csv','flight.csv','route218.csv'))
    require(len(nora)==len(flight)==len(route)==690,'count')
    poses=[]
    for j,(n,f,r) in enumerate(zip(nora,flight,route),1):
        require(n['serial']==r['serial']==str(j) and n['t']==f['t'] and n['id']==f['id'] and n['aircraft']=='Arc07', (j,'pose'))
        require([f[k] for k in 'period quality weather rt fx w h out_w out_h status interrupted'.split()]
                == '0 1 0 1 1 1536 1081 2853 2007 4 0'.split(),(j,'quality'))
        require(all(r[k]=='F' for k in ('arm','requested','actual','library_origin')) and r['library']=='2' and r['library_sha256']==shader and r['resources']==meta['lab']['resources'],(j,'library'))
        poses.append(','.join([str(j),f['t'],n['shot'],f['x'],f['y'],f['z'],n['cx'],n['cy'],n['cz']]))
    require((OLD/'poses.csv').read_text().splitlines()==poses,'230 and archived pose/shot data')
    return ''.join(f'{h}  {p}\n' for p,h in sorted(result.items()))
def main():
    require(ROOT==BASE/'231/Arc07/jobs/D1','D1 only')
    require(len(sys.argv)==2 and re.fullmatch('[A-Za-z][A-Za-z0-9_-]*',sys.argv[1]),'python3 -B run.py new_run_name')
    os.environ.update(TMPDIR=str(ROOT/'tmp'), PYTHONDONTWRITEBYTECODE='1')
    out=ROOT/sys.argv[1]
    out.mkdir()
    os.chdir(out)
    pin=verify()
    Path('inputs.sha256').write_text(pin)
    version=subprocess.check_output([str(RUST),'--version','--verbose'],text=True)
    require('rustc 1.100.1' in version,'toolchain')
    Path('compiler.txt').write_text(version)
    args=[str(RUST),'--edition=2021','-O','-Adead_code','-Aunused_variables',str(ROOT/'project.rs'),'-o','project']
    for k,h in {'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e'}.items():
        args+=['--extern',f'{k}={PREBUILT/k/h/"out"/("lib"+k+"-"+h+".rlib")}']
    for k in ('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
        for p in sorted((PREBUILT/k).glob('*/out')): args+=['-L','dependency='+str(p)]
    Path('build.json').write_text(json.dumps(args, indent=2)+'\n')
    subprocess.run(args,check=True)
    with open('receipt.log','x') as f:
        subprocess.run(['./project'],stdout=f,check=True)
    require(pin==verify(),'input changed during run')
    print(Path('receipt.log').read_text(),end='')
    print('Pinned inputs matched before and after. Arc07 / 230 / F / daylight / 690 poses confirmed.')
    Path('outputs.sha256').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(out.iterdir())
        if p.suffix in {'.csv','.log','.z','.txt','.json'}))
if __name__=='__main__': main()
