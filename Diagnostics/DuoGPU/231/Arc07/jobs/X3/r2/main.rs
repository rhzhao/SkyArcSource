//! SkyArc Arc07 · X3 Round-2 Standalone Metal Host (Rust 2021, metal-rs 0.31.0, std + metal only)
//!
//! Compile (coordinator only, never run offline by sub-agent):
//!   bash tools/pso/setup.sh jobs/X3/r2/main.rs -o tmp/x3_r2_host
//!
//! Default-OFF safety contract (per D/maclab/round2.md):
//!   - Without `--enable-x3-r2`, exits 0 immediately without touching GPU or disk.
//!   - Requires `--out <ABSOLUTE_NEW_DIR>` that does NOT exist yet; never overwrites.
//!   - Timing reps (`role=time`) execute with ZERO readback & ZERO audit writes.
//!   - Readback & verification (`role=read`) run separately and dump raw + CSV + JSON.
//!   - Scope: Phase-1 X3 fixed cost (classify + prefix sum + compact + indirect dispatch +
//!     noop passthrough writeback) vs direct 1-pass passthrough on X1/sample.npz 128x96 proxy.
//!     NEVER represents full frozen F shading or iPhone A20 Pro performance.

use metal::*;
use std::env;
use std::ffi::c_void;
use std::fs;
use std::io::Write;
use std::mem::size_of;
use std::path::{Path, PathBuf};
use std::time::Instant;

const WIDTH: usize = 128;
const HEIGHT: usize = 96;
const PIXELS: usize = WIDTH * HEIGHT;
const NUM_BUCKETS: usize = 6;
const OPAQUE_BUCKETS: usize = 5;
const SHADE_TG_SIZE: u64 = 64;

const DEFAULT_FIXTURE_DIR: &str =
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/X3/r2/fixture";
const DEFAULT_METAL_PATH: &str =
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/X3/r2/x3_r2.metal";

#[allow(dead_code)]
#[repr(C)]
#[derive(Clone, Copy)]
struct X3R2Globals {
    width: u32,
    height: u32,
    scene_gen: u32,
    stamped_scene_gen: u32,
    queue_capacity: u32,
    flags: u32,
    _pad0: u32,
    _pad1: u32,
}

#[allow(dead_code)]
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct X3R2QueueHeader {
    bucket_atomics: [u32; NUM_BUCKETS],
    bucket_final_counts: [u32; NUM_BUCKETS],
    bucket_offsets: [u32; NUM_BUCKETS],
    total_enqueued: u32,
    overflow_flag: u32,
    stamped_scene_gen: u32,
    fallback_to_f: u32,
    audit_written_pixels: u32,
    audit_excluded_pixels: u32,
}

#[allow(dead_code)]
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct X3R2IndirectArgs {
    threadgroups_per_grid: [u32; 3],
}

#[allow(dead_code)]
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct X3R2WorkItem {
    packed_xy: u32,
    vis_id: u32,
}

struct Cli {
    enabled: bool,
    out_dir: Option<PathBuf>,
    fixture_dir: PathBuf,
    metal_path: PathBuf,
    warm: usize,
    reps: usize,
}

fn parse_cli() -> Result<Cli, String> {
    let mut cli = Cli {
        enabled: false,
        out_dir: None,
        fixture_dir: PathBuf::from(DEFAULT_FIXTURE_DIR),
        metal_path: PathBuf::from(DEFAULT_METAL_PATH),
        warm: 2,
        reps: 8,
    };
    let args: Vec<String> = env::args().skip(1).collect();
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--enable-x3-r2" => {
                cli.enabled = true;
                i += 1;
            }
            "--out" => {
                i += 1;
                let v = args.get(i).ok_or("--out requires an absolute path")?;
                cli.out_dir = Some(PathBuf::from(v));
                i += 1;
            }
            "--fixture" => {
                i += 1;
                let v = args.get(i).ok_or("--fixture requires a directory path")?;
                cli.fixture_dir = PathBuf::from(v);
                i += 1;
            }
            "--metal" => {
                i += 1;
                let v = args.get(i).ok_or("--metal requires a .metal file path")?;
                cli.metal_path = PathBuf::from(v);
                i += 1;
            }
            "--warm" => {
                i += 1;
                let v = args.get(i).ok_or("--warm requires integer")?;
                cli.warm = v.parse::<usize>().map_err(|e| format!("bad --warm: {e}"))?;
                i += 1;
            }
            "--reps" => {
                i += 1;
                let v = args.get(i).ok_or("--reps requires integer")?;
                cli.reps = v.parse::<usize>().map_err(|e| format!("bad --reps: {e}"))?;
                i += 1;
            }
            "-h" | "--help" => {
                cli.enabled = false;
                return Ok(cli);
            }
            other => return Err(format!("unknown argument: {other}")),
        }
    }
    Ok(cli)
}

