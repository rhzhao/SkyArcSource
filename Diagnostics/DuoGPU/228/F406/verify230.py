"""Match each R6 artifact separately to Astra's independent review of the returned Neon code."""
from collect import *
spec=prov.spec(230)
doc=(P/'review/astra-revision/report.md').read_text()
require(list(spec['arms'])==['FW','FC'] and spec['version']=='0.10.37','round')
for arm,author in [('FW','B3'),('FC','C1')]:
    source=P/'jobs'/author/'reply'/'candidate.py'
    require(sha(source)==spec['scripts'][arm]==sha(prov.snap(230)/(arm+'.py')),'script')
    require(f'|{author}|reply/candidate.py|{sha(source)}|' in doc,'source review')
    for name,versions in spec['libs'].items():
        if name in ['daylight','clear_dusk']:
            require(f'|{author}|{author}-{name}.metal|{versions[arm]}|' in doc and versions[arm]!=versions['F'],'output')
        else:require(versions[arm]==versions['F'],'other library drift')
    print(author,arm,'review match')
for n in [228,229]:
    for lib,versions in prov.spec(n)['libs'].items():
        require(all(spec['libs'][lib][base]==versions[base]for base in ('A','F')),'control drift')
print('same A & F and other libraries')
