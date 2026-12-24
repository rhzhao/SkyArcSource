//! Separate adapter for V2; absence of this module leaves the plain VO path.
use super::super::hiz219::{Observation, Observer, Query};
use super::super::{geometry::Geometry, pipeline::Programs, render::buffer};
use super::{audit, count_samples, groups, io, readback, Slot, GROUP};
use metal::*;
use std::{
    fs::File,
    io::{BufWriter, Write},
    path::Path,
    sync::atomic::{AtomicU32, Ordering},
};
#[path = "indirect.rs"]
mod indirect;
use indirect::{Args, STRIDE};

pub(super) struct State {
    evidence: audit::Evidence,
    observer: Observer,
    propose: ComputePipelineState,
    generation: u32,
    log: BufWriter<File>,
}
pub(super) struct Frame {
    observation: Observation,
    stamp: [u32; 4],
    queries: Vec<Query>,
    full: Buffer,
    proposed: Buffer,
    direct: Vec<Buffer>,
    indirect: Vec<Buffer>,
    issued: Vec<(usize, u64)>,
}

fn ticket() -> Result<u32, String> {
    static NEXT: AtomicU32 = AtomicU32::new(1);
    NEXT.try_update(Ordering::Relaxed, Ordering::Relaxed, |n| n.checked_add(1))
        .map_err(|_| "V3 ticket exhaustion".into())
}

