"""E2/r4: the role of one result that jobs/E2/r3/verify.py has already written. No file, process or network access.

classify(res, tag, read) -> 'reference' | 'image' | 'candidate' | 'control' | 'blocked'
  res   the parsed JSON of verify.py     tag   the run tag, for instance 'a_R2C'     read   bool: images were read back
why(res, tag, read) -> (role, reason)     the same decision with its reason

candidate  timed, usable for E2, no blocker, F on both sides. Not a release.
control    the same evidence, but a null, attachment or diagnosis arm. Its difference may be calculated, never claimed as a gain.
reference  timed F, e_F or XF.
image      sound readback run of a known arm. Never a time.
blocked    everything else: failed, unfinished, unknown tag, unknown blocker, idle slot, fault arm, odd types.
Never raises. Does not judge size of a gain, drift, "unproven" or picture quality.
"""
import math, re

REFERENCE = {'F', 'e_F', 'XF'}
CANDIDATE = set('A1 B1 Bm C1 D1 P1B W1 Wb Wm C2 C2sky C2trim C2wall C2sea DR DN DB XI XI2 XD X1 X2 '
                'a_R2C a_R2H a_R2O a_R2G a_R2P a_W1 a_P1 e_a_R2C'.split())
# Null libraries. E2 always marks these by their path. A missing mark means that another file was used.
NULL = set('Pcopy A0 B0 D0 W0 Wn Wbn C2n C2skyn C2trimn C2walln C2sean C2helpn DR0 DN0 DB0 XI0 a_R2N'.split())
# E2 does not mark these. CH and C2help are diagnosis only, a_R2W is W1 spread over three slots to weigh the split.
DIAGNOSIS = {'CH', 'C2help', 'a_R2W'}
XCONTROL = {'XB': 'null control: B draws the ordinary facade shader from the X library',
            'XC': 'attachment control: C stores the extra targets and resolves nothing'}
CONTROL = NULL | DIAGNOSIS | set(XCONTROL)
# Faults and witnesses: pictures only. Timed, they are always blocked.
MARKED = set('AW AP DW a_R2K a_R2Kpos a_R2D a_R2Dpos a_R2E a_R2Eneg a_W1K a_W1Kpos a_W1D a_W1Dpos'.split())
PICTURE = MARKED | {'XN'} | set('ap_FF ap_CC ap_FC ap_CF ap_GAP ap_GAPneg'.split())
XKIND = {'XF': ('F', 'none'), 'XB': ('B', 'none'), 'XC': ('C', 'none'), 'XD': ('D', 'base'), 'X1': ('D', 'r1'), 'X2': ('D', 'r2'), 'XN': ('N', 'base')}
SLOTS = {k: {'h', 'o', 'g'} for k in ('a_R2N', 'a_R2C', 'a_R2P', 'a_R2W', 'e_a_R2C')}

SELF, UNTIMED, ALONE = 'this run is F itself', 'no timing rows', 'no F reference'
PATH = 'the source path is marked as a control'
SHADELESS = 'fault control: facades are not shaded, never a speed or image result'
IDLE = 'null control: selected pages are never drawn at these points'


class No(Exception):
    pass


def need(ok, reason):
    if not ok: raise No(reason)


def marks(tag):
    """Exact texts by which E2 may name this arm as a control."""
    if tag in XCONTROL: return {XCONTROL[tag]}
    if tag == 'XN': return {SHADELESS}
    if tag in NULL: return {PATH} | {f'null control: {n} has the same code as F' for n in {tag} | SLOTS.get(tag, set())}
    return {PATH} if tag in MARKED else set()


def count(v): return type(v) is int and v > 0
def number(v): return type(v) in (int, float) and math.isfinite(v)


def batch(name, tag):
    """Batch of a run name. Retries r1, r2, ... belong to it."""
    m = re.fullmatch(r'(.+?)(?:r\d+)?-\d+-' + re.escape(tag), name)
    need(m, f'{name} is not a run of {tag}')
    return m[1]


def paired(p):
    need(p['reference_is_F'] is True and p['same_start'] is True and count(p['frames']), 'incomplete pair')
    need(type(p['pose_differs']) is int and p['pose_differs'] == 0 and p.get('residency_differs', 0) == 0, 'the pair does not show the same scene')
    return p['reference']


