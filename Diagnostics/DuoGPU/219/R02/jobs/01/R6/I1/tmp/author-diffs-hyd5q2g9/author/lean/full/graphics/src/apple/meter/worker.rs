//! A private queue, one command at a time. The foreground thread never owns
//! a meter resource, apart from a retained in-flight command for suspension.
use super::super::{ray, render};
use super::{
    plan::{plan, Job, Kind, Mode, Request, REFERENCE},
    report::{heat, Report, Row},
    verify::{self, Board, Check, Word},
};
use block2::RcBlock;
use foreign_types::{ForeignType, ForeignTypeRef};
use metal::*;
use objc::{msg_send, rc::autoreleasepool, runtime::Object, sel, sel_impl};
use serde_json::json;
use std::{
    cell::Cell,
    collections::HashMap,
    ffi::c_void,
    ops::Deref,
    rc::Rc,
    sync::{mpsc, Condvar, Mutex},
    time::Instant,
};

#[derive(Default)]
struct Life {
    stop: Option<&'static str>,
    backgrounded: bool,
    scheduling: bool,
    pending: Option<CommandBuffer>,
    closed: bool,
    submissions_sealed: bool,
}
#[derive(Default)]
pub(super) struct Control(Mutex<Life>, Condvar);

struct Stamp {
    start: f64,
    end: f64,
    submit_us: f64,
    wall_ms: f64,
    h0: isize,
    h1: isize,
}
impl Control {
    pub(super) fn cancel(&self, reason: &'static str) {
        // Serialize with commit, including a BLAS build. No next command
        // can slip in after cancellation. Wait only for scheduling on suspend.
        let mut life = self.0.lock().unwrap_or_else(|p| p.into_inner());
        if life.closed {
            return;
        }
        life.stop.get_or_insert(reason);
        if reason != "background" || life.backgrounded {
            return;
        }
        // Suspension is independent of whichever event stopped the run first.
        life.backgrounded = true;
        let Some(cmd) = life.pending.clone() else {
            return;
        };
        life.scheduling = true;
        drop(life);
        cmd.wait_until_scheduled();
        drop(cmd);
        self.0.lock().unwrap_or_else(|p| p.into_inner()).scheduling = false;
        self.1.notify_all();
    }
    pub(super) fn backgrounded(&self) -> bool {
        self.0
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .backgrounded
    }
    pub(super) fn drain_after_panic(&self) {
        let pending = {
            let mut life = self.0.lock().unwrap_or_else(|p| p.into_inner());
            life.closed = true;
            life.pending.take()
        };
        if let Some(cmd) = pending {
            cmd.wait_until_completed()
        }
    }
    pub(super) fn stopped(&self) -> Option<&'static str> {
        self.0.lock().unwrap_or_else(|p| p.into_inner()).stop
    }
    fn check(&self) -> Result<(), String> {
        if self.stopped().is_some() {
            Err("cancelled".into())
        } else {
            Ok(())
        }
    }
    fn seal_submissions(&self) -> Result<(), String> {
        let mut life = self.0.lock().unwrap_or_else(|p| p.into_inner());
        if life.stop.is_some() {
            return Err("cancelled".into());
        }
        if life.closed || life.submissions_sealed || life.pending.is_some() || life.scheduling {
            return Err("cannot seal an active or closed queue".into());
        }
        life.submissions_sealed = true;
        Ok(())
    }
    fn close(&self) -> Option<&'static str> {
        let mut state = self.0.lock().unwrap_or_else(|p| p.into_inner());
        state.closed = true;
        // Do not certify retirement while a suspension call still owns its
        // temporary command reference. No lock is held while it schedules.
        let state = self
            .1
            .wait_while(state, |life| life.scheduling)
            .unwrap_or_else(|p| p.into_inner());
        state.stop
    }
    fn submit(
        &self,
        cmd: &CommandBufferRef,
        report: &mut Report,
        cancel: bool,
    ) -> Result<Stamp, String> {
        let (tx, rx) = mpsc::channel::<(f64, f64, isize, isize)>();
        let callback = RcBlock::new(move |raw: *mut c_void| {
            let c = raw.cast::<Object>();
            let status: isize = unsafe { msg_send![c, status] };
            let mut code = 0isize;
            let (a, b) = if status == MTLCommandBufferStatus::Completed as isize {
                unsafe { (msg_send![c, GPUStartTime], msg_send![c, GPUEndTime]) }
            } else {
                let err: *mut Object = unsafe { msg_send![c, error] };
                if !err.is_null() {
                    code = unsafe { msg_send![err, code] }
                }
                (0., 0.)
            };
            let _ = tx.send((a, b, status, code));
        });
        unsafe {
            let ptr: *mut Object = std::ptr::from_ref(&*callback).cast_mut().cast();
            let _: () = msg_send![cmd,addCompletedHandler:ptr];
        }
        let h0 = heat();
        let mut life = self.0.lock().unwrap_or_else(|p| p.into_inner());
        if life.stop.is_some() || life.closed || life.submissions_sealed {
            return Err("cancelled".into());
        }
        life.pending = Some(cmd.to_owned());
        let start = Instant::now();
        cmd.commit();
        let submit_us = start.elapsed().as_secs_f64() * 1e6;
        report.submitted += 1;
        drop(life);
        if cancel {
            self.cancel("auto-cancel")
        }
        // The worker always waits for hardware retirement before releasing
        // attachments. A missing handler cannot add a 30 s wait on exit.
        cmd.wait_until_completed();
        let (receipt, grace) =
            super::plan::receive_completion(|limit| rx.recv_timeout(limit), || self.backgrounded());
        if grace {
            report.receipt_grace_commands.push(report.submitted);
        }
        let wall_ms = start.elapsed().as_secs_f64() * 1e3;
        let h1 = heat();
        self.0.lock().unwrap_or_else(|p| p.into_inner()).pending = None;
        let (start, end, status, code) = match receipt {
            Ok(value) => value,
            Err(_) => {
                let status = cmd.status() as isize;
                let error: *mut Object = unsafe { msg_send![cmd, error] };
                let code: isize = if error.is_null() {
                    0
                } else {
                    unsafe { msg_send![error, code] }
                };
                report.missing_receipt(
                    status,
                    code,
                    status != MTLCommandBufferStatus::Completed as isize,
                );
                return Err("missing Metal completion callback".into());
            }
        };
        report.completed += 1;
        if status != MTLCommandBufferStatus::Completed as isize {
            report.metal_error = Some((status, code, report.submitted));
            if status == MTLCommandBufferStatus::Error as isize
                && super::plan::background_abort(self.backgrounded(), code)
            {
                return Err("cancelled".into());
            }
            return Err(format!(
                "Metal status={status} code={code} command={}",
                report.submitted
            ));
        }
        Ok(Stamp {
            start,
            end,
            submit_us,
            wall_ms,
            h0,
            h1,
        })
    }
}

