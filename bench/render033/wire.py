from pathlib import Path
import os
y=Path(os.environ['Y'])
files={}
def change(p,a,b,n=1):
    p=y/p
    s=files.setdefault(p,p.read_text())
    assert s.count(a)==n, (p,a,s.count(a))
    files[p]=s.replace(a,b)
change('mod.rs','pub(crate) mod m2;','pub(crate) mod m2;\npub(super) mod pin223;')
change('m2.rs','static CONFIG: OnceLock<Config> = OnceLock::new();', '''
static CONFIG: OnceLock<Config> = OnceLock::new();
static PROBE: OnceLock<(bool,bool)> = OnceLock::new();
pub(crate) fn proof_mode() -> (bool,bool) { PROBE.get().copied().unwrap_or_default() }

/// A diagnostic command owns this array until its GPU completion callback.
/// The first 16 counters are main, the second 16 planar. Witnesses follow.
fn diagnostic(cmd: &CommandBufferRef, buf: &BufferRef, serial: u64) -> Option<Buffer> {
    use block2::RcBlock;
    use objc::{msg_send, runtime::Object, sel, sel_impl};
    let page = super::super::render::buffer(buf.device(), &[0;256])?;
    let readback = page.clone();
    let done = RcBlock::new(move |raw: *mut std::ffi::c_void| {
        let status: usize = unsafe { msg_send![raw.cast::<Object>(),status] };
        if status == MTLCommandBufferStatus::Completed as usize {
            // The callback exclusively owns the CPU read. No subsequent GPU writer.
            let words = unsafe { std::slice::from_raw_parts(readback.contents().cast::<u32>(),64) };
            eprintln!("S07GPU serial={serial} status={status} bins={words:?}");
        } else {
            eprintln!("S07GPU failed serial={serial} status={status}");
        }
    });
    unsafe {
        let p: *mut Object = std::ptr::from_ref(&*done).cast_mut().cast();
        let _: () = msg_send![cmd,addCompletedHandler:p];
    }
    Some(page)
}''')
change('m2.rs','    let cfg = *CONFIG.get_or_init(|| Config::from_args(args, &env, arm_a));','''    let proof=args.iter().any(|s|s=="--solar07-proof");
    let negative=args.iter().any(|s|s=="--solar07-negative");
    let photos=args.windows(2).any(|a|a[0]=="--duo" && matches!(&*a[1],"photos"|"nora-photos"));
    let permitted=arm_a && (!proof || photos) && (!negative || proof);
    let _=PROBE.set((permitted && proof,permitted && negative));
    let cfg = *CONFIG.get_or_init(|| Config::from_args(args, &env, permitted));''')
change('m2.rs','    current: Option<Frame07>,','    current: Option<Frame07>,\n    counters: Option<Buffer>,')
change('m2.rs','                    current: None,','                    current: None,\n                    counters: None,')
change('m2.rs','        let world = match frozen.world() {','''        if proof_mode().0 && !s.pairs.is_empty() {
            s.counters = diagnostic(cmd, &s.pairs[0].dir, serial);
            if s.counters.is_none() {
                s.inflight.back_mut().unwrap().2 = true;
                eprintln!("S07GPU failed allocation serial={serial}");
            }
        }
        let world = match frozen.world() {''')
change('m2.rs','                let control = core::control(cfg.mode, barred, &bound, *sun, optics);','''                let mut control = core::control(cfg.mode, barred, &bound, *sun, optics);
                if proof_mode().1 {control.flags=0;}''')
change('m2.rs','''        if let Some(f) = self.lock().current.as_ref() {
            f.bind(enc);
        }''','''        let s = self.lock();
        if let Some(f) = s.current.as_ref() {
            f.bind(enc);
            if let Some(counters) = &s.counters {enc.set_fragment_buffer(11, Some(counters), 0);}
        }''')
change('m2.rs','        let mut pairs = Vec::new();\n        // Current direction','''        if proof_mode().0 || cfg!(test) {
            eprintln!("S07AS tris={total} xyz_crc={:08x}",super::super::gp219::crc(tris));
        }
        let mut pairs = Vec::new();
        // Current direction''')
