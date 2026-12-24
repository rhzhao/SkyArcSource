from unittest.mock import patch
import tempfile,contextlib,types,shutil
from common import *
import provenance as q
# No device calls. Require correct original build and count even on any uncertain submission.
real=q.P
for t in ('clean','wrong','limit','installer','tamper','lost'):
 with tempfile.TemporaryDirectory(dir=real/'tmp') as tmp:
    base=Path(tmp)
    device=base/'device'; device.mkdir()
    cert=base/'snapshots/b228'
    cert.mkdir(parents=True)
    for item in ['audit.json','spec.json','source.sha256']:shutil.copyfile(real/'snapshots/b228'/item,cert/item)
    (base/'logs').mkdir()
    for f in (real/'logs').glob('*228*'):shutil.copyfile(f,base/'logs'/f.name)
    (device/'exclusive.lock').touch()
    (base/'dummy-review').write_text('dummy-review')
    put(cert/'allow.json',dict(allow=True,audit=sha(cert/'audit.json'),arms=['FB','FR'],reviews={'dummy-review':sha(base/'dummy-review')}))
    if t=='tamper':(base/'logs/manifest-ios-b228.txt').write_text('state on\nwarn: error\n')
    if t=='limit':
        for n in (1,2,3):put(device/f'submitted-{n}.json',{})
    calls=[]
    def sim(n,path):
        if t=='wrong' and n==225:raise RuntimeError('previous build')
        if t=='lost' and n==228:raise RuntimeError('not verified')
        put(path,dict(build=n,at=now()))
        return 'test','wire'
    def dry(args,**kw):
        require('--install-only' in args and not any('uninstall' in str(s) for s in args),'mode')
        calls.append(len(args))
        kw['stdout'].write(('Signed executable SHA256 '+'a'*64+'\n开发签名，准备更新到 228\n225 → 228\n').encode())
        return types.SimpleNamespace(returncode=int(t=='installer'))
    with patch.multiple(q,P=base,SCOPE=device,verify_build=sim,host=lambda:{'duo':lambda:('test','fake')},source=lambda n:real/'work'/f'f{n}',validate_signing=lambda s:None,subprocess=types.SimpleNamespace(run=dry,STDOUT=-2)):
        try:q.install(228)
        except RuntimeError as ex:
            print('mock',t,ex)
            assert t!='clean'
        assert (device/'installed-00.json').exists()==False
        assert (device/'installed-228.json').exists()==(t=='clean')
        assert (device/'readback-228.json').exists()==(t=='clean')
        assert len(calls)==int(t in ('clean','lost','installer'))
        assert (device/'submitted-228.json').exists()==bool(calls)
print('fake installer only; negative and success simulations OK')