// Count actual Rust-owned objects, not observed driver cache deltas. Scope
// covers every queue, shader library, pipeline, buffer, texture and BLAS.
#[derive(Default)]
struct Ledger {
    created: Cell<u64>,
    live: Cell<u64>,
    peak: Cell<u64>,
}
struct Owned<T> {
    value: Option<T>,
    ledger: Rc<Ledger>,
}
impl Ledger {
    fn keep<T>(self: &Rc<Self>, value: T) -> Owned<T> {
        self.created.set(self.created.get() + 1);
        self.live.set(self.live.get() + 1);
        self.peak.set(self.peak.get().max(self.live.get()));
        Owned {
            value: Some(value),
            ledger: self.clone(),
        }
    }
}
impl<T> Deref for Owned<T> {
    type Target = T;
    fn deref(&self) -> &T {
        self.value.as_ref().expect("owned while in scope")
    }
}
impl<T> Drop for Owned<T> {
    fn drop(&mut self) {
        drop(self.value.take());
        self.ledger.live.set(self.ledger.live.get() - 1);
    }
}

fn command(q: &CommandQueueRef) -> Result<&CommandBufferRef, String> {
    unsafe {
        let raw: *mut Object = msg_send![q, commandBuffer];
        if raw.is_null() {
            return Err("no command buffer".into());
        }
        Ok(CommandBufferRef::from_ptr(raw.cast()))
    }
}
fn queue(d: &DeviceRef) -> Result<CommandQueue, String> {
    unsafe {
        let raw: *mut Object = msg_send![d, newCommandQueue];
        if raw.is_null() {
            return Err("no meter command queue".into());
        }
        Ok(CommandQueue::from_ptr(raw.cast()))
    }
}
fn milliseconds(start: Instant) -> f64 {
    start.elapsed().as_secs_f64() * 1e3
}