change('m2.rs','                    hold = Some(h);','''                    eprintln!("S07Budget debit={want} existing={observed} limit={limit} headroom=8388608");
                    hold = Some(h);''')
change('m2.rs','    let key = plan.key();\n    let resident = solar.resident();','''    let key = plan.key();
    let mut intake = admit07::Backoff07::new();
    if !intake.on_rebuild_started(key.epoch) {
        let _ = tracker.abort(plan.ticket());
        return Err("C02 initial ticket rejected".into());
    }
    let resident = solar.resident();''')
change('m2.rs','''                    return Err(format!("budget post-build accounting refused: {e:?}"));
                }''','''                    return Err(format!("budget post-build accounting refused: {e:?}"));
                }
                let charge = solar.last_charge().ok_or("missing checked charge")?;
                let rt = charge.ticket.ok_or("missing charge identity")?;
                let input = admit07::Receipt07 {
                    snapshot: rt.snapshot, epoch: rt.epoch, day: charge.direction_day.ok_or("missing charge direction")?,
                    complete: charge.complete, within: !charge.over && charge.unmeasured==0,
                };
                // Receipt is only for this synchronous first build. No current
                // rendered frame, worker refresh or cross-scene reuse exists yet.
                let wf=host_freeze(dirty::freeze_host(Some(stamp),0,std::iter::empty::<&Tracker>()));
                let cred=admit07::frame_cred(wf, u64::from(key.epoch));
                if admit07::intake(&cred,&intake,period==DAY,&input)!=admit07::Intake07::Accept {
                    let _=tracker.abort(plan.ticket());
                    return Err("C02 refused initial receipt".into());
                }''')
change('m2.rs','    let route = tracker.route(&frame);','    intake.on_rebuild_finished(key.epoch,true);\n    let route = tracker.route(&frame);')
change('m2.rs','        backoff: admit07::Backoff07::new(),','        backoff: intake,')
change('m2.rs','    let mut tracker = Tracker::default();','    let mut tracker = Tracker::default();')
change('m2.rs','    let (dir, pool, memo) = {','    let (dir, pool, memo) = {')
change('m2.rs','        let _=one(&sun,1.0,period);','        let _=one(&sun,1.0,period);',2)
change('../pipeline.rs','''        match Self::compile(d, rt, src) {
            Ok(p) => Ok(p),''','''        use super::solar219::{m2::proof_mode,pin223::identify};
        let kind = if proof_mode().0 {"S07P"} else if src==split {"S07S"} else {"S07"};
        let (sha,code) = identify(lib as u8,kind);
        if sha.is_empty() || (kind!="S07P" && code!=src) || (kind=="S07P" && identify(lib as u8,"S07").1!=src) {
            return Err("unregistered solar library".into());
        }
        match Self::compile(d, rt, code) {
            Ok(p) => {
                if !super::lab218::freeze(lib,super::lab218::Pick{src:code,origin:kind,sha,note:""}) {
                    super::solar219::compile_failed(s07,"conflicting generation");
                    return Self::library(d, rt, lib, a);
                }
                eprintln!("S07Library lib={lib:?} origin={kind} sha={sha} negative={}",proof_mode().1);
                Ok(p)
            },''')
change('../lab218.rs','''    if let Some(p) = FROZEN[lib as usize].get() {
        return *p;
    }''','''    if let Some(p) = FROZEN[lib as usize].get() {
        // A different scene did not earn a binding. Do not reuse a solar
        // library through the ordinary A loader. The stale run is invalid.
        if p.origin.starts_with("S07") {return a_pick(lib,a,"missing");}
        return *p;
    }''')
change('../lab218.rs','''    if off.iter().any(|p| p.note == "compile") {''','''    if !off.is_empty() && off.iter().all(|p|p.origin.starts_with("S07")) {
        "solar"
    } else if off.iter().any(|p| p.note == "compile") {''')
change('../lab218.rs','''    if want != "A" && loaded.iter().all(|p| p.origin == "A") {''','''    if let Some(p)=loaded.iter().find(|p|p.origin.starts_with("S07")) {
        return p.origin.into();
    }
    if want != "A" && loaded.iter().all(|p| p.origin == "A") {''')
for f,s in files.items(): f.write_text(s)
