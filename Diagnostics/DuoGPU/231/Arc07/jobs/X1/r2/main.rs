// X1-R2, offline macOS diagnostic. The controller owns compilation and execution.
// Build from the Arc07 directory with tools/pso/setup.sh jobs/X1/r2/main.rs -o tmp/x1r2
use metal::*;
use std::error::Error;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

type Run<T> = Result<T, Box<dyn Error>>;
const INPUT: &[u8; 2813384] = include_bytes!("source.bin");
const SHADER: &str = include_str!("probe.metal");
const BASE: &str = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07";
const TRIANGLES: usize = 43871;
const VERTICES: usize = 87967;
const FIRST_VERTEX: usize = 240;
const FIRST_INDEX: usize = FIRST_VERTEX + VERTICES * 24;
const FIRST_KEY: usize = FIRST_INDEX + TRIANGLES * 12;
const WIDTH: u64 = 128;
const HEIGHT: u64 = 96;
const PIXELS: usize = (WIDTH * HEIGHT) as usize;
const X: u64 = 704;
const Y: u64 = 640;
const FULL_W: u64 = 1536;
const FULL_H: u64 = 1081;

fn word(bytes: &[u8], n: usize) -> u32 {
    u32::from_le_bytes(bytes[n * 4..n * 4 + 4].try_into().unwrap())
}
fn fnv(bytes: &[u8]) -> u64 {
    bytes
        .iter()
        .fold(14695981039346656037, |h, &b| (h ^ b as u64).wrapping_mul(1099511628211))
}
fn put(dir: &Path, file: &str, data: &[u8]) -> Run<()> {
    OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dir.join(file))?
        .write_all(data)?;
    Ok(())
}
fn check_input() -> Run<Vec<u32>> {
    if fnv(INPUT) != 0x58c15fb58eef29b1 || &INPUT[..8] != b"X1R2-325" {
        return Err("Unregistered source.bin".into());
    }
    let mut keys = Vec::with_capacity(TRIANGLES);
    for draw in INPUT[128..FIRST_VERTEX].chunks_exact(16) {
        let base = word(draw, 0) as usize;
        let count = word(draw, 1) as usize;
        if base != keys.len() || count == 0 || base + count > TRIANGLES {
            return Err("Invalid compact draw range".into());
        }
        for t in base..base + count {
            let key = word(&INPUT[FIRST_KEY..], t);
            if key >> 24 != word(draw, 2) || key & 0xffffff == 0 || keys.last().is_some_and(|&k| k >= key) {
                return Err("Wrong source key".into());
            }
            keys.push(key);
            for k in 0..3 {
                if word(&INPUT[FIRST_INDEX..], 3 * t + k) as usize >= VERTICES {
                    return Err("Index out of range".into());
                }
            }
        }
    }
    if keys.len() != TRIANGLES {
        return Err("Missing triangle".into());
    }
    Ok(keys)
}
fn upload(d: &DeviceRef, data: &[u8]) -> Buffer {
    d.new_buffer_with_data(
        data.as_ptr().cast(),
        data.len() as u64,
        MTLResourceOptions::StorageModeShared,
    )
}
fn target(d: &DeviceRef, format: MTLPixelFormat, w: u64, h: u64, readable: bool) -> Texture {
    let desc = TextureDescriptor::new();
    desc.set_texture_type(MTLTextureType::D2);
    desc.set_pixel_format(format);
    desc.set_width(w);
    desc.set_height(h);
    desc.set_storage_mode(MTLStorageMode::Private);
    let mut use_as = MTLTextureUsage::RenderTarget;
    if readable {
        use_as |= MTLTextureUsage::ShaderRead;
    }
    desc.set_usage(use_as);
    d.new_texture(&desc)
}
fn pipeline(d: &DeviceRef, lib: &LibraryRef, fs_name: &str) -> Run<RenderPipelineState> {
    let city = fs_name != "resolve_fs";
    let vs_name = if city { "city_vs" } else { "screen_vs" };
    let p = RenderPipelineDescriptor::new();
    p.set_label(fs_name);
    p.set_vertex_function(Some(&*lib.get_function(vs_name, None)?));
    p.set_fragment_function(Some(&*lib.get_function(fs_name, None)?));
    let colors: u64 = if fs_name == "record_fs" { 1 } else { 2 };
    for i in 0..colors {
        p.color_attachments()
            .object_at(i)
            .unwrap()
            .set_pixel_format(MTLPixelFormat::RGBA32Uint);
    }
    if city {
        use MTLVertexFormat::*;
        p.set_depth_attachment_pixel_format(MTLPixelFormat::Depth32Float);
        let vd = VertexDescriptor::new();
        let l = vd.layouts().object_at(0).unwrap();
        l.set_step_function(MTLVertexStepFunction::PerVertex);
        l.set_step_rate(1);
        l.set_stride(24);
        for (i, (fmt, offset)) in [(Float3, 0), (Char4, 12), (Float, 16), (Short2, 20)]
            .into_iter()
            .enumerate()
        {
            let a = vd.attributes().object_at(i as u64).unwrap();
            a.set_buffer_index(0);
            a.set_offset(offset);
            a.set_format(fmt);
        }
        p.set_vertex_descriptor(Some(vd));
    }
    Ok(d.new_render_pipeline_state(&p)
        .map_err(|e| format!("{fs_name} PSO: {e}"))?)
}
fn begin<'a>(
    cmd: &'a CommandBufferRef,
    a: &TextureRef,
    b: Option<&TextureRef>,
    z: Option<&TextureRef>,
) -> &'a RenderCommandEncoderRef {
    let pass = RenderPassDescriptor::new();
    for (i, tex) in [Some(a), b].into_iter().enumerate() {
        if let Some(t) = tex {
            let color = pass.color_attachments().object_at(i as u64).unwrap();
            color.set_texture(Some(t));
            color.set_load_action(MTLLoadAction::Clear);
            color.set_store_action(MTLStoreAction::Store);
            color.set_clear_color(MTLClearColor::new(0., 0., 0., 0.));
        }
    }
    if let Some(t) = z {
        let depth = pass.depth_attachment().unwrap();
        depth.set_texture(Some(t));
        depth.set_clear_depth(0.);
        depth.set_load_action(MTLLoadAction::Clear);
        depth.set_store_action(MTLStoreAction::Store);
    }
    let enc = cmd.new_render_command_encoder(pass);
    enc.set_cull_mode(MTLCullMode::None);
    enc.set_viewport(MTLViewport {
        originX: 0.,
        originY: 0.,
        width: a.width() as f64,
        height: a.height() as f64,
        znear: 0.,
        zfar: 1.,
    });
    let (x, y) = if z.is_some() { (X, Y) } else { (0, 0) };
    enc.set_scissor_rect(MTLScissorRect {
        x,
        y,
        width: WIDTH,
        height: HEIGHT,
    });
    enc
}
fn transfer(d: &DeviceRef, cmd: &CommandBufferRef, t: &TextureRef, bpp: u64) -> Buffer {
    let stride = WIDTH * bpp;
    let dst = d.new_buffer(stride * HEIGHT, MTLResourceOptions::StorageModeShared);
    let full = t.width() == FULL_W;
    let src = MTLOrigin {
        x: if full { X } else { 0 },
        y: if full { Y } else { 0 },
        z: 0,
    };
    let blit = cmd.new_blit_command_encoder();
    blit.copy_from_texture_to_buffer(
        t,
        0,
        0,
        src,
        MTLSize::new(WIDTH, HEIGHT, 1),
        &dst,
        0,
        stride,
        stride * HEIGHT,
        MTLBlitOption::None,
    );
    blit.end_encoding();
    dst
}
fn read_after_completion(b: &BufferRef) -> Vec<u8> {
    // All calls follow a successful synchronous wait. The shared buffer remains
    // alive for the full copy, and every byte has been filled by the prior blit.
    unsafe { std::slice::from_raw_parts(b.contents().cast::<u8>(), b.length() as usize) }.to_vec()
}
struct ResultSet {
    record: Vec<u8>,
    detail: Vec<u8>,
    depth: Vec<u8>,
}
impl ResultSet {
    fn check(&self, keys: &[u32]) -> Run<usize> {
        let mut count = 0;
        for i in 0..PIXELS {
            let key = word(&self.record, 4 * i);
            let z = f32::from_bits(word(&self.depth, i));
            if key == 0 {
                if z.to_bits() != 0 {
                    return Err(format!("Orphan depth, pixel {i}").into());
                }
            } else if keys.binary_search(&key).is_err() || !(0. < z && z <= 1.) {
                return Err(format!("Invalid key/depth at pixel {i}: {key:08x}, {z}").into());
            } else {
                count += 1;
            }
        }
        if count == 0 {
            return Err("No coverage, refusing empty comparison".into());
        }
        Ok(count)
    }
}
fn row(name: &str, a: &ResultSet, b: &ResultSet, compare_payload: bool) -> String {
    let mut n = [0usize; 8];
    for i in 0..PIXELS {
        let p = 4 * i;
        let (x, y) = (word(&a.record, p), word(&b.record, p));
        n[0] += ((x == 0) != (y == 0)) as usize;
        n[1] += (x != y) as usize;
        n[2] += (word(&a.depth, i) != word(&b.depth, i)) as usize;
        if compare_payload {
            n[3] += (a.record[16 * i + 4..16 * i + 16] != b.record[16 * i + 4..16 * i + 16]) as usize;
        }
        if !a.detail.is_empty() && !b.detail.is_empty() {
            for j in 0..4 {
                n[4 + j] += (word(&a.detail, p + j) != word(&b.detail, p + j)) as usize;
            }
        }
    }
    let mut line = name.to_string();
    for (j, value) in n.iter().enumerate() {
        line.push(',');
        if (j == 3 && !compare_payload) || (j >= 4 && (a.detail.is_empty() || b.detail.is_empty())) {
            continue;
        }
        line.push_str(&value.to_string());
    }
    line.push('\n');
    line
}
fn run(out: &Path, keys: &[u32]) -> Run<()> {
    let d = Device::system_default().ok_or("No Metal device")?;
    if !d.supports_shader_barycentric_coordinates() {
        return Err("No hardware barycentric coordinates".into());
    }
    let lib = d.new_library_with_source(SHADER, &CompileOptions::new())?;
    let direct = pipeline(&d, &lib, "direct_fs")?;
    let keep = pipeline(&d, &lib, "retain_fs")?;
    let record = pipeline(&d, &lib, "record_fs")?;
    let resolve = pipeline(&d, &lib, "resolve_fs")?;
    let queue = d.new_command_queue();
    let camera = upload(&d, &INPUT[32..128]);
    let vertices = upload(&d, &INPUT[FIRST_VERTEX..FIRST_INDEX]);
    let indices = upload(&d, &INPUT[FIRST_INDEX..FIRST_KEY]);
    let source_keys = upload(&d, &INPUT[FIRST_KEY..]);
    let z = DepthStencilDescriptor::new();
    z.set_depth_write_enabled(true);
    z.set_depth_compare_function(MTLCompareFunction::GreaterEqual);
    let test = d.new_depth_stencil_state(&z);
    let main0 = target(&d, MTLPixelFormat::RGBA32Uint, FULL_W, FULL_H, true);
    let main1 = target(&d, MTLPixelFormat::RGBA32Uint, FULL_W, FULL_H, false);
    let depth = target(&d, MTLPixelFormat::Depth32Float, FULL_W, FULL_H, false);
    let local0 = target(&d, MTLPixelFormat::RGBA32Uint, WIDTH, HEIGHT, false);
    let local1 = target(&d, MTLPixelFormat::RGBA32Uint, WIDTH, HEIGHT, false);
    let mut runs = String::from("step,arm,covered,record_fnv1a64,detail_fnv1a64,depth_fnv1a64\n");
    let mut results = Vec::new();
    let arms = ["direct0", "retain", "record16", "bc3", "bc2", "direct1"];
    for (step, name) in arms.into_iter().enumerate() {
        let cmd = queue.new_command_buffer();
        cmd.set_label(name);
        let screen = name == "bc3" || name == "bc2";
        let (a, b): (&TextureRef, Option<&TextureRef>) = if screen {
            (&local0, Some(&local1))
        } else if name == "record16" {
            (&main0, None)
        } else {
            (&main0, Some(&main1))
        };
        if screen {
            // The only color input is the one-attachment record16 pass.
            let e = begin(cmd, a, b, None);
            e.set_render_pipeline_state(&resolve);
            e.set_fragment_texture(0, Some(&main0));
            e.set_fragment_buffer(0, Some(&vertices), 0);
            e.set_fragment_buffer(1, Some(&camera), 0);
            e.set_fragment_buffer(2, Some(&source_keys), 0);
            let two = (name == "bc2") as u32;
            e.set_fragment_bytes(3, 4, (&two as *const u32).cast());
            e.set_fragment_buffer(4, Some(&indices), 0);
            e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
            e.end_encoding();
        } else {
            let e = begin(cmd, a, b, Some(&depth));
            let p = match name {
                "record16" => &record,
                "retain" => &keep,
                _ => &direct,
            };
            e.set_render_pipeline_state(p);
            e.set_depth_stencil_state(&test);
            e.set_vertex_buffer(0, Some(&vertices), 0);
            e.set_vertex_buffer(1, Some(&camera), 0);
            e.set_fragment_buffer(2, Some(&source_keys), 0);
            for draw in INPUT[128..FIRST_VERTEX].chunks_exact(16) {
                e.set_fragment_bytes(3, 16, draw.as_ptr().cast());
                e.draw_indexed_primitives(
                    MTLPrimitiveType::Triangle,
                    u64::from(word(draw, 1)) * 3,
                    MTLIndexType::UInt32,
                    &indices,
                    u64::from(word(draw, 0)) * 12,
                );
            }
            e.end_encoding();
        }
        let rr = transfer(&d, cmd, a, 16);
        let aa = b.map(|t| transfer(&d, cmd, t, 16));
        // For bc3/bc2 explicitly re-read the actual preserved record16 D32.
        let zz = transfer(&d, cmd, &depth, 4);
        cmd.commit();
        cmd.wait_until_completed();
        if cmd.status() != MTLCommandBufferStatus::Completed {
            return Err(format!("Command {name} ended with {:?}", cmd.status()).into());
        }
        let result = ResultSet {
            record: read_after_completion(&rr),
            detail: aa.as_ref().map(|buf| read_after_completion(buf)).unwrap_or_default(),
            depth: read_after_completion(&zz),
        };
        put(out, &format!("{name}.record.raw"), &result.record)?;
        if !result.detail.is_empty() {
            put(out, &format!("{name}.detail.raw"), &result.detail)?;
        }
        put(out, &format!("{name}.depth.raw"), &result.depth)?;
        let covered = result.check(keys)?;
        let extra = if result.detail.is_empty() {
            String::new()
        } else {
            format!("{:016x}", fnv(&result.detail))
        };
        runs.push_str(&format!(
            "{step},{name},{covered},{:016x},{extra},{:016x}\n",
            fnv(&result.record),
            fnv(&result.depth)
        ));
        println!("{name} completed, {covered} covered samples");
        results.push(result);
    }
    put(out, "runs.csv", runs.as_bytes())?;
    let mut csv =
        String::from("compare,coverage,source,d32,rgb_or_bary,raw_bits,rounded,branch,frag_or_estimated_z\n");
    for (name, i, j, compare_payload) in [
        ("direct1-direct0", 5, 0, true),
        ("retain-direct0", 1, 0, false),
        ("record16-retain", 2, 1, true),
        ("record16-direct0", 2, 0, false),
        ("bc3-direct0", 3, 0, true),
        ("bc2-direct0", 4, 0, true),
        ("bc2-bc3", 4, 3, true),
    ] {
        csv.push_str(&row(name, &results[i], &results[j], compare_payload));
    }
    put(out, "compare.csv", csv.as_bytes())?;
    print!("{csv}");
    let a = &results[0];
    let b = &results[5];
    let stable = a.record == b.record && a.detail == b.detail && a.depth == b.depth;
    let info=format!("device={}\ninput_fnv1a64={:016x}\nmetal_fnv1a64={:016x}\nviewport=1536x1081\ncrop=704,640,128,96\ndirect_repeat_stable={stable}\nfinish=readback_only\n",d.name(),fnv(INPUT),fnv(SHADER.as_bytes()));
    put(out, "complete.txt", info.as_bytes())?;
    if !stable {
        return Err("Direct raster repeated inconsistently; comparisons invalid".into());
    }
    Ok(())
}
fn main() -> Run<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.is_empty() || (args.len() == 1 && args[0] == "--no-x1") {
        println!("X1 disabled. Explicit usage: --x1 NEW_ABSOLUTE_ARC07_SUBDIRECTORY");
        return Ok(());
    }
    if args.len() != 2 || args[0] != "--x1" {
        return Err("Expected --x1 NEW_ABSOLUTE_ARC07_SUBDIRECTORY".into());
    }
    let out = PathBuf::from(&args[1]);
    if !out.is_absolute() || out.file_name().is_none() || out.exists() {
        return Err("Output must be a new absolute directory".into());
    }
    let parent = out.parent().ok_or("Missing output parent")?.canonicalize()?;
    if !parent.starts_with(Path::new(BASE).canonicalize()?) {
        return Err("Output parent must be inside the registered Arc07 directory".into());
    }
    let keys = check_input()?;
    fs::create_dir(&out)?;
    run(&out, &keys)
}
