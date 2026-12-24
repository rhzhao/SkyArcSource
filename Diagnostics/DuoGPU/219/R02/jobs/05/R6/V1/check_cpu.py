"""Small CPU-only fault fixtures. No app, device, user records or clocks."""
import json, os, re, subprocess, sys, tempfile, zlib
from pathlib import Path
import patch
from dependencies import deps

HERE = Path(__file__).resolve().parent
D = patch.D
A = D/'baseline/src218'
I2 = D/'reviews/R5/01/input/I2/full/graphics/src/apple'
RUST = Path((A/'.local/rust-home').read_text().strip())/'rustup/toolchains/stable-aarch64-apple-darwin/bin'
BUILD = sorted((D/'target').glob('native-*/release/build'))[0]


def part(s,a,b):
    i=s.index(a)
    return s[i:s.index(b,i)]


def compile_unit(unit,source,extra):
    flags = deps()
    for n in extra:
        lib = sorted((BUILD/n.replace('_','-')).glob('*/out/lib'+n+'-*.rlib'))[0]
        flags.extend(['--extern',n+'='+str(lib)])
    binary=unit/Path(source).stem
    subprocess.run([RUST/'rustc','--edition=2021',source,*flags,'-o',binary],cwd=unit,check=True)
    return binary


def host(unit):
    for name in ('v3_close.rs','tail_io.rs'):
        (unit/name).write_bytes((HERE.parent/'V3'/name).read_bytes())
    files=patch.plan(A)
    render=files[patch.RENDER]
    i2=(I2/'trial.rs').read_text()
    hooks=part(i2,'    pub(super) fn submitting(', '\n}').replace('pub(super) ','').replace(
        'CommandBuffer>', 'Command>').replace('unsafe { CACurrentMediaTime() }','42.0')
    assert 'self.frames.len() == probe.submissions.len() + 1' in hooks
    assert 'if self.epoch.is_none()' in part(i2,'fn advance_nora(', '    pub fn advance(')
    chunks={
        'TARGET':part(render,'            let Some(targets) = Targets::new(', '            self.surface = Some(Surface {'),
        'INTERRUPT':part(i2,'    pub fn interrupt(&mut self)', '    pub fn rejected('),
        'ACCOUNT':part(render,'                if scene.receipt219.is_some()','                t.sample218='),
        'HANDOFF':part(render,'        // V1-219: ownership','        let fx ='),
        'DRAWABLE':part(render,'        let Some(drawable) = self.layer.next_drawable()', '        if let Some(t) = trial.as_mut()'),
        'SUBMIT':part((I2/'render.rs').read_text(),'        // I2-219 submission','        // Track only committed work'),
        'POSTCOMMIT':part(render,'        if let Some(t) = trial.as_mut().filter(|t| t.diagnostic) {\n            t.diagnostic_finished(cmd);','        if verify {'),
        'OBSERVE_FAILURE':part(i2,'                eprintln!("Duo capture allocation failed");','            };'),
        'MATCHED_PENDING':part(i2,'        let Some((time, in_flight)) = self.pending.take()','        let now = Instant::now();'),
        'I2_HOOKS':hooks
    }
    src=(HERE/'submission.rs').read_text()
    for name,body in chunks.items():
        src=patch._once(src,'// '+name,body)
    (unit/'submission.rs').write_text(src)
    (unit/'v219.rs').write_text(files[patch.CORE]+'\n'+(HERE/'fault.rs').read_text())
    (unit/'c04b219.rs').write_text(files[patch.CUTTER])
    stage=(A/'crates/sky-world/src/kovik.rs').read_text().split('#[cfg(all(test')[0]
    (unit/'kovik.rs').write_text(stage.replace('../../../graphics/',str(A/'graphics')+'/'))
    return compile_unit(unit,'submission.rs',[])


def mirror(unit):
    world=(A/'graphics/src/world/survey.rs').read_text()
    runs=part(world,'pub(crate) fn mirror_runs(', '#[cfg(test)]')
    for name in ['c04mirror219.rs','mirror_parent.rs']:
        (unit/name).write_bytes((HERE/'mirror'/name).read_bytes())
    with (unit/'mirror_parent.rs').open('a') as f:
        f.write((HERE/'mirror/adversarial.rs').read_text())
    (unit/'mirror.rs').write_text('''#![allow(dead_code)]
mod world {
    pub struct Vertex { pub p:[f32;3],pub part:f32,pub paint:[f32;4] }
    pub struct Tile { pub center:glam::Vec3,pub radius:f32,pub reach:f32,pub id:usize,pub far:std::ops::Range<u32> }
    pub mod survey {
        use super::Tile;
        use std::ops::Range;
    '''+runs+''' }
}
mod mirror_parent;
fn main(){mirror_parent::adversarial();}
''')
    subprocess.run([compile_unit(unit,'mirror.rs',['glam'])],check=True,cwd=unit)


