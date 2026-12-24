"""One authority publishes a complete immutable set of proofs at a frame boundary."""
from collections import Counter
from time import perf_counter_ns
from typing import NamedTuple
from types import MappingProxyType
from fixture import STATES, SCENES, LIGHTS, PHASES
from transport import evaluate, classify, touched, FULL, transport

class Batch(NamedTuple):
    epoch: int
    ticket: int
    versions: tuple    # main / RT / material-hit / indirect / reflections
    table: dict

class Frame(NamedTuple):
    groups: dict
    links: dict
    paths: dict

def ballot(epoch,dynamic=False):
    return epoch,epoch*2+int(not dynamic),(epoch,)*5

def publish(live,job,epoch,ok=True,dynamic=False):
    # The ticket remains unique even for retrying identical input.
    return job if ok and job[:3]==ballot(epoch,dynamic) else live

def sweep(i,endpoints=False):
    if not i:
        return ()
    old = {p.name:p for p in SCENES[i-1][2]}
    new = {p.name:p for p in SCENES[i][2]}
    out = []
    for key in sorted(set(old)|set(new)):
        a,b = old.get(key),new.get(key)
        if a==b:
            continue
        if not a or not b:
            out.append(a or b)
        elif key=='tower':
            # Translation at fixed depth. Input event carries the planned end.
            end = STATES[i].planned
            b = b if end is None else b._replace(z0=end-1.3,z1=end+1.3)
            if endpoints:
                out.extend((a,b))
            else:
                out.append(a._replace(z0=min(a.z0,b.z0),z1=max(a.z1,b.z1)))
        else:
            out.extend((a,b))
    return tuple(out)

def advance(i,live,stats,endpoints=False,profile=False):
    """A changed receiver or lamp discards that pair's entire swept influence.
    The test domain is finite, so all pairs are visited, including offscreen.
    Every intersected occupancy change invalidates even a cached empty proof.
    """
    recs,lights,panels = SCENES[i]
    orig = live.table if live else {}
    waiting,committed = {},{}
    changes = sweep(i,endpoints)
    for l in lights:
        stat = stats[l.name]
        start = perf_counter_ns() if profile else 0
        for r in recs:
            key = (r.name,l.name)
            old = orig.get(key)
            if not l.power:
                continue
            if old and old[:2]==(r,l) and not any(touched(r,l,p) for p in changes):
                waiting[key] = committed[key] = old
                stat['reused'] += 1
            else:
                method = classify(r,l,panels)
                committed[key] = (r,l,method)
                stat['rebuilt'] += 1
        if profile:
            stat['refresh_ns'] += perf_counter_ns()-start
    for key in orig.keys()-waiting.keys():
        stats[key[1]]['invalidated'] += 1
    return (Batch(*ballot(i,True),MappingProxyType(waiting)),
            Batch(*ballot(i),MappingProxyType(committed)))

def draw(i,batch,stats=None,profile=False):
    s = STATES[i]
    recs,lights,panels = SCENES[i]
    groups = {}
    for l in lights:
        for r in recs:
            key = r.name,l.name
            method = FULL
            if batch and l.power:
                if profile:
                    start = perf_counter_ns()
                entry = batch.table.get(key)
                if entry and entry[:2]==(r,l):
                    method = entry[2]
                if profile:
                    stats[l.name]['lookup_ns'] += perf_counter_ns()-start
            groups[key] = evaluate(s,r,l,panels,method)
    return Frame(groups,*transport(s,recs,panels,groups))

def frames(cached,profile=False,faults=True,live_only=False):
    live = None
    history = []
    stats = {l:Counter() for l in LIGHTS}
    rejected = Counter()
    for i in range(len(STATES)):
        if cached:
            dynamic,candidate = advance(i,live,stats,profile=profile)
        else:
            dynamic = candidate = None
        for phase in PHASES:
            if cached:
                if phase=='dynamic':
                    live = publish(live,dynamic,i,dynamic=True)
                elif phase=='switch':
                    live = publish(live,candidate,i)
                if faults and phase=='switch':
                    history.append(candidate)
                    # A late completion, same-epoch obsolete retry and mixed
                    # dependencies must not reach the reader, even on ABA.
                    trials = [('ticket',dynamic,True),
                              ('mixed',candidate._replace(versions=(i,i-1,i,i,i)),True),
                              ('failed',candidate._replace(table={}),False)]
                    if i:
                        trials.append(('stale',history[-2],True))
                    if i>=2:
                        trials.append(('delayed',history[-3],True))
                    if STATES[i].event=='undo':
                        trials.append(('ABA',history[5],True))
                    for reason,job,ok in trials:
                        old = live
                        live = publish(live,job,i,ok)
                        assert live is old and live is candidate, (i,reason)
                        rejected[reason] += 1
                assert live[:3]==ballot(i,phase=='dynamic')
            if not live_only or phase=='dynamic':
                yield i,phase,draw(i,live,stats,profile),stats,rejected,live
