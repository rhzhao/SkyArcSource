"""Exercise the caller-owned launch ledger and refusal of forged test/real mixtures."""
from datetime import datetime,timedelta
from pathlib import Path
import copy,json,sys
from sample232 import HERE,opts,put,load,digest,anchor
from reproduce_v6 import clone,change
import collect232 as c
import compare232 as d

def run(out):
    root=out/'ledger'
    root.mkdir()
    pair=[clone(out/k,root/k) for k in ('TEST-DUSK','TEST-DUSK-FN')]
    entries=[]
    for folder in pair:
        marker=load(folder/'spec.json')
        entries.append(dict(name=folder.name,spec=digest(folder/'spec.json'),at=marker['at']))
    put(root/'debits.json',entries)
    options=opts(out)
    for i,folder in enumerate(pair):
        sealed=c.check(folder,**options,debits=entries[:i+1])
        assert sealed['chronology']['controller']['debit']['ordinal']==i+1 and sealed['synthetic']
        put(folder/'record.json',dict(**sealed,hashes=c.hashes(folder)))
        assert c.extra(folder,**options,debits=entries)==sealed
    result=d.compare(pair,**options,debits=entries)
    put(root/'pair.json',result)
    assert result['comparison']=='identical decoded RGBA only' and result['grant_timing'] is False
    checks=[]
    def fail(key,packet,reason):
        put(root/(key+'.json'),packet)
        try:c.extra(pair[0],**options,debits=packet)
        except ValueError as e:
            assert reason in str(e),(key,e)
            checks.append(dict(case=key,reason=str(e)))
        else:raise AssertionError('incorrectly accepted '+key)
    a,b=entries
    fail('empty',[],'Independent launch ledger')
    fail('duplicate',[a,a],'duplicate launch debit')
    fail('wrong-name',[b],'duplicate launch debit')
    fail('wrong-spec',[dict(a,spec='b'*64)],'spec mismatch')
    fail('reversed',[b,a],'Unordered')
    fail('malformed',[dict(a,other='extra')],'Malformed')
    fail('early',[dict(a,at='2020-01-01T00:00:00+00:00')],'outside controller window')
    fail('late',[dict(a,at=load(pair[0]/'after.json')['at'])],'outside controller window')
    failures=(datetime.fromisoformat(load(pair[0]/'ended.json')['at'])+timedelta(seconds=179.999))
    fail('early-next',[a,dict(b,at=failures.isoformat())],'violates cooldown')
    # All receipt synthetic flags removed. No trusted debit must stop immediately.
    # A simulated debit cannot turn a marked synthetic launch log into a real receipt.
    erased=clone(pair[0],root/'TEST-ERASED-FLAGS')
    for key in ('spec.json','before.json','after.json','ended.json','data/nora219.json'):
        change(erased/key,lambda r:r.pop('synthetic'))
    opt=copy.deepcopy(options)
    opt['bundle'].pop('synthetic')
    entry=[dict(a,name=erased.name,spec=digest(erased/'spec.json'))]
    for ledger,message in [(None,'Independent launch ledger'),(entry,'Mixed test and real launch logs')]:
        try:c.check(erased,**opt,debits=ledger)
        except ValueError as err:
            assert message in str(err)
            checks.append(dict(case='lost-test-markers',reason=str(err)))
        else:raise AssertionError('simulated launch treated as authentic')
    put(root/'summary.json',dict(synthetic=True,passed=len(checks),results=checks,
                                 identity_verified=False,grant_timing=False))
    print('Synthetic external ledger pair rechecked, refusals',len(checks))
if __name__=='__main__':
    assert sys.argv[1].isalnum()
    run(HERE/'samples'/sys.argv[1])
