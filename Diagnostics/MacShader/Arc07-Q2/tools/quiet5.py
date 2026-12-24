"""Mac GPU slot guard. Record compiler counts only. Never send signals to other tasks."""
import os,sys,subprocess,time,collections,re,json,datetime as dt
from pathlib import Path
M=Path(__file__).resolve().parents[1]
COMMANDS=set('xcodebuild xcbuild swift-driver swiftc swift-frontend swift-build swift-test swift-package swift-autolink-extract clang clang++ clang-cl clangd-scan-deps ld ld64 ld-classic lld ld.lld lipo dsymutil dwarfdump actool ibtool metal metallib metal-ar metal-link metal-as metal-tt rustc cargo rustdoc build-script-build cmake gmake make ninja bazel bazelisk buck2 gcc cc cc1 cc1plus g++ javac gradle gradlew esbuild rollup webpack tsc go compile gobuild ar ranlib libtool nasm buildtool PackagePlugin build-script-main codesign'.split())
def busy():
 s=subprocess.check_output(['/bin/ps','-axo','comm='],text=True,errors='replace',env={'LC_ALL':'C'})
 hits=collections.Counter()
 for line in s.splitlines():
  app=line.strip().split('/')[-1].strip('()')
  if app in COMMANDS or re.fullmatch('(?:clang|gcc|xcbuild|swiftc|rustc)-[.0-9]+',app):hits[app]+=1
 # Node build front-ends often outlive the compilers. Keep args in memory only.
 lines=subprocess.check_output(['/bin/ps','-axo','args='],text=True,errors='replace',env={'LC_ALL':'C'}).splitlines()
 # Xcode may keep a test-without-building control process for the lifetime of
 # a different session. Its name alone does not mean a compile. All compilers
 # and packaging processes in the same or other process trees still count.
 idle_only=sum(bool(re.match(r'^\S*/xcodebuild test-without-building(?: |$)',s)) for s in lines)
 if idle_only and hits.get('xcodebuild',0):
  n=hits['xcodebuild']-idle_only
  if n==0:del hits['xcodebuild']
  elif n>0:hits['xcodebuild']=n
 for s in lines:
  if re.match(r'^(?:\S*/)?(?:node|npm|yarn|bun|pnpm|deno|vite|npx)(?: |$)',s) and re.search(r'\b(build|tsc|compile|rollup|bundle|webpack)\b',s) and not re.search(r'(?:--watch|build-server|language-server|webpack-dev-server)',s):hits['js-build']+=1
 return dict(hits)
def testonly():
 a=subprocess.check_output(['/bin/ps','-axo','pcpu=,args='],text=True,errors='replace',env={'LC_ALL':'C'}).splitlines()
 return sum(1 for x in a if re.match(r'^\s*[0-9.]+\s+\S*/xcodebuild test-without-building(?: |$)',x))
def test_pcpu():
 a=subprocess.check_output(['/bin/ps','-axo','pcpu=,args='],text=True,errors='replace',env={'LC_ALL':'C'}).splitlines()
 return round(sum(float(x.split(None,1)[0]) for x in a if re.match(r'^\s*[0-9.]+\s+\S*/xcodebuild test-without-building(?: |$)',x)),2)
def now():return dt.datetime.now().astimezone().isoformat()
def preclear(n=15,timeout=5400):
 start=time.monotonic();quiet=start;old=None;record=[]
 while True:
  b=busy();t=time.monotonic()
  if b:quiet=t; n=max(n,15)
  if b!=old:
   record.append([now(),b]);old=b
  if t-quiet>=n:return record+[[now(),{}]]
  if t-start>timeout:raise RuntimeError('compiler remains active')
  time.sleep(1.5 if b else min(0.37,n+0.01-(t-quiet)))
def guarded(cmd,cwd,env,f,rec,save):
 rec['load_start']=os.getloadavg()
 rec['testonly_pcpu_start']=test_pcpu()
 rec['sample_period_target']=0.32
 rec['guard_version']='v5'
 rec['max_sample_interval']=0
 rec['timeout_seconds']=720 if rec.get("read") and rec.get("seq") else 300
 p=subprocess.Popen(cmd,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
 start=prev=time.monotonic();rec['nocmp_test_only_start']=testonly(); rec['last_check']=now(); rec['overlap']=[];rec['samples']=0
 try:
  while True:
   try:p.wait(timeout=rec["sample_period_target"])
   except subprocess.TimeoutExpired:pass
   b=busy();rec['samples']+=1; t=time.monotonic(); rec['max_sample_interval']=max(rec['max_sample_interval'],t-prev); prev=t
   if b:
    rec['overlap'].append([now(),b])
    if p.poll()==None:p.terminate()
    try:p.wait(timeout=6)
    except subprocess.TimeoutExpired:p.kill();p.wait()
    rec['exit']=p.returncode;rec['last_check']=now();save()
    raise InterruptedError('compiler overlap; discard')
   if p.returncode!=None:break
   if time.monotonic()-start>rec['timeout_seconds']:raise RuntimeError('Mac worker timeout')
 finally:
  if p.poll()==None:p.terminate();p.wait(timeout=6)
 rec['load_end']=os.getloadavg(); rec['testonly_pcpu_end']=test_pcpu()
 rec['nocmp_test_only_end']=testonly(); rec['last_check']=now()
 return p
if __name__=='__main__':
 print(busy())
