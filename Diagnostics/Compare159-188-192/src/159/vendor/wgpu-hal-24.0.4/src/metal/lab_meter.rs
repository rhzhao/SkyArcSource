//! Opt-in stage timestamps. Only attach on a serial diagnostic run, on the
//! encoding thread. Do not serialize the presentation benchmark.
use ::metal::*;
use objc::{msg_send, runtime::Object, sel, sel_impl};
use std::{cell::RefCell, fs::File, io::Write, path::Path, time::Instant};

struct Capture {
    counters: CounterSampleBuffer,
    labels: Vec<String>,
    file: File,
    tick_ms: f64,
}
thread_local! {static STAGES:RefCell<Option<Capture>>=const{RefCell::new(None)};}
pub fn reset() {
    STAGES.with(|c| *c.borrow_mut() = None)
}
pub fn begin(d: &DeviceRef, dir: &Path) -> Result<(), String> {
    if !d.supports_counter_sampling(MTLCounterSamplingPoint::AtStageBoundary) {
        return Err("Stage timestamps unsupported".into());
    }
    let sets = d.counter_sets();
    let desc = CounterSampleBufferDescriptor::new();
    desc.set_counter_set(
        sets.iter()
            .find(|c| c.name().eq_ignore_ascii_case("timestamp"))
            .ok_or("No timestamp counter")?,
    );
    desc.set_sample_count(48);
    desc.set_storage_mode(MTLStorageMode::Shared);
    let counters = d.new_counter_sample_buffer_with_descriptor(&desc)?;
    let (mut cpu, mut lo, mut hi) = (0, 0, 0);
    d.sample_timestamps(&mut cpu, &mut lo);
    let start = Instant::now();
    std::thread::sleep(std::time::Duration::from_millis(30));
    d.sample_timestamps(&mut cpu, &mut hi);
    if hi <= lo {
        return Err("Invalid GPU clock".into());
    }
    let tick_ms = start.elapsed().as_secs_f64() * 1000. / (hi - lo) as f64;
    let mut file = File::create(dir.join("stages.csv")).map_err(|e| e.to_string())?;
    writeln!(file, "id,repeat,stage,v_ms,f_ms,v_start_ms,f_start_ms").map_err(|e| e.to_string())?;
    STAGES.with(|c| {
        *c.borrow_mut() = Some(Capture {
            counters,
            labels: vec![],
            file,
            tick_ms,
        })
    });
    Ok(())
}
pub fn attach(pass: &RenderPassDescriptorRef, name: &str) {
    STAGES.with(|c| {
        let mut borrow = c.borrow_mut();
        let Some(s) = borrow.as_mut() else { return };
        let n = (s.labels.len() * 4) as u64;
        if n + 4 > s.counters.sample_count() {
            return;
        }
        s.labels.push(name.to_owned());
        unsafe {
            let slots: *mut Object = msg_send![pass, sampleBufferAttachments];
            let a: *mut Object = msg_send![slots,objectAtIndexedSubscript:0u64];
            let _: () = msg_send![a,setSampleBuffer:&*s.counters];
            let _: () = msg_send![a,setStartOfVertexSampleIndex:n];
            let _: () = msg_send![a,setEndOfVertexSampleIndex:(n+1)];
            let _: () = msg_send![a,setStartOfFragmentSampleIndex:(n+2)];
            let _: () = msg_send![a,setEndOfFragmentSampleIndex:(n+3)];
        }
    })
}
pub fn clear() {
    STAGES.with(|c| {
        if let Some(s) = c.borrow_mut().as_mut() {
            s.labels.clear()
        }
    })
}
pub fn finish(id: usize, rep: usize) {
    STAGES.with(|c| {
        let mut borrow = c.borrow_mut();
        let Some(s) = borrow.as_mut() else { return };
        if s.labels.is_empty() {
            return;
        }
        let t = s.counters.resolve_counter_range(NSRange {
            location: 0,
            length: s.labels.len() as u64 * 4,
        });
        let clock = s.tick_ms;
        let base = t[0];
        for (label, times) in s.labels.drain(..).zip(t.chunks_exact(4)) {
            if rep == 0 || times.contains(&u64::MAX) || base == 0 {
                continue;
            }
            let ms = |i: usize, j: u64| times[i].saturating_sub(j) as f64 * clock;
            let _ = writeln!(
                s.file,
                "{id:02},{rep},{label},{:.5},{:.5},{:.5},{:.5}",
                ms(1, times[0]),
                ms(3, times[2]),
                ms(0, base),
                ms(2, base)
            );
        }
    })
}
