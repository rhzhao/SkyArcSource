"""Accept an expected bit mismatch only after both complete five-library runs."""
import re
import patch
from verify import check,compile_cpu

def classify(fast,rc,log):
    check(rc==(1 if fast else 0),'unexpected exit '+str(rc))
    rows=re.findall(r'^(\w+) N=(\d+) .*? A/split changed=(\d+) maxULP=(\d+) A/on changed=(\d+) maxULP=(\d+)$',log,re.M)
    check(tuple(row[0] for row in rows)==patch.LIBS,'missing or duplicate libraries')
    for name,n,split,ulp,on,maxulp in rows:
        check(n=='8192' and split==ulp=='0','invalid control '+name)
        check((int(on)>0)==fast and (int(maxulp)>0)==fast,'wrong stage '+name)
    check(bool(re.search(r'^word=\d+ .* [0-9a-f]{8} [0-9a-f]{8}$',log,re.M))==fast,'missing word evidence')

def must_fail(fast,rc,log):
    try:
        classify(fast,rc,log)
    except AssertionError:
        return
    raise AssertionError('accepted a malformed negative')

def run_negative(name,unit):
    for fast in (False,True):
        rc,log=compile_cpu(unit,name,fast,capture=True)
        print(log,end='',flush=True)
        classify(fast,rc,log)
        must_fail(fast,rc,log[:log.index('daylight N=')])
        must_fail(fast,rc,log.replace('A/split changed=0','A/split changed=1',1))
        must_fail(fast,rc,log.replace('N=8192','N=8191',1))
        if fast:
            must_fail(True,1,'')
            must_fail(True,1,log.replace('A/on changed=', 'A/on changed=0 invalid=',1))
    token='candidate.compare(reference,events);'
    check(unit.count(token)==1,'truncation hook')
    broken=unit.replace(token,'if(slot==0 && i==0)events.pop_back(); '+token)
    rc,log=compile_cpu(broken,name+'-truncate',True,capture=True)
    check(rc==73 and 'event count changed' in log and ' N=' not in log,'expected first-library truncation')
    must_fail(True,rc,log)
    print('REJECTED',name,'O0/5 clean, O2/5 explicit on divergence, split clean. Truncated event exit 73 rejected. Missing library, count and split mutations rejected.')