def stub(path,arm,mode,case,quality=1,period=1):
    # All fake numbers, including presentation flags. No live snapshots used.
    schemas=dict(re.findall(r'self.csv\(&meta,"(\w+.csv)","([^"]+)"\)',(HERE/'v219.rs').read_text()))
    assert set(schemas)=={'route218.csv','nora.csv','flight.csv'}
    sums={}
    for name,header in schemas.items():
        fields=header.split(',')
        lines=[header]
        for i in range(1,691):
            if name=='nora.csv' and i==690 and case=='truncated':
                continue
            row=dict.fromkeys(fields,'0')
            active=int(i>39)
            row.update(serial=i,quality=quality,period=period,arm=arm,requested=arm,actual=arm,library_origin='A',
                       t=f'{(i-61)/30:.6f}',batches=active,tris=active,
                       candidates=active*int(arm=='VO'),candidate_tris=active*int(arm=='VO'),
                       submit_s=10*i,gpu_start_s=10*i+1,gpu_end_s=10*i+2,status=4,
                       present_seen=1,displayed=1,present_s=10*i+3)
            if i==690:
                row.update({
                  'zero-display':dict(present_s=0,displayed=0),'lost':dict(present_seen=0,present_s=-1,displayed=0),
                  'bad-time':dict(gpu_end_s='NaN'),'status':dict(status=3),'stale':dict(present_s=5),
                  'invalid-zero':dict(present_s=0),'interrupted':dict(interrupted=1),
                  'submit':dict(submit_s=1),'route':dict(tris=2),'wrong-id':dict(id=3) if name=='flight.csv' else {},
                  'badclock':dict(t=20),'serial':dict(serial=689),'bad-display':dict(displayed=0),
                  'wrong-origin':dict(library_origin='F'),'stamp':dict(gpu_end_s=10*i+4),
                  'hidden-sea':dict(hidden_sea=1),'planar':dict(planar=2),'uploads':dict(uploads='-1'),
                  'charge':dict(charged=2),'missing-arm':dict(requested='A')
                }.get(case,{}))
            if i==162 and case=='async-gpu': row['status']=5
            if i==162 and case=='lost-early': row.update(present_seen=0,present_s=-1,displayed=0)
            lines.append(','.join(str(row[f]) for f in fields))
        raw=('\n'.join(lines)+'\n').encode()
        if case=='partial-line' and name=='nora.csv': raw=raw[:-1]
        if case=='oversize' and name=='flight.csv':raw=b'x'*(4*1024*1024+1)
        (path/name).write_bytes(raw)
        sums[name]=f'{zlib.crc32(raw):08x}'
    if case=='crc': sums['route218.csv']='00000000'
    if case!='missing':
        (path/'nora219.json').write_text(json.dumps(dict(
            run='else' if case=='wrong-run' else path.name,mode=mode,rows=690,
            interrupted=case=='early-stop',files_crc32=sums,
            lab=dict(actual=arm,requested='A' if case=='wrong-meta' else arm,partial='lost' if case=='partial' else ''))))
    if case=='foreign': (path/'v1.frames.csv').write_bytes(b'keep')
    if case=='existing-part': (path/'v1.frames.csv.part').write_bytes(b'foreign')
    if case=='invalid-v3': (path/'v3.invalid').touch()
    if case=='i2part': (path/'nora219.json.part').touch()
    if case=='file-link':
        (path/'flight.csv').rename(path/'other')
        (path/'flight.csv').symlink_to(path/'other')


