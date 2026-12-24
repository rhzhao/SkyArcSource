"""Static composition and CPU-only substitute. No client or GPU dependencies."""
from pathlib import Path
from tempfile import TemporaryDirectory
import difflib
import os
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import motion_patch as M
TOOLS=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin')
BASE=(HERE.parent/'full'/M.TRIAL).read_text()
ROUTE=(HERE.parent/'full/graphics/src/apple/route/nora.rs').read_text()


def reject(f,*args):
    try:
        f(*args)
    except ValueError:
        return
    raise AssertionError('Should have rejected '+str(f))


def cpu_source(src):
    def between(a,b):
        return src[src.index(a):src.index(b,src.index(a))]
    gate=between('if self.capture() ||',' {\n            let size = [base.width()')[3:]
    parts={'ROUTE':ROUTE[ROUTE.index('pub const LEAD'):ROUTE.index('// t, world position')],
           'PARSER':between('// I2 motion219','pub(super) struct Trial'),
           'METHODS':between('    fn motion_index219','    // Clock, simulation'),
           'GATE':gate,'SAVE':between('    pub fn save_photo','    pub fn finished')}
    harness=(HERE/'cpu.rs').read_text()
    for key,value in parts.items():
        harness=harness.replace('/*'+key+'*/',value)
    return harness


def check_host():
    from unittest.mock import patch as mock
    import hashlib
    import json
    import selftest as i2
    host=runpy.run_path(str(HERE/'check.py'))
    check=host['inspect']
    n=host['N']
    meta,app,tables=i2.fixture(mode='nora-photos')
    meta.update(build=221,motion219="489-518")
    app.update(interrupted=False,build='221',end_battery_state=2,end_thermal=1,end_low_power=0)
    lab=app['lab']
    lab.update(partial='',content='a'*16,seal_version=2)
    lab['seal']=n['generation'](lab)
    for r,t in zip(tables['flight.csv'],tables['nora.csv']):
        t['displayed']=str(int(float(r['present_s'])>0))
    files=i2.virtual(meta,app,tables)
    names=[f'frame-{i:04}.png' for i in range(489,519)]
    files.update({name:name.encode() for name in names})
    files['frame-0504.png']=files['Nora-04.png']
    def digest(path,size):
        assert tuple(size)==(2853,2007)
        return hashlib.sha256(files[path.name]).hexdigest()
    target=HERE/'synthetic/data'
    def listing(folder):
        return [folder/name for name in names]
    with i2.memory(files),mock.object(Path,'is_dir',return_value=True),mock.object(Path,'is_symlink',return_value=False), \
         mock.object(Path,'iterdir',listing),mock.object(Path,'glob',lambda p,g:[p/k for k in files if k.startswith('Nora-')]), \
         mock.dict(n,verify_photo=digest),mock.dict(n['validate'].__globals__,verify_photo=digest):
        keep=files.pop('run.json')
        reject(check,target,'489-518')
        files['run.json']=keep
        result=check(target,'489-518')
        assert result['full_nora_checked'] and len(result['frames'])==30
        assert [r['serial'] for r in result['frames']]==list(range(550,580))
        reject(check,target.parent,'489-518')
        for attr,wrong in [('seal','f'*16),('content','b'*16),('rt','active=false')]:
            with mock.dict(files,{'nora219.json':json.dumps(dict(app,lab=dict(lab,**{attr:wrong}))).encode()}):
                reject(check,target,'489-518')
        with mock.dict(lab['libs']['clear_dusk'],error='compilation failed'):
            with mock.dict(files,{'nora219.json':json.dumps(app).encode()}):
                reject(check,target,'489-518')
        with mock.dict(files,{'route218.csv':files['route218.csv']+b'\n'}):
            reject(check,target,'489-518')
        reject(check,target,'489-517')
        reject(check,target,'489-521')
        with mock.dict(files,{'frame-0504.png':b'wrong'}):
            reject(check,target,'489-518')
        with mock.dict(files,{'nora219.json':json.dumps(dict(app,interrupted=True)).encode()}):
            reject(check,target,'489-518')
        with mock.dict(files,{'nora219.json':json.dumps(dict(app,lab=dict(app['lab'],requested='GP'))).encode()}):
            reject(check,target,'489-518')
    print('Offline host manifest fixture: 550..579, overlap bytes, missing run.json, CRC, stale seal/content, RT, compile, range, interrupted and GP rejection OK (PNG decoder mocked)')


def main():
    check_host()
    new=M.transform(BASE)
    assert new==(HERE/'full'/M.TRIAL).read_text()
    assert ''.join(difflib.unified_diff(BASE.splitlines(True),new.splitlines(True),
              fromfile='a/'+M.TRIAL,tofile='b/'+M.TRIAL))==(HERE/'changes.patch').read_text()
    reject(M.transform,new)
    reject(M.transform,BASE.replace('writer.finish()?;', 'writer.finish() ?;'))
    gp=runpy.run_path(str(M.D/'jobs/02/R3/G1/patch.py'))
    src=BASE
    for name,a,b in gp['host_edits']():
        if name=='trial.rs':
            src=gp['one'](src,a,b)
    src=gp['cold_route'](src)
    for old in (BASE,src):
        patched=M.transform(old)
        assert M.transform(patched,True)==old
        assert patched[patched.index('    pub fn finished('):]==old[old.index('    pub fn finished('):]
        assert patched.count('tex.get_bytes(')==old.count('tex.get_bytes(')==1
        assert patched.count('b.copy_from_texture(')==old.count('b.copy_from_texture(')==1
        assert patched.count('self.capture());')==old.count('self.capture());')
        subprocess.run([TOOLS/'rustfmt','--edition','2021','--emit','stdout'],input=patched,text=True,
                       stdout=subprocess.DEVNULL,check=True)
    print('R3 trial.rs with and without G1, V3 completion anchor, Rust parse and reversible delta OK')
    with TemporaryDirectory(dir=HERE/'tmp') as name:
        temp=Path(name)
        root=temp/'work'/'test'
        target=root/M.TRIAL
        target.parent.mkdir(parents=True)
        target.write_text(src)
        saved=M.D
        try:
            M.D=temp
            reject(M.apply,HERE)
            M.apply(root)
            assert target.read_text()==M.transform(src)
            reject(M.apply,root)
            M.revert(root)
            assert target.read_text()==src
            link=temp/'work'/'linked'
            link.symlink_to(root)
            reject(M.apply,link)
            os.link(target,temp/'hard')
            reject(M.apply,root)
        finally:
            M.D=saved
        print('Private fixture apply/revert, duplicate, drift and link guards OK')
        harness=temp/'harness.rs'
        harness.write_text(cpu_source(new))
        env=dict(os.environ,TMPDIR=name,HOME=name,CLANG_MODULE_CACHE_PATH=str(temp/'clang'))
        subprocess.run([TOOLS/'rustc','--edition','2021',harness,'-o',temp/'harness'],env=env,check=True)
        subprocess.run([temp/'harness'],env=env,check=True)


if __name__=='__main__':
    main()
