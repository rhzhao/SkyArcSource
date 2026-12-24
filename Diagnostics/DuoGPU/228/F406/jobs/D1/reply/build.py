from pathlib import Path
import subprocess
tool=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust')
rust=tool/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'
bld=tool/'target/release/build'
libs={'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e'}
args=[str(rust),'--edition=2021','-O','-Adead_code','-Aunused_variables','probe.rs','-o','probe']
for key,h in libs.items():
    args+=['--extern',f'{key}={bld/key/h/"out"/("lib"+key+"-"+h+".rlib")}']
for name in ('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
    for d in sorted((bld/name).glob('*/out')): args+=['-L','dependency='+str(d)]
subprocess.run(args,check=True)
subprocess.run(['./probe'],check=True)
