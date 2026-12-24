//! Untimed VO only, installed separately from V1. No draw decisions escape.
use super::{
    geometry::Geometry,
    lab218::{arm, Arm, Stats},
    pipeline::{Programs, DEPTH},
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
#[path = "v3_close.rs"]
mod close;
pub(super) use audit::{Draw, Slot, Summary};
use audit::{Page, Totals, FRAMES, GROUP};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    OnceLock,
};
#[path = "v3_merge.rs"] mod merge;

// Object addresses only disambiguate owners during a synchronous city
// loop. No address is persisted, dereferenced, or reused as a generation.
std::thread_local! {
    static CALLS:std::cell::RefCell<Option<Vec<Draw>>>=const{std::cell::RefCell::new(None)};
}
pub(super) fn begin_calls() {
    CALLS.with(|r| *r.borrow_mut() = Some(Vec::new()));
}
pub(super) fn end_calls() -> Option<Vec<Draw>> {
    CALLS.with(|r| r.borrow_mut().take())
}
#[inline]
pub(super) fn observe_draw(m: &Geometry, width: u64, ix: &std::ops::Range<u32>) {
    if !requested() {
        return;
    }
    CALLS.with(|r| {
        if let Some(out) = r.borrow_mut().as_mut() {
            out.push(Draw {
                object: m as *const Geometry as usize,
                generation: m.generation219(),
                width,
                range: ix.clone(),
            });
        }
    });
}

pub(super) struct Pending {
    owner: CommandBuffer,
    visit_matched: bool,
    summary: Summary,
    expected: Vec<Draw>,
    pages: Vec<Page>,
    selected: Vec<usize>,
    draws: Vec<usize>,
    slots: Vec<Slot>,
    totals: Totals,
    batches: Vec<Buffer>,
    size: [u32; 2],
    period: u8,
    library: u8,
    merged: merge::Plan, merge_buffers: Vec<Buffer>,
}
pub(super) struct Probe {
    pub(super) pending: Option<Result<Pending, String>>,
    serial: u32,
    seal: String,
    dir: PathBuf,
    label: String,
    evidence: audit::Evidence,
    uploads: Vec<Page>,
    frames: BufWriter<File>,
    pages: BufWriter<File>,
    rows: BufWriter<File>,
    groups: BufWriter<File>,
    controls: BufWriter<File>,
    merge_log: BufWriter<File>, port_hit:bool,
}

fn io(e: std::io::Error) -> String {
    e.to_string()
}

struct Run {
    label: String,
    dir: PathBuf,
    hiz: usize,
}
static RUN: OnceLock<Run> = OnceLock::new();
static CLOSED: AtomicBool = AtomicBool::new(false);
const HAS_VB: bool = false;

fn invalid(dir: &std::path::Path, why: &str) {
    eprintln!("V3 INVALID {why}");
    if close::tail::directory(dir).is_err() {
        return;
    }
    if let Err(e) = File::create_new(dir.join("v3.invalid")).and_then(|mut f| writeln!(f, "{why}"))
    {
        eprintln!("V3 invalidation: {e}");
    }
}

pub(super) fn init(args: &[String], trial: bool) -> bool {
    let count = |flag: &str| args.iter().filter(|s| s.as_str() == flag).count();
    let value = |flag: &str| {
        args.windows(2)
            .find(|p| p[0] == flag)
            .map(|p| p[1].as_str())
    };
    let hiz = count("--v3-hiz");
    if count("--v3-proof") == 0 && hiz == 0 {
        return true;
    }
    let Some(label) = value("--run").filter(|s| {
        count("--run") == 1
            && !s.is_empty()
            && s.len() <= 48
            && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
    }) else {
        eprintln!("V3 INVALID need unique --run");
        return false;
    };
    let Some(home) = std::env::var_os("HOME") else {
        return false;
    };
    let dir = PathBuf::from(home).join("Documents/SkyTrials").join(label);
    // Only touch a fresh directory just created by Trial. Never invalidate a previous run.
    if !trial
        || close::tail::directory(&dir).is_err()
        || !std::fs::read_dir(&dir).is_ok_and(|mut d| d.next().is_none())
    {
        eprintln!("V3 INVALID missing trial or reused run directory");
        return false;
    }
    if arm() != Arm::VO
        || count("--experiment219") != 1
        || value("--experiment219") != Some("VO")
        || count("--duo") != 1
        || value("--duo") != Some("nora-stages")
        || count("--v3-proof") != 1
        || hiz > usize::from(HAS_VB)
    {
        invalid(
            &dir,
            "need VO nora-stages --v3-proof, optional --v3-hiz on V-B build only",
        );
        return false;
    }
    RUN.set(Run {
        label: label.to_owned(),
        dir,
        hiz,
    })
    .is_ok()
}
pub(super) fn launched() -> bool {
    RUN.get().is_some()
}
pub(super) fn requested() -> bool {
    RUN.get().is_some() && !CLOSED.load(Ordering::Acquire)
}
pub(super) fn abort(why: &str) {
    if let Some(run) = RUN.get() {
        if !CLOSED.swap(true, Ordering::AcqRel) {
            invalid(&run.dir, why);
        }
    }
}

