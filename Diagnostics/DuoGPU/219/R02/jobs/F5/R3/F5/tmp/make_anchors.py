import json,os
from pathlib import Path as P
import patch, pinned
bases=patch.frozen(os.environ['A'])
m3=pinned.load('M3',os.environ['K'])
profiles={}
for lib in patch.LIBS:
    s=bases[lib]
    trip=m3.inject(s)
    profiles[lib]=dict(dependencies=patch._anchors(s,patch._mask(s)),m3=patch._m3(trip,patch._mask(trip)))
record={'profiles':profiles,'pass':[patch._hash(bases[l]) for l in ['apple','post']],
 'templates':{name:patch._hash(P(name).read_text()) for name in ['inland.metal','light.metal','height.metal']}}
P('anchors.json').write_text(json.dumps(record,indent=2,sort_keys=True)+'\n')
for name,t in patch.ARMS.items():
    for mode in ['off','split','on']:
        print(name,mode,len(t(bases['hardware'],mode)))
