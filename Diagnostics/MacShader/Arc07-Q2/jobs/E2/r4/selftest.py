#!/usr/bin/env python3
"""Synthetic controls for roles.py. Results are made up in memory in the shape of jobs/E2/r3/verify.py. Reads no run. Under a second.

selftest.py      exit 0: all as expected, exit 1: some case differs
"""
import copy, sys
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import roles as r

done = wrong = 0


def result(tag, read=False, slots=None):
    """A sound result of this arm."""
    x, late = r.XKIND.get(tag), tag.startswith('e_'); own = tag in r.REFERENCE
    ref = 'XF' if x else 'e_F' if late else 'F'
    pair = lambda n: dict(reference=n, frames=171, same_start=True, reference_is_F=True, pose_differs=0)
    info = dict(heat={'0': 342}, math='default', binding=['lazy' if late else 'eager'], facade_indices=1000, candidate_indices=0 if own or x else 900, pair=pair(f'syn-01-{ref}'))
    if x: info['x'] = dict(kind=x[0], arm=x[1])
    stops = []
    if tag in r.NULL | r.MARKED: stops.append(r.PATH)
    if tag in ('B0', 'W0', 'Wn', 'Wbn'): stops.insert(0, f'null control: {tag} has the same code as F')
    if tag in r.XCONTROL: stops.append(r.XCONTROL[tag])
    if tag == 'XN': stops.append(r.SHADELESS)
    flags = list(stops)
    if not own and not x: info['activation'] = {n: dict(points=9, of=19, share=.3) for n in r.SLOTS.get(tag, ['single'])}
    if not own and not read:
        part = lambda n: dict(poses=n, gain_ms=.1, gain_to_before=.1, gain_to_after=.1, F_drift_signed=0., F_drift_abs=.02, F_drift_worst=.05)
        tail = lambda: dict(frames=133, p50=9., p95=12., p99=12.5, max=13.)
        info['other_pairs'] = [pair(f'syn-03-{ref}')]
        info['bracket'] = dict(before=f'syn-01-{ref}', after=f'syn-03-{ref}', seconds_before=2.2, seconds_after=2.2, all=part(19), candidate_drawn=part(9), tails=dict(before=tail(), run=tail(), after=tail()))
    if read: stops.insert(0, r.UNTIMED)
    if own: stops.append(r.SELF)
    return dict(run=f'syn-02-{tag}', verdict='OK', fails={}, unproven=[], flags=flags, usable_as_speed_pair=not stops, speed_pair_blockers=stops, info=info)


def check(name, want, res, tag, read=False, text=''):
    global done, wrong
    before = copy.deepcopy(res); got, reason = r.why(res, tag, read); done += 1
    good = got == want == r.classify(res, tag, read) and text in reason and repr(before) == repr(res)
    wrong += not good
    if not good: print('WRONG', name, f'expected {want} {text!r}, got {got}: {reason}')


def bad(name, tag, damage, text, read=False):
    res = result(tag, read); damage(res); check(name, 'blocked', res, tag, read, text)


def stop(*texts, flag=False):
    """Extra blockers, as E2 would add them."""
    def go(q):
        q['speed_pair_blockers'] += texts; q['usable_as_speed_pair'] = False
        if flag: q['flags'] += texts
    return go
def at(*path, **new):
    def go(q):
        for k in path: q = q[k]
        q.update(new)
    return go
def lose(*path):
    def go(q):
        for k in path[:-1]: q = q[k]
        del q[path[-1]]
    return go


# every known tag, both modes
every = r.REFERENCE | r.CANDIDATE | r.CONTROL | r.PICTURE
for t in sorted(every):
    role = 'reference' if t in r.REFERENCE else 'candidate' if t in r.CANDIDATE else 'control' if t in r.CONTROL else 'blocked'
    check(f'time-{t}', role, result(t), t); check(f'read-{t}', 'image', result(t, True), t, True)
groups = [r.REFERENCE, r.CANDIDATE, r.NULL, r.DIAGNOSIS, set(r.XCONTROL), r.PICTURE]
check('groups-are-disjoint', 'blocked' if sum(map(len, groups)) == len(every) else 'groups overlap', {}, 'F')