// The PSO comes from the actual Programs instance chosen for this frame.
// Refuse any loaded fallback, even if an active file happens to match.
fn verified_library(id: u8) -> bool {
    use super::lab218 as lab;
    let sha = match id {
        1 => "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
        2 => "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
        3 => "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
        _ => return false,
    };
    lab::lib_origin(id) == "A"
        && lab::lib_sha(id) == sha
        && lab::lib_note(id).is_empty()
        && lab::partial().is_empty()
}

fn snapshot(city: &[Geometry]) -> Result<Vec<Page>, String> {
    if city.first().is_none_or(|m| m.facade) {
        return Err("missing base survey".into());
    }
    let mut out = Vec::with_capacity(audit::FROZEN.len());
    for (page, m) in city.iter().enumerate().skip(1) {
        if !m.facade || m.cuts219().is_none() {
            return Err(format!("invalid compact page {page}"));
        }
        out.push(Page {
            generation: m.generation219(),
            tiles: m.scenery.len(),
            indices: m.len,
            width: m.index_bytes219(),
            main_width: m.main_index_bytes219(),
        });
    }
    audit::inventory(&out)?;
    Ok(out)
}

impl Drop for Probe {
    fn drop(&mut self) {
        if requested() {
            self.fail("probe dropped before seal");
        }
    }
}