def check(unit):
    exe=host(unit)
    home=unit/'host'
    folder=home/'Documents/SkyTrials'
    folder.mkdir(parents=True)
    def run(case,path,args,arm='VS',expected='no'):
        env=dict(os.environ,CASE=case,CASE_DIR=str(path),HOME=str(home),ARM=arm,EXPECTED=expected)
        cmd=subprocess.run([exe,*args],cwd=unit,env=env,capture_output=True,text=True)
        if cmd.returncode: raise AssertionError((case,cmd.stderr))
        return cmd.stderr.strip().replace('\n',' | ')
    flags='--duo nora-stages --experiment219 VO --run stub'
    invalid=[flags,flags.replace('VO','VS'),flags+' --run copy',flags+' --duo nora-photos',flags+' --experiment219 VO',
             flags.replace('--run stub',''),flags.replace('stub','../bad'),flags.replace('nora-stages','broken'),
             flags.replace('stub','X'*49),flags.replace('nora-stages',''),flags.replace('VO',''),
             flags+' --run',flags.replace('--duo nora-stages',''),flags.replace('--duo nora-stages','--duo=nora-stages')]
    for args in invalid:
        assert 'invalid receipt' in run('zero',unit,args.split())
    for args in ('','--duo nora-photos --experiment219 A','--duo nora --experiment219 VO'):
        run('noop',unit,args.split())
    print('zero-submit reject',len(invalid),'non-target no-op',3)
    for arm in ('VS','VO','A'):
        assert 'Metal render target allocation failed' in run('target',unit,[],arm)
    print('Actual target-failure block with I2 interrupt, armed epoch: VS/VO interrupted, A unchanged')
    io_dir=unit/'io'
    io_dir.mkdir()
    run('io',io_dir,[])
    print('write-error cleanup, exclusive destination, foreign/replaced temporary preserved')
    cases=('ok zero-display early extra none photo-error stage-error allocation plan badrow '
           'crc foreign existing-part invalid-v3 i2part file-link truncated missing wrong-run partial '
           'wrong-meta early-stop lost lost-early bad-time status stale invalid-zero interrupted submit route wrong-id '
           'badclock serial bad-display wrong-origin stamp charge hidden-sea planar uploads missing-arm async-gpu oversize partial-line').split()
    for case in cases:
        arm='VS' if case in ('photo-error','allocation','zero-display') else 'VO'
        mode='nora-photos' if arm=='VS' else 'nora-stages'
        label='cpu-'+case
        path=folder/label
        path.mkdir()
        stub(path,arm,mode,case)
        msg=run(case,path,['--duo',mode,'--experiment219',arm,'--run',label],arm)
        if case=='lost': assert 'missing final presentation callback at 690' in msg
        if case=='lost-early': assert 'missing presentation callback at 162' in msg
        dst=path/'v1.frames.csv'
        tmp=path/'v1.frames.csv.part'
        if case=='foreign':
            assert dst.read_bytes()==b'keep'
        elif case in ('ok','zero-display'):
            assert len(dst.read_bytes().splitlines())==691
        else:
            assert not dst.exists()
        if case=='existing-part': assert tmp.read_bytes()==b'foreign'
        else: assert not tmp.exists()
        if case=='ok':
            final=path
        print(case,'synthetic ledger accepted, second close rejected' if case in ('ok','zero-display')
              else msg.split(' | V1 invalid receipt V1 closed')[0] or 'no ledger')
    print('submission cases',len(cases),'including 39 legal empty frames, drawable retry before 1/211/690')
    run('recheck',final,[],expected='yes')
    names=['v1.frames.csv','nora219.json','route218.csv','nora.csv','flight.csv']
    for name in names:
        f=final/name
        good=f.read_bytes()
        f.write_bytes(good[:-1])
        run('recheck',final,[])
        f.write_bytes(good)
    for i,bad in [(0,'689'),(6,'0'),(10,'a'*16),(13,'f'*16),(14,'0')]:
        f=final/names[0]
        good=f.read_bytes()
        lines=good.decode().splitlines()
        last=lines[-1].split(',')
        last[i]=bad
        lines[-1]=','.join(last)
        f.write_text('\n'.join(lines)+'\n')
        run('recheck',final,[])
        f.write_bytes(good)
    link=unit/'linked'
    link.symlink_to(folder,target_is_directory=True)
    run('recheck',link/final.name,[])
    link2=unit/'linked-run'
    link2.symlink_to(final,target_is_directory=True)
    run('recheck',link2,[])
    run('recheck',final,[],expected='yes')
    print('reopen: 5 end truncations, 5 final row mutations, 2 directory links rejected; restored input accepted')
    # Make a synthetic peer summary, never mark any sample as observed on a GPU.
    # Replay only the real two last-frame joins, without issuing a V3 seal.
    peer=final/'v3.frames.csv'
    ledger=(final/'v1.frames.csv').read_text().splitlines()
    lines=['serial,pages,parents,draws,uploads,parent_hash,a_hash']
    for line in ledger[1:]:
        row=line.split(',')
        lines.append(','.join(row[i] for i in (0,2,4,5,10,11,12)))
    peer.write_text('\n'.join(lines)+'\n')
    good=peer.read_bytes()
    run('joint',final,[],expected='yes')
    for i,bad in enumerate(('689','22','9','0','0'*16,'f'*16,'d'*16)):
        fields=lines[-1].split(',')
        assert fields[i]!=bad
        fields[i]=bad
        peer.write_text('\n'.join(lines[:-1]+[','.join(fields)])+'\n')
        run('joint',final,[])
    peer.write_bytes(good[:-1])
    run('joint',final,[])
    peer.write_bytes(good)
    for name,field,bad in [('nora.csv','present_seen','0'),('flight.csv','status','3'),
                          ('route218.csv','requested','A'),('nora.csv','t','0')]:
        f=final/name
        meta=final/'nora219.json'
        original=f.read_bytes()
        identity=meta.read_bytes()
        raw=original.decode().splitlines()
        fields=raw[-1].split(',')
        fields[raw[0].split(',').index(field)]=bad
        raw[-1]=','.join(fields)
        f.write_text('\n'.join(raw)+'\n')
        rec=json.loads(identity)
        rec['files_crc32'][name]=f'{zlib.crc32(f.read_bytes()):08x}'
        meta.write_text(json.dumps(rec))
        run('joint',final,[])
        f.write_bytes(original)
        meta.write_bytes(identity)
    run('joint',final,[],expected='yes')
    assert not (final/'v3.seal').exists()
    print('R6 verify_final219 + V3 close::join: 7 peer fields, lost newline and 4 CRC-rebuilt last rows rejected. No seal issued.')
    sys.stdout.flush()  # the child writes directly to stdout
    mirror(unit)


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_cpu.py')
    unit=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='cpu-'))
    os.environ.update(TMPDIR=str(unit),CLANG_MODULE_CACHE_PATH=str(unit/'clang'))
    check(unit)