struct Gpu<'a> {
    d: &'a DeviceRef,
    gate: &'a Control,
    ledger: &'a Rc<Ledger>,
    q: Owned<CommandQueue>,
    pipes: HashMap<&'static str, Owned<ComputePipelineState>>,
    original: Option<Owned<AccelerationStructure>>,
    layers: Option<(Owned<AccelerationStructure>, Board)>,
    alu_reference: Vec<Word>,
    seeds: Vec<Job>,
    fixtures: Vec<Option<Buffers>>,
    captured: Option<verify::Capture>,
}
impl Gpu<'_> {
    fn build(&self, board: &Board, r: &mut Report) -> Result<Owned<AccelerationStructure>, String> {
        self.gate.check()?;
        let d = self.d;
        let vertices = self
            .ledger
            .keep(render::buffer(d, bytemuck::cast_slice(&board.points)).ok_or("BLAS vertices")?);
        let tri = AccelerationStructureTriangleGeometryDescriptor::descriptor();
        tri.set_vertex_buffer(Some(&vertices));
        tri.set_vertex_buffer_offset(0);
        tri.set_vertex_stride(12);
        tri.set_triangle_count((board.points.len() / 3) as u64);
        tri.set_opaque(true);
        // Packed float3 is the descriptor default; ray::support already
        // excludes devices below Apple9 and non-native ray tracing.
        let geometry: AccelerationStructureGeometryDescriptor = tri.into();
        let desc = PrimitiveAccelerationStructureDescriptor::descriptor();
        desc.set_geometry_descriptors(Array::from_slice(&[&*geometry]));
        let sizes = d.acceleration_structure_sizes_with_descriptor(&desc);
        let size = sizes.acceleration_structure_size;
        if size == 0 {
            return Err("zero BLAS size".into());
        }
        let blas = self.ledger.keep(unsafe {
            let raw: *mut Object = msg_send![d,newAccelerationStructureWithSize:size];
            if raw.is_null() {
                return Err("BLAS allocation".into());
            }
            AccelerationStructure::from_ptr(raw.cast())
        });
        let bytes = sizes.build_scratch_buffer_size.max(1);
        let scratch=self.ledger.keep(unsafe{
            let raw:*mut Object=msg_send![d,newBufferWithLength:bytes options:MTLResourceOptions::StorageModePrivate.bits()];
            if raw.is_null(){return Err("BLAS scratch".into())}
            Buffer::from_ptr(raw.cast())
        });
        r.peak_bytes = r.peak_bytes.max(d.current_allocated_size());
        let cb = command(&self.q)?;
        let enc = cb.new_acceleration_structure_command_encoder();
        enc.build_acceleration_structure(&blas, &desc, &scratch, 0);
        enc.end_encoding();
        self.gate.submit(cb, r, false)?;
        Ok(blas)
    }
    fn compile(&mut self, jobs: &[Job], rt: bool) -> Result<(), String> {
        self.gate.check()?;
        let src = format!(
            "#define METER_RT {}\n{}",
            u8::from(rt),
            include_str!("meter.metal")
        );
        let lib = self.ledger.keep(
            self.d
                .new_library_with_source(&src, &CompileOptions::new())?,
        );
        for &job in jobs {
            self.gate.check()?;
            if job.kernel.is_empty() || self.pipes.contains_key(job.kernel) {
                continue;
            }
            let f = lib.get_function(job.kernel, None)?;
            let p = self.d.new_compute_pipeline_state_with_function(&f)?;
            self.pipes.insert(job.kernel, self.ledger.keep(p));
        }
        Ok(())
    }
    fn encode(&self, cb: &CommandBufferRef, b: &Buffers) -> Result<(), String> {
        let job = b.job;
        if job.kind == Kind::Empty {
            return Ok(());
        }
        let p = self.pipes.get(job.kernel).ok_or("missing pipeline")?;
        let scene: Option<&AccelerationStructureRef> = match job.kind {
            Kind::Trace(..) => {
                let board = self.original.as_ref().ok_or("missing checkerboard")?;
                Some(board)
            }
            Kind::Layers(_) => {
                let (board, _) = self.layers.as_ref().ok_or("missing O01 board")?;
                Some(board)
            }
            _ => None,
        };
        let read = match b.slot {
            Some(i) => self
                .fixtures
                .get(i)
                .and_then(Option::as_ref)
                .ok_or("read-only input no longer available")?,
            None => b,
        };
        let e = cb.new_compute_command_encoder();
        e.set_compute_pipeline_state(p);
        if let Some(dst) = &b.dst {
            e.set_buffer(0, Some(dst), 0)
        }
        if let Some(src) = &read.src {
            e.set_buffer(1, Some(src), 0)
        }
        if let Some(tex) = &read.tex {
            e.set_texture(0, Some(tex))
        }
        if matches!(job.kind, Kind::Alu | Kind::Scattered | Kind::Texrand) {
            let n = if job.kind == Kind::Alu {
                job.loops()
            } else {
                job.n as u32
            };
            e.set_bytes(3, 4, (&n as *const u32).cast());
        }
        if scene.is_some() {
            e.set_acceleration_structure(2, scene);
        }
        let width = 128u64
            .min(job.n as u64)
            .min(p.max_total_threads_per_threadgroup());
        e.dispatch_threads(MTLSize::new(job.n as u64, 1, 1), MTLSize::new(width, 1, 1));
        e.end_encoding();
        Ok(())
    }
    fn prepare(&self, job: Job, seed: bool) -> Result<Buffers, String> {
        self.gate.check()?;
        let slot = if seed || self.seeds.is_empty() {
            None
        } else {
            fixture_slot(&self.seeds, job)?
        };
        if let Some(i) = slot {
            if self.fixtures.get(i).and_then(Option::as_ref).is_none() {
                return Err("fixture read outside lifetime".into());
            }
        }
        let mut b = Buffers {
            job,
            slot,
            capture: (slot.is_some() && job.kind == Kind::Alu).then(verify::Capture::default),
            dst: None,
            src: None,
            tex: None,
            rays: Vec::new(),
            last: None,
        };
        if !seed && job.words() != 0 {
            b.dst = Some(
                self.ledger
                    .keep(render::shared(self.d, (job.words() * 16) as u64)?),
            );
        }
        self.gate.check()?;
        if slot.is_some() {
            return Ok(b);
        }
        match job.kind {
            Kind::Alu | Kind::Contiguous | Kind::Scattered => {
                let src = self
                    .ledger
                    .keep(render::shared(self.d, (job.n * 16) as u64)?);
                let out =
                    unsafe { std::slice::from_raw_parts_mut(src.contents().cast::<Word>(), job.n) };
                for (i, v) in out.iter_mut().enumerate() {
                    if i % (1 << 16) == 0 {
                        self.gate.check()?;
                    }
                    *v = verify::source(i)
                }
                b.src = Some(src);
            }
            Kind::Texlin | Kind::Texrand => {
                let td = TextureDescriptor::new();
                td.set_width(1024);
                td.set_height((job.n / 1024) as u64);
                td.set_pixel_format(MTLPixelFormat::RGBA32Uint);
                td.set_usage(MTLTextureUsage::ShaderRead);
                td.set_storage_mode(MTLStorageMode::Shared);
                let tex = self
                    .ledger
                    .keep(render::allocate_texture(self.d, &td).ok_or("texture allocation")?);
                let mut block = vec![[0u32; 4]; 1 << 16];
                for i in (0..job.n).step_by(block.len()) {
                    self.gate.check()?;
                    for (k, v) in block.iter_mut().enumerate() {
                        *v = verify::source(i + k)
                    }
                    tex.replace_region(
                        MTLRegion::new_2d(0, (i / 1024) as u64, 1024, 64),
                        0,
                        block.as_ptr().cast(),
                        16384,
                    )
                }
                b.tex = Some(tex);
            }
            Kind::Layers(spread) => {
                b.rays = verify::rays(spread);
                b.src = Some(
                    self.ledger.keep(
                        render::buffer(self.d, bytemuck::cast_slice(&b.rays))
                            .ok_or("O01 ray buffer")?,
                    ),
                )
            }
            _ => {}
        }
        Ok(b)
    }
}