// Pure-std SHA-256 (FIPS 180-4) so every dumped artifact has a verifiable digest with zero extra crates.
fn sha256_hex(data: &[u8]) -> String {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4,
        0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe,
        0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
        0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
        0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
        0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
        0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab,
        0x5be0cd19,
    ];
    let bit_len = (data.len() as u64) * 8;
    let mut msg = Vec::with_capacity(((data.len() + 9 + 63) / 64) * 64);
    msg.extend_from_slice(data);
    msg.push(0x80);
    while (msg.len() % 64) != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bit_len.to_be_bytes());

    for chunk in msg.chunks_exact(64) {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([
                chunk[i * 4],
                chunk[i * 4 + 1],
                chunk[i * 4 + 2],
                chunk[i * 4 + 3],
            ]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }
        let mut a = h[0];
        let mut b = h[1];
        let mut c = h[2];
        let mut d = h[3];
        let mut e = h[4];
        let mut f = h[5];
        let mut g = h[6];
        let mut hh = h[7];
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let t1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
        h[5] = h[5].wrapping_add(f);
        h[6] = h[6].wrapping_add(g);
        h[7] = h[7].wrapping_add(hh);
    }
    let mut out = String::with_capacity(64);
    for word in h {
        out.push_str(&format!("{word:08x}"));
    }
    out
}

fn read_exact_bytes(path: &Path, expected_len: usize) -> Result<Vec<u8>, String> {
    let bytes = fs::read(path).map_err(|e| format!("failed reading {}: {e}", path.display()))?;
    if bytes.len() != expected_len {
        return Err(format!(
            "{}: expected {expected_len} bytes, got {}",
            path.display(),
            bytes.len()
        ));
    }
    Ok(bytes)
}

fn make_tex_2d(
    d: &DeviceRef,
    fmt: MTLPixelFormat,
    usage: MTLTextureUsage,
    init_bytes: Option<&[u8]>,
    bytes_per_pixel: usize,
) -> Texture {
    let td = TextureDescriptor::new();
    td.set_texture_type(MTLTextureType::D2);
    td.set_pixel_format(fmt);
    td.set_width(WIDTH as u64);
    td.set_height(HEIGHT as u64);
    td.set_storage_mode(MTLStorageMode::Shared);
    td.set_usage(usage);
    let tex = d.new_texture(&td);
    if let Some(bytes) = init_bytes {
        tex.replace_region(
            MTLRegion::new_2d(0, 0, WIDTH as u64, HEIGHT as u64),
            0,
            bytes.as_ptr().cast(),
            (WIDTH * bytes_per_pixel) as u64,
        );
    }
    tex
}

fn make_fc(enabled: bool, bucket_id: u32, audit: bool) -> FunctionConstantValues {
    let fc = FunctionConstantValues::new();
    fc.set_constant_value_at_index((&enabled as *const bool).cast(), MTLDataType::Bool, 0);
    fc.set_constant_value_at_index((&bucket_id as *const u32).cast(), MTLDataType::UInt, 1);
    fc.set_constant_value_at_index((&audit as *const bool).cast(), MTLDataType::Bool, 2);
    fc
}

fn build_pso(
    d: &DeviceRef,
    lib: &LibraryRef,
    name: &str,
    fc: Option<FunctionConstantValues>,
) -> Result<ComputePipelineState, String> {
    let fun = lib.get_function(name, fc)?;
    d.new_compute_pipeline_state_with_function(&fun)
}

struct Pipelines {
    clear_poison: ComputePipelineState,
    direct_time: ComputePipelineState,
    direct_read: ComputePipelineState,
    classify: ComputePipelineState,
    prefix: ComputePipelineState,
    compact: ComputePipelineState,
    noop_time: Vec<ComputePipelineState>,
    noop_read: Vec<ComputePipelineState>,
}

struct BuffersAndTextures {
    vis_id_tex: Texture,
    raw_w_tex: Texture,
    neg_raw_w_tex: Texture,
    src_rgba_tex: Texture,
    poison_rgba_tex: Texture,
    bucket_tex: Texture,
    dst_rgba_tex: Texture,
    hdr_buf: Buffer,
    indirect_buf: Buffer,
    worklist_buf: Buffer,
    write_count_buf: Buffer,
    audit_total_buf: Buffer,
}

