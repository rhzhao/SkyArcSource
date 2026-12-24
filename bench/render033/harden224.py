"""Isolated fixes for the reviewer findings. Input is the verified 223 source clone."""
import os,hashlib
from pathlib import Path
w=Path(os.environ['W'])
h=Path(os.environ['H'])
assert w==h/'work/solar224'
g=w/'graphics/src/apple'
y=g/'solar219'
fs={}
def edit(p,a,b,n=1):
    p=y/p
    s=fs.setdefault(p,p.read_text())
    assert s.count(a)==n,(p,a[:68],s.count(a))
    fs[p]=s.replace(a,b)
edit(w/'platform/Apple/build-native.sh','CFBundleVersion="223"','CFBundleVersion="224"')
edit(g/'host.rs','SkyArc 223 · Metal check','SkyArc 224 · Metal check')
edit('upload.rs','let writer_list_bytes = index::stage_list_bytes(&dirty.pages, &dirty.retired).ok();','''// The Stage takes this independent retired vector, not dirty.retired.
        let writer_list_bytes = index::stage_list_bytes(&dirty.pages, &retired).ok();''')
edit('upload.rs','&& writer_list_bytes == Some(65536) && dirty.retired.capacity() == 0;','''&& writer_list_bytes == Some(65536)
            && retired.capacity() == 0 && dirty.retired.capacity() == 0;''')
edit('upload.rs','''                    fatal = Some(Fault::Budget);
                    stop.store(true, Ordering::Release);
                    wake.notify_all();
                    break;''','''                    fatal = Some(Fault::Budget);
                    break; // always stop and join through the common exit below''')
edit('upload.rs','''            stop.store(true, Ordering::Release);
            wake.notify_all();''','''            stop_and_wake(&committed, &stop, &wake);''')
# Test-only fault injection at the actual scheduling boundary. Hold the first worker
# inside the predicate, simulating delayed creation of the second thread.
edit('upload.rs','''            for _ in 0..threads {
                let tx = tx.clone();''','''            for _index in 0..threads {
                #[cfg(test)]
                if std::env::var("S07_FAULT").as_deref()==Ok("second") && _index==1 {
                    use std::time::{Duration, Instant};
                    let started=Instant::now();
                    while !WINDOW_TEST.load(Ordering::Acquire) && started.elapsed()<Duration::from_secs(10) {
                        std::thread::yield_now();
                    }
                    let reached=WINDOW_TEST.load(Ordering::Acquire);
                    eprintln!("S07_TEST injected second spawn; at_wait={reached}");
                    WINDOW_RELEASE.store(true,Ordering::Release);
                    fatal=Some(Fault::Budget);
                    break;
                }
                let tx = tx.clone();''')
edit('upload.rs','''                                c = match wake.wait(c) {''','''                                #[cfg(test)]
                                if std::env::var("S07_FAULT").as_deref()==Ok("second") {
                                    WINDOW_TEST.store(true,Ordering::Release);
                                    while !WINDOW_RELEASE.load(Ordering::Acquire) {std::thread::yield_now();}
                                    std::thread::sleep(std::time::Duration::from_millis(12));
                                }
                                c = match wake.wait(c) {''')
edit('upload.rs','''                match r {
                    Ok(v) => {
                        // N07-09:''','''                #[cfg(test)]
                if k==0 && std::env::var("S07_FAULT").as_deref()==Ok("reject") {
                    eprintln!("S07_TEST injected early stripe rejection");
                    fatal=Some(Fault::Budget);
                    break;
                }
                match r {
                    Ok(v) => {
                        // N07-09:''')
edit('upload.rs','''    let bad = AtomicBool::new(false);
    let rows = plan.strip_rows as f64;''','''    let bad = AtomicBool::new(false);
    let mut spawn_failed = false;
    let rows = plan.strip_rows as f64;''')
edit('upload.rs','''            let bad = &bad;
            if std::thread::Builder::new()''','''            #[cfg(test)]
            if c==1 && std::env::var("S07_FAULT").as_deref()==Ok("bin") {
                eprintln!("S07_TEST injected bin spawn");
                spawn_failed=true;
                break;
            }
            let bad = &bad;
            if std::thread::Builder::new()''')
edit('upload.rs','''            }).is_err() {
                bad.store(true, Ordering::Relaxed);
                break;
            }
        }
    });
    if bad.load(Ordering::Relaxed)''','''            }).is_err() {
                spawn_failed = true;
                break;
            }
        }
    });
    if spawn_failed {return Err(Fault::Budget);}
    if bad.load(Ordering::Relaxed)''')
fs[y/'upload.rs']+="""

#[cfg(test)]
static WINDOW_TEST: AtomicBool = AtomicBool::new(false);
#[cfg(test)]
static WINDOW_RELEASE: AtomicBool = AtomicBool::new(false);

/// Synchronize every stop with the wait predicate, even when spawning fails.
/// A waiter taking the lock later sees stop, while one about to sleep releases
/// this lock atomically with wait before the notifier can acquire it.
fn stop_and_wake(committed: &Mutex<usize>, stop: &AtomicBool, wake: &Condvar) {
    {
        let _guard = committed.lock().unwrap_or_else(|e| e.into_inner());
        stop.store(true, Ordering::Release);
    }
    wake.notify_all();
}
"""
edit('m2.rs','''            eprintln!("S07GPU serial={serial} status={status} bins={words:?}");''','''            // Same command times as Trial::observe. This matches an individual
            // capture with no reliance on callback order or warm-up counts.
            let gpu_begin: f64 = unsafe { msg_send![raw.cast::<Object>(), GPUStartTime] };
            let gpu_end: f64 = unsafe { msg_send![raw.cast::<Object>(), GPUEndTime] };
            eprintln!("S07GPU serial={serial} status={status} bins={words:?} gpu={gpu_begin:.8},{gpu_end:.8}");''')
edit(g/'scene.rs','''            accel.s07_begin(&u.sun, u.optics[0], time as u32, cmd);''','''            accel.s07_begin(&u.sun, u.optics[0], time as u32, cmd);
            // Do not attempt a draw with proof buffer 11 missing. The host
            // still calls cancel_uploads and abandon on this unsubmitted cmd.
            if super::solar219::m2::proof_mode().0 && !accel.s07_committable(cmd) {
                return;
            }''')
edit('m2.rs','''        if expected == 0 { return; }''','''        if expected == 0 {
            drop(slot);
            settle_held();
            assert_eq!(LIVE_BYTES.load(Ordering::Acquire),0);
            return;
        }''')
for path,source in fs.items():
    assert path.read_bytes()==(h/'work/solar'/path.relative_to(w)).read_bytes(),path
    path.write_text(source)
    print(path.relative_to(w),hashlib.sha256(path.read_bytes()).hexdigest()[:16])