impl State {
    pub(super) fn new(d: &DeviceRef, dir: &Path) -> Result<Self, String> {
        let observer = Observer::new(d)?;
        let options = CompileOptions::new();
        options.set_fast_math_enabled(false);
        let lib = d.new_library_with_source(include_str!("indirect.metal"), &options)?;
        let propose =
            d.new_compute_pipeline_state_with_function(&*lib.get_function("v3_propose", None)?)?;
        let generation = ticket()?;
        let mut log = BufWriter::new(File::create_new(dir.join("v3.vb.csv")).map_err(io)?);
        writeln!(log,"generation,serial,view,table,slot,solid,hide,reason,level,near,far,bias,proposed,instances,first,base_vertex,base_instance,direct,indirect,d_head,d_tail,i_head,i_tail,bound_slot,byte_offset,full_count,full_instances,full_first,full_base,full_instance,proposal_executed").map_err(io)?;
        Ok(Self {
            evidence: Default::default(),
            observer,
            propose,
            generation,
            log,
        })
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn issue(
        &self,
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        u: &super::super::frame::Uniforms,
        size: [u32; 2],
        serial: u32,
        slots: &[Slot],
        city: &[Geometry],
        pipes: &Programs,
        readonly: &DepthStencilStateRef,
        bind: &impl Fn(&RenderCommandEncoderRef),
        replay: impl FnOnce(&Observer, [u32; 4], &[Query]) -> Result<Observation, String>,
    ) -> Result<Option<Frame>, String> {
        if slots.is_empty() {
            return Ok(None); // Full-page/selection checks and both V-A controls still apply.
        }
        let stamp = [self.generation, serial, ticket()?, ticket()?];
        let queries: Vec<_> = slots
            .iter()
            .map(|s| city[s.page].hiz_query219(s.first, s.count, s.bounds))
            .collect();
        if slots.iter().zip(&queries).any(|(s, q)| {
            q.generation == 0
                || q.generation != city[s.page].generation219()
                || q.bounds.map(f32::to_bits) != s.bounds.map(f32::to_bits)
        }) {
            return Err("wrong V-B target upload or bounds".into());
        }
        let [lo, hi] = indirect::protected_slots(slots.iter().zip(&queries).map(|(s, q)| {
            let page = &city[s.page];
            (
                s.page,
                page.main_index_bytes219(),
                page.index_bytes219(),
                q.opaque_static,
            )
        }))?;
        let observation = replay(&self.observer, stamp, &queries)?;
        let n = slots.len();
        if observation.stamp != stamp
            || observation.count as usize != n
            || observation.rows.length() != 48 * n as u64
            || observation.depth.width() != u64::from(size[0])
            || observation.depth.height() != u64::from(size[1])
            || observation.depth.pixel_format() != super::DEPTH
            || observation.depth.sample_count() != 1
        {
            return Err("different V2 snapshot or layout".into());
        }
        let mut cpu: Vec<_> = slots
            .iter()
            .map(|s| indirect::full(s.first, s.count))
            .collect();
        // Only this immutable, full table can be consumed by drawIndirect.
        let full = buffer(d, bytemuck::cast_slice(&cpu)).ok_or("indirect original")?;
        for args in &mut cpu {
            args[0] = u32::MAX;
        }
        let proposed = buffer(d, bytemuck::cast_slice(&cpu)).ok_or("indirect proposal")?;
        let params = [stamp, [observation.count, lo, hi, 0]];
        let c = cmd.new_compute_command_encoder();
        c.set_label("V3 isolated count proposals");
        c.set_compute_pipeline_state(&self.propose);
        c.set_buffer(0, Some(&full), 0);
        c.set_buffer(1, Some(&proposed), 0);
        c.set_buffer(2, Some(&observation.rows), 0);
        c.set_bytes(3, 32, params.as_ptr().cast());
        c.dispatch_thread_groups(
            MTLSize::new(n.div_ceil(64) as u64, 1, 1),
            MTLSize::new(64, 1, 1),
        );
        c.end_encoding();

        // Every batch loads the exact same immutable V2 depth. No writes,
        // no intervening city/aircraft occluders, no cross-frame fallback.
        let direct = count_samples(
            d,
            cmd,
            size,
            slots,
            pipes,
            readonly,
            bind,
            &observation.depth,
            true,
            u,
            false,
            |e, _, s| city[s.page].witness_draw219(e, s.first..s.first + s.count),
        )?;
        let mut issued = Vec::with_capacity(n);
        let indirect = count_samples(
            d,
            cmd,
            size,
            slots,
            pipes,
            readonly,
            bind,
            &observation.depth,
            true,
            u,
            true,
            |e, i, s| {
                let offset = (i as u64).checked_mul(STRIDE).ok_or("argument overflow")?;
                if i != issued.len() {
                    return Err("wrong static argument ordinal");
                }
                city[s.page].v3_indirect(e, s.first..s.first + s.count, &full, i, offset)?;
                issued.push((i, offset));
                Ok(())
            },
        )?;
        Ok(Some(Frame {
            observation,
            stamp,
            queries,
            full,
            proposed,
            direct,
            indirect,
            issued,
        }))
    }

    pub(super) fn finish(
        &mut self,
        cmd: &CommandBufferRef,
        serial: u32,
        slots: &[Slot],
        clear: &[Buffer],
        frame: Option<Frame>,
        controls: &mut impl Write,
    ) -> Result<(), String> {
        let Some(f) = frame else {
            if !slots.is_empty() || clear.len() != 1 {
                return Err("missing V-B frame".into());
            }
            return self.close_frame(serial);
        };
        let [generation, index, view, table] = f.stamp;
        let n = slots.len();
        if generation != self.generation
            || index != serial
            || view == 0
            || table == 0
            || n == 0
            || f.queries.len() != n
            || f.direct.len() != groups(n)
            || f.indirect.len() != groups(n)
            || f.issued.len() != n
        {
            return Err("stale V-B ticket or truncated batch".into());
        }
        let rows = f.observation.read(cmd, f.stamp)?;
        if rows.len() != n {
            return Err("missing V2 rows".into());
        }
        let args = |b: &BufferRef, i: usize| -> Result<Args, String> {
            if b.length() != n as u64 * STRIDE || i >= n || b.contents().is_null() {
                return Err("invalid indirect map".into());
            }
            // SAFETY: fresh shared buffers kept alive by Frame, no shared writers,
            // matching cmd completed, lengths checked. Args permits all bit patterns.
            Ok(unsafe { b.contents().cast::<Args>().add(i).read_unaligned() })
        };
        for (g, chunk) in slots.chunks(GROUP).enumerate() {
            let a = readback(&f.direct[g], chunk.len() + 3)?;
            let b = readback(&f.indirect[g], chunk.len() + 3)?;
            let all = readback(&clear[g], chunk.len() + 3)?;
            super::record_controls(controls, serial, "VB-D", g, chunk.len(), &a)?;
            super::record_controls(controls, serial, "VB-I", g, chunk.len(), &b)?;
            let raw = audit::controls(&all, chunk.len())?;
            let da = audit::controls(&a, chunk.len())?;
            let db = audit::controls(&b, chunk.len())?;
            for (j, s) in chunk.iter().enumerate() {
                let i = g * GROUP + j;
                let row = rows[i];
                let keep = args(&f.full, i)?;
                let proposal = args(&f.proposed, i)?;
                let target = f.queries[i].opaque_static;
                let [_, hide, reason, level] = row.meta;
                let [near, far, bias, _] = row.z;
                let [count, instances, first, base, base_instance] = proposal;
                let (bound, offset) = f.issued[i];
                if bound != i || offset != i as u64 * STRIDE {
                    return Err("static command drift".into());
                }
                let [fc, fi, ff, fb, finst] = keep;
                writeln!(self.log,"{generation},{serial},{view},{table},{i},{},{hide},{reason},{level},{near},{far},{bias},{count},{instances},{first},{base},{base_instance},{},{},{},{},{},{},{bound},{offset},{fc},{fi},{ff},{fb},{finst},0",
                    target as u8,da[j],db[j],a[0],a[chunk.len()+2],b[0],b[chunk.len()+2]).map_err(io)?;
                if da[j] > raw[j] {
                    return Err(format!(
                        "V-B more samples than clear depth serial={serial} slot={i}"
                    ));
                }
                indirect::verify_short(
                    s.page,
                    target,
                    row.meta,
                    row.z,
                    indirect::full(s.first, s.count),
                    proposal,
                )
                .map_err(|why| format!("serial={serial} slot={i}: {why}"))?;
                self.evidence.note(serial, hide != 0, da[j]);
                indirect::verify(
                    f.stamp,
                    row.stamp,
                    i as u32,
                    row.meta,
                    row.z,
                    target,
                    indirect::full(s.first, s.count),
                    keep,
                    proposal,
                    da[j],
                    db[j],
                )
                .map_err(|why| format!("serial={serial} {why} {s:?}"))?;
            }
        }
        self.close_frame(serial)
    }

    fn close_frame(&mut self, serial: u32) -> Result<(), String> {
        if serial == audit::FRAMES && !self.evidence.complete() {
            return Err("no V-B port candidate or positive port geometry control".into());
        }
        self.log.flush().map_err(io)
    }

    pub(super) fn complete(&self) -> bool {
        self.evidence.complete()
    }

    pub(super) fn flush(&mut self) {
        let _ = self.log.flush();
    }
}
