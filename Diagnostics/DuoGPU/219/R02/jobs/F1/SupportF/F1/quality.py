"""Triage historical summaries and synthetic guard examples. No image access."""
from collections import Counter
from assemble import P, rows, save, table
import sys


def decide(*, identity, a_samples, beyond, hit, generation, temporal, unstable, explained):
    """One capture, no sign-off authority. None represents missing evidence."""
    if identity is not True or a_samples != 5 or type(beyond) is not int or beyond < 0:
        return 'invalid'
    if beyond or any(x is False for x in (hit,generation,temporal)):
        return 'stop_A'
    if any(x is not True for x in (hit,generation,temporal)) or unstable is None:
        return 'hold'
    if unstable and explained is not True:
        return 'hold'
    return 'eligible_for_review'


def outside(a, sample):
    assert len(a)==5 and all(len(x)==len(sample) for x in a)
    return any(not min(channel)<=v<=max(channel) for channel,v in zip(zip(*a),sample))


def main(emit):
    old = rows(P/'evidence/b219.csv')
    detail, positions, totals = [], set(), Counter()
    for r in old:
        key = r['period'],r['image'],r['arm']
        assert key not in positions and r['q']=='1'
        positions.add(key)
        n = int(r['beyond'])
        verdict = decide(identity=True,a_samples=int(r['a_samples']),beyond=n,hit=None,
                         generation=None,temporal=None,unstable=int(r['a_unstable']),explained=None)
        assert verdict == ('stop_A' if n else 'hold')
        totals[key[0],key[2]] += n
        detail.append((219,'R1',*key,r['run'],r['a_samples'],r['a_unstable'],r['changed'],
                       n,r['peak'],r['excess'],r['position'],verdict,'historical_only'))
    assert positions == {(p,'Nora-%02d.png'%n,k) for p in ('0','1') for n in range(1,6) for k in ('FS','F')}
    assert totals[('0','F')]==205 and totals[('1','F')]==14 and not any(totals[p,'FS'] for p in ('0','1'))
    assert max(int(r['excess']) for r in old)==5
    save('evidence/counterexamples.csv',table('build edition period image arm capture a_samples a_unstable changed beyond peak excess position diagnostic scope',detail),emit)
    a = [(1,2,3)]*5
    noisy = [(1,1,3),(1,3,3),*a[2:]]
    assert outside(a,(1,2,4)) and not outside(noisy,(1,3,3)) and outside(noisy,(1,4,3))
    ref = dict(identity=True,a_samples=5,beyond=0,hit=True,generation=True,temporal=True,unstable=0,explained=None)
    trials = [
        ('stable',{},'eligible_for_review'),
        ('one-channel',dict(beyond=1),'stop_A'),
        ('same-colour wrong hit',dict(hit=False),'stop_A'),
        ('same-colour stale mirror',dict(generation=False),'stop_A'),
        ('motion flicker',dict(temporal=False),'stop_A'),
        ('unmatched request',dict(identity=False),'invalid'),
        ('missing A',dict(a_samples=4),'invalid'),
        ('hit unavailable',dict(hit=None),'hold'),
        ('unexplained edge',dict(unstable=1),'hold'),
        ('edge reviewed',dict(unstable=1,explained=True),'eligible_for_review'),
    ]
    assert all(decide(**{**ref,**overrides})==want for _,overrides,want in trials)
    save('evidence/quality-fixtures.csv',table('synthetic_case change expected',[(label,str(change),goal) for label,change,goal in trials]),emit)
    print('Historical 219 R1',dict(totals),'summary rows',len(detail),'synthetic verdicts',len(trials))
    print('No 221 raw data or pixels read. No new image claim.')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    main('--emit' in sys.argv)