impl Probe {
    pub(super) fn open(d: &DeviceRef) -> Option<Self> {
        if !requested() {
            return None;
        }
        let run = RUN.get()?;
        let open = || -> Result<Self, String> {
            let dir = run.dir.clone();
            close::tail::directory(&dir).map_err(io)?;
            let label = &run.label;
            let hiz = run.hiz;
            let _ = d;
            if hiz != 0 {
                return Err("V-B not installed".into());
            }
            let mut frames =
                BufWriter::new(File::create_new(dir.join("v3.frames.csv")).map_err(io)?);
            writeln!(
                frames,
                "serial,pages,parents,draws,uploads,parent_hash,a_hash"
            )
            .map_err(io)?;
            let mut pages = BufWriter::new(File::create_new(dir.join("v3.pages.csv")).map_err(io)?);
            writeln!(
                pages,
                "serial,page,generation,parents,indices,width,main_width,selected,draws"
            )
            .map_err(io)?;
            let mut rows = BufWriter::new(File::create_new(dir.join("v3.rows.csv")).map_err(io)?);
            let mut groups =
                BufWriter::new(File::create_new(dir.join("v3.groups.csv")).map_err(io)?);
            writeln!(
                rows,
                "serial,slot,page,tile,parent,end,first,count,plane,samples,generation"
            )
            .map_err(io)?;
            writeln!(
                groups,
                "serial,period,w,h,library,group,first,len,head,tail"
            )
            .map_err(io)?;
            let mut controls =
                BufWriter::new(File::create_new(dir.join("v3.controls.csv")).map_err(io)?);
            writeln!(controls, "serial,lane,group,first,len,head,indexed,tail").map_err(io)?;
            let mut merge_log=BufWriter::new(File::create_new(dir.join("v3.merge.csv")).map_err(io)?);
            writeln!(merge_log,"serial,group,head,tail,ordinal,lo,hi,page,tile,generation,first,end,samples").map_err(io)?;
            Ok(Self {
                controls,
                pending: None,
                serial: 0,
                seal: super::lab218::seal(),
                dir,
                label: label.to_owned(),
                evidence: Default::default(),
                uploads: Vec::new(),
                frames,
                pages,
                rows,
                groups, merge_log,port_hit:false,
            })
        };
        open().map_err(|e| abort(&format!("setup: {e}"))).ok()
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn issue(
        &self,
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        u: &super::frame::Uniforms,
        size: [u32; 2],
        period: u8,
        library: u8,
        slots: Vec<Slot>,
        summary: Summary,
        expected: Vec<Draw>,
        parents: &[(usize, usize, std::ops::Range<u32>)],
        city: &[Geometry],
        pipes: &Programs,
        readonly: &DepthStencilStateRef,
        bind: impl Fn(&RenderCommandEncoderRef),
        // VB callback
    ) -> Result<Pending, String> {
        if self.pending.is_some()
            || !verified_library(library)
            || super::lab218::seal() != self.seal
            || self.serial >= FRAMES
            || period > 1
            || size[0] < 2
            || size[1] == 0
            || size.iter().any(|&v| v > 8192)
        {
            return Err("stale/unsupported snapshot".into());
        }
        let pages = snapshot(city)?;
        if self.serial != 0 && pages != self.uploads {
            return Err("upload changed within frozen run".into());
        }
        let totals = audit::coverage(&pages, parents, &slots)?;
        let mut selected = vec![0usize; pages.len()];
        let mut draws = vec![0usize; pages.len()];
        let mut last = None;
        for (page, _, range) in parents {
            selected[*page - 1] += 1;
            if last != Some((*page, range.start)) {
                draws[*page - 1] += 1;
            }
            last = Some((*page, range.end));
        }
        let depth = texture(d, size, DEPTH, false).ok_or("probe depth")?;
        let batches = count_samples(
            d,
            cmd,
            size,
            &slots,
            pipes,
            readonly,
            &bind,
            &depth,
            false,
            u,
            false,
            |e, _, s| city[s.page].witness_draw219(e, s.first..s.first + s.count),
        )?;
        // Keep separate result buffers. Clear the same private depth again.
        let mut merged=merge::Plan::new(&slots,&pages)?;
        merged.append_port(self.serial+1,&slots);
        let merge_buffers=count_samples(d,cmd,size,&merged.draws,pipes,readonly,&bind,&depth,false,u,false,
            |e,_,s| city[s.page].witness_draw219(e,s.first..s.first+s.count))?;
        Ok(Pending {
            owner: cmd.to_owned(),
            visit_matched: false,
            summary,
            expected,
            pages,
            selected,
            draws,
            slots,
            totals,
            batches,
            size,
            library,
            period, merged,merge_buffers,
        })
    }

    // Match actual VO by identity, not just the total number of segments.
    pub(super) fn check_visit(
        &mut self,
        observed: Option<&[super::geometry::v219::Record]>,
        calls: Option<&[Draw]>,
    ) {
        let Some(Ok(p)) = self.pending.as_ref() else {
            return;
        };
        if let Err(why) = audit::actual(&p.expected, calls) {
            self.pending = Some(Err(why));
            return;
        }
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

    pub(super) fn finish(
        &mut self,
        cmd: &CommandBufferRef,
        stats: Stats,
        city: &[Geometry],
    ) -> Result<(), String> {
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
        if snapshot(city)? != p.pages
            || stats.library != p.library
            || !verified_library(stats.library)
            || super::lab218::seal() != self.seal
        {
            return Err(format!("stale geometry or wrong library at {serial}"));
        }
        if self.serial == 0 {
            self.uploads = p.pages.clone();
        }
        let a = &p.summary;
        if a.pages != p.pages.len() + 1
            || a.parents < p.selected.iter().sum::<usize>()
            || a.draws < p.draws.iter().sum::<usize>()
        {
            return Err("incomplete A ledger".into());
        }
        writeln!(
            self.frames,
            "{serial},{},{},{},{:016x},{:016x},{:016x}",
            a.pages, a.parents, a.draws, a.uploads, a.parent_hash, a.a_hash
        )
        .map_err(io)?;
        for (i, page) in p.pages.iter().enumerate() {
            writeln!(
                self.pages,
                "{serial},{},{},{},{},{},{},{},{}",
                i + 1,
                page.generation,
                page.tiles,
                page.indices,
                page.width,
                page.main_width,
                p.selected[i],
                p.draws[i]
            )
            .map_err(io)?;
        }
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
            let words = readback(buf, records.len() + 3)?;
            record_controls(&mut self.controls, serial, "VA", g, records.len(), &words)?;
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
                words[records.len() + 2]
            )
            .map_err(io)?;
            for (j, (s, n)) in records.iter().zip(pass).enumerate() {
                writeln!(
                    self.rows,
                    "{serial},{},{},{},{},{},{},{},{},{n},{}",
                    start + j,
                    s.page,
                    s.tile,
                    s.parent.start,
                    s.parent.end,
                    s.first,
                    s.count,
                    s.plane,
                    p.pages[s.page - 1].generation
                )
                .map_err(io)?;
                let limit = u64::from(p.size[0]) * u64::from(p.size[1]) * u64::from(s.count / 3);
                if *n > limit {
                    return Err(format!(
                        "impossible frame={serial} slot={} samples={n}",
                        start + j
                    ));
                }
                self.evidence.note(serial, s.plane != 0, *n);
                audit::reject_hit(s, *n)
                    .map_err(|why| format!("frame={serial} slot={} {why}", start + j))?;
            }
        }
        if p.merge_buffers.len()!=groups(p.merged.draws.len()) {
            return Err("missing merge group".into());
        }
        let mut original=Vec::new();
        if audit::port(serial) {
            for (g,b) in p.batches.iter().enumerate(){
                let n=(p.slots.len()-g*GROUP).min(GROUP);
                original.extend_from_slice(audit::controls(&readback(b,n+3)?,n)?);
            }
        }
        let mut positive=false;
        for (g,b) in p.merge_buffers.iter().enumerate(){
            let n=(p.merged.draws.len()-g*GROUP).min(GROUP);
            let words=readback(b,n+3)?;
            record_controls(&mut self.controls,serial,"VM",g,n,&words)?;
            positive|=p.merged.positives(g*GROUP,audit::controls(&words,n)?,&original)?;
            p.merged.record(serial,g,&p.pages,&words,&mut self.merge_log)?;
        }
        self.port_hit |= audit::port(serial) && positive;
        if serial==276 && !self.port_hit {return Err("missing VM visible port geometry".into())}
        self.merge_log.flush().map_err(io)?;
        self.frames.flush().map_err(io)?;
        self.pages.flush().map_err(io)?;
        self.groups.flush().map_err(io)?;
        self.controls.flush().map_err(io)?;
        self.rows.flush().map_err(io)?;
        if serial == FRAMES {
            if !self.evidence.complete() {
                return Err("no V-A port candidate or positive port geometry control".into());
            }
        }
        self.serial = serial;
        Ok(())
    }

