"""Tiny in-memory fixtures. No executable, GPU, lock, job or shader access."""
import collections
import io
import fly
import analyze
import nora_input


class Csv:
    def __init__(self, text):
        self.text = text

    def open(self, **kwargs):
        return io.StringIO(self.text)


def rejected(op):
    try:
        op()
    except ValueError:
        return
    raise AssertionError('expected rejection')


def synthetic(plan, slot, inflation=1, change_heat=False):
    arm = plan['order'][slot]
    sea = plan['sea'][int(arm == 'B')]
    control = plan['pair'] == 'AA' or arm == 'A'
    data = [','.join(fly.HEADER)]
    for ident in plan['ids']:
        for i in fly.ticks(ident):
            a = 50 if 234 <= i <= 263 else 20
            b = 45 if 244 <= i <= 273 else 18
            gpu = (a if control else b) * inflation
            heat = int(change_heat and i == -1)
            data.append(f'{ident:02},{round(1000*i/30)},0,0,hardware,2,0,0,{arm},0,{len(data)},{heat},'
                        f'{gpu:.6f},0.150000,100,false,{sea},0')
    return '\n'.join(data)+'\n'


def block(spec, change_heat=False, factors=(1,1,1,1), probe=False):
    meta = fly.parse(spec, probe)
    meta.update(binary='mock', route='mock', protocol='mock', scene='mock',
                geometry='mock', runner='mock', frozen={'hardware.metal': 'mock-A'},
                control={'hardware.metal': meta['base']}, sources={'hardware.metal': meta['src']})
    slots = []
    for slot, factor in enumerate(factors):
        rows = Csv(synthetic(meta, slot, factor, change_heat and slot == 0))
        slots.append(fly.read_frames(rows, meta, slot))
    return meta, slots


def exercise():
    outputs = collections.defaultdict(list)
    pool = collections.defaultdict(list)
    for pair, sea in (('AA','00'), ('B','01'), ('M03stable','00'), ('MixS01','01'),
                      ('BXvsXMixS01','11'), ('BBXvsXBB','11'), ('MixS01XvsXA','10')):
        plan = fly.parse(pair+':BAAB:27,20,21,28:r1')
        env = fly.switches(plan, 0)
        assert env['M211_FLIGHT'] == 'B' and env['M211_SEA'] == sea
        assert ('M211_BASE' in env) == (plan['base'] != 'AA')
        assert plan['frames_per_slot'] == 1110 and 'SKYARC_STREAM211' not in env
    plan = fly.parse('ABBA:28')
    assert plan['frames_per_slot'] == 420 and plan['sea'] == '01'
    assert len(fly.ticks(2)) == 240 and len(fly.ticks(14)) == 420
    print('OK protocol, SEA 00/01/10/11, base override, 1110 ordered frames in dusk plan')
    for invalid in ('B:ABAB:28', 'AA:ABBA:28,28', 'A:BAAB:57', 'Mix:ABBA:28',
                    'B:ABBA:28:../x', 'B:ABBA:0'):
        rejected(lambda: fly.parse(invalid))
    raw = synthetic(plan, 0)
    for bad in (raw.rsplit('\n',2)[0], raw.replace('28,7800,','28,7833,'),
                raw.replace('20.000000','nan'), raw.replace('false,0,0','false,0,1'),
                raw.replace('hardware','daylight'), raw+raw.splitlines()[-1]):
        rejected(lambda: fly.read_frames(Csv(bad), plan, 0))
    print('OK reject invalid order/id/path, truncation, duplicate tick, NaN, false SEA, wrong library, extra row')
    for pair in ('AA','B'):
        for rep, order in enumerate(('ABBA','BAAB','ABBA')):
            meta, slots = block(f'{pair}:{order}:28:r{rep}')
            analyze.inspect(meta, slots, outputs, pool)
    analyze.summarize(pool, outputs)
    windows = [x for x in outputs['windows'] if x['phase'] == 'i234_273']
    assert len(windows) == 6*11 and len(outputs['transonic']) == 6*4*40
    row = next(x for x in outputs['blocks'] if x['pair']=='B' and x['phase']=='i234_273')
    assert (row['at_a_worst_first_i'], row['at_b_worst_first_i']) == (234,244)
    assert (row['at_a_worst_sum30_a'], row['at_a_worst_sum30_b']) == (1500,1080)
    assert (row['at_b_worst_sum30_a'], row['at_b_worst_sum30_b']) == (1200,1350)
    assert row['paired_slowdown_p99'] == 25
    assert analyze.pct([0,10]) == 9.9
    assert all(x['n_per_arm']==6 for x in outputs['poses'])
    assert any(x['screen']=='review_tail_visual' for x in outputs['summary'])
    print('OK 40 ticks, 11 windows including last, different worst starts, matched tails and type-7 p99')
    for params, reason in [({'change_heat':True}, 'heat'),
                           ({'factors':(1.10,1,1,1)}, 'leg_drift'),
                           ({'factors':(1,1,1.10,1)}, 'leg_drift'),
                           ({'probe':True}, 'probe')]:
        meta, slots = block('B:BAAB:27,28', **params)
        out, excluded = collections.defaultdict(list), collections.defaultdict(list)
        analyze.inspect(meta, slots, out, excluded)
        assert not excluded and all(reason in x['reason'] for x in out['blocks'])
    print('OK warmup heat change, 10% outer and inner drifts, STREAM diagnostics excluded')
    meta, slots = block('B:ABBA:28', probe=True)
    probe = 'seq,settle,pending,uploads,upload_us,upload_charged_bytes,wait_us,advance_us,stale,rejected,upload_failed,charged_bytes\n'
    probe += ''.join(f'{i},0,0,0,0,0,0,0,0,0,0,0\n' for i in range(420))
    fly.read_probe(Csv(probe), slots[0])
    rejected(lambda: fly.read_probe(Csv(probe.replace('\n1,0,','\n2,0,')), slots[0]))
    print('OK STREAM seq+1 match and skew rejection')
    examples = [dict(serial=str(i+61), id=str(1+sum(i>=x for x in (207,347,467))),
                     frame=str(i), t=str(i/30), gear='0', period='1', quality='2', lib='hardware',
                     proof='0', skip='0', pending='0', allocated='1', gpu_ms='7', encode_ms='1',
                     heat='0', **dict.fromkeys('x y z cx cy cz speed agl bank throttle'.split(),'1'))
                for i in range(-60,630)]
    frames, pose_hash = nora_input.track(iter(examples), '1', '0')
    assert len(frames) == 690
    samples = {i:(7,7) for i in frames}
    windows = list(analyze.window_rows(samples, list(range(630))))
    assert len(windows)==601 and windows[195]['last_i']==224
    examples[61]['cx']='2'
    assert nora_input.track(iter(examples), '1', '0')[1]!=pose_hash
    rejected(lambda: nora_input.track(iter(examples), '0', '0'))
    print('OK Nora continuous 601 windows and changed camera/period detection')


if __name__ == '__main__':
    exercise()