fn encode_clear(
    cmd: &CommandBufferRef,
    p: &Pipelines,
    r: &BuffersAndTextures,
    g: &X3R2Globals,
) {
    let enc = cmd.new_compute_command_encoder();
    enc.set_compute_pipeline_state(&p.clear_poison);
    enc.set_texture(0, Some(&r.poison_rgba_tex));
    enc.set_texture(1, Some(&r.dst_rgba_tex));
    enc.set_bytes(0, size_of::<X3R2Globals>() as u64, (g as *const X3R2Globals).cast());
    enc.set_buffer(1, Some(&r.hdr_buf), 0);
    enc.set_buffer(2, Some(&r.write_count_buf), 0);
    enc.dispatch_thread_groups(
        MTLSize::new(((WIDTH as u64) + 7) / 8, ((HEIGHT as u64) + 7) / 8, 1),
        MTLSize::new(8, 8, 1),
    );
    enc.end_encoding();
}

fn encode_direct_pass(
    cmd: &CommandBufferRef,
    p: &Pipelines,
    r: &BuffersAndTextures,
    g: &X3R2Globals,
    raw_tex: &TextureRef,
    audit: bool,
) {
    let enc = cmd.new_compute_command_encoder();
    enc.set_compute_pipeline_state(if audit { &p.direct_read } else { &p.direct_time });
    enc.set_texture(0, Some(&r.vis_id_tex));
    enc.set_texture(1, Some(raw_tex));
    enc.set_texture(2, Some(&r.src_rgba_tex));
    enc.set_texture(3, Some(&r.dst_rgba_tex));
    enc.set_bytes(0, size_of::<X3R2Globals>() as u64, (g as *const X3R2Globals).cast());
    enc.set_buffer(1, Some(&r.write_count_buf), 0);
    enc.dispatch_thread_groups(
        MTLSize::new(((WIDTH as u64) + 7) / 8, ((HEIGHT as u64) + 7) / 8, 1),
        MTLSize::new(8, 8, 1),
    );
    enc.end_encoding();
}

fn encode_x3_noop_pipeline(
    cmd: &CommandBufferRef,
    p: &Pipelines,
    r: &BuffersAndTextures,
    g: &X3R2Globals,
    raw_tex: &TextureRef,
    audit: bool,
) {
    let g_ptr: *const c_void = (g as *const X3R2Globals).cast();
    let g_len = size_of::<X3R2Globals>() as u64;
    let grid_2d = MTLSize::new(((WIDTH as u64) + 7) / 8, ((HEIGHT as u64) + 7) / 8, 1);
    let tg_2d = MTLSize::new(8, 8, 1);

    // Stage 0: Classify & Count
    {
        let enc = cmd.new_compute_command_encoder();
        enc.set_compute_pipeline_state(&p.classify);
        enc.set_texture(0, Some(&r.vis_id_tex));
        enc.set_texture(1, Some(raw_tex));
        enc.set_texture(2, Some(&r.bucket_tex));
        enc.set_bytes(0, g_len, g_ptr);
        enc.set_buffer(1, Some(&r.hdr_buf), 0);
        enc.dispatch_thread_groups(grid_2d, tg_2d);
        enc.end_encoding();
    }
    // Stage 1: Exclusive Prefix Sum & Indirect Dispatch Args
    {
        let enc = cmd.new_compute_command_encoder();
        enc.set_compute_pipeline_state(&p.prefix);
        enc.set_bytes(0, g_len, g_ptr);
        enc.set_buffer(1, Some(&r.hdr_buf), 0);
        enc.set_buffer(2, Some(&r.indirect_buf), 0);
        enc.dispatch_thread_groups(MTLSize::new(1, 1, 1), MTLSize::new(1, 1, 1));
        enc.end_encoding();
    }
    // Stage 2: Two-Level Stream Compaction
    {
        let enc = cmd.new_compute_command_encoder();
        enc.set_compute_pipeline_state(&p.compact);
        enc.set_texture(0, Some(&r.vis_id_tex));
        enc.set_texture(1, Some(&r.bucket_tex));
        enc.set_bytes(0, g_len, g_ptr);
        enc.set_buffer(1, Some(&r.hdr_buf), 0);
        enc.set_buffer(2, Some(&r.worklist_buf), 0);
        enc.dispatch_thread_groups(grid_2d, tg_2d);
        enc.end_encoding();
    }
    // Stage 3: Indirect Per-Bucket Noop Passthrough Writeback (Opaque buckets 0..4 only)
    {
        let enc = cmd.new_compute_command_encoder();
        enc.set_texture(0, Some(&r.src_rgba_tex));
        enc.set_texture(1, Some(&r.dst_rgba_tex));
        enc.set_bytes(0, g_len, g_ptr);
        enc.set_buffer(1, Some(&r.hdr_buf), 0);
        enc.set_buffer(2, Some(&r.worklist_buf), 0);
        enc.set_buffer(3, Some(&r.write_count_buf), 0);
        enc.set_buffer(4, Some(&r.audit_total_buf), 0);
        let psos = if audit { &p.noop_read } else { &p.noop_time };
        for b in 0..OPAQUE_BUCKETS {
            enc.set_compute_pipeline_state(&psos[b]);
            let off = (b * size_of::<X3R2IndirectArgs>()) as u64;
            enc.dispatch_thread_groups_indirect(
                &r.indirect_buf,
                off,
                MTLSize::new(SHADE_TG_SIZE, 1, 1),
            );
        }
        enc.end_encoding();
    }
}

