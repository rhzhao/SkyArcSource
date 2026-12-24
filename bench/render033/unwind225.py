"""Unsubmitted Mac regression branch. APFS clone of 225 with synthetic faults, then guard."""
from reproduce import *
assert b==225
fork=H/'work/host-unwind'
upload=fork/'graphics/src/apple/solar219/upload.rs'
host=upload.with_name('m2.rs')
aux=H/'tests/unwind'
def edit(p,before,after):
    s=p.read_text()
    assert s.count(before)==1,before
    p.write_text(s.replace(before,after))
def inject():
    assert not fork.exists() and not aux.exists() and manifest(W)==(dest/'source.sha256').read_text()
    subprocess.run(['cp','-cR',str(W),str(fork)],check=True)
    aux.mkdir()
    for var,marker,indent,index in (
        ('bin','let base = c * chunk;',16,'c'),
        ('worker','let rect = strips[i];',24,'i'),
        ('committer','if k==0 && std::env::var("S07_FAULT").as_deref()==Ok("reject") {',16,'k'),
    ):
        pos=' '*indent
        anchor=pos+marker
        if var=='committer':anchor=pos+'#[cfg(test)]\n'+anchor
        ins=(pos+'#[cfg(test)]\n'+pos+f'if {index} == 0 && std::env::var("S07_FAULT").as_deref() == Ok("panic-{var}") {{\n'
             +pos+f'    panic!("S07_TEST injected panic-{var}");\n'+pos+'}\n')
        edit(upload,anchor,ins+anchor)
    (aux/'injection.patch').write_text(''.join(delta(W,fork,tree(W),tree(fork))))
    (aux/'injected.sha256').write_text(manifest(fork))
def guard():
    assert manifest(fork)==(aux/'injected.sha256').read_text()
    edit(upload, '            for _index in 0..threads {', '''            // Declared inside the scope so it drops BEFORE the implicit join.
            // A lost writer or a missing ordered strip must never strand a waiter.
            let _writer_wake = WakeOnUnwind(&committed, &stop, &wake);
            for _index in 0..threads {''')
    edit(upload,'                    // R9 (S2): one private dusk page scratch per worker','''                    let _worker_wake = WakeOnUnwind(committed, stop, wake);
                    // R9 (S2): one private dusk page scratch per worker''')
    edit(upload,'/// Synchronize every stop with the wait predicate, even when spawning fails.', '''/// Do not stop siblings on ordinary worker exit. Propagate a panic to all
/// peers while the channel and condition variable are still alive.
struct WakeOnUnwind<'a>(&'a Mutex<usize>, &'a AtomicBool, &'a Condvar);
impl Drop for WakeOnUnwind<'_> {
    fn drop(&mut self) {
        if std::thread::panicking() {
            stop_and_wake(self.0, self.1, self.2);
        }
    }
}

/// Synchronize every stop with the wait predicate, even when spawning fails.''')
    edit(host,'''    } else {
        run(tris)
    };
    match built {''','''    } else if direct {
        run(tris)
    } else {
        // Only the private whole build: no published pair or earlier epoch
        // references this Solar. Abort and discard the entire build on unwind.
        // Never reuse the provisional job or solar after a panic.
        match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run(tris))) {
            Ok(result) => result,
            Err(_) => {
                let _ = tracker.abort(plan.ticket());
                return Err("07 isolated whole build unwound".into());
            }
        }
    };
    match built {''')
    (aux/'guarded.sha256').write_text(manifest(fork))
    # Keep the production change separate from the test-only failure points.
    nextsrc=H/'work/host-unwind-no-faults'
    assert not nextsrc.exists()
    subprocess.run(['cp','-cR',str(fork),str(nextsrc)],check=True)
    subprocess.run(['git','apply','-R',str(aux/'injection.patch')],cwd=nextsrc,check=True)
    (aux/'wake.patch').write_text(''.join(delta(W,nextsrc,tree(W),tree(nextsrc))))
    subprocess.run(['git','apply','--check',str(aux/'wake.patch')],cwd=W,check=True)
    subprocess.run(['git','apply','--check','-R',str(aux/'wake.patch')],cwd=nextsrc,check=True)
    (aux/'no-faults.sha256').write_text(manifest(nextsrc))
def timed(tag):
    import re
    assert tag in ('injected','guarded')
    assert manifest(fork)==(aux/(tag+'.sha256')).read_text()
    exe=re.findall(r'Running unittests .* \((.*)\)$',(H/'logs'/f'cpu-{tag}.log').read_text(),re.M)[-1]
    rows0=[]
    for period in ('day','dusk'):
        for fault in ('panic-committer','panic-worker','panic-bin'):
            for i in range(1 if tag=='injected' else 3):
                log=aux/f'{tag}-{period}-{fault}-{i}.log'
                env=dict(os.environ,S07_WANT='0',S07_ARGS=f'--solar07 {period} --solar07-budget-mib 768',S07_FAULT=fault,S07_POINTS=str(H/'tests/mobile-f32x3.bin'))
                start=time.monotonic()
                with log.open('xb')as out:
                    try:
                        r=subprocess.run([exe,'phone_s07_smoke','--ignored','--nocapture','--test-threads=1'],env=env,timeout=6,stdout=out,stderr=subprocess.STDOUT)
                        status=str(r.returncode)
                    except subprocess.TimeoutExpired:
                        status='timeout'
                elapsed=time.monotonic()-start
                txt=log.read_text()
                require('S07_TEST injected '+fault in txt and 'active snapshot=' not in txt,'fault did not fire')
                passed=bool(status=='0' and 'isolated whole build unwound' in txt and 'table unavailable, original hardware RT' in txt and '1 passed; 0 failed;'in txt)
                if tag=='guarded':require(passed,'failure '+str(log))
                rows0.append(dict(tag=tag,period=period,fault=fault,trial=i,exit=status,duration_s=elapsed,clean_fallback=passed,log=log.name,sha256=sha(log)))
                print(tag,period,fault,i,status,passed,flush=True)
    c.output(aux/(tag+'.csv'),rows0)
if __name__=='__main__':
    if sys.argv[1]=='inject':inject()
    elif sys.argv[1]=='guard':guard()
    else:timed(sys.argv[1])