    // Called only after Trial::finished has flushed and V1 has published its
    // own final ledger. Neither encoding nor a last-frame count seals a run.
    pub(super) fn publish(&mut self, v1_ok: bool) -> Result<(), String> {
        if !requested()
            || !v1_ok
            || self.pending.is_some()
            || self.serial != FRAMES
            || !self.evidence.complete()
            || !self.port_hit
            || super::lab218::seal() != self.seal
            || self.dir.join("v3.invalid").exists()
            || self.dir.join("v3.seal").exists()
        {
            return Err("unclosed V1/V3 or stale scene".into());
        }
        let meta: serde_json::Value =
            serde_json::from_slice(&close::tail::small(&self.dir, "nora219.json").map_err(io)?)
                .map_err(|e| e.to_string())?;
        if meta["mode"] != "nora-stages"
            || meta["run"] != self.label.as_str()
            || meta["interrupted"] != false
            || meta["rows"] != FRAMES
            || meta["lab"]["seal_version"].as_u64() != Some(2)
            || meta["lab"]["seal"] != self.seal.as_str()
            || meta["lab"]["partial"] != ""
            || meta["lab"]["actual"] != "VO"
            || meta["lab"]["requested"] != "VO"
        {
            return Err("I2 did not close this VO run".into());
        }
        super::geometry::v219::verify_final219(&self.dir,"nora-stages","VO")?;
        close::join(&self.dir, &meta)?;
        let serial = self.serial;
        let mode = "VM";
        close::tail::publish(&self.dir, |file| {
            writeln!(file, "{mode},{serial},{}", self.label)
        })
        .map_err(io)?;
        CLOSED.store(true, Ordering::Release);
        Ok(())
    }