fn readback_rgba(tex: &TextureRef) -> Vec<u8> {
    let mut out = vec![0u8; PIXELS * 4];
    tex.get_bytes(
        out.as_mut_ptr().cast(),
        (WIDTH * 4) as u64,
        MTLRegion::new_2d(0, 0, WIDTH as u64, HEIGHT as u64),
        0,
    );
    out
}

fn readback_struct<T: Copy>(buf: &BufferRef) -> T {
    unsafe { *(buf.contents() as *const T) }
}

fn readback_slice<T: Copy>(buf: &BufferRef, count: usize) -> Vec<T> {
    if count == 0 {
        return Vec::new();
    }
    unsafe { std::slice::from_raw_parts(buf.contents() as *const T, count).to_vec() }
}

fn run_cmd_and_time(q: &CommandQueueRef, encode_fn: impl FnOnce(&CommandBufferRef)) -> Result<f64, String> {
    let cmd = q.new_command_buffer();
    encode_fn(cmd);
    let t0 = Instant::now();
    cmd.commit();
    cmd.wait_until_completed();
    let ms = t0.elapsed().as_secs_f64() * 1000.0;
    if cmd.status() != MTLCommandBufferStatus::Completed {
        return Err(format!("command buffer failed with status {:?}", cmd.status()));
    }
    Ok(ms)
}

fn median_f64(vals: &[f64]) -> f64 {
    if vals.is_empty() {
        return 0.0;
    }
    let mut s = vals.to_vec();
    s.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let n = s.len();
    if n % 2 == 1 {
        s[n / 2]
    } else {
        0.5 * (s[n / 2 - 1] + s[n / 2])
    }
}

