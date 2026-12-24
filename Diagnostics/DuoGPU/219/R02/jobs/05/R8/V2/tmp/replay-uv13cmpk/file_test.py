"""Only synthetic registrations. No reconstruction of missing artifacts for actual runs."""
import json
from dataclasses import replace
from offline_close import ExitEvidence,snapshot
from collector_profile import bound_inventory

def exercise(good,listed,data,rev,opts,run,seal,reject):
    ok=ExitEvidence(0,False,None,False,False,0)
    bound=listed(good,data)
    def prior(raw): return snapshot(raw,data,run,rev,1)
    def verify(raw,proof=ok,options=None,before=None):
        return bound_inventory(raw,data,options or opts(rev),run,c03=rev,exit=proof,
                               prior=prior(raw) if before is None else before)
    assert verify(bound)==seal
    reject(verify,good)
    prefix,body=bound.split(b'Duo219 closed ')
    def mutate(change):
        state=json.loads(body)
        change(state['parts'])
        reject(verify,prefix+b'Duo219 closed '+json.dumps(state).encode()+b'\n')
    mutate(lambda parts:parts.clear())
    mutate(lambda parts:parts[0]['artifacts'].clear())
    mutate(lambda parts:parts[1]['artifacts'].clear())
    mutate(lambda parts:parts[1]['artifacts'].pop())
    mutate(lambda parts:parts[1]['artifacts'].__setitem__(0,parts[1]['artifacts'][1]))
    mutate(lambda parts:parts[1]['artifacts'].__setitem__(0,parts[0]['artifacts'][0]))
    mutate(lambda parts:parts[1]['artifacts'][0].update(bytes=True))
    mutate(lambda parts:parts[1]['artifacts'][0].update(crc32='wrong'))
    for code in [0,None,False,0.0,1,-15]:
        reject(verify,bound,code)
    for kwargs in [dict(poll=None,waited=0),dict(poll=False),dict(returncode=0.0),
                   dict(local_stop=True),dict(local_stop=0),dict(timeout=True),dict(killed=True),
                   dict(returncode=-15),dict(poll=-15,returncode=-15)]:
        reject(verify,bound,replace(ok,**kwargs))
    for key,bad in [('period',0),('quality',2),('v3_c03_revision',11-rev)]:
        wrong=opts(rev)
        setattr(wrong,key,bad)
        reject(verify,bound,ok,wrong)
    for file in sorted(data.glob('v[13].*')):
        raw=file.read_bytes()
        file.write_bytes(b'X'+raw[1:])
        reject(verify,bound)
        file.write_bytes(raw)
    # Prove stability of all 13 items even when the changed file is not in V1/V3 CRCs.
    for file in sorted(data.iterdir()):
        before=prior(bound)
        blob=file.read_bytes()
        file.write_bytes(b'X'+blob[1:])
        reject(verify,bound,ok,None,before)
        file.write_bytes(blob)
    path=data/'stages.csv'
    before=prior(bound)
    alt=data.parent/'new-stages'
    alt.write_bytes(path.read_bytes())
    alt.replace(path)
    reject(verify,bound,ok,None,before)
    before=prior(bound)
    reject(verify,bound,ok,None,replace(before,run='other'))
    reject(verify,bound,ok,None,replace(before,rev=11-rev))
    reject(verify,bound,ok,None,replace(before,log=b'other\n'))
    reject(verify,bound+b'Duo219 stale close_part V1 after close\n',ok,None,before)
    reject(verify,bound,ok,None,replace(before,log=prefix))
    reject(verify,bound,ok,None,replace(before,log=bound.split(b'V219 closed')[0]))
    assert verify(bound,ok,None,before)==seal
    assert verify(bound+b'normal trailing line\n',ok,None,before)==seal
    print('VB offline binding: empty actual, 8 malformed manifests, 15 exit faults, 8 CRC changes, 13 late changes, replacement and stale logs rejected')
    return bound

def daylight(data,raw,opts,rev,run,seal,reject):
    before=snapshot(raw,data,run,rev,0)
    ok=ExitEvidence(0,False,None,False,False,0)
    option=opts(rev)
    option.period=0
    assert bound_inventory(raw,data,option,run,c03=rev,exit=ok,prior=before)==seal
    option.period=1
    reject(bound_inventory,raw,data,option,run,c03=rev,exit=ok,prior=before)
    reject(bound_inventory,raw,data,option,run,c03=rev,exit=ok,prior=replace(before,period=1))
