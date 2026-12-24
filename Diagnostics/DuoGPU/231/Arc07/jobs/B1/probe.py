"""Probe the selected Xcode/iOS toolchain on the CPU. No project, device, simulator, downloads or Metal API."""
from pathlib import Path
import json, os, subprocess, sys, hashlib
ROOT = Path(__file__).resolve().parent
out = ROOT / (sys.argv[1] if len(sys.argv)>1 else 'toolcheck')
if out.resolve().parent != ROOT or out.exists(): raise SystemExit("Use a fresh subdirectory of this job")
out.mkdir()
tmp = ROOT/'tmp'
tmp.mkdir(exist_ok=True)
env = dict(os.environ,TMPDIR=str(tmp),XCRUN_NO_CACHE='1',CLANG_MODULE_CACHE_PATH=str(tmp/'clang'))
def run(*args):
    r = subprocess.run(args, cwd=out, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
    return dict(command=list(args),code=r.returncode,stdout=r.stdout.strip(),stderr=r.stderr.strip())
sdk = ('xcrun','--sdk','iphoneos')
results = {'developer':run('xcode-select','-p'), 'xcode':run('xcodebuild','-version')}
for flag in ('path','version','build-version'):
    results[flag] = run(*sdk, '--show-sdk-'+flag)
for tool in ['metal','metal-dis','metal-objdump','metal-tt','metallib','air-dis','llvm-dis','metal-shaderconverter']:
    results[tool] = run(*sdk,'--find',tool)
results['driver'] = run(*sdk,'metal','--version')
# Driver health check only. The Apple target floor is copied from the archived iOS LC_BUILD_VERSION.
# No app formula, no claim of matching runtime CompileOptions, no PSO creation or invocation.
probe = out/'smoke.metal'
probe.write_text('#include <metal_stdlib>\nfragment float4 b1_smoke(float4 p [[position]]) { return p * 0.5f; }\n')
results['smoke'] = run(*sdk,'metal','-mios-version-min=17.0','-c',probe.name,'-o','smoke.air')
results['source_sha256'] = hashlib.sha256(probe.read_bytes()).hexdigest()
results['smoke_air_created'] = (out/'smoke.air').is_file()
(out/'toolchain.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
for k,v in results.items():
    if isinstance(v,dict): print(k,v['code'], (v['stdout'] or v['stderr']).splitlines()[-1][:210])
print('AIR present', results['smoke_air_created'])
