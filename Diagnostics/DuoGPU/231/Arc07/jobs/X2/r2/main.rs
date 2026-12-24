//! X2 round 2 · off-screen micro test. Proxy shading, one render pass, memoryless G-buffer.
//! Does nothing without an explicit mode and a NEW absolute output directory.
//!   x2 check <x2.metal> <fixture dir> <new out dir> [--strict]
//!   x2 time  <x2.metal> <fixture dir> <new out dir> [--strict] [--grid 12x11] [--loops 0,16,64] [--rounds 6]
use metal::objc::{msg_send, rc::autoreleasepool, runtime::Object, sel, sel_impl};
use metal::*;
use std::{env, ffi::CStr, fs, io::Write, path::{Path, PathBuf}, process::exit};

const STRIDE: usize = 44;
const OTHER: u64 = 6; // the last six vertices are the later non-facade quad

#[derive(Clone, Copy, PartialEq)]
enum Layout { Forward, Exact, Folded }

#[derive(Clone, Copy)]
struct Arm {
    name: &'static str,
    wall: &'static str,
    screen: &'static str, // "" = no screen draw
    other: &'static str,  // "" = no later opaque draw
    layout: Layout,
    words: bool,   // color 0 is RGBA32Uint
    greater: bool, // planted mistake: strict depth compare
    stale: bool,   // planted mistake: the later draw leaves the facade owner mark
    backed: bool,  // G-buffer in memory and stored, to price what memoryless avoids
}
const fn arm(name: &'static str, wall: &'static str, screen: &'static str, other: &'static str, layout: Layout) -> Arm {
    Arm { name, wall, screen, other, layout, words: false, greater: false, stale: false, backed: false }
}
use Layout::*;
const F: Arm = arm("f", "x2_f", "", "", Forward);
const X60: Arm = arm("x60", "x2_store60", "x2_resolve60", "", Exact);
const X24: Arm = arm("x24", "x2_store24", "x2_resolve24", "", Folded);
const ATTACHED: Arm = arm("f_attached", "x2_f_attached", "", "", Exact);
const UNLIT: Arm = arm("f_unlit", "x2_f_unlit", "", "", Forward);
const EMPTY60: Arm = arm("empty60", "x2_store60", "x2_empty60", "", Exact);
const EMPTY24: Arm = arm("empty24", "x2_store24", "x2_empty24", "", Folded);
const BACKED: Arm = Arm { name: "x60_backed", backed: true, ..X60 };
const CHECK: [Arm; 18] = [
    F, X60, X24, ATTACHED, UNLIT, EMPTY60, EMPTY24, BACKED,
    Arm { words: true, ..arm("words_f", "x2_f_words", "", "", Forward) },
    Arm { words: true, ..arm("words_x60", "x2_store60_id", "x2_words60", "", Exact) },
    Arm { words: true, ..arm("words_x24", "x2_store24_id", "x2_words24", "", Folded) },
    arm("later_f", "x2_f", "", "x2_other", Forward),
    arm("later_x60", "x2_store60", "x2_resolve60", "x2_other60", Exact),
    arm("later_x24", "x2_store24", "x2_resolve24", "x2_other24", Folded),
    Arm { stale: true, ..arm("bad_stale60", "x2_store60", "x2_resolve60", "x2_other60", Exact) },
    Arm { greater: true, ..arm("bad_greater60", "x2_store60", "x2_resolve60", "", Exact) },
    arm("bad_rint60", "x2_store60", "x2_bad_rint60", "", Exact),
    Arm { name: "f_again", ..F },
];
const TIMED: [Arm; 8] = [UNLIT, F, ATTACHED, EMPTY60, X60, EMPTY24, X24, BACKED];

struct Made { arm: Arm, wall: RenderPipelineState, other: Option<RenderPipelineState>, screen: Option<RenderPipelineState> }
struct Bench { device: Device, queue: CommandQueue, library: Library, vertices: Buffer, count: u64, params: Vec<f32> }
struct Targets { pass: RenderPassDescriptor, color: Texture }