# unknown or odd input
for t in ('Wc', 'Wcn', 'Bc', 'Bcn', 'e_a_W1', 'C2lobe', 'C2pave', 'a1n', 'a_r2c', 'X3', '', 'F ', 'confirm1-01-F'): check(f'unknown-{t}', 'blocked', result(t), t, text='unknown tag')
for n, v in (('none', None), ('list', []), ('text', '{}')): check(f'res-{n}', 'blocked', v, 'A1', text='wrong argument types')
check('res-empty', 'blocked', {}, 'A1', text='incomplete result')
for n, v in (('text', '0'), ('number', 0), ('none', None)): check(f'read-as-{n}', 'blocked', result('A1'), 'A1', v, 'wrong argument types')
check('tag-none', 'blocked', result('A1'), None, text='wrong argument types')
check('tag-of-other-run', 'blocked', result('A0'), 'A1'); check('control-named-candidate', 'blocked', dict(result('B0'), run='syn-02-B1'), 'B1', text='other blocker')
check('timing-called-read', 'blocked', result('A1'), 'A1', True, 'read disagrees'); check('read-called-timing', 'blocked', result('A1', True), 'A1', False, 'read disagrees')

# E2 has refused, or its fields disagree
for t in ('F', 'A1', 'A0', 'XB'):
    bad(f'fail-{t}', t, at(verdict='FAIL', fails={'pair': ['x']}), 'did not accept'); bad(f'fails-only-{t}', t, at(fails={'pair': ['x']}), 'did not accept')
    bad(f'unfinished-{t}', t, at(verdict='UNFINISHED'), 'did not accept'); bad(f'fail-read-{t}', t, at(verdict='FAIL'), 'did not accept', True)
    bad(f'no-fails-field-{t}', t, lose('fails'), 'incomplete result')
bad('usable-with-blocker', 'A0', at(usable_as_speed_pair=True), 'disagrees'); bad('not-usable-without-reason', 'A1', at(usable_as_speed_pair=False), 'disagrees')
bad('usable-as-number', 'A1', at(usable_as_speed_pair=1), 'disagrees'); bad('mark-only-in-flags', 'A1', lambda q: q['flags'].append(r.PATH), 'missing among the blockers')

# any other blocker, for each kind of arm
others = ('failed checks', r.ALONE, 'no sound finished F on both sides', "timed at a raised thermal state: {1: 9}", 'timed at different thermal states', 'reference: timed at a raised thermal state: {1: 9}',
          "a nearer F exists: ['syn-04-F']", 'adjacent F syn-03-F fails: upload: x', 'slot single is never drawn at these points', 'no facade is drawn at these points, so X has nothing to do',
          'native05 is a diagnostic host, its times are never used', 'some new blocker', 'some new control', r.SHADELESS, r.IDLE, r.SELF)
for t in ('A1', 'A0', 'CH', 'XB', 'X1'):
    for i, x in enumerate(others): bad(f'blocker-{t}-{i}', t, stop(x), '')
for i, x in enumerate(others):
    if x not in (r.ALONE, r.SELF): bad(f'blocker-F-{i}', 'F', stop(x), '')
bad('candidate-marked-as-control', 'A1', stop(r.PATH, flag=True), 'other blocker'); bad('candidate-with-F-code', 'a_R2C', stop('null control: h has the same code as F', flag=True), 'other blocker')
bad('control-with-label-of-another', 'B0', stop('null control: W0 has the same code as F', flag=True), 'other blocker'); bad('XB-with-mark-of-C', 'XB', stop(r.XCONTROL['XC'], flag=True), 'other blocker')
bad('read-unknown-blocker', 'A1', stop('some new blocker'), 'other blocker', True); bad('read-without-F', 'A1', stop(r.ALONE), 'no F to compare', True); bad('read-candidate-marked', 'A1', stop(r.PATH, flag=True), 'other blocker', True)
def unmarked(q): q.update(flags=[], speed_pair_blockers=[], usable_as_speed_pair=True)
for t in ('A0', 'a_R2N', 'XB', 'XC'): bad(f'control-without-mark-{t}', t, unmarked, 'not marked')
for t, text in (('F', 'no F reference'), ('e_F', 'no F reference')): q = result(t); stop(text)(q); check(f'first-{t}', 'reference', q, t)
q = result('Bm', True); stop('slot single is never drawn at these points', r.IDLE, flag=True)(q); check('read-idle-is-image', 'image', q, 'Bm', True)
q = result('a_R2N'); stop(*(f'null control: {n} has the same code as F' for n in 'hog'), flag=True)(q); check('three-null-slots', 'control', q, 'a_R2N')