    pub(super) fn fail(&mut self, why: &str) {
        let _ = self.frames.flush();
        let _ = self.pages.flush();
        let _ = self.merge_log.flush();
        let _ = self.rows.flush();
        let _ = self.groups.flush();
        let _ = self.controls.flush();
        abort(&format!("after={} {why}", self.serial));
        self.pending = None;
    }
}

fn record_controls(
    w: &mut impl Write,
    serial: u32,
    lane: &str,
    g: usize,
    len: usize,
    words: &[u64],
) -> Result<(), String> {
    audit::controls(words, len)?;
    writeln!(
        w,
        "{serial},{lane},{g},{},{len},{},{},{}",
        g * GROUP,
        words[0],
        words[len + 1],
        words[len + 2]
    )
    .map_err(io)
}

fn groups(n: usize) -> usize {
    n.div_ceil(GROUP).max(1)
}

// Private allocations, always read after the matching command has completed.
fn readback(buf: &BufferRef, n: usize) -> Result<Vec<u64>, String> {
    if n > GROUP + 3 || buf.length() != n as u64 * 8 || buf.contents().is_null() {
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
    depth: &TextureRef,
    load: bool,
    u: &super::frame::Uniforms,
    indirect: bool,
    mut draw: impl FnMut(&RenderCommandEncoderRef, usize, &Slot) -> Result<(), &'static str>,
) -> Result<Vec<Buffer>, String> {
    let (facade, sky) = pipes.v3_depth.as_ref().ok_or("missing V3 depth pipeline")?;
    if depth.width() != u64::from(size[0])
        || depth.height() != u64::from(size[1])
        || depth.pixel_format() != DEPTH
        || depth.sample_count() != 1
    {
        return Err("invalid depth witness".into());
    }
    // A compact survey triangle through the same facade_vs PSO and indexed
    // encoder used for this lane. Reset only this private encoder's globals.
    let vertex = |x: f32, y: f32| {
        [
            x.to_bits(),
            y.to_bits(),
            0.5f32.to_bits(),
            u32::from_ne_bytes([0, 127, 0, 33]),
            0,
            0,
        ]
    };
    let vertices = [vertex(-1., -1.), vertex(3., -1.), vertex(-1., 3.)];
    let v = buffer(d, bytemuck::cast_slice(&vertices)).ok_or("control vertex")?;
    let ix = buffer(d, bytemuck::cast_slice(&[0u32, 1, 2])).ok_or("control indices")?;
    let args = if indirect {
        Some(buffer(d, bytemuck::cast_slice(&[3u32, 1, 0, 0, 0])).ok_or("control args")?)
    } else {
        None
    };
    let mut control_u = *u;
    control_u.vp = glam::Mat4::IDENTITY.to_cols_array();
    control_u.origin = [0.; 4];
    let bytes = bytemuck::bytes_of(&control_u);
    let mut buffers = Vec::new();
    for g in 0..groups(slots.len()) {
        let start = g * GROUP;
        let records = &slots[start..(start + GROUP).min(slots.len())];
        let result = buffer(d, &vec![0u8; 8 * (records.len() + 3)]).ok_or("probe visibility")?;
        let pass = RenderPassDescriptor::new();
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
            e.set_render_pipeline_state(sky);
            query(slot);
            e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        };
        control(0, 1);
        e.set_viewport(viewport(0.));
        e.set_scissor_rect(rect(size[0] as u64, size[1] as u64));
        e.set_render_pipeline_state(facade);
        for (j, s) in records.iter().enumerate() {
            query(j + 1);
            if let Err(why) = draw(e, start + j, s) {
                e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
                e.end_encoding();
                return Err(format!("witness {}: {why}", start + j));
            }
        }
        e.set_vertex_bytes(1, bytes.len() as u64, bytes.as_ptr().cast());
        e.set_viewport(viewport(1.));
        e.set_scissor_rect(rect(1, 1));
        query(records.len() + 1);
        if let Err(why) = Geometry::v3_emit(
            e,
            &v,
            MTLIndexType::UInt32,
            &ix,
            0..3,
            args.as_deref().map(|a| (a, 0, 0)),
        ) {
            e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
            e.end_encoding();
            return Err(why.into());
        }
        control(records.len() + 2, 2);
        e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
        e.end_encoding();
        buffers.push(result);
    }
    Ok(buffers)
}