fn formats(a: Arm) -> Vec<MTLPixelFormat> {
    use MTLPixelFormat::*;
    let mut f = vec![if a.words { RGBA32Uint } else { RGBA8Unorm }];
    match a.layout {
        Forward => {}
        Exact => f.extend([RGBA32Float, RGBA32Float, RGBA32Float, RG32Float]),
        Folded => f.extend([R32Float, R32Float, RGBA16Float, RG16Snorm]),
    }
    f
}
fn depth_format(a: Arm) -> MTLPixelFormat {
    if a.layout == Forward { MTLPixelFormat::Depth32Float } else { MTLPixelFormat::Depth32Float_Stencil8 }
}

impl Bench {
    fn pipeline(&self, a: Arm, vs: &str, fs: &str) -> Result<RenderPipelineState, String> {
        let p = RenderPipelineDescriptor::new();
        p.set_label(&format!("{} {fs}", a.name));
        let v = self.library.get_function(vs, None)?;
        let f = self.library.get_function(fs, None)?;
        p.set_vertex_function(Some(&*v));
        p.set_fragment_function(Some(&*f));
        for (i, format) in formats(a).into_iter().enumerate() {
            p.color_attachments().object_at(i as u64).ok_or("color slot")?.set_pixel_format(format);
        }
        p.set_depth_attachment_pixel_format(depth_format(a));
        if a.layout != Forward { p.set_stencil_attachment_pixel_format(depth_format(a)); }
        self.device.new_render_pipeline_state(&p).map_err(|e| format!("{} {fs}: {e}", a.name))
    }
    fn make(&self, a: Arm) -> Result<Made, String> {
        let maybe = |vs: &str, fs: &str| if fs.is_empty() { Ok(None) } else { self.pipeline(a, vs, fs).map(Some) };
        Ok(Made { arm: a, wall: self.pipeline(a, "x2_wall_vs", a.wall)?, other: maybe("x2_wall_vs", a.other)?, screen: maybe("x2_screen_vs", a.screen)? })
    }
    fn texture(&self, format: MTLPixelFormat, w: u64, h: u64, mode: MTLStorageMode) -> Texture {
        let t = TextureDescriptor::new();
        t.set_pixel_format(format);
        t.set_width(w);
        t.set_height(h);
        t.set_storage_mode(mode);
        t.set_usage(MTLTextureUsage::RenderTarget);
        self.device.new_texture(&t)
    }
    fn targets(&self, a: Arm, w: u64, h: u64) -> Result<Targets, String> {
        let color = self.texture(formats(a)[0], w, h, MTLStorageMode::Private);
        let pass = RenderPassDescriptor::new().to_owned();
        for (i, format) in formats(a).into_iter().enumerate() {
            let c = pass.color_attachments().object_at(i as u64).ok_or("color slot")?;
            c.set_load_action(MTLLoadAction::Clear);
            c.set_clear_color(MTLClearColor::new(0., 0., 0., 0.));
            if i == 0 {
                c.set_texture(Some(&*color));
                c.set_store_action(MTLStoreAction::Store);
            } else {
                let mode = if a.backed { MTLStorageMode::Private } else { MTLStorageMode::Memoryless };
                let t = self.texture(format, w, h, mode);
                c.set_texture(Some(&*t));
                c.set_store_action(if a.backed { MTLStoreAction::Store } else { MTLStoreAction::DontCare });
            }
        }
        let depth = self.texture(depth_format(a), w, h, MTLStorageMode::Memoryless);
        let z = pass.depth_attachment().ok_or("depth slot")?;
        z.set_texture(Some(&*depth));
        z.set_clear_depth(0.);
        z.set_load_action(MTLLoadAction::Clear);
        z.set_store_action(MTLStoreAction::DontCare);
        if a.layout != Forward {
            let s = pass.stencil_attachment().ok_or("stencil slot")?;
            s.set_texture(Some(&*depth));
            s.set_clear_stencil(0);
            s.set_load_action(MTLLoadAction::Clear);
            s.set_store_action(MTLStoreAction::DontCare);
        }
        Ok(Targets { pass, color })
    }
    fn depth_state(&self, a: Arm, screen: bool) -> DepthStencilState {
        let d = DepthStencilDescriptor::new();
        d.set_depth_write_enabled(!screen);
        d.set_depth_compare_function(if screen { MTLCompareFunction::Always } else if a.greater { MTLCompareFunction::Greater } else { MTLCompareFunction::GreaterEqual });
        if a.layout != Forward {
            let s = StencilDescriptor::new();
            s.set_stencil_compare_function(if screen { MTLCompareFunction::Equal } else { MTLCompareFunction::Always });
            s.set_depth_stencil_pass_operation(if screen { MTLStencilOperation::Keep } else { MTLStencilOperation::Replace });
            d.set_front_face_stencil(Some(&*s));
            d.set_back_face_stencil(Some(&*s));
        }
        self.device.new_depth_stencil_state(&d)
    }
    /// One pass: facade, optional later opaque quad, optional screen lighting. Returns GPU seconds.
    fn draw(&self, m: &Made, t: &Targets, grid: (u64, u64), loops: u32) -> Result<f64, String> {
        let (cw, ch) = (self.params[20] as u64, self.params[21] as u64);
        let mut params = self.params.clone();
        params[22] = loops as f32;
        let bytes = (params.len() * 4) as u64;
        let cmd = self.queue.new_command_buffer();
        cmd.set_label(m.arm.name);
        let e = cmd.new_render_command_encoder(&t.pass);
        e.set_cull_mode(MTLCullMode::None);
        e.set_vertex_buffer(0, Some(&*self.vertices), 0);
        e.set_fragment_bytes(1, bytes, params.as_ptr().cast());
        let cells = |first: u64, count: u64| {
            for y in 0..grid.1 {
                for x in 0..grid.0 {
                    e.set_viewport(MTLViewport { originX: (x * cw) as f64, originY: (y * ch) as f64, width: cw as f64, height: ch as f64, znear: 0., zfar: 1. });
                    e.set_scissor_rect(MTLScissorRect { x: x * cw, y: y * ch, width: cw, height: ch });
                    e.draw_primitives(MTLPrimitiveType::Triangle, first, count);
                }
            }
        };
        let opaque = self.depth_state(m.arm, false);
        let screen = self.depth_state(m.arm, true);
        e.set_depth_stencil_state(&opaque);
        e.set_stencil_reference_value(1);
        e.set_render_pipeline_state(&m.wall);
        cells(0, self.count);
        if let Some(p) = &m.other {
            e.set_stencil_reference_value(u32::from(m.arm.stale));
            e.set_render_pipeline_state(p);
            cells(self.count, OTHER);
        }
        if let Some(p) = &m.screen {
            let (w, h) = (cw * grid.0, ch * grid.1);
            e.set_viewport(MTLViewport { originX: 0., originY: 0., width: w as f64, height: h as f64, znear: 0., zfar: 1. });
            e.set_scissor_rect(MTLScissorRect { x: 0, y: 0, width: w, height: h });
            e.set_depth_stencil_state(&screen);
            e.set_stencil_reference_value(1);
            e.set_render_pipeline_state(p);
            e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        }
        e.end_encoding();
        finish(cmd, m.arm.name)
    }
    fn read(&self, t: &Targets, w: u64, h: u64, pixel: u64) -> Result<Vec<u8>, String> {
        let b = self.device.new_buffer(w * h * pixel, MTLResourceOptions::StorageModeShared);
        let cmd = self.queue.new_command_buffer();
        let e = cmd.new_blit_command_encoder();
        e.copy_from_texture_to_buffer(&t.color, 0, 0, MTLOrigin { x: 0, y: 0, z: 0 }, MTLSize { width: w, height: h, depth: 1 }, &b, 0, w * pixel, w * h * pixel, MTLBlitOption::empty());
        e.end_encoding();
        finish(cmd, "readback")?;
        Ok(unsafe { std::slice::from_raw_parts(b.contents().cast::<u8>(), (w * h * pixel) as usize) }.to_vec())
    }
}
fn finish(cmd: &CommandBufferRef, name: &str) -> Result<f64, String> {
    cmd.commit();
    cmd.wait_until_completed();
    if cmd.status() == MTLCommandBufferStatus::Completed {
        let (a, b): (f64, f64) = unsafe { (msg_send![cmd, GPUStartTime], msg_send![cmd, GPUEndTime]) };
        return Ok(b - a);
    }
    let detail = unsafe {
        let error: *mut Object = msg_send![cmd, error];
        if error.is_null() { "no NSError".to_owned() } else {
            let code: i64 = msg_send![error, code];
            let text: *mut Object = msg_send![error, localizedDescription];
            let utf8: *const std::ffi::c_char = msg_send![text, UTF8String];
            format!("code {code}{} {}", if code == 10 { " (memoryless limit)" } else { "" }, CStr::from_ptr(utf8).to_string_lossy())
        }
    };
    Err(format!("{name}: command buffer {:?}, {detail}", cmd.status()))
}
fn fnv(b: &[u8]) -> u64 {
    b.chunks(8).fold(0xcbf29ce484222325, |h, c| {
        let mut w = [0; 8];
        w[..c.len()].copy_from_slice(c);
        (h ^ u64::from_le_bytes(w)).wrapping_mul(0x100000001b3)
    })
}
fn save(p: PathBuf, b: &[u8]) -> Result<(), String> { fs::write(&p, b).map_err(|e| format!("{}: {e}", p.display())) }
fn different(a: &[u8], b: &[u8]) -> usize { a.chunks(4).zip(b.chunks(4)).filter(|(x, y)| x != y).count() }

