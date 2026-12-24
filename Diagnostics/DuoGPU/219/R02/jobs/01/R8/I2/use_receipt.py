"""Offline observations from a complete, already-drained diagnostic log. No acceptance."""
import argparse
import json
from pathlib import Path
import map_replay as R

require=R.require


def read_use(raw,exit_code):
    require(type(exit_code) is int and exit_code==0 and raw.endswith(b'\n'),'missing EOF or failed exit')
    tickets={}
    owners={}
    installs=[]
    encoded=set()
    completed=set()
    displayed=set()
    seen_times=set()
    submissions={}
    posted={}
    failed=[]
    zero=[]
    closed=False
    for line in raw.split(b'\n')[:-1]:
        require(not any(x in line for x in (b'Duo219 stale',b'Duo219 unbound',b'Metal submission error',
                b'A1 scene error:',b'Duo save error',b'Duo photo error',b'Metal render target allocation failed')),
                'unbound, stale or runtime error')
        if b'Duo219 ' not in line:
            continue
        require(line.startswith(b'Duo219 ') and b'\r' not in line.removesuffix(b'\r'),'damaged console line')
        kind,_,body=line[7:].partition(b' ')
        require(not closed,'observation after closure')
        if kind==b'closed':
            state=R.record(body)
            require(set(state)==set('schema valid lock registered expected missing unexpected duplicate late parts requested actual seal'.split())
                    and type(state.get('registered')) is int and state['registered']==0
                    and state['requested']==state['actual']=='A' and state['expected']==state['parts']==[]
                    and type(state.get('schema')) is int and state.get('valid') is True and state.get('schema')==2 and state.get('lock')=='ok'
                    and all(state.get(k)==[] for k in ('missing','unexpected','duplicate','late')),
                    'invalid close')
            closed=True
            continue
        require(kind in (b'installed',b'encoded',b'submitted',b'use',b'presented',b'attempt',b'ticket'),
                'unexpected diagnostic line')
        r=R.record(body)
        gen=r['gen']
        require(R.uint(gen) and gen>0,'unbound generation')
        if kind==b'installed':
            require(set(r)=={'gen','latest_started'} and R.uint(r['latest_started'])
                    and gen==r['latest_started'] and not installs,'stale or duplicate installation')
            installs.append(gen)
            continue
        key=(gen,r['seq'],r['library'])
        require(installs==[gen] and R.uint(key[1]) and key[1]>0 and R.uint(key[2])
                and key[2] in R.BASE,'unbound program')
        require(owners.setdefault(key[1],key)==key,'program crossed libraries')
        if kind!=b'ticket':
            require(r['sha']==R.BASE[key[2]],'wrong A library')
            base={'gen','seq','library','sha'}
            allowed={b'encoded':[set()],b'submitted':[set()],b'use':[{'gpu'}],
                     b'presented':[{'presented_s'}],b'attempt':[{'submitted'},{'presented'},{'gpu'}]}
            require(set(r)-base in allowed[kind] and (kind==b'encoded' or key in encoded),
                    'unbound or malformed observation')
            if kind==b'encoded':
                encoded.add(key)
            elif kind==b'submitted':
                submissions[key]=submissions.get(key,0)+1
                require(submissions[key]<=posted.get(key,0),'orphan submission summary')
            elif kind==b'attempt':
                if r.get('gpu')=='failed':
                    failed.append(key)
                elif type(r.get('presented')) is int and r['presented']==0:
                    zero.append(key)
                else:
                    require(r.get('submitted') is False,'unknown attempt')
            elif kind==b'use':
                require(r.get('gpu')=='completed' and key not in completed,'duplicate or false GPU use')
                completed.add(key)
            elif kind==b'presented':
                require(R.finite(r['presented_s']) and r['presented_s']>0,'nonpositive presentation')
                require((key,r['presented_s']) in seen_times,'presentation time has no raw callback')
                displayed.add(key)
            continue
        epoch,draw,phase,val=r['epoch'],r['drawable_id'],r['phase'],r['value']
        require(set(r)=={'epoch','drawable_id','observed','phase','gen','seq','library','value'}
                and key in encoded and R.uint(epoch) and epoch>0 and R.uint(draw) and draw>0
                and R.uint(r['observed']) and draw==r['observed'] and R.finite(val)
                and phase in ('submitted','completed','presented'),'invalid ticket')
        t=tickets.setdefault(epoch,dict(key=key,drawable=draw,events={}))
        require(t['key']==key and draw==t['drawable'] and phase not in t['events'],'crossed or duplicate receipt')
        t['events'][phase]=val
        if phase=='submitted':
            posted[key]=posted.get(key,0)+1
        if phase=='presented':
            seen_times.add((key,val))
    require(tickets and sorted(tickets)==list(range(1,len(tickets)+1)),'missing epoch')
    succeeded=[]
    actual_gpu=set()
    actual_shown=set()
    for e,t in sorted(tickets.items()):
        v=t['events']
        require(set(v)=={'submitted','completed','presented'} and v['submitted']==1
                and type(v['completed']) is int and v['completed'] in (4,5) and v['presented']>=0,
                'missing, late or invalid callback')
        if v['completed']==4:
            actual_gpu.add(t['key'])
        if v['presented']>0:
            actual_shown.add(t['key'])
        if v['completed']==4 and v['presented']>0:
            succeeded.append(e)
    for reports,phase,value in ((failed,'completed',5),(zero,'presented',0)):
        require(sorted(reports)==sorted(t['key'] for t in tickets.values() if t['events'][phase]==value),
                'missing, forged or duplicate attempt')
    require(actual_gpu==completed and actual_shown==displayed,'C03 summary and raw callbacks disagree')
    return dict(acceptance=False,flight_eligible=False,observed_epochs=len(tickets),
                failed_epochs=[e for e,t in sorted(tickets.items()) if t['events']['completed']==5],
                zero_epochs=[e for e,t in sorted(tickets.items()) if t['events']['presented']==0],
                successful_epochs=succeeded,first_displayed=succeeded[0] if succeeded else None,
                closed_line=closed,termination='caller_supplied_exit_and_eof')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    ap.add_argument('--offline',type=Path,required=True)
    ap.add_argument('--exit-code',type=int,required=True)
    args=ap.parse_args()
    try:
        result=read_use(R.read(args.offline.absolute()),args.exit_code)
        print(json.dumps(result))
        if not result['successful_epochs'] or result['failed_epochs'] or result['zero_epochs']:
            raise SystemExit(1)
    except R.ERRORS as exc:
        raise SystemExit('Unproven use: '+str(exc))
