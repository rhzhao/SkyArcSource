"""Check the R7 CPU evidence, including intentionally divergent outputs, on the recorded toolchain."""
import csv
import re
from collections import Counter
from pathlib import Path
from hashlib import sha256
from patch import LIBS
from verify import check, HERE


def blocks(s,tag):
    parts=s.split(tag+' -O')
    check(len(parts)==4,tag+' flags')
    for i,(part,flags) in enumerate(zip(parts[1:],('0 -ffp-contract=off','2 -ffp-contract=fast','2 -ffast-math'))):
        check(part.splitlines()[0]==flags,tag+' order')
        rows=re.split(r'^(\w+) N=',part,flags=re.M)
        check(tuple(rows[1::2])==LIBS,tag+' missing library')
        for name,body in zip(rows[1::2],rows[2::2]):
            yield i,name,body


def metrics(body,key):
    matches=re.findall('^ '+key+r' (.*)$',body,re.M)
    check(len(matches)==1,key)
    return dict((k,int(v)) for k,v in re.findall(r'(\w+)=(\d+)',matches[0]))


def contact(s):
    check(s.count('contact directed=320 far=126')==3,'directed')
    for i,name,body in blocks(s,'contact'):
        check(body.startswith('4096 fast=1418 contact=1104 rayCalls=3723 staleFallback=118'),'contact samples')
        for variant in ('split','on'):
            mode=i if variant=='on' and name in ('hardware','night') else 0
            wave=(0,616,2043)[mode]
            color=7 if mode==2 else 0
            check(metrics(body,variant+' delta')==dict(AO=color,wave=wave,normal=0,ray=0,
                  output=color,eventTrace=color,callCount=0),'contact differences')
            check((' '+variant+' beforeFog=0 farAO=0 farOut=0\n') in body,'contact trace')
            check((' '+variant+' changed='+str(wave)+' ') in body,'contact count')
    check(s.count('first output on i=375 fast=0 lane=0 out=3cf28980/3cf28982')==2,'fast-math witness')


def zero(s):
    lake,spray=s.split('spray standalone')
    for tag,text in [('lake',lake),('spray',spray)]:
        for i,name,body in blocks(text,tag+'-zero'):
            check(body.startswith('8192 ') and ' HOLD '+name+':' in body,'zero samples')
            check(not any(metrics(body,'split').values()),'split drift')
            m=metrics(body,'on')
            fast_lake=i==2 and tag=='lake'
            dead=(2208,2154,2154+(name not in ('hardware','night')))[i] if tag=='lake' else (3232,3210,3210)[i]
            check(m['deadWhiteOrSpray']==dead and m['retainedSamples']==0,'inactive change')
            check(m['output']==([23,32,44,35,20][LIBS.index(name)] if fast_lake else 0),'output')
            check(bool(m['liveAny'])==fast_lake,'live delta')
    check(lake.count('first output change')==5 and 'first output change' not in spray,'output witnesses')


def run():
    for name,probe in [('zero',zero),('contact',contact)]:
        s=(HERE/(name+'.txt')).read_text()
        probe(s)
        for bad in (s.replace('hardware N=','missing N=',1),s.replace('output=0','output=1',1),s.split('-ffast-math')[0]):
            try:probe(bad)
            except (AssertionError,ValueError):continue
            raise AssertionError('log mutant survived')
        print(name,'five library records in all three modes, known differences reproduced. Wrong library, split and truncated logs rejected.')
    log=(HERE/'interleave.txt').read_text()
    check(log.count('synthetic +8ulp probe wrong winner=128/128')==4,'wrong winner')
    files=sorted(HERE.glob('preempt-*.csv'))
    check(len(files)==4,'trace count')
    for p in files:
        check(sha256(p.read_bytes()).hexdigest() in log,p.name)
        with p.open() as f:rows=list(csv.DictReader(f))
        check(len(rows)==4608,'directed rows')
        keys=Counter()
        for r in rows:
            check((r['original'],r['kind'],r['id'])==('CRMT','3','11'),'winner')
            keys[(r['opaque'],r['source'],r['trial'])]+=1
        check(keys==Counter({(x,src,t):n for x in ('12','1088') for src in ('lake','paving')
                    for t,n in [('Pt',768),('PtCRMT',384)]}),'coverage')
        print(p.name,len(rows),'distance and route partitions complete')
    check((HERE/'vectors.txt').read_text().count('doubleSignWrong=1 >= mutant caught=5')==2,'grazing')
    print('CPU evidence complete. HOLD. No claim on GPU or scene dispatch.')


if __name__=='__main__':run()
