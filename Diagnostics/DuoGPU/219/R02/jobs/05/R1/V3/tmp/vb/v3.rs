//! Untimed VO only, installed separately from V1. No draw decisions escape.
use super::{
    geometry::Geometry,
    lab218::{arm, Arm, Stats},
    pipeline::{Programs, COLOR, DEPTH},
    render::{buffer, texture},
};
use metal::*;
use std::{
    fs::File,
    io::{BufWriter, Write},
    path::PathBuf,
};
#[path = "v3_core.rs"]
mod audit;
pub(super) use audit::Slot;
use audit::{Totals, FRAMES, GROUP};
#[path = "v3_vb.rs"] mod vb;
use super::hiz219;

pub(super) struct Pending {
    owner: CommandBuffer,
    visit_matched: bool,
    slots: Vec<Slot>,
    totals: Totals,
    batches: Vec<Buffer>,
    size: [u32; 2],
    period: u8,
    vb:Option<vb::Frame>,
}
pub(super) struct Probe {
    pub(super) pending: Option<Result<Pending, String>>,
    serial: u32,
    dir: PathBuf,
    label: String,
    rows: BufWriter<File>,
    groups: BufWriter<File>,
    vb:Option<vb::State>,
}

fn io(e: std::io::Error) -> String {
    e.to_string()
}

pub(super) fn requested() -> bool {
    static ACTIVE: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    arm() == Arm::VO
        && *ACTIVE.get_or_init(|| {
            let args: Vec<_> = std::env::args_os().collect();
            args.iter().any(|a| a == "--v3-proof")
                && args
                    .windows(2)
                    .any(|a| a[0] == "--duo" && a[1] == "nora-stages")
        })
}

impl Probe {
    pub(super) fn sealed(&self) -> bool {
        self.serial == FRAMES
    }