struct Buffers {
    job: Job,
    slot: Option<usize>,
    capture: Option<verify::Capture>,
    dst: Option<Owned<Buffer>>,
    src: Option<Owned<Buffer>>,
    tex: Option<Owned<Texture>>,
    rays: Vec<[f32; 4]>,
    last: Option<String>,
}
impl Buffers {
    fn poison(&mut self) {
        // The previous callback retired the only possible user of this buffer.
        if let Some(dst) = &self.dst {
            let out = unsafe {
                std::slice::from_raw_parts_mut(dst.contents().cast::<Word>(), self.job.words())
            };
            verify::poison(self.job, out);
        }
    }
    fn inspect(
        &mut self,
        alu: &[Word],
        grid: Option<&Board>,
        inject: bool,
    ) -> Result<Check, String> {
        let out = match &self.dst {
            None => &[][..],
            Some(dst) => unsafe {
                std::slice::from_raw_parts(dst.contents().cast::<Word>(), self.job.words())
            },
        };
        if let Some(capture) = self.capture.as_mut() {
            return capture.observe(out);
        }
        let mut check = verify::verify(
            self.job,
            out,
            alu,
            grid.map(|b| (self.rays.as_slice(), b)),
            inject,
        );
        if !check.gated_sig.is_empty() {
            if self.last.as_ref().is_some_and(|s| *s != check.gated_sig) {
                check.bad(0, "deterministic digest changed")
            }
            self.last = Some(check.gated_sig.clone());
        }
        Ok(check)
    }
    fn inputs(&self, gate: &Control) -> Result<(), String> {
        // Recreate the seed independently, including for the 64 MiB working set.
        if let Some(src) = &self.src {
            if !self.rays.is_empty() {
                let bytes = unsafe {
                    std::slice::from_raw_parts(src.contents().cast::<u8>(), self.rays.len() * 16)
                };
                if bytes != bytemuck::cast_slice::<[f32; 4], u8>(&self.rays) {
                    return Err("ray input mutated".into());
                }
            } else {
                let data = unsafe {
                    std::slice::from_raw_parts(src.contents().cast::<Word>(), self.job.n)
                };
                for (page, chunk) in data.chunks(1 << 16).enumerate() {
                    gate.check()?;
                    if chunk
                        .iter()
                        .enumerate()
                        .any(|(i, v)| *v != verify::source((page << 16) + i))
                    {
                        return Err("buffer input mutated".into());
                    }
                }
            }
        }
        if let Some(t) = &self.tex {
            let mut chunk = vec![[0u32; 4]; 1 << 16];
            for i in (0..self.job.n).step_by(chunk.len()) {
                gate.check()?;
                t.get_bytes(
                    chunk.as_mut_ptr().cast(),
                    16384,
                    MTLRegion::new_2d(0, (i / 1024) as u64, 1024, 64),
                    0,
                );
                if chunk
                    .iter()
                    .enumerate()
                    .any(|(j, v)| *v != verify::source(i + j))
                {
                    return Err("texture input mutated".into());
                }
            }
        }
        Ok(())
    }
}

// The slot is tied to this exact run and device. No mutable output, O01
// ray buffer, or world object is ever stored in the read-only set.
fn fixture_plan(jobs: &[Job]) -> Result<Vec<Job>, String> {
    let src = jobs
        .iter()
        .copied()
        .filter(|j| j.kind == Kind::Contiguous)
        .max_by_key(|j| j.n)
        .ok_or("missing contiguous fixture")?;
    let mut seeds = vec![src];
    seeds.extend(jobs.iter().copied().filter(|j| j.kind == Kind::Texlin));
    for job in jobs {
        fixture_slot(&seeds, *job)?;
    }
    Ok(seeds)
}

fn fixture_slot(seeds: &[Job], job: Job) -> Result<Option<usize>, String> {
    let slot = match job.kind {
        Kind::Alu | Kind::Contiguous | Kind::Scattered => seeds
            .iter()
            .position(|s| s.kind == Kind::Contiguous && job.n <= s.n),
        Kind::Texlin | Kind::Texrand => seeds
            .iter()
            .position(|s| s.kind == Kind::Texlin && job.n == s.n),
        _ => return Ok(None),
    };
    slot.map(Some)
        .ok_or_else(|| format!("missing read-only input {} {}", job.label, job.n))
}

