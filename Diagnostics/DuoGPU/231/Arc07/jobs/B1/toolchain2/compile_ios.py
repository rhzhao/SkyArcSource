"""Standalone per-library iOS AIR. No project, PSO compiler, device, Metal API or GPU."""
from pathlib import Path
import os, csv, re, json, hashlib, subprocess, sys
ROOT=Path(__file__).resolve().parent
B1=ROOT.parent
D=B1.parent.parent
HOST=D/'work/f231/graphics/src/apple'
SDK=['xcrun','--sdk','iphoneos']
TMP=B1/'tmp'
CACHE=TMP/'metal-module'
ENV=dict(os.environ,TMPDIR=str(TMP),CLANG_MODULE_CACHE_PATH=str(CACHE),XCRUN_NO_CACHE='1')
def need(ok,why):
    if not ok: raise ValueError(why)
def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(cmd,cwd):
    r=subprocess.run(cmd,cwd=cwd,env=ENV,capture_output=True,text=True,timeout=90)
    return dict(command=cmd,rc=r.returncode,stdout=r.stdout,stderr=r.stderr)
def freeze(out):
    result=B1/'result'
    checks=json.loads((result/'checks.json').read_text())
    need(hashfile(result/'sources.csv')==checks['hashes']['sources.csv'],'historical source index')
    source={}
    for r in csv.DictReader((result/'sources.csv').open()):
        if r['build']!='225':continue
        arm,lib=r['arm'],r['library']
        file=HOST/'bench219'/arm/(lib+'.metal') if arm!='A' else Path(r['source'])
        need(hashfile(file)==r['sha256'],'baseline source')
        source[arm+'.'+lib]=(file,r['sha256'])
    p=(HOST/'pipeline.rs').read_text()
    for arm in ('FK','FTW','FRQ'):
        file=HOST/'diag231'/(arm+'.metal')
        want,=re.findall(r'include_str!\("diag231/'+arm+r'\.metal"\), "([a-f0-9]{64})"',p)
        need(hashfile(file)==want,arm+' diag code')
        source[arm+'.daylight']=(file,want)
    need(len(source)==9,'wrong input count')
    directory=out/'input'
    directory.mkdir()
    input_rows=[]
    for label,(file,want) in source.items():
        dest=directory/(label+'.metal')
        dest.write_bytes(file.read_bytes())
        need(hashfile(dest)==want and 'function_constant' not in dest.read_text(),label)
        input_rows.append(dict(target=label,source=str(file),sha256=want,copy=str(dest.relative_to(out)),constants='none in MSL'))
    for fn in ['pipeline.rs','scene.rs']:
        f=HOST/fn
        dest=directory/fn
        dest.write_bytes(f.read_bytes())
        need(hashfile(dest)==hashfile(f),fn+' mutated during snapshot')
        input_rows.append(dict(target=fn,source=str(f),sha256=hashfile(f),copy=str(dest.relative_to(out)),constants='host evidence'))
    (out/'inputs.json').write_text(json.dumps(input_rows,indent=2)+'\n')
    return input_rows[:9]
def compile_all(out,inputs):
    versions=[['xcode-select','-p'],['xcodebuild','-version']]+[SDK+[f] for f in ('--show-sdk-path','--show-sdk-version','--show-sdk-build-version')]
    versions+=[SDK+[tool,flag] for tool,flag in [('metal','--version'),('metal-objdump','--version'),('metal-tt','-version')]]
    versions+=[SDK+['--find',tool] for tool in ['metal','metal-objdump','metal-tt','metallib','metal-dis','llvm-dis']]
    meta=[run(cmd,out) for cmd in versions]
    (out/'versions.json').write_text(json.dumps(meta,indent=2)+'\n')
    need(all(v['rc']==0 for v in meta[:8]) and meta[3]['stdout'].strip()=='27.3' and '27C47' in meta[1]['stdout'],'ios toolchain drift')
    flags=SDK+['metal','-mios-version-min=17.0','-fmodules-cache-path='+str(CACHE)]
    profiles={'default':[], 'explicit':['-std=metal3.1','-O2','-fmetal-math-mode=fast','-fmetal-math-fp32-functions=fast'],
              'comment24':['-std=metal2.4','-O2','-fmetal-math-mode=fast','-fmetal-math-fp32-functions=fast']}
    index=[]
    for profile,extra in profiles.items():
        d=out/profile
        d.mkdir()
        launch=flags+extra+['-c']
        details=run(launch+['-###','../input/F.daylight.metal','-o','F.daylight.air'],d)
        (d/'driver.json').write_text(json.dumps(details,indent=2)+'\n')
        need(details['rc']==0 and 'air64_v26-apple-ios17.0.0' in details['stderr'] and str(CACHE) in details['stderr'],('driver',profile))
        for r in inputs:
            name=r['target']
            src=out/r['copy']
            need(hashfile(src)==r['sha256'],'source changed')
            air=d/(name+'.air')
            ll=d/(name+'.ll')
            cmd=launch+['../'+r['copy'],'-o',air.name]
            stage=run(cmd,d)
            record=dict(profile=profile,source=r['sha256'],target=name,stage='offline AIR before PSO and hardware specialization',compile=stage)
            if stage['rc']==0:
                record['air']=hashfile(air)
                decomp=run(SDK+['metal-objdump','--disassemble',air.name],d)
                need(decomp['rc']==0 and 'target triple = "air64_v26-apple-ios17.0.0"' in decomp['stdout'] and ' @facade_fs(' in decomp['stdout'],'invalid AIR')
                ll.write_text(decomp.pop('stdout'))
                record['read']=decomp
                record['ll']=hashfile(ll)
            index.append(record)
            (d/(name+'.log.json')).write_text(json.dumps(record,indent=2)+'\n')
            print(profile,name,stage['rc'],record.get('air','')[:10],stage['stderr'].count('warning:'),flush=True)
    (out/'compile.json').write_text(json.dumps(index,indent=2)+'\n')
    need(all(i['compile']['rc']==0 for i in index if i['profile']!='comment24'),'default profile compile failures')
if __name__=='__main__':
    out=(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'batch')).resolve()
    need(out.parent==ROOT and not out.exists(),'new job-local directory required')
    out.mkdir()
    CACHE.mkdir(exist_ok=True)
    compile_all(out,freeze(out))