fn check(b: &Bench, out: &Path) -> Result<(), String> {
    let (w, h) = (b.params[20] as u64, b.params[21] as u64);
    let mut table = fs::File::create(out.join("arms.csv")).map_err(|e| e.to_string())?;
    writeln!(table, "index,arm,file,pixel_bytes,width,height,gpu_seconds").map_err(|e| e.to_string())?;
    for (i, a) in CHECK.into_iter().enumerate() {
        autoreleasepool(|| -> Result<(), String> {
            let (m, t) = (b.make(a)?, b.targets(a, w, h)?);
            let s = b.draw(&m, &t, (1, 1), 0)?;
            let pixel = if a.words { 16 } else { 4 };
            let file = format!("{i:02}-{}.raw", a.name);
            save(out.join(&file), &b.read(&t, w, h, pixel)?)?;
            writeln!(table, "{i},{},{file},{pixel},{w},{h},{s:e}", a.name).map_err(|e| e.to_string())
        })?;
    }
    Ok(())
}
fn time(b: &Bench, out: &Path, grid: (u64, u64), loops: &[u32], rounds: u32) -> Result<(), String> {
    let (cw, ch) = (b.params[20] as u64, b.params[21] as u64);
    let (w, h) = (cw * grid.0, ch * grid.1);
    let mut made = Vec::new();
    for a in TIMED { made.push(autoreleasepool(|| Ok::<_, String>((b.make(a)?, b.targets(a, w, h)?)))?); }
    // Pictures first, so a wrong arm is never timed.
    let mut same = fs::File::create(out.join("pictures.csv")).map_err(|e| e.to_string())?;
    writeln!(same, "loops,arm,different_from_f_px,different_from_first_cell_px").map_err(|e| e.to_string())?;
    for &n in loops {
        let mut reference = Vec::new();
        for i in [1usize, 2, 4, 6, 7, 1] {
            autoreleasepool(|| -> Result<(), String> {
                let (m, t) = &made[i];
                b.draw(m, t, grid, n)?;
                let p = b.read(t, w, h, 4)?;
                if reference.is_empty() { reference = p.clone(); }
                let at = |x: u64, y: u64| { let o = ((y * w + x) * 4) as usize; &p[o..o + 4] };
                let uneven = (0..h).map(|y| (0..w).filter(|&x| at(x, y) != at(x % cw, y % ch)).count()).sum::<usize>();
                let d = different(&reference, &p);
                writeln!(same, "{n},{},{d},{uneven}", m.arm.name).map_err(|e| e.to_string())?;
                // x24 is lossy on purpose. Everything else must match, including the repeated f.
                if d > 0 && m.arm.layout != Folded { return Err(format!("{} differs from f in {d} pixels at loops {n}, not timed", m.arm.name)); }
                Ok(())
            })?;
        }
    }
    let mut table = fs::File::create(out.join("timing.csv")).map_err(|e| e.to_string())?;
    writeln!(table, "sequence,loops,round,arm,gpu_us").map_err(|e| e.to_string())?;
    let mut sequence = 0;
    for &n in loops {
        for round in 0..=rounds { // round 0 warms up and is written as such
            let forward: Vec<usize> = (0..made.len()).map(|i| (i + round as usize) % made.len()).collect();
            for i in forward.iter().chain(forward.iter().rev()) {
                let s = autoreleasepool(|| b.draw(&made[*i].0, &made[*i].1, grid, n))?;
                writeln!(table, "{sequence},{n},{round},{},{:.3}", made[*i].0.arm.name, s * 1e6).map_err(|e| e.to_string())?;
                sequence += 1;
            }
        }
    }
    Ok(())
}
fn run() -> Result<(), String> {
    let args: Vec<String> = env::args().skip(1).collect();
    let usage = "usage: x2 check|time <x2.metal> <fixture dir> <new absolute out dir> [--strict] [--grid 12x11] [--loops 0,16,64] [--rounds 6]";
    if args.len() < 4 || !matches!(args[0].as_str(), "check" | "time") { return Err(usage.into()); }
    let (mut strict, mut grid, mut loops, mut rounds) = (false, (12, 11), vec![0, 16, 64], 6);
    let mut rest = args[4..].iter();
    while let Some(k) = rest.next() {
        if k == "--strict" { strict = true; continue; }
        let v = rest.next().ok_or(usage)?;
        let number = |s: &str| s.parse::<u32>().map_err(|_| format!("bad number {s}"));
        match k.as_str() {
            "--grid" => { let (x, y) = v.split_once('x').ok_or(usage)?; grid = (u64::from(number(x)?), u64::from(number(y)?)); }
            "--loops" => loops = v.split(',').map(number).collect::<Result<_, _>>()?,
            "--rounds" => rounds = number(v)?,
            _ => return Err(usage.into()),
        }
    }
    if !(1..=16).contains(&grid.0) || !(1..=16).contains(&grid.1) || loops.is_empty() || loops.iter().any(|&n| n > 256) || !(1..=50).contains(&rounds) { return Err("argument out of range".into()); }
    let out = PathBuf::from(&args[3]);
    if !out.is_absolute() { return Err("output directory must be absolute".into()); }
    let read = |p: PathBuf| fs::read(&p).map_err(|e| format!("{}: {e}", p.display()));
    let source = read(PathBuf::from(&args[1]))?;
    let vertices = read(Path::new(&args[2]).join("vertices.bin"))?;
    let raw = read(Path::new(&args[2]).join("params.bin"))?;
    let count = (vertices.len() / STRIDE) as u64;
    if raw.len() != 96 || vertices.len() % STRIDE != 0 || count <= OTHER || count % 3 != 0 { return Err("fixture has the wrong shape".into()); }
    let params: Vec<f32> = raw.chunks_exact(4).map(|c| f32::from_le_bytes([c[0], c[1], c[2], c[3]])).collect();
    if (params[20], params[21]) != (128., 96.) { return Err("fixture cell must be 128x96".into()); }
    fs::create_dir(&out).map_err(|e| format!("{}: {e} (must not exist yet)", out.display()))?;

    let device = Device::system_default().ok_or("no Metal device")?;
    if !device.supports_family(MTLGPUFamily::Apple7) { return Err("needs an Apple tile GPU".into()); }
    let options = CompileOptions::new();
    options.set_fast_math_enabled(!strict);
    let library = device.new_library_with_source(std::str::from_utf8(&source).map_err(|e| e.to_string())?, &options)?;
    let buffer = device.new_buffer_with_data(vertices.as_ptr().cast(), vertices.len() as u64, MTLResourceOptions::StorageModeShared);
    save(out.join("platform.csv"), format!("key,value\nsource,Metal\ndevice,{}\nmode,{}\nfast_math,{}\nmetal_fnv,{:016x}\nvertices_fnv,{:016x}\nparams_fnv,{:016x}\ngrid,{}x{}\n",
        device.name(), args[0], !strict, fnv(&source), fnv(&vertices), fnv(&raw), grid.0, grid.1).as_bytes())?;
    let bench = Bench { queue: device.new_command_queue(), library, vertices: buffer, count: count - OTHER, params, device };
    let done = if args[0] == "check" { check(&bench, &out) } else { time(&bench, &out, grid, &loops, rounds) };
    save(out.join("status.txt"), match &done { Ok(()) => "complete\n".to_owned(), Err(e) => format!("stopped: {e}\n") }.as_bytes())?;
    done
}
fn main() {
    if let Err(e) = autoreleasepool(run) {
        eprintln!("{e}");
        exit(1);
    }
}
