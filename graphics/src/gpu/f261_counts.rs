//! Test-only diagnostic. No colour/depth attachment is read. A dedicated
//! writable fragment buffer counts branch entries, including overdraw.
//! The host must submit each draw before the next one and drop the renderer
//! after submitting the final draw. Never use these runs for timings.
use std::{
    borrow::Cow,
    cell::{Cell, RefCell},
};
use wgpu as w;
const N: usize = 32;
const SIZE: u64 = 4 * N as u64;

fn requested(src: &str, enabled: bool) -> bool {
    if !enabled || !src.contains("/*F261_COUNT(") {
        return false;
    }
    // The installer checks both layout arrays. Independently refuse to
    // overwrite an existing group-0 declaration in a composed test shader.
    let bind = 11;
    let compact: String = src.chars().filter(|c| !c.is_whitespace()).collect();
    assert!(
        !compact.contains(&format!("@group(0)@binding({bind})"))
            && !compact.contains(&format!("@binding({bind})@group(0)"))
            && !compact.contains("f261_counts:"),
        "F261 diagnostic binding conflict"
    );
    true
}

pub(super) fn source(src: Cow<'static, str>, active: bool) -> Cow<'static, str> {
    if !active {
        return src;
    }
    let mut text = src.to_string();
    // Prefix length is an aggregate rather than a single branch entry.
    text = text.replace(
        "/*F261_PREFIX_ADD*/",
        "atomicAdd(&f261_counts[28u],f261_first);",
    );
    let main_a2 = text.contains("/*F261_COUNT(15)*/");
    assert!(
        !main_a2 || text.contains("fn f1_main("),
        "F261 slot 15 needs the F1 main-view gate"
    );
    const RECORD_LIST: &str = "if f261_armed { /*F261_COUNT(26)*/ }";
    if text.contains("/*F261_COUNT(26)*/") {
        assert_eq!(
            text.matches(RECORD_LIST).count(),
            1,
            "unexpected F2 list marker"
        );
        // h.y can be fractional with *only* lamps. Entering this block
        // does not imply that the ray found any box records.
        text = text.replace(
            RECORD_LIST,
            "if f261_armed && h.y>=1. { /*F261_COUNT(26)*/ }",
        );
    }
    let mut count = 0;
    for i in 0..N {
        let marker = format!("/*F261_COUNT({i})*/");
        count += text.matches(&marker).count();
        let add = format!("atomicAdd(&f261_counts[{i}u],1u);");
        let statement = if i == 15 {
            format!("if f1_main() {{ {add} }}")
        } else {
            add
        };
        text = text.replace(&marker, &statement);
    }
    assert!(
        !text.contains("/*F261_COUNT("),
        "F261 invalid counter marker"
    );
    if count == 0 {
        eprintln!("F261_COUNTS no marked branches in source");
        return src;
    }
    let bind = 11;
    let a2 = if main_a2 { " slot15=main_a2" } else { "" };
    eprintln!("F261_SCHEMA version=5 slot26=box_lists{a2}");
    eprintln!("F261_COUNTS armed {count} branch sites at binding {bind}");
    format!("@group(0) @binding({bind}) var<storage,read_write> f261_counts:array<atomic<u32>,{N}>;\n{text}").into()
}
pub(super) struct Probe {
    pub(super) words: w::Buffer,
    read: w::Buffer,
    device: w::Device,
    queue: w::Queue,
    period: String,
    pub(super) active: bool,
    seen: Cell<usize>,
    succeeded: Cell<usize>,
    failed: Cell<usize>,
    totals: RefCell<[u64; N]>,
}
impl Probe {
    pub(super) fn new(d: &w::Device, q: &w::Queue, period: String, scene: &str) -> Self {
        let make = |usage| {
            d.create_buffer(&w::BufferDescriptor {
                label: Some("F261 invocation counters"),
                size: SIZE,
                usage,
                mapped_at_creation: false,
            })
        };
        Self {
            words: make(
                w::BufferUsages::COPY_SRC | w::BufferUsages::COPY_DST | w::BufferUsages::STORAGE,
            ),
            read: make(w::BufferUsages::COPY_DST | w::BufferUsages::MAP_READ),
            device: d.clone(),
            queue: q.clone(),
            period,
            active: requested(
                scene,
                std::env::var("SKY261_F_COUNTS").as_deref() == Ok("1"),
            ),
            seen: Cell::new(0),
            succeeded: Cell::new(0),
            failed: Cell::new(0),
            totals: RefCell::new([0; N]),
        }
    }
    pub(super) fn before(&self) {
        if !self.active {
            return;
        }
        if self.seen.get() > 0 {
            self.collect();
        }
        self.seen.set(self.seen.get() + 1);
    }
    fn collect(&self) {
        let number = self.seen.get();
        match self.read_frame() {
            Ok(frame) => {
                self.succeeded.set(self.succeeded.get() + 1);
                eprintln!(
                    "F261_COUNTS period={} frame={} entries={frame:?}",
                    self.period, number
                );
            }
            Err(reason) => {
                // The copy already cleared the source counter buffer. Retrying
                // cannot recover the missing draw. Keep the frame ID and reject
                // the entire segment even when all subsequent maps succeed.
                self.failed.set(self.failed.get() + 1);
                eprintln!(
                    "F261_COUNTS read failed period={} frame={} reason={reason}",
                    self.period, number
                );
            }
        }
    }
    fn read_frame(&self) -> Result<[u32; N], &'static str> {
        let mut enc = self.device.create_command_encoder(&Default::default());
        enc.copy_buffer_to_buffer(&self.words, 0, &self.read, 0, SIZE);
        enc.clear_buffer(&self.words, 0, None);
        self.queue.submit(Some(enc.finish()));
        let slice = self.read.slice(..);
        let (tx, rx) = std::sync::mpsc::channel();
        slice.map_async(w::MapMode::Read, move |result| {
            let _ = tx.send(result);
        });
        let _ = self.device.poll(w::Maintain::Wait);
        rx.recv().map_err(|_| "callback")?.map_err(|_| "mapping")?;
        let frame = {
            let mapped = slice.get_mapped_range();
            (mapped.len() == SIZE as usize).then(|| {
                std::array::from_fn(|i| {
                    u32::from_ne_bytes(mapped[4 * i..4 * i + 4].try_into().unwrap())
                })
            })
        };
        self.read.unmap();
        let frame: [u32; N] = frame.ok_or("length")?;
        // Commit only after the entire frame was read and added successfully.
        let mut next = *self.totals.borrow();
        for (total, n) in next.iter_mut().zip(frame) {
            *total = total.checked_add(u64::from(n)).ok_or("overflow")?;
        }
        self.totals.replace(next);
        Ok(frame)
    }
}
impl Drop for Probe {
    fn drop(&mut self) {
        if self.active && self.seen.get() > 0 && !std::thread::panicking() {
            self.collect();
            if self.failed.get() != 0 || self.succeeded.get() != self.seen.get() {
                eprintln!(
                    "F261_INVALID period={} frames={} succeeded={} failed={}",
                    self.period,
                    self.seen.get(),
                    self.succeeded.get(),
                    self.failed.get()
                );
                return;
            }
            eprintln!(
                "F261_TOTAL period={} frames={} entries={:?}",
                self.period,
                self.succeeded.get(),
                self.totals.borrow()
            );
        }
    }
}

#[cfg(test)]
#[test]
fn counts_gate() {
    let marked = "/*F261_COUNT(16)*/";
    assert!(requested(marked, true));
    assert!(!requested(marked, false));
    assert!(!requested("fn map(){}", true));
    let bind = 11;
    let conflict = format!("{marked} @group(0) @binding({bind}) var old: texture_2d<f32>;");
    assert!(std::panic::catch_unwind(|| requested(&conflict, true)).is_err());
}
