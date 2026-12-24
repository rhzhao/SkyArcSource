"""Select the matching release target for each build. Run before provenance.audit."""
from provenance import *
import shutil
n=int(sys.argv[1])
require(n in (228,229,230),'scope')
target=P/'target'/('native-'+digest((str(source(n).resolve())+'\n').encode())[:20])
for key,arch in [('ios','aarch64-apple-ios/'),('mac','')]:
    src,=target.glob(arch+'release/build/sky-arc/*/out/lab219_manifest.txt')
    out=P/'logs'/f'manifest-{key}-b{n}.txt'
    if out.exists():require(sha(src)==sha(out),'stale transcript')
    else:
        with out.open('xb') as f:f.write(src.read_bytes())
    print(n,key,sha(out)[:12],target.name)
