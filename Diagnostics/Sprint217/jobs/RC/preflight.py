"""Static report only. No host changes and no device queries."""
from pathlib import Path
import ast
import json
import bridge as b

s=b.K.parents[1]
sea=b.K/'SEA/patch.py'
tree=ast.parse(sea.read_text())
anchors=next(ast.literal_eval(a.value) for a in tree.body if isinstance(a,ast.Assign) and a.targets[0].id=='ANCHORS')
for root in [b.D/'frozen',s]:
    apple=root/'graphics/src/apple'
    scene=(apple/'scene.rs').read_text()
    route=(apple/'route.rs').read_text()
    print(root,'scene',b.sha(scene.encode()),'route',b.sha(route.encode()))
    print('SEA anchors', [scene.count(old) for old,new in anchors], 'cover', scene.count('cover: super::mirror_crop::Cover::new(heights),'))
    print('planar',scene.count('self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some();'),'pub mod nora;',route.count('pub mod nora;'))
    print('SEA module already installed', 'sea_proof' in scene)
    print('exchange entry, night',scene.count('    pub(super) fn swap_experiment'),scene.count('let pipes = self.nocturnal.as_ref().filter(|_| eligible_night).unwrap_or(pipes);'))
for f in [sea,b.K/'integrate.py',s/'graphics/src/apple/render.rs',s/'graphics/src/apple/trace.rs',s/'graphics/src/apple/route/nora.rs',b.D/'lab/graphics/src/apple/route/nora.rs']:
    print(b.sha(f.read_bytes()),f)
for profile in ['B','T']:
    audit=json.loads((Path(__file__).parent/f'{profile}-audit-v2.json').read_text())
    for arm in ['RA','RB']:
        libs=audit['arms'][arm]['libs']
        for glob in ['run/*/inputs.json','nora/*/run.json']:
            files=list(b.D.glob(glob))
            matched=[]
            for f in files:
                try:
                    j=json.loads(f.read_text())
                except json.JSONDecodeError:
                    print('unfinished',f)
                    continue
                for side in ['control','sources','libs']:
                    m=j.get(side,{})
                    if any(m.get(n)==libs[n] for n in b.ACTIVE):
                        matched.append((str(f.relative_to(b.D)),side,m==libs))
            print(profile,arm,glob,'inspected',len(files),'any candidate lib',matched)
