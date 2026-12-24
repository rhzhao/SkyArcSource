"""Use old 225 rows and monkey-patched old host identities off device. No new performance claims."""
import tempfile,shutil,copy
import group,collect,check_pair,flight,validate228
from common import *
O=Path(os.environ['O'])
def reject(f,msg):
    try:z=f()
    except (RuntimeError,ValueError,AssertionError,KeyError):return
    if isinstance(z,dict) and z.get('valid')==False:return
    raise AssertionError(msg)
with tempfile.TemporaryDirectory(dir=group.P/'tmp') as tmp:
    base=Path(tmp); (base/'tmp').mkdir()
    (base/'jobs/E2').mkdir(parents=True); shutil.copyfile(group.P/'jobs/E2/independent.py',base/'jobs/E2/independent.py')
    for module in (group,collect,check_pair,flight,validate228):module.P=base
    for i in ('begin','end'):
        origin,=(O/'device').glob(i+'-*')
        shutil.copytree(origin,base/'device'/origin.name)
        group.meter(i)
    collect.certified=lambda b:load(O/'R2/pins.json')
    flight.source_for=validate228.source_for=lambda b:Path(os.environ['W'])/'platform/Apple/duo-nora.py'
    records=[]
    for i,n in enumerate(('r3-1A','r3-2F','r3-3F','r3-4A','r2-dusk-A')):
        label=n+'-'+n[-1]
        folder=base/'runs'/label
        src=O/'runs'/n
        shutil.copytree(src,folder)
        m=load(folder/'spec.json')
        (folder/'spec.json').write_text(json.dumps(dict(m,build=225)))
        cert=load(folder/'record.json')
        cert['hashes']['spec.json']=sha(folder/'spec.json')
        (folder/'record.json').write_text(json.dumps(cert))
        if i==4:
            check_pair.fixed(label)
            validate228.extra(label)
        else:
            x=flight.one(label)
            group.recheck(label,x)
            records.append(x)
        original=load(folder/'data/nora219.json')
        for mode in ('CRC','apple','low'):
            v=copy.deepcopy(original)
            if mode=='CRC':del v['files_crc32']['route218.csv']
            if mode=='apple':v['lab']['libs']['apple']['sha256']='x'*64
            if mode=='low':v['end_low_power']=1
            (folder/'data/nora219.json').write_text(json.dumps(v))
            reject(lambda:collect.check(folder),mode)
        (folder/'data/nora219.json').write_text(json.dumps(original))
        if i==4:
            log=folder/'launch.log'
            log.write_text(log.read_text().replace('settled=true pending=false','settled=false pending=true'))
            reject(lambda:collect.check(folder),'tiles')
        else:
            log=folder/'launch.log'
            log.write_text(log.read_text()+'\nMetal submission error\n')
            reject(lambda:collect.check(folder),'error')
            v=copy.deepcopy(original)
            v['end_thermal']=0 if v['end_thermal'] else 1
            (folder/'data/nora219.json').write_text(json.dumps(v))
            reject(lambda:validate228.extra(label),'thermal')
    print(group.summarize(records)['issues'])
    for key,val in [('build',229),('period',1),('battery',[0]),('heat',[1,0]),('warnings',['error']),('arm','bad'),('connection','usb')]:
        r=copy.deepcopy(records)
        r[2][key]=val
        reject(lambda:group.summarize(r),key)
    r=copy.deepcopy(records);r[-1]['cuts'][2]['fps']*=1.3
    reject(lambda:group.summarize(r),'fps')
    print('offline OK: 4 timing + 1 photo; 24 receipt negatives + 8 group negatives')