// Intervals are inclusive and refer to the frozen block order, never to a
// clock. Count payload bytes only: immutable inputs, one current output,
// writes reference and ALU capture. Driver allocations and BLAS are separate.
#[derive(Debug)]
struct FixtureWindow {
    first: usize,
    last: usize,
}
fn fixture_windows(jobs: &[Job], seeds: &[Job]) -> Result<(Vec<FixtureWindow>, usize), String> {
    let mut windows: Vec<_> = seeds
        .iter()
        .map(|_| FixtureWindow {
            first: usize::MAX,
            last: 0,
        })
        .collect();
    for (index, &job) in jobs.iter().enumerate() {
        if let Some(i) = fixture_slot(seeds, job)? {
            windows[i].first = windows[i].first.min(index);
            windows[i].last = index;
        }
    }
    if windows.is_empty() || windows.iter().any(|w| w.first > w.last) {
        return Err("unused or empty fixture".into());
    }
    windows[0].first = 0; // shared source prepared during setup
    let mut peak = 0;
    for (i, &job) in jobs.iter().enumerate() {
        let mut words = 2 * super::plan::N; // writes reference and retained FP32 copy
        for (w, seed) in windows.iter().zip(seeds) {
            if w.first <= i && i <= w.last {
                words = words.checked_add(seed.n).ok_or("input size overflow")?;
            }
        }
        let bytes = words
            .checked_add(job.words())
            .and_then(|n| n.checked_mul(16))
            .ok_or("fixture size overflow")?;
        peak = peak.max(bytes);
    }
    if peak > 136 * 1024 * 1024 {
        return Err("lean full fixture budget exceeded".into());
    }
    Ok((windows, peak))
}

impl Gpu<'_> {
    fn prepare_fixtures(
        &mut self,
        jobs: &[Job],
        r: &mut Report,
    ) -> Result<Vec<FixtureWindow>, String> {
        let seeds = fixture_plan(jobs)?;
        let (windows, peak) = if r.mode == Mode::Full {
            fixture_windows(jobs, &seeds)?
        } else {
            (Vec::new(), 20 * 1024 * 1024)
        };
        let sizes: Vec<_> = seeds.iter().skip(1).map(|s| s.n).collect();
        let words = seeds[0].n + sizes.iter().sum::<usize>();
        let readers = jobs
            .iter()
            .filter(|job| {
                matches!(
                    job.kind,
                    Kind::Contiguous | Kind::Scattered | Kind::Alu | Kind::Texlin | Kind::Texrand
                )
            })
            .count();
        r.fixture_audit = json!({"schema":1,"source_words":seeds[0].n,"texture_words":sizes,
            "source_count":1,"readers":readers,"planned_input_bytes":words*16,
            "input_words_checked":0,"alu_words_checked":0,"alu_outputs":0,
            "sealed_at":null,"max_abs":null,"first_error":null,"errors":0});
        eprintln!("Duo meter lean budget run={} mode={} cumulative_input_bytes={} peak_payload_bytes={} excludes=scene,blas,driver,aux",
            r.run, r.mode.name(), words*16, peak);
        self.seeds = seeds;
        self.fixtures.resize_with(self.seeds.len(), || None);
        for i in 0..self.seeds.len() {
            if i == 0 || r.mode == Mode::Quick {
                self.open_input(i, r)?;
            }
        }
        Ok(windows)
    }

    fn open_input(&mut self, i: usize, r: &mut Report) -> Result<(), String> {
        self.gate.check()?;
        let seed = self.seeds[i];
        if self.fixtures[i].is_some()
            || (seed.kind == Kind::Texlin && seed.n == 1 << 22 && self.fixtures[0].is_some())
        {
            return Err("overlapping lean fixture lifetime".into());
        }
        let b = self.prepare(seed, true)?;
        self.fixtures[i] = Some(b);
        r.peak_bytes = r.peak_bytes.max(self.d.current_allocated_size());
        Ok(())
    }

    // A block has returned from its autorelease pool before the last reader
    // can be audited. A failed audit leaves the run closed to further work.
    fn retire_input(&mut self, i: usize, r: &mut Report) -> Result<(), String> {
        self.gate.check()?;
        if r.submitted == 0
            || r.completed != r.submitted
            || r.metal_error.is_some()
            || r.missing_callback.is_some()
            || r.retirement_unknown
        {
            return Err("incomplete fixture retirement".into());
        }
        let expected = self.seeds[i];
        let b = self.fixtures[i].take().ok_or("fixture already retired")?;
        let correct_input = match expected.kind {
            Kind::Contiguous => b.src.is_some() && b.tex.is_none(),
            Kind::Texlin => b.tex.is_some() && b.src.is_none(),
            _ => false,
        };
        if !correct_input
            || b.job.kind != expected.kind
            || b.job.n != expected.n
            || b.slot.is_some()
            || b.dst.is_some()
            || !b.rays.is_empty()
        {
            return Err("missing or mismatched shared input".into());
        }
        b.inputs(self.gate)?;
        let n = b.job.n;
        drop(b);
        self.gate.check()?;
        let checked = r.fixture_audit["input_words_checked"]
            .as_u64()
            .ok_or("missing group count")?;
        r.fixture_audit["input_words_checked"] = json!(checked + n as u64);
        Ok(())
    }

    fn group_edge(
        &mut self,
        windows: &[FixtureWindow],
        index: usize,
        before: bool,
        r: &mut Report,
    ) -> Result<(), String> {
        for (i, w) in windows.iter().enumerate() {
            if before && i != 0 && w.first == index {
                self.open_input(i, r)?;
            } else if !before && w.last == index {
                self.retire_input(i, r)?;
            }
        }
        Ok(())
    }

    // Only the final seal certifies the run. Full inputs were checked one
    // group at a time. Quick keeps its original end-of-loop verification.
    fn audit(&mut self, r: &mut Report) -> Result<(), String> {
        self.gate.seal_submissions()?;
        if r.submitted == 0
            || r.completed != r.submitted
            || r.metal_error.is_some()
            || r.missing_callback.is_some()
            || r.retirement_unknown
            || self.seeds.len() != self.fixtures.len()
        {
            return Err("incomplete fixture retirement".into());
        }
        r.fixture_audit["sealed_at"] = json!(r.submitted);
        if r.mode == Mode::Quick {
            for i in 0..self.fixtures.len() {
                self.retire_input(i, r)?;
            }
        }
        let words = r.fixture_audit["input_words_checked"]
            .as_u64()
            .ok_or("missing group count")?;
        if self.fixtures.iter().any(Option::is_some)
            || words == 0
            || r.fixture_audit["planned_input_bytes"] != json!(words * 16)
        {
            return Err("fixture coverage mismatch".into());
        }
        let capture = self
            .captured
            .as_ref()
            .ok_or("missing captured ALU output")?;
        let expected = if r.mode == Mode::Full { 9 } else { 5 };
        if capture.outputs != expected
            || r.samples.iter().filter(|s| s["test"] == "alu").count() != expected
        {
            return Err("incomplete ALU observations".into());
        }
        r.fixture_audit["alu_outputs"] = json!(capture.outputs);
        let checked = capture.audit(super::plan::N, || self.gate.check())?;
        r.fixture_audit["alu_words_checked"] = json!(super::plan::N);
        r.fixture_audit["first_error"] = json!(checked.first);
        r.fixture_audit["max_abs"] = json!(checked.max_abs);
        r.fixture_audit["errors"] = json!(checked.errors);
        for s in &mut r.samples {
            if s["test"] == "alu" {
                s["max_abs"] = json!(checked.max_abs);
                s["oracle_checked"] = json!(true);
                if checked.errors != 0 {
                    s["errors"] = json!(checked.errors);
                    s["first_error"] = json!(checked.first);
                }
            }
        }
        if checked.errors != 0 {
            r.errors += checked.errors;
            if let Some(row) = r.tests.iter_mut().find(|row| row.test == "alu") {
                row.errors += checked.errors;
            }
            return Err(format!("deferred ALU mismatch {:?}", checked.first));
        }
        self.gate.check()
    }
}