    pub(super) fn open(d: &DeviceRef) -> Option<Self> {
        if !requested() {
            return None;
        }
        let args: Vec<_> = std::env::args().collect();
        let count = |name: &str| args.iter().filter(|a| a.as_str() == name).count();
        let value = |name: &str| {
            args.windows(2)
                .find(|p| p[0] == name)
                .map(|p| p[1].as_str())
        };
        if count("--v3-proof") != 1 || count("--duo") != 1 || value("--duo") != Some("nora-stages")
        {
            return None;
        }
        let open = || -> Result<Self, String> {
            let label = value("--run")
                .filter(|s| {
                    count("--run") == 1
                        && !s.is_empty()
                        && s.len() <= 48
                        && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
                })
                .ok_or("need unique --run")?;
            let dir = PathBuf::from(std::env::var_os("HOME").ok_or("HOME")?)
                .join("Documents/SkyTrials")
                .join(label);
            let hiz = count("--v3-hiz");
            let vb = match hiz {
                0 => None,
                1 => Some(vb::State::new(d,&dir)?),
                _ => return Err("duplicate --v3-hiz".into()),
            };
            let mut rows = BufWriter::new(File::create_new(dir.join("v3.rows.csv")).map_err(io)?);
            let mut groups =
                BufWriter::new(File::create_new(dir.join("v3.groups.csv")).map_err(io)?);
            writeln!(
                rows,
                "serial,slot,page,tile,parent,end,first,count,plane,samples"
            )
            .map_err(io)?;
            writeln!(
                groups,
                "serial,period,w,h,library,group,first,len,head,tail"
            )
            .map_err(io)?;
            Ok(Self {
                pending: None,
                serial: 0,
                dir,
                label: label.to_owned(),
                rows,
                groups, vb,
            })
        };
        open().map_err(|e| eprintln!("V3 INVALID setup: {e}")).ok()
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn issue(
        &self,
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        size: [u32; 2],
        period: u8,
        slots: Vec<Slot>,
        city: &[Geometry],
        pipes: &Programs,
        readonly: &DepthStencilStateRef,
        bind: impl Fn(&RenderCommandEncoderRef),
        replay:impl FnOnce(&hiz219::Observer,[u32;4],&[hiz219::Query])->Result<hiz219::Observation,String>,
    ) -> Result<Pending, String> {
        if self.pending.is_some()
            || self.serial >= FRAMES
            || period > 1
            || size[0] < 2
            || size[1] == 0
            || size.iter().any(|&v| v > 8192)
        {
            return Err("stale/unsupported snapshot".into());
        }
        let totals = audit::validate(&slots)?;
        let color = texture(d, size, COLOR, false).ok_or("probe color")?;
        let depth = texture(d, size, DEPTH, false).ok_or("probe depth")?;
        let batches = count_samples(
            d,
            cmd,
            size,
            &slots,
            pipes,
            readonly,
            &bind,
            &color,
            &depth,
            false,
            |e, _, s| city[s.page].draw(e, s.first..s.first + s.count),
        )?;
        let vb=if let Some(state)=&self.vb {
            state.issue(d,cmd,size,self.serial+1,&slots,city,pipes,readonly,&bind,&color,replay)?
        }else{None};
        Ok(Pending {
            owner: cmd.to_owned(),
            visit_matched: false,
            slots,
            totals,
            batches,
            size,
            period, vb,
        })
    }

    // Match actual VO by identity, not just the total number of segments.
    pub(super) fn check_visit(&mut self, observed: Option<&[super::geometry::v219::Record]>) {
        let Some(Ok(p)) = self.pending.as_ref() else {
            return;
        };
        if !observed.is_some_and(|rows| {
            rows.len() == p.slots.len()
                && rows.iter().zip(&p.slots).all(|(r, s)| {
                    r.page == s.page
                        && r.tile == s.tile
                        && r.first == s.first
                        && r.count == s.count
                        && r.plane == s.plane
                        && r.bounds.map(f32::to_bits) == s.bounds.map(f32::to_bits)
                })
        }) {
            self.pending = Some(Err("different V1 submission and proof records".into()));
        } else if let Some(Ok(p)) = self.pending.as_mut() {
            p.visit_matched = true;
        }
    }

    pub(super) fn finish(&mut self, cmd: &CommandBufferRef, stats: Stats) -> Result<(), String> {
        let p = self
            .pending
            .take()
            .ok_or("missing measured VO snapshot")??;
        if !p.visit_matched
            || !std::ptr::eq(&*p.owner, cmd)
            || cmd.status() != MTLCommandBufferStatus::Completed
        {
            return Err("wrong or uncompleted command".into());
        }
        let serial = self.serial + 1;
        let actual = Totals {
            batches: stats.batches,
            rejected: stats.rejected,
            selected: stats.selected,
            triangles: stats.triangles,
        };
        if p.totals != actual || p.batches.len() != groups(p.slots.len()) {
            return Err(format!(
                "V1 count mismatch at {serial}: {:?} vs {actual:?}",
                p.totals
            ));
        }
        for (g, buf) in p.batches.iter().enumerate() {
            let start = g * GROUP;
            let records = &p.slots[start..(start + GROUP).min(p.slots.len())];
            let words = readback(buf, records.len() + 2)?;
            let pass = audit::controls(&words, records.len())?;
            writeln!(
                self.groups,
                "{serial},{},{},{},{},{g},{start},{},{},{}",
                p.period,
                p.size[0],
                p.size[1],
                stats.library,
                records.len(),
                words[0],
                words[records.len() + 1]
            )
            .map_err(io)?;
            for (j, (s, n)) in records.iter().zip(pass).enumerate() {
                writeln!(
                    self.rows,
                    "{serial},{},{},{},{},{},{},{},{},{n}",
                    start + j,
                    s.page,
                    s.tile,
                    s.parent.start,
                    s.parent.end,
                    s.first,
                    s.count,
                    s.plane
                )
                .map_err(io)?;
                let limit = u64::from(p.size[0]) * u64::from(p.size[1]) * u64::from(s.count / 3);
                if *n > limit {
                    return Err(format!(
                        "impossible frame={serial} slot={} samples={n}",
                        start + j
                    ));
                }
                audit::reject_hit(s, *n)
                    .map_err(|why| format!("frame={serial} slot={} {why}", start + j))?;
            }
        }
        if let Some(state)=&mut self.vb {
            state.finish(cmd,serial,&p.slots,&p.batches,p.vb)?;
        }
        self.groups.flush().map_err(io)?;
        self.rows.flush().map_err(io)?;
        self.serial = serial;
        if serial == FRAMES {
            let mut file = File::create_new(self.dir.join("v3.seal")).map_err(io)?;
            let mode = if self.vb.is_some(){"VB"}else{"VO"};
            writeln!(file, "{mode},{serial},{}", self.label).map_err(io)?;
            file.sync_all().map_err(io)?;
        }
        Ok(())
    }

    pub(super) fn fail(&mut self, why: &str) {
        if let Some(state)=&mut self.vb {state.flush();}
        let _ = self.rows.flush();
        let _ = self.groups.flush();
        let _ = File::create_new(self.dir.join("v3.invalid"))
            .and_then(|mut f| writeln!(f, "after={} {why}", self.serial));
        eprintln!("V3 INVALID after={} {why}", self.serial);
        self.pending = None;
    }
}

fn groups(n: usize) -> usize {
    n.div_ceil(GROUP).max(1)
}

// Private allocations, always read after the matching command has completed.
fn readback(buf: &BufferRef, n: usize) -> Result<Vec<u64>, String> {
    if n > GROUP + 2 || buf.length() != n as u64 * 8 || buf.contents().is_null() {
        return Err("bad visibility buffer".into());
    }
    let ptr = buf.contents().cast::<u64>();
    Ok((0..n)
        .map(|i| unsafe { ptr.add(i).read_unaligned() })
        .collect())
}

#[allow(clippy::too_many_arguments)]
fn count_samples(
    d: &DeviceRef,
    cmd: &CommandBufferRef,
    size: [u32; 2],
    slots: &[Slot],
    pipes: &Programs,
    readonly: &DepthStencilStateRef,
    bind: &impl Fn(&RenderCommandEncoderRef),
    color: &TextureRef,
    depth: &TextureRef,
    load: bool,
    draw: impl Fn(&RenderCommandEncoderRef, usize, &Slot),
) -> Result<Vec<Buffer>, String> {
    let mut buffers = Vec::new();
    for g in 0..groups(slots.len()) {
        let start = g * GROUP;
        let records = &slots[start..(start + GROUP).min(slots.len())];
        let result = buffer(d, &vec![0u8; 8 * (records.len() + 2)]).ok_or("probe visibility")?;
        let pass = RenderPassDescriptor::new();
        let c = pass
            .color_attachments()
            .object_at(0)
            .ok_or("probe color attachment")?;
        c.set_texture(Some(color));
        c.set_load_action(MTLLoadAction::DontCare);
        c.set_store_action(MTLStoreAction::DontCare);
        let z = pass.depth_attachment().ok_or("probe depth attachment")?;
        z.set_texture(Some(depth));
        z.set_clear_depth(0.);
        z.set_load_action(if load {
            MTLLoadAction::Load
        } else {
            MTLLoadAction::Clear
        });
        z.set_store_action(if load {
            MTLStoreAction::Store
        } else {
            MTLStoreAction::DontCare
        });
        pass.set_visibility_result_buffer(Some(&result));
        let e = cmd.new_render_command_encoder(pass);
        e.set_label(if load {
            "V3 terrain depth witnesses"
        } else {
            "V3 uncluttered coverage"
        });
        bind(e);
        // Same GreaterEqual as opaque. Disable depth writes to prevent any
        // candidate (or the controls) hiding a hole in the next candidate.
        e.set_depth_stencil_state(readonly);
        let viewport = |near: f64| MTLViewport {
            originX: 0.,
            originY: 0.,
            width: size[0] as f64,
            height: size[1] as f64,
            znear: near,
            zfar: 1.,
        };
        let rect = |w: u64, h: u64| MTLScissorRect {
            x: 0,
            y: 0,
            width: w,
            height: h,
        };
        let query = |i: usize| {
            e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, 8 * i as u64)
        };
        // sky_vs emits a fullscreen triangle at z=0. Map to depth 1 so it
        // passes even loaded terrain, including a tie exactly on the near plane.
        let control = |slot: usize, w: u64| {
            e.set_viewport(viewport(1.));
            e.set_scissor_rect(rect(w, 1));
            e.set_render_pipeline_state(&pipes.sky);
            query(slot);
            e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        };
        control(0, 1);
        e.set_viewport(viewport(0.));
        e.set_scissor_rect(rect(size[0] as u64, size[1] as u64));
        e.set_render_pipeline_state(&pipes.facade);
        for (j, s) in records.iter().enumerate() {
            query(j + 1);
            draw(e, start + j, s);
        }
        control(records.len() + 1, 2);
        e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
        e.end_encoding();
        buffers.push(result);
    }
    Ok(buffers)
}
