from common import *
import shutil, difflib
P=Path(os.environ['P']); W=Path(os.environ['W']); O=Path(os.environ['O']);H=Path(os.environ['H'])

def patch(path,pairs,alt):
    orig=(W/path).read_text()
    doc=orig
    for x,y in pairs:
        require(doc.count(x)==1,'ambiguous anchor '+x)
        doc=doc.replace(x,y)
    (alt/path).write_text(doc)
    return ''.join(difflib.unified_diff(orig.splitlines(True),doc.splitlines(True),'a/'+path,'b/'+path))
def package(build,arms):
    BASE=load(O/'R2/pins.json')['libs']
    require(228<=build<=230 and not (P/'STOP').exists(),'range')
    bb='b'+str(build)
    out=P/'snapshots'/bb
    work=P/'work'/('f'+str(build))
    if not work.exists():subprocess.run(['cp','-cR',W,work],check=True)
    require(manifest(W)==(H/'packages/b225/source.sha256').read_text()==manifest(work),'wrong checkout')
    out.mkdir()
    names=list(arms)
    require(0<len(names)<=6 and all(re.fullmatch(r'F[A-Z][A-Z0-9]?',x)and x!='FS' for x in names),'bad arm')
    version='0.10.'+str(35+build-228)
    spec=dict(build=build,version=version,parent=sha(H/'packages/b225/source.sha256'),libs=BASE,arms=arms,scripts={},at=now())
    def make(s,pre,sep=', '):
        return (sep.join(pre+x for x in names))+s
    text=''
    for path in ['graphics/Cargo.toml','Cargo.lock']:
        text+=patch(path,[('version = "0.10.33"',f'version = "{version}"')],work)
    text+=patch('graphics/src/apple/host.rs',[('SkyArc 225 · Metal check',f'SkyArc {build} · Metal check')],work)
    text+=patch('platform/Apple/build-native.sh',[('CFBundleVersion="225"',f'CFBundleVersion="{build}"')],work)
    text+=patch('graphics/lab219_build.rs',[('ARMS: [&str; 6]',f'ARMS: [&str; {6+len(names)}]'),('"F2", "GP"]','"F2", "GP", '+', '.join(json.dumps(x) for x in names)+']')],work)
    text+=patch('graphics/src/apple/lab218.rs',[
        ('    GP,\n}', '    GP,\n'+''.join(f'    {x},\n' for x in names)+'}'),
        ('ARMS: [Arm; 10]',f'ARMS: [Arm; {10+len(names)}]'),
        ('Arm::F2, Arm::GP];','Arm::F2, Arm::GP, '+make('];','Arm::')),
        ('Self::GP => "GP",','Self::GP => "GP",\n'+''.join(f'            Self::{x} => "{x}",\n' for x in names).rstrip()),
        ('Self::GP => Some(self.name())','Self::GP | '+make(' => Some(self.name())','Self::',' | ')),
        ('a.library_dir().is_some()).count(), 6);',f'a.library_dir().is_some()).count(), {6+len(names)});')
        ],work)
    text+=patch('platform/Apple/duo-nora.py',[("'F2','GP')","'F2','GP',"+','.join(repr(x) for x in names)+')')],work)
    (out/'wiring.diff').write_text(text)
    for arm,fn in arms.items():
        file,op=fn.split(':')
        script=P/file
        require(script.resolve(strict=True).is_relative_to(P.resolve()) and str(script.resolve())==str(script) and not any(x.is_symlink() for x in (script,*script.parents)),'path')
        run=runpy.run_path(str(script))[op]
        shutil.copyfile(script,out/(arm+'.py'))
        spec['scripts'][arm]=sha(script)
        base=work/'graphics/src/apple/bench219'
        dest=base/arm
        dest.mkdir()
        for lib,ls in BASE.items():
            f=lib+'.metal'
            src=(base/'F'/f).read_text()
            require(digest(src.encode())==ls['F']==sha(O/'R2'/f) and ls['A']==sha(H/'baseline/A1'/f),'baseline')
            new=run(src,lib)
            require(new==run(src,lib),'nondeterministic')
            if lib in ('clear_dusk','daylight'):
                require(new!=src,'inactive')
                (out/f'{arm}-{lib}.diff').write_text(''.join(difflib.unified_diff(src.splitlines(True),new.splitlines(True),'F/'+f,arm+'/'+f)))
            else: require(new==src,'other library')
            (dest/f).write_text(new)
            ls[arm]=sha(dest/f)
    put(out/'spec.json',spec)
    (out/'source.sha256').write_text(manifest(work))
    print(bb,version,[(x,BASE['daylight'][x][:10])for x in names])
if __name__=='__main__':
    package(int(sys.argv[1]),dict(x.split('=',1) for x in sys.argv[2:]))