impl Gpu<'_> {
    fn sample(
        &self,
        b: &mut Buffers,
        row: &mut Row,
        r: &mut Report,
        role: &str,
        ordinal: usize,
    ) -> Result<Option<f64>, String> {
        self.gate.check()?;
        b.poison();
        let job = b.job;
        let cb = command(&self.q)?;
        self.encode(cb, b)?;
        let control = matches!(role, "before" | "after" | "dvfs_settle");
        let first = job.label == "writes" && role == "sample" && ordinal == 0;
        let cancel = first && r.mode == Mode::Cancel;
        let stamp = self.gate.submit(cb, r, cancel)?;
        let retired = (r.dvfs_guard && role == "warmup").then(Instant::now);
        if matches!(role, "warmup" | "reference_warmup") {
            r.warmup_ms += stamp.wall_ms;
        }
        let start = stamp.start;
        let end = stamp.end;
        let ms = (start.is_finite()
            && end.is_finite()
            && start > 0.
            && end >= start
            && (end > start || job.words() == 0))
            .then_some((end - start) * 1e3);
        let allocated = self.d.current_allocated_size();
        row.peak_bytes = row.peak_bytes.max(allocated);
        r.peak_bytes = r.peak_bytes.max(allocated);
        row.thermal_drift |= stamp.h0 != stamp.h1 || stamp.h0 != row.thermal0;
        if self.gate.check().is_err() {
            r.record_sample(
                json!({"block":row.test,"block_n":row.n,"test":job.label,"n":job.n,
                "role":role,"ordinal":ordinal,"retired":true,"cancelled":true,"valid":false,
                "gpu_start":start,"gpu_end":end,"gpu_ms":ms,"submit_us":stamp.submit_us,
                "wall_ms":stamp.wall_ms,"thermal0":stamp.h0,"thermal1":stamp.h1,
                "allocated":allocated,"loops":job.loops()}),
            );
            return Err("cancelled".into());
        }
        let inject = first && r.mode == Mode::Fail;
        let check = b.inspect(
            &self.alu_reference,
            self.layers.as_ref().map(|pair| &pair.1),
            inject,
        )?;
        r.injected |= inject;
        if !control {
            row.hits = check.hits;
            if role != "warmup" {
                row.checks += 1;
            }
        }
        row.errors += check.errors;
        let valid = role == "sample" && ms.is_some() && check.errors == 0;
        let mut data = json!({
            "block":row.test,"block_n":row.n,"test":job.label,"n":job.n,"loops":job.loops(),
            "role":role,"ordinal":ordinal,"valid":valid,"injected":inject,
            "thermal0":stamp.h0,"thermal1":stamp.h1,"allocated":allocated,
            "gpu_start":start,"gpu_end":end,"gpu_ms":ms,"submit_us":stamp.submit_us,"wall_ms":stamp.wall_ms,
            "sig256":check.sig,"repeat_sig":check.gated_sig,"hits":check.hits,"misses":check.misses,
            "errors":check.errors,"first_error":check.first,"max_abs":check.max_abs,
        });
        if b.capture.is_some() {
            data["max_abs"] = json!(null);
            data["oracle_checked"] = json!(false);
        }
        if matches!(job.kind, Kind::Layers(_)) {
            data["fixtures"] = json!(check.cells.iter().enumerate().map(|(i,c)|json!({
                "name":verify::NAMES[i],"rays":c.rays,"query_hits":c.hits,"query_misses":c.misses,
                "closest_high":c.high,"errors":c.errors
            })).collect::<Vec<_>>());
        }
        r.record_sample(data);
        if let Some(completed) = retired {
            // The completed warmup gives the last measured inter-command
            // gap. CPU work since its retirement is a second, conservative
            // lower bound on idle time before the next real submission.
            let gap = r
                .samples
                .last()
                .and_then(|s| s["gpu_gap_ms"].as_f64())
                .unwrap_or_default();
            let cpu_ms = milliseconds(completed);
            row.post_warmup_cpu_ms = Some(cpu_ms);
            let trigger = gap.max(cpu_ms);
            if trigger > super::plan::IDLE_MS {
                row.settle_trigger_ms = Some(trigger);
            }
        }
        if check.errors != 0 {
            let why = if inject { "injected" } else { "verification" };
            return Err(format!(
                "{why} {} {} errors={} {:?}",
                job.label, job.n, check.errors, check.first
            ));
        }
        // Some drivers do not timestamp a genuinely empty command. Keep it
        // explicitly missing rather than synthesising a zero GPU duration.
        if ms.is_none() && job.measured() {
            row.missed_timestamps += 1;
            if job.kind != Kind::Empty {
                return Err(format!("invalid GPU timestamps {}", job.label));
            }
        }
        Ok(ms)
    }
    fn block(&mut self, job: Job, reference: &mut Buffers, r: &mut Report) -> Result<(), String> {
        let mut row = Row::new(job);
        let mut before = Vec::new();
        let mut after = Vec::new();
        let mut times = Vec::new();
        let outcome = (|| -> Result<(), String> {
            let mut b = self.prepare(job, false)?;
            row.peak_bytes = self.d.current_allocated_size();
            r.peak_bytes = r.peak_bytes.max(row.peak_bytes);
            autoreleasepool(|| self.sample(&mut b, &mut row, r, "warmup", 0))?;
            if r.dvfs_guard && row.settle_trigger_ms.is_some() {
                row.pstate_unsettled = true;
                let mut previous: Option<(f64, i64)> = None;
                for i in 0..super::plan::MAX_SETTLE {
                    let ms =
                        autoreleasepool(|| self.sample(reference, &mut row, r, "dvfs_settle", i))?
                            .ok_or("missing settle timestamp")?;
                    let sample = r.settle_samples.last().ok_or("missing settle receipt")?;
                    let h = sample["thermal1"]
                        .as_i64()
                        .ok_or("missing settle thermal")?;
                    if sample["thermal0"].as_i64() == Some(h) {
                        if previous
                            .is_some_and(|(prev, heat)| heat == h && super::plan::settled(prev, ms))
                        {
                            row.pstate_unsettled = false;
                            break;
                        }
                        previous = Some((ms, h));
                    } else {
                        previous = None;
                    }
                }
            }
            for (role, pair) in [("before", &mut before), ("after", &mut after)] {
                for i in 0..3 {
                    if let Some(ms) =
                        autoreleasepool(|| self.sample(reference, &mut row, r, role, i))?
                    {
                        pair.push(ms)
                    }
                }
                if role == "before" {
                    for i in 0..job.repeats(r.mode) {
                        let role = if job.measured() { "sample" } else { "check" };
                        if let Some(ms) =
                            autoreleasepool(|| self.sample(&mut b, &mut row, r, role, i))?
                        {
                            if job.measured() {
                                times.push(ms)
                            }
                        }
                    }
                }
            }
            self.gate.check()?;
            if b.slot.is_none() {
                b.inputs(self.gate)?;
            }
            if let Some(capture) = b.capture.take() {
                if self.captured.replace(capture).is_some() {
                    return Err("duplicate ALU capture".into());
                }
            }
            if job.measured() && job.kind != Kind::Empty && times.len() != job.repeats(r.mode) {
                return Err("missing timed samples".into());
            }
            Ok(())
        })();
        let stopped = self.gate.stopped().is_some();
        row.summarize(&times, &before, &after, stopped);
        if let Err(e) = &outcome {
            if e != "cancelled" {
                row.errors = row.errors.max(1)
            }
        }
        r.errors += row.errors;
        if r.lean_host {
            eprintln!(
                "Duo meter lean provisional run={} test={} n={} samples={} errors={}",
                r.run, row.test, row.n, row.valid, row.errors
            );
        } else {
            eprintln!("Duo meter block run={} test={} n={} valid={} median_ms={:?} p95_ms={:?} hits={} errors={} drift={}",
                r.run,row.test,row.n,row.valid,row.gpu_median_ms,row.gpu_p95_ms,row.hits,row.errors,row.drift);
        }
        r.tests.push(row);
        outcome
    }
}

