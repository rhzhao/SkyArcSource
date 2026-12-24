"""Source-comment sensitivity only. Correct iOS-specific Metal 2.4 switch."""
from compile_ios import *
out=(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'batch')).resolve()
need(out.parent==ROOT and out.exists(),'job-local batch required')
pins=json.loads((out/'inputs.json').read_text())
d=out/'ios24'
d.mkdir()
launch=SDK+['metal','-mios-version-min=17.0','-fmodules-cache-path='+str(CACHE),'-std=ios-metal2.4','-O2','-fmetal-math-mode=fast','-fmetal-math-fp32-functions=fast','-c']
details=run(launch+['-###','../input/F.daylight.metal','-o','F.daylight.air'],d)
(d/'driver.json').write_text(json.dumps(details,indent=2)+'\n')
need(details['rc']==0 and 'air64_v26-apple-ios17.0.0' in details['stderr'] and str(CACHE) in details['stderr'],'driver')
index=[]
for r in pins[:9]:
    name=r['target']
    need(hashfile(out/r['copy'])==r['sha256'],'input drift')
    air=d/(name+'.air')
    ll=d/(name+'.ll')
    stage=run(launch+['../'+r['copy'],'-o',air.name],d)
    record=dict(profile='ios24',source=r['sha256'],target=name,stage='offline AIR before PSO and hardware specialization',compile=stage)
    if stage['rc']==0:
        record['air']=hashfile(air)
        decomp=run(SDK+['metal-objdump','--disassemble',air.name],d)
        need(decomp['rc']==0 and 'target triple = "air64_v26-apple-ios17.0.0"' in decomp['stdout'] and ' @facade_fs(' in decomp['stdout'],'invalid AIR')
        ll.write_text(decomp.pop('stdout'))
        record['read']=decomp
        record['ll']=hashfile(ll)
    index.append(record)
    (d/(name+'.log.json')).write_text(json.dumps(record,indent=2)+'\n')
    print(name,stage['rc'],record.get('air','')[:10],stage['stderr'].count('warning:'),flush=True)
(d/'compile.json').write_text(json.dumps(index,indent=2)+'\n')
