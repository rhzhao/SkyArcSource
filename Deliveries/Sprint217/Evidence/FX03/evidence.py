"""Physical source checks only. Never starts replay or acquires a lock."""
from pathlib import Path
import fly

plans = [fly.parse(spec) for spec in ('AA:ABBA:27,20,21,28:r1', 'B:BAAB:27,20,21,28:r1',
                                      'BXvsXMixLGL:ABBA:13,6,7,14:r1')]
protocol = (fly.K / 'replay.rs').read_text()
for item in ['M211_MODE','M211_FLIGHT','M211_BASE','M211_SEA','M211_SRC','M211_IDS',
             'M211_QUALITY','M211_DST', 'mode=="stream"', '234..=273',
             'native && trace', 'cmd.wait_until_completed()', ','.join(fly.HEADER)]:
    fly.require(item in protocol, 'protocol drift: '+item)
data = dict(kind='static-input-audit-no-replay', sources={p.name:fly.digest(p) for p in
            (fly.K / 'replay.rs', fly.K / 'run.py', fly.K / 'stock_integrate.py',
             fly.STOCK / 'frozen/graphics/src/apple/route.rs')}, plans=[])
for plan in plans:
    hashes = fly.fingerprints(plan)
    data['plans'].append(dict(plan=plan, overrides=[fly.switches(plan,s) for s in range(4)],
                              hashes=hashes))
    print(plan['spec'], plan['sea'], plan['frames_per_slot'], hashes['binary'][:12],
          hashes['control']['hardware.metal'][:12], hashes['sources']['hardware.metal'][:12])
fly.save(Path(__file__).with_name('static.json'), data)