fn execute(
    d: &DeviceRef,
    gate: &Control,
    ledger: &Rc<Ledger>,
    r: &mut Report,
) -> Result<(), String> {
    gate.check()?;
    let full = r.mode == Mode::Full;
    let jobs = if matches!(r.mode, Mode::Cancel | Mode::Fail) {
        // The negative controls do not depend on whether an empty command
        // gets valid GPU timestamps. Build the normal scratch BLAS if enabled.
        vec![REFERENCE]
    } else {
        plan(full, r.rt)
    };
    let mut gpu = Gpu {
        d,
        gate,
        ledger,
        q: ledger.keep(queue(d)?),
        pipes: HashMap::new(),
        original: None,
        layers: None,
        alu_reference: Vec::new(),
        seeds: Vec::new(),
        fixtures: Vec::new(),
        captured: None,
    };
    let start = Instant::now();
    let compiled = autoreleasepool(|| gpu.compile(&jobs, r.rt));
    r.compile_ms = milliseconds(start);
    compiled?;
    let start = Instant::now();
    if r.rt {
        gpu.original = Some(autoreleasepool(|| gpu.build(&verify::board(false), r))?);
        if full {
            let board = verify::board(true);
            let accel = autoreleasepool(|| gpu.build(&board, r))?;
            gpu.layers = Some((accel, board));
        }
    }
    // The ordinary path still prepares the full oracle in setup. The trial
    // retains only immutable inputs here and computes its oracle after sealing.
    let mut windows = Vec::new();
    if r.lean_host {
        windows = gpu.prepare_fixtures(&jobs, r)?;
    } else if let Some(job) = jobs.iter().find(|job| job.kind == Kind::Alu) {
        gpu.alu_reference
            .try_reserve_exact(job.n)
            .map_err(|_| "CPU ALU reference allocation")?;
        for i in 0..job.n {
            if i % 4096 == 0 {
                gate.check()?;
            }
            gpu.alu_reference.push(verify::alu(i));
        }
    }
    let mut reference = gpu.prepare(REFERENCE, false)?;
    r.setup_ms = milliseconds(start);
    // Warm the independent writes reference before the first bracket.
    let mut initial = Row::new(REFERENCE);
    autoreleasepool(|| gpu.sample(&mut reference, &mut initial, r, "reference_warmup", 0))?;
    for (index, job) in jobs.into_iter().enumerate() {
        gate.check()?;
        if !windows.is_empty() {
            autoreleasepool(|| gpu.group_edge(&windows, index, true, r))?;
        }
        autoreleasepool(|| gpu.block(job, &mut reference, r))?;
        if !windows.is_empty() {
            gpu.group_edge(&windows, index, false, r)?;
        }
        if job.kind == Kind::Alu {
            // Discard the CPU oracle before any larger memory working set.
            gpu.alu_reference = Vec::new();
        }
    }
    if matches!(r.mode, Mode::Fail | Mode::Cancel) {
        return Err("negative control did not trigger".into());
    }
    if r.lean_host {
        let verify_start = Instant::now();
        let result = gpu.audit(r);
        r.deferred_verify_ms = Some(milliseconds(verify_start));
        if let Err(error) = result {
            if error != "cancelled" && r.fixture_audit["first_error"].is_null() {
                r.fixture_audit["first_error"] = json!(error);
                r.fixture_audit["errors"] = json!(1);
            }
            return Err(error);
        }
        r.deferred_verified = true;
    }
    Ok(())
}

