import re
from pathlib import Path
p=Path('/tmp/sky165')
with Path('reports/dev165/checks/validation.txt').open('w') as dst:
    for k in ['desktop-dev','last-tests','last-smoke','survey143','apple-lib','apple-tests','apple-views','aarch64-apple-ios-check','aarch64-apple-ios-sim-check','x86_64-unknown-linux-gnu-final','x86_64-pc-windows-gnu-final','android-final']:
        content=(p/(k+'.log')).read_text().splitlines()
        print('['+k+']',file=dst)
        print(*[s.strip() for s in content if re.search(r'Finished .release. profile|^test result:|test (gpu::shaders_are|atlas::atlas_smoke|apple::review::|world::(water|survey)::|gpu::crowns::)|Metal API Validation Enabled|^warning: the following packages contain code',s)],sep='\n',file=dst)
        assert any('Finished' in s for s in content) and not any(s.startswith('error') for s in content)
        if k=='apple-views':
            shots=[s.split(' GPU+blit')[0] for s in content if s.startswith('view ')]
            assert len(shots)==44 and all('RT=true' in s for s in shots)
            print(*shots,sep='\n',file=dst)
        print('',file=dst)
    for target in ['x86_64-unknown-linux-gnu','x86_64-pc-windows-gnu','aarch64-linux-android']:
        tree=(p/(target+'-tree')).read_text()
        for name in ['wgpu-core feature "vulkan"']+(['winit feature "android-native-activity"'] if 'android' in target else []):
            assert name in tree
            print(target,name,file=dst)