def bracketed(res, tag, base):
    """Both adjacent F runs were paired and measured. Every number that a difference needs is there."""
    info = res['info']; b = info['bracket']; ref = 'XF' if tag in XKIND else 'e_F' if tag.startswith('e_') else 'F'
    need(b['before'] != b['after'] and {batch(b['before'], ref), batch(b['after'], ref)} == {base}, 'the bracket is not two F runs of this batch')
    seen = {paired(p) for p in [info['pair'], *info['other_pairs']]}
    need({b['before'], b['after']} <= seen, 'a side of the bracket was not paired')
    need(all(number(b[k]) and b[k] >= 0 for k in ('seconds_before', 'seconds_after')), 'the runs are not in order')
    for part in ('all', 'candidate_drawn'):
        need(count(b[part]['poses']) and all(number(b[part][k]) for k in ('gain_ms', 'gain_to_before', 'gain_to_after', 'F_drift_abs', 'F_drift_worst')), f'bracket.{part} is incomplete')
    need(b['candidate_drawn']['poses'] <= b['all']['poses'], 'more active poses than poses')
    tails = [b['tails'][k] for k in ('before', 'run', 'after')]
    need(all(count(t['frames']) and all(number(t[k]) and t[k] > 0 for k in ('p50', 'p95', 'p99', 'max')) for t in tails), 'tails are incomplete')
    need(len({t['frames'] for t in tails}) == 1 and tails[0]['frames'] >= b['all']['poses'], 'frame counts differ')


def drawn(info, tag):
    """The arm really shaded something, in every slot."""
    need(count(info['facade_indices']), 'no facade was drawn')
    if tag in XKIND: return
    need(count(info['candidate_indices']) and info['candidate_indices'] <= info['facade_indices'], 'the arm was never drawn')
    slots = info['activation']
    need(set(slots) == SLOTS.get(tag, set(slots)) and slots, 'other slots than this arm has')
    need(all(count(s['points']) and count(s['of']) and s['points'] <= s['of'] for s in slots.values()), 'a slot was never drawn')


def decide(res, tag, read):
    need(type(res) is dict and type(tag) is str and type(read) is bool, 'wrong argument types')
    need(tag in REFERENCE | CANDIDATE | CONTROL | PICTURE, f'unknown tag {tag!r}')
    need(res['verdict'] == 'OK' and res['fails'] == {} and type(res['fails']) is dict, 'E2 did not accept the run')
    stops, flags, usable, info = res['speed_pair_blockers'], res['flags'], res['usable_as_speed_pair'], res['info']
    need(all(type(v) is list and all(type(x) is str for x in v) for v in (stops, flags, res['unproven'])), 'unreadable lists')
    need(type(usable) is bool and usable == (not stops), 'usable_as_speed_pair disagrees with its blockers')
    need(set(x for x in flags if 'control' in x) <= set(stops), 'a control mark is missing among the blockers')
    base = batch(res['run'], tag); stops = set(stops); own = tag in REFERENCE
    need((UNTIMED in stops) == read, 'read disagrees with the result'); stops.discard(UNTIMED)
    need((SELF in stops) == own, 'F and arm are confused'); stops.discard(SELF)
    if own: stops.discard(ALONE)                 # the first F of a batch. An arm without F stays blocked.
    # Is this the arm that the tag names?
    if tag in XKIND: need((info['x']['kind'], info['x']['arm']) == XKIND[tag] and info['candidate_indices'] == 0, 'another X arm')
    else: need('x' not in info, 'X evidence under a native tag')
    need(('lazy' if tag.startswith('e_') else 'eager') in info['binding'], 'another binding order')
    if own: need(info['candidate_indices'] == 0, 'F drew with an alternative')
    allowed = marks(tag)
    if tag in NULL | MARKED: need(PATH in stops, 'this control is not marked, so its library is another one')
    if tag in XCONTROL or tag == 'XN': need(allowed <= stops, 'this X control is not marked')
    rest = stops - allowed

    if read:
        if not own: need(ALONE not in stops, 'no F to compare with'); paired(info['pair'])
        rest -= {IDLE} | {x for x in rest if re.fullmatch(r'slot \w+ is never drawn at these points', x)}      # an idle picture is still a picture
        rest -= {'native05 is a diagnostic host, its times are never used', 'reference: native05 is a diagnostic host, its times are never used'}
        need(not rest, f'other blocker: {sorted(rest)[:2]}')
        return 'image', 'readback run'
    need(not rest, f'other blocker: {sorted(rest)[:2]}')
    need(tag not in PICTURE, 'fault or witness arm, never timed')
    need(info['math'] == 'default', 'not the default compile')
    need(set(info['heat']) == {'0'} and count(info['heat']['0']), 'raised or unknown thermal state')
    if own: return 'reference', 'timed F'
    drawn(info, tag); bracketed(res, tag, base)
    if tag in CONTROL: return 'control', 'difference only, never a gain'
    need(usable, 'E2 does not call it usable')
    return 'candidate', 'usable for E2 on both sides, not a release'


def why(res, tag, read):
    try: return decide(res, tag, read)
    except No as e: return 'blocked', str(e)
    except Exception as e: return 'blocked', f'incomplete result, {type(e).__name__}: {e}'


def classify(res, tag, read):
    return why(res, tag, read)[0]