pub(super) fn run(req: &Request, gate: &Control, rt_enabled: bool) -> Report {
    autoreleasepool(|| {
        let mut r = Report::new(req);
        let ledger = Rc::new(Ledger::default());
        let device = Device::system_default();
        let result = if let Some(d) = device.as_ref() {
            r.gpu = d.name().to_owned();
            r.initial_bytes = d.current_allocated_size();
            r.peak_bytes = r.initial_bytes;
            r.rt_reason = if rt_enabled {
                ray::support(d).err().unwrap_or_default()
            } else {
                "RT disabled or power-saving quality".into()
            };
            r.rt = r.rt_reason.is_empty();
            r.library_sha256 = super::SHAS[usize::from(r.rt)];
            eprintln!(
                "Duo meter start run={} mode={} build={} gpu={:?} rt={} msl={} bytes={}",
                r.run,
                r.mode.name(),
                r.build,
                r.gpu,
                r.rt,
                r.library_sha256,
                r.initial_bytes
            );
            if r.rt {
                autoreleasepool(|| execute(d, gate, &ledger, &mut r))
            } else {
                Err(format!("RT OFF: {}", r.rt_reason))
            }
        } else {
            r.gpu = "unavailable".into();
            Err("no Metal device".into())
        };
        if let Err(reason) = &result {
            if r.lean_host {
                if reason != "cancelled"
                    && r.fixture_audit.is_object()
                    && r.fixture_audit["first_error"].is_null()
                {
                    r.fixture_audit["first_error"] = json!(reason);
                    r.fixture_audit["errors"] = json!(1);
                }
                eprintln!("Duo meter lean stopped run={} reason={:?} retry=false fallback=separate-run-only",
                    r.run, reason);
            }
        }
        r.created = ledger.created.get();
        r.live = ledger.live.get();
        r.peak_objects = ledger.peak.get();
        let stop = gate.close();
        if let Some(d) = device {
            // Includes the last temporary reference used by suspension.
            r.retired_bytes = d.current_allocated_size();
        }
        r.backgrounded = gate.backgrounded();
        r.finish(result, stop);
        r.log_retired();
        if req.automatic {
            r.export()
        }
        r
    })
}