# evidence of the pair, for a candidate, a marked and an unmarked control, and X
for t in ('a_R2C', 'A0', 'CH', 'X1', 'XC'):
    b = ('info', 'bracket'); ref = 'XF' if t[0] == 'X' else 'F'
    for n, damage in (('no-bracket', lose(*b)), ('no-pair', lose('info', 'pair')), ('no-other-pair', lose('info', 'other_pairs')), ('other-pair-empty', at('info', other_pairs=[])), ('same-F-twice', at(*b, after=f'syn-01-{ref}')),
                      ('side-not-paired', at(*b, after=f'syn-05-{ref}')), ('arm-as-F', at(*b, after='syn-03-A1')), ('other-batch', at(*b, before=f'old-01-{ref}')), ('not-F', at('info', 'pair', reference_is_F=False)),
                      ('other-start', at('info', 'other_pairs', 0, same_start=False)), ('pose', at('info', 'pair', pose_differs=1)), ('residency', at('info', 'pair', residency_differs=2)), ('wrong-order', at(*b, seconds_after=-1.)),
                      ('no-poses', at(*b, all=None)), ('no-active-poses', at(*b, candidate_drawn=None)), ('nan-gain', at(*b, 'all', gain_ms=float('nan'))), ('no-tails', lose(*b, 'tails')), ('tail-frames', at(*b, 'tails', 'after', frames=99)),
                      ('heat', at('info', heat={'0': 300, '1': 42})), ('heat-only-1', at('info', heat={'1': 342})), ('no-heat', lose('info', 'heat')), ('safe-math', at('info', math='safe')), ('binding', at('info', binding=['lazy'])),
                      ('no-facade', at('info', facade_indices=0))): bad(f'evidence-{t}-{n}', t, damage, '')
for t in ('a_R2C', 'A0', 'CH'): bad(f'never-drawn-{t}', t, at('info', candidate_indices=0), 'never drawn'); bad(f'no-activation-{t}', t, lose('info', 'activation'), 'incomplete result'); bad(f'x-in-native-{t}', t, at('info', x=dict(kind='D', arm='r1')), 'X evidence')
bad('one-slot-idle', 'a_R2C', at('info', 'activation', 'o', points=0), 'a slot was never drawn'); bad('one-slot-missing', 'a_R2C', lose('info', 'activation', 'o'), 'other slots')
bad('F-with-alternative', 'F', at('info', candidate_indices=5), 'alternative'); bad('F-heat', 'F', at('info', heat={'0': 300, '1': 42}), 'thermal'); bad('F-safe-math', 'F', at('info', math='safe'), 'default compile')
bad('F-named-e_F', 'e_F', at('info', binding=['eager']), 'binding'); bad('X1-is-X2', 'X1', at('info', 'x', arm='r2'), 'another X arm'); bad('XB-is-N', 'XB', at('info', 'x', kind='N', arm='base'), 'another X arm')
bad('deferred-arm-against-plain-F', 'e_a_R2C', at('info', 'bracket', before='syn-01-F'), 'not a run of e_F')
q = result('a_R2C'); q['run'] = 'synr1-02-a_R2C'; check('retry-of-the-batch', 'candidate', q, 'a_R2C')
q = result('A1'); q['info']['bracket']['all']['gain_ms'] = -3.; check('slower-is-still-evidence', 'candidate', q, 'A1')
q = result('A0'); q['info']['bracket']['all']['gain_ms'] = 9.; check('fast-control-stays-control', 'control', q, 'A0')

print(f'{done} cases, {wrong} wrong'); sys.exit(int(wrong > 0))
