from pathlib import Path
import os,sys
app=Path(os.environ['D'])/'work/app'
build=int(sys.argv[1])
assert 219 <= build < 300
edits={'graphics/Cargo.toml':('version = "0.10.31"','version = "0.10.32"'),
       'Cargo.lock':('name = "sky-arc"\nversion = "0.10.31"','name = "sky-arc"\nversion = "0.10.32"'),
       'graphics/src/apple/host.rs':('SkyArc 218 · Metal check',f'SkyArc {build} · Metal check'),
       'platform/Apple/build-native.sh':('CFBundleVersion="218"',f'CFBundleVersion="{build}"')}
files={}
for rel,(s,t) in edits.items():
 a=app/rel; raw=a.read_text()
 assert raw.count(s)==1,rel
 files[a]=raw.replace(s,t)
for p,v in files.items(): p.write_text(v)