fn main() -> Result<(), String> {
    let cli = parse_cli()?;
    if !cli.enabled {
        println!(
            "X3_R2_DEFAULT_OFF: pass --enable-x3-r2 --out <ABSOLUTE_NEW_DIR> [--fixture DIR] [--metal FILE] [--warm N] [--reps N]"
        );
        return Ok(());
    }
    let out_dir = cli
        .out_dir
        .ok_or("--enable-x3-r2 requires --out <ABSOLUTE_NEW_DIR>")?;
    if !out_dir.is_absolute() {
        return Err(format!("--out must be an absolute path, got {}", out_dir.display()));
    }
    if out_dir.exists() {
        return Err(format!(
            "--out directory already exists (refusing to overwrite): {}",
            out_dir.display()
        ));
    }
    fs::create_dir(&out_dir).map_err(|e| format!("failed creating {}: {e}", out_dir.display()))?;

    // Load binary fixtures exported by export_fixture.py
    let vis_bytes = read_exact_bytes(&cli.fixture_dir.join("vis_id.u32"), PIXELS * 4)?;
    let raw_bytes = read_exact_bytes(&cli.fixture_dir.join("raw_paint_w.f32"), PIXELS * 4)?;
    let neg_raw_bytes =
        read_exact_bytes(&cli.fixture_dir.join("neg_excluded_raw.f32"), PIXELS * 4)?;
    let proxy_rgba = read_exact_bytes(&cli.fixture_dir.join("proxy_rgba.u8"), PIXELS * 4)?;
    let poison_rgba = read_exact_bytes(&cli.fixture_dir.join("poison_rgba.u8"), PIXELS * 4)?;
    let expected_bucket = read_exact_bytes(&cli.fixture_dir.join("expected_bucket.u8"), PIXELS)?;
    let neg_expected_bucket =
        read_exact_bytes(&cli.fixture_dir.join("neg_expected_bucket.u8"), PIXELS)?;

    let metal_src = fs::read_to_string(&cli.metal_path)
        .map_err(|e| format!("failed reading {}: {e}", cli.metal_path.display()))?;
    let metal_sha = sha256_hex(metal_src.as_bytes());

    let device = Device::system_default().ok_or("no Metal system default device")?;
    let queue = device.new_command_queue();

    // Compile MSL with fast-math DISABLED so IEEE float32 rint & equality predicates match CPU/F
    let opt = CompileOptions::new();
    opt.set_fast_math_enabled(false);
    let lib = device.new_library_with_source(&metal_src, &opt)?;

    let mut noop_time = Vec::with_capacity(OPAQUE_BUCKETS);
    let mut noop_read = Vec::with_capacity(OPAQUE_BUCKETS);
    for b in 0..OPAQUE_BUCKETS {
        noop_time.push(build_pso(&device, &lib, "x3_r2_noop_writeback", Some(make_fc(true, b as u32, false)))?);
        noop_read.push(build_pso(&device, &lib, "x3_r2_noop_writeback", Some(make_fc(true, b as u32, true)))?);
    }
    let pipes = Pipelines {
        clear_poison: build_pso(&device, &lib, "x3_r2_clear_poison", None)?,
        direct_time: build_pso(&device, &lib, "x3_r2_direct_copy", Some(make_fc(true, 0, false)))?,
        direct_read: build_pso(&device, &lib, "x3_r2_direct_copy", Some(make_fc(true, 0, true)))?,
        classify: build_pso(&device, &lib, "x3_r2_classify_and_count", Some(make_fc(true, 0, false)))?,
        prefix: build_pso(&device, &lib, "x3_r2_prefix_sum_and_indirect", Some(make_fc(true, 0, false)))?,
        compact: build_pso(&device, &lib, "x3_r2_compact_worklist", None)?,
        noop_time,
        noop_read,
    };

    let res = BuffersAndTextures {
        vis_id_tex: make_tex_2d(&device, MTLPixelFormat::R32Uint, MTLTextureUsage::ShaderRead, Some(&vis_bytes), 4),
        raw_w_tex: make_tex_2d(&device, MTLPixelFormat::R32Float, MTLTextureUsage::ShaderRead, Some(&raw_bytes), 4),
        neg_raw_w_tex: make_tex_2d(&device, MTLPixelFormat::R32Float, MTLTextureUsage::ShaderRead, Some(&neg_raw_bytes), 4),
        src_rgba_tex: make_tex_2d(&device, MTLPixelFormat::RGBA8Unorm, MTLTextureUsage::ShaderRead, Some(&proxy_rgba), 4),
        poison_rgba_tex: make_tex_2d(&device, MTLPixelFormat::RGBA8Unorm, MTLTextureUsage::ShaderRead, Some(&poison_rgba), 4),
        bucket_tex: make_tex_2d(&device, MTLPixelFormat::R8Uint, MTLTextureUsage::ShaderRead | MTLTextureUsage::ShaderWrite, None, 1),
        dst_rgba_tex: make_tex_2d(&device, MTLPixelFormat::RGBA8Unorm, MTLTextureUsage::ShaderRead | MTLTextureUsage::ShaderWrite, Some(&poison_rgba), 4),
        hdr_buf: device.new_buffer(size_of::<X3R2QueueHeader>() as u64, MTLResourceOptions::StorageModeShared),
        indirect_buf: device.new_buffer((NUM_BUCKETS * size_of::<X3R2IndirectArgs>()) as u64, MTLResourceOptions::StorageModeShared),
        worklist_buf: device.new_buffer((PIXELS * size_of::<X3R2WorkItem>()) as u64, MTLResourceOptions::StorageModeShared),
        write_count_buf: device.new_buffer((PIXELS * size_of::<u32>()) as u64, MTLResourceOptions::StorageModeShared),
        audit_total_buf: device.new_buffer(size_of::<u32>() as u64, MTLResourceOptions::StorageModeShared),
    };

    let g_ok = X3R2Globals {
        width: WIDTH as u32,
        height: HEIGHT as u32,
        scene_gen: 1,
        stamped_scene_gen: 1,
        queue_capacity: PIXELS as u32,
        flags: 0xF,
        _pad0: 0,
        _pad1: 0,
    };

    let mut csv = fs::File::create(out_dir.join("observed.csv"))
        .map_err(|e| format!("failed creating observed.csv: {e}"))?;
    writeln!(csv, "arm,rep,role,host_cmd_complete_ms,fallback_to_f,total_enqueued,audit_written").map_err(|e| e.to_string())?;

    // ------------------------------------------------------------------------
    // Phase A: Timing passes (ZERO readback, ZERO audit writes; F/X3/F order)
    // ------------------------------------------------------------------------
    let mut direct_a_ms = Vec::new();
    let mut x3_noop_ms = Vec::new();
    let mut direct_b_ms = Vec::new();

    for rep in 0..(cli.warm + cli.reps) {
        let role = if rep < cli.warm { "warm" } else { "time" };

        let ms_da = run_cmd_and_time(&queue, |cmd| {
            encode_clear(cmd, &pipes, &res, &g_ok);
            encode_direct_pass(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        writeln!(csv, "direct_a,{rep},{role},{ms_da:.6},0,0,0").map_err(|e| e.to_string())?;

        let ms_x3 = run_cmd_and_time(&queue, |cmd| {
            encode_clear(cmd, &pipes, &res, &g_ok);
            encode_x3_noop_pipeline(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        writeln!(csv, "x3_noop,{rep},{role},{ms_x3:.6},0,0,0").map_err(|e| e.to_string())?;

        let ms_db = run_cmd_and_time(&queue, |cmd| {
            encode_clear(cmd, &pipes, &res, &g_ok);
            encode_direct_pass(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        writeln!(csv, "direct_b,{rep},{role},{ms_db:.6},0,0,0").map_err(|e| e.to_string())?;

        if rep >= cli.warm {
            direct_a_ms.push(ms_da);
            x3_noop_ms.push(ms_x3);
            direct_b_ms.push(ms_db);
        }
    }

    // ------------------------------------------------------------------------
    // Phase B: Dedicated Readback & Verification Passes (Excluded from timing)
    // ------------------------------------------------------------------------
    // 1) Direct readback
    let direct_read_ms = run_cmd_and_time(&queue, |cmd| {
        encode_clear(cmd, &pipes, &res, &g_ok);
        encode_direct_pass(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, true);
    })?;
    let direct_rgba = readback_rgba(&res.dst_rgba_tex);
    fs::write(out_dir.join("direct_rgba.raw"), &direct_rgba).map_err(|e| e.to_string())?;
    writeln!(csv, "direct_read,0,read,{direct_read_ms:.6},0,0,0").map_err(|e| e.to_string())?;

    // 2) X3 noop readback (zero audit_total_buf before dispatch)
    unsafe { *(res.audit_total_buf.contents() as *mut u32) = 0; }
    let x3_read_ms = run_cmd_and_time(&queue, |cmd| {
        encode_clear(cmd, &pipes, &res, &g_ok);
        encode_x3_noop_pipeline(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, true);
    })?;
    let x3_rgba = readback_rgba(&res.dst_rgba_tex);
    let x3_hdr: X3R2QueueHeader = readback_struct(&res.hdr_buf);
    let x3_indirect: Vec<X3R2IndirectArgs> = readback_slice(&res.indirect_buf, NUM_BUCKETS);
    let x3_wcnt: Vec<u32> = readback_slice(&res.write_count_buf, PIXELS);
    let x3_audit_total: u32 = readback_struct(&res.audit_total_buf);
    let x3_worklist: Vec<X3R2WorkItem> = readback_slice(&res.worklist_buf, x3_hdr.total_enqueued as usize);

    fs::write(out_dir.join("x3_noop_rgba.raw"), &x3_rgba).map_err(|e| e.to_string())?;
    let wl_bytes: &[u8] = if x3_worklist.is_empty() {
        &[]
    } else {
        unsafe {
            std::slice::from_raw_parts(
                x3_worklist.as_ptr() as *const u8,
                x3_worklist.len() * size_of::<X3R2WorkItem>(),
            )
        }
    };
    fs::write(out_dir.join("x3_worklist.raw"), wl_bytes).map_err(|e| e.to_string())?;
    let wc_bytes: &[u8] = unsafe {
        std::slice::from_raw_parts(x3_wcnt.as_ptr() as *const u8, x3_wcnt.len() * size_of::<u32>())
    };
    fs::write(out_dir.join("x3_write_count.raw"), wc_bytes).map_err(|e| e.to_string())?;
    writeln!(
        csv,
        "x3_noop_read,0,read,{x3_read_ms:.6},{},{},{}",
        x3_hdr.fallback_to_f, x3_hdr.total_enqueued, x3_audit_total
    )
    .map_err(|e| e.to_string())?;

    // Verify worklist integrity: every item lands in its exact bucket, matches vis_id, zero duplicates
    let mut wl_bad_items = 0usize;
    let mut wl_seen = vec![0u8; PIXELS];
    for b in 0..OPAQUE_BUCKETS {
        let off = x3_hdr.bucket_offsets[b] as usize;
        let cnt = x3_hdr.bucket_final_counts[b] as usize;
        if off + cnt > x3_worklist.len() {
            wl_bad_items += cnt;
            continue;
        }
        for item in &x3_worklist[off..off + cnt] {
            let x = (item.packed_xy & 0xFFFF) as usize;
            let y = (item.packed_xy >> 16) as usize;
            if x >= WIDTH || y >= HEIGHT {
                wl_bad_items += 1;
                continue;
            }
            let px = y * WIDTH + x;
            let exp_vis = u32::from_le_bytes([
                vis_bytes[px * 4],
                vis_bytes[px * 4 + 1],
                vis_bytes[px * 4 + 2],
                vis_bytes[px * 4 + 3],
            ]);
            if expected_bucket[px] != b as u8 || item.vis_id != exp_vis || wl_seen[px] != 0 {
                wl_bad_items += 1;
            }
            wl_seen[px] = 1;
        }
    }

    // Check parity & exact-once writeback on X3 noop
    let mut live_mismatch = 0usize;
    let mut bg_mismatch = 0usize;
    let mut wcnt_mismatch = 0usize;
    for px in 0..PIXELS {
        let b = expected_bucket[px];
        let o = px * 4;
        if b < OPAQUE_BUCKETS as u8 {
            if x3_rgba[o..o + 4] != proxy_rgba[o..o + 4] {
                live_mismatch += 1;
            }
            if x3_wcnt[px] != 1 {
                wcnt_mismatch += 1;
            }
        } else {
            if x3_rgba[o..o + 4] != poison_rgba[o..o + 4] {
                bg_mismatch += 1;
            }
            if x3_wcnt[px] != 0 {
                wcnt_mismatch += 1;
            }
        }
    }
    let x3_eq_direct = x3_rgba == direct_rgba;

    // 3) Negative control: stale scene_gen (stamped=1 != cur=2)
    let g_stale = X3R2Globals { scene_gen: 2, stamped_scene_gen: 1, ..g_ok };
    unsafe { *(res.audit_total_buf.contents() as *mut u32) = 0; }
    let stale_ms = run_cmd_and_time(&queue, |cmd| {
        encode_clear(cmd, &pipes, &res, &g_stale);
        encode_x3_noop_pipeline(cmd, &pipes, &res, &g_stale, &res.raw_w_tex, true);
    })?;
    let stale_rgba = readback_rgba(&res.dst_rgba_tex);
    let stale_hdr: X3R2QueueHeader = readback_struct(&res.hdr_buf);
    let stale_ind: Vec<X3R2IndirectArgs> = readback_slice(&res.indirect_buf, NUM_BUCKETS);
    let stale_audit: u32 = readback_struct(&res.audit_total_buf);
    fs::write(out_dir.join("neg_stale_rgba.raw"), &stale_rgba).map_err(|e| e.to_string())?;
    let stale_tgs_sum: u32 = stale_ind.iter().map(|a| a.threadgroups_per_grid[0]).sum();
    let stale_ok = stale_hdr.fallback_to_f == 1 && stale_tgs_sum == 0 && stale_audit == 0 && stale_rgba == poison_rgba;
    writeln!(csv, "neg_stale_gen,0,read,{stale_ms:.6},{},{},{stale_audit}", stale_hdr.fallback_to_f, stale_hdr.total_enqueued).map_err(|e| e.to_string())?;

    // 4) Negative control: queue capacity overflow (cap=4890 < 9781)
    let g_ovf = X3R2Globals { queue_capacity: 4890, ..g_ok };
    unsafe { *(res.audit_total_buf.contents() as *mut u32) = 0; }
    let ovf_ms = run_cmd_and_time(&queue, |cmd| {
        encode_clear(cmd, &pipes, &res, &g_ovf);
        encode_x3_noop_pipeline(cmd, &pipes, &res, &g_ovf, &res.raw_w_tex, true);
    })?;
    let ovf_rgba = readback_rgba(&res.dst_rgba_tex);
    let ovf_hdr: X3R2QueueHeader = readback_struct(&res.hdr_buf);
    let ovf_ind: Vec<X3R2IndirectArgs> = readback_slice(&res.indirect_buf, NUM_BUCKETS);
    let ovf_audit: u32 = readback_struct(&res.audit_total_buf);
    fs::write(out_dir.join("neg_overflow_rgba.raw"), &ovf_rgba).map_err(|e| e.to_string())?;
    let ovf_tgs_sum: u32 = ovf_ind.iter().map(|a| a.threadgroups_per_grid[0]).sum();
    let ovf_ok = ovf_hdr.fallback_to_f == 1 && ovf_hdr.overflow_flag == 1 && ovf_tgs_sum == 0 && ovf_audit == 0 && ovf_rgba == poison_rgba;
    writeln!(csv, "neg_overflow,0,read,{ovf_ms:.6},{},{},{ovf_audit}", ovf_hdr.fallback_to_f, ovf_hdr.total_enqueued).map_err(|e| e.to_string())?;

    // 5) Negative control: excluded HW-RT materials (256 injected pixels in B5)
    unsafe { *(res.audit_total_buf.contents() as *mut u32) = 0; }
    let excl_ms = run_cmd_and_time(&queue, |cmd| {
        encode_clear(cmd, &pipes, &res, &g_ok);
        encode_x3_noop_pipeline(cmd, &pipes, &res, &g_ok, &res.neg_raw_w_tex, true);
    })?;
    let excl_rgba = readback_rgba(&res.dst_rgba_tex);
    let excl_hdr: X3R2QueueHeader = readback_struct(&res.hdr_buf);
    let excl_wcnt: Vec<u32> = readback_slice(&res.write_count_buf, PIXELS);
    let excl_audit: u32 = readback_struct(&res.audit_total_buf);
    fs::write(out_dir.join("neg_excluded_rgba.raw"), &excl_rgba).map_err(|e| e.to_string())?;
    let mut excl_overwrites = 0usize;
    for px in 0..PIXELS {
        if neg_expected_bucket[px] == OPAQUE_BUCKETS as u8 {
            let o = px * 4;
            if excl_rgba[o..o + 4] != poison_rgba[o..o + 4] || excl_wcnt[px] != 0 {
                excl_overwrites += 1;
            }
        }
    }
    let excl_ok = excl_hdr.fallback_to_f == 0 && excl_hdr.bucket_final_counts[5] == 256 && excl_overwrites == 0;
    writeln!(csv, "neg_excluded_rt,0,read,{excl_ms:.6},{},{},{excl_audit}", excl_hdr.fallback_to_f, excl_hdr.total_enqueued).map_err(|e| e.to_string())?;

    // Write structured summary.json (pure std formatting)
    let ind_tgs: Vec<u32> = x3_indirect.iter().map(|a| a.threadgroups_per_grid[0]).collect();
    let summary_json = format!(
        "{{\n\
         \x20 \"device\": \"{}\",\n\
         \x20 \"scope\": \"X3_R2_PHASE1_FIXED_COST_MICROBENCH_NOT_FULL_F_OR_IPHONE\",\n\
         \x20 \"metal_source_sha256\": \"{metal_sha}\",\n\
         \x20 \"fast_math_enabled\": false,\n\
         \x20 \"resolution\": [{}, {}],\n\
         \x20 \"timing_no_readback_host_cmd_complete_ms\": {{\n\
         \x20   \"warm_reps\": {},\n\
         \x20   \"measured_reps\": {},\n\
         \x20   \"direct_a_median_ms\": {:.6},\n\
         \x20   \"x3_noop_median_ms\": {:.6},\n\
         \x20   \"direct_b_median_ms\": {:.6}\n\
         \x20 }},\n\
         \x20 \"x3_noop_readback\": {{\n\
         \x20   \"bucket_final_counts\": {:?},\n\
         \x20   \"bucket_offsets\": {:?},\n\
         \x20   \"indirect_tgs_64\": {:?},\n\
         \x20   \"total_enqueued\": {},\n\
         \x20   \"audit_written_pixels\": {},\n\
         \x20   \"x3_rgba_equals_direct_rgba\": {},\n\
         \x20   \"live_mismatches_vs_proxy\": {},\n\
         \x20   \"bg_poison_mismatches\": {},\n\
         \x20   \"write_count_mismatches\": {},\n\
         \x20   \"worklist_bad_items\": {},\n\
         \x20   \"direct_rgba_sha256\": \"{}\",\n\
         \x20   \"x3_noop_rgba_sha256\": \"{}\"\n\
         \x20 }},\n\
         \x20 \"negative_controls\": {{\n\
         \x20   \"stale_scene_gen_pass\": {},\n\
         \x20   \"queue_overflow_pass\": {},\n\
         \x20   \"excluded_rt_b5_count\": {},\n\
         \x20   \"excluded_rt_overwrites\": {},\n\
         \x20   \"excluded_rt_pass\": {}\n\
         \x20 }}\n\
         }}\n",
        device.name(),
        WIDTH,
        HEIGHT,
        cli.warm,
        cli.reps,
        median_f64(&direct_a_ms),
        median_f64(&x3_noop_ms),
        median_f64(&direct_b_ms),
        x3_hdr.bucket_final_counts,
        x3_hdr.bucket_offsets,
        ind_tgs,
        x3_hdr.total_enqueued,
        x3_audit_total,
        x3_eq_direct,
        live_mismatch,
        bg_mismatch,
        wcnt_mismatch,
        wl_bad_items,
        sha256_hex(&direct_rgba),
        sha256_hex(&x3_rgba),
        stale_ok,
        ovf_ok,
        excl_hdr.bucket_final_counts[5],
        excl_overwrites,
        excl_ok,
    );
    fs::write(out_dir.join("summary.json"), &summary_json).map_err(|e| e.to_string())?;

    println!(
        "[X3_R2 DONE] dev={} x3==direct:{} live_err={} bg_err={} wcnt_err={} wl_err={} neg(stale={},ovf={},excl={}) out={}",
        device.name(),
        x3_eq_direct,
        live_mismatch,
        bg_mismatch,
        wcnt_mismatch,
        wl_bad_items,
        stale_ok,
        ovf_ok,
        excl_ok,
        out_dir.display()
    );
    if !(x3_eq_direct
        && live_mismatch == 0
        && bg_mismatch == 0
        && wcnt_mismatch == 0
        && wl_bad_items == 0
        && stale_ok
        && ovf_ok
        && excl_ok)
    {
        return Err("X3 Round-2 verification assertion failed; see summary.json".to_string());
    }
    Ok(())
}
