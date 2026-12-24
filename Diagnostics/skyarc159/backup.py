import sys,subprocess,pathlib,hashlib,zipfile,shutil,os,stat
from pathlib import Path
t=Path('/tmp/skyarc159')
path=Path('reports/rust160')
dest=path/'SkyArc-SWRT-0.10.10-b159.zip'
inputs=['AGENTS.md','Cargo.toml','Cargo.lock','build-mac.sh','tools/rust-env.sh','vendor','apps','crates','fixtures','maps/02-Kovik-v5','graphics/assets','graphics/shaders','graphics/src','graphics/Cargo.toml','graphics/tests','graphics/examples','graphics/Info.plist','platform/Apple/FlightLab','platform/Apple/compile-engine.sh','platform/Apple/build-flight.sh','platform/Apple/SkyArc.xcodeproj/project.pbxproj','Architecture/InterfaceContract.md','reports/cycle01010/looks.csv']
files=[]
for name in inputs:
 p=Path(name);assert p.exists(),name
 for f in (sorted(p.rglob('*')) if p.is_dir() else [p]):
  if not f.is_file() or any(x in f.parts for x in ['.DS_Store','__pycache__','xcuserdata','.git','target']) or f.suffix in ('.pyc','.mobileprovision','.p12','.pem'):continue
  files.append(f)
with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=2) as archive:
 hashes=[]
 for f in files:
  s=f.read_bytes()
  archive.write(f)
  hashes.append(hashlib.sha256(s).hexdigest()+'  '+str(f))
 archive.writestr('SWRT.sha256','\n'.join(hashes)+'\n')
 archive.writestr('BASELINE.txt','SkyArc 0.10.10 Build 159. Identical shader sources to 158. Includes uncommitted files from '+subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()+'. Verify with shasum -a 256 -c SWRT.sha256. Build on arm64 macOS with Rust, Xcode and ./build-mac.sh. This is the software scene-ray and C17 reference.\n')
print('wrote',len(files),dest.stat().st_size,flush=True)
with zipfile.ZipFile(dest) as z:z.extractall(t/'restore')
(path/'SWRT.sha256').write_text(hashlib.sha256(dest.read_bytes()).hexdigest()+'  '+dest.name+'\n')
for f in ['build-mac.sh','platform/Apple/compile-engine.sh','platform/Apple/build-flight.sh']:
 (t/'restore'/f).chmod(0o755)
