//! SkyArc Arc07 · X3 Round-3 Standalone Metal GPU-Timing Host (Rust 2021, metal-rs 0.31.0)
//!
//! Compile (coordinator only — NO extra flags needed for `D/tools/pso/setup.sh`!):
//!   bash tools/pso/setup.sh jobs/X3/r3/main.rs -o tmp/x3_r3_host
//!
//! Why ZERO extra flags are needed for `GPUStartTime` / `GPUEndTime`:
//!   `metal` 0.31.0 publicly re-exports `pub extern crate objc;` (`metal::objc`),
//!   including `msg_send!`, `sel!`, `sel_impl!`, and `rc::autoreleasepool`.
//!   We annotate `#[allow(unexpected_cfgs)]` on the GPU-timestamp helper so
//!   `objc` 0.2.7's internal `cargo-clippy` cfg compiles cleanly under `-D warnings`.
//!
//! Default-OFF & Non-Overwrite Safety Contract:
//!   - Without `--enable-x3-r3`, exits 0 immediately without touching GPU or disk.
//!   - Requires `--out <ABSOLUTE_NEW_DIR>` that does NOT exist yet; never overwrites.
//!   - Default tiling: `--tiles-x 12 --tiles-y 11` (1536x1056 = 1,622,016 px, 97.69% of 1536x1081).
//!   - Identity-first gate: pre-timing readback verifies byte-for-byte parity between `direct`
//!     and `x3_noop` across the full tiled frame; any mismatch aborts before timing!
//!   - Timing phase: ZERO readback, ZERO audit writes, warmup + pre/post `direct` drift controls +
//!     ABBA balanced forward/reverse pairs (`D_fwd -> X_fwd -> X_rev -> D_rev`), recording true
//!     `MTLCommandBuffer` `GPUStartTime` / `GPUEndTime` (`gpu_ms`) alongside `host_ms`.
//!   - Post-timing readback + 3 negative controls (`stale_gen`, `overflow`, `excluded_rt`).
//!   - Outputs contain NO personal paths or device-unique identifiers.

use metal::objc::rc::autoreleasepool;
use metal::objc::{msg_send, sel, sel_impl};
use metal::*;
use std::env;
use std::ffi::c_void;
use std::fs;
use std::io::Write;
use std::mem::size_of;
use std::path::{Path, PathBuf};
use std::time::Instant;

const TILE_W: usize = 128;
const TILE_H: usize = 96;
const TILE_PIXELS: usize = TILE_W * TILE_H;
const NUM_BUCKETS: usize = 6;
const OPAQUE_BUCKETS: usize = 5;
const SHADE_TG_SIZE: u64 = 64;
const MAX_TILES_TOTAL: usize = 256;

const DEFAULT_FIXTURE_DIR: &str =
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/X3/r3/fixture";
const DEFAULT_METAL_PATH: &str =
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/X3/r3/x3_r3.metal";

#[allow(dead_code)]
#[repr(C)]
#[derive(Clone, Copy)]
struct X3R3Globals {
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
struct X3R3QueueHeader {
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
struct X3R3IndirectArgs {
    threadgroups_per_grid: [u32; 3],
}

#[allow(dead_code)]
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct X3R3WorkItem {
    packed_xy: u32,
    vis_id: u32,
}

struct Cli {
    enabled: bool,
    out_dir: Option<PathBuf>,
    fixture_dir: PathBuf,
    metal_path: PathBuf,
    tiles_x: usize,
    tiles_y: usize,
    warm: usize,
    blocks: usize,
    ctrl_reps: usize,
    queue_cap_override: Option<u32>,
    dump_full_raw: bool,
}

fn parse_cli() -> Result<Cli, String> {
    let mut cli = Cli {
        enabled: false,
        out_dir: None,
        fixture_dir: PathBuf::from(DEFAULT_FIXTURE_DIR),
        metal_path: PathBuf::from(DEFAULT_METAL_PATH),
        tiles_x: 12,
        tiles_y: 11,
        warm: 4,
        blocks: 8,
        ctrl_reps: 4,
        queue_cap_override: None,
        dump_full_raw: false,
    };
    let args: Vec<String> = env::args().skip(1).collect();
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--enable-x3-r3" => {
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
                let v = args.get(i).ok_or("--metal requires a .metal path")?;
                cli.metal_path = PathBuf::from(v);
                i += 1;
            }
            "--tiles-x" => {
                i += 1;
                let v = args.get(i).ok_or("--tiles-x requires integer")?;
                cli.tiles_x = v.parse::<usize>().map_err(|e| format!("bad --tiles-x: {e}"))?;
                i += 1;
            }
            "--tiles-y" => {
                i += 1;
                let v = args.get(i).ok_or("--tiles-y requires integer")?;
                cli.tiles_y = v.parse::<usize>().map_err(|e| format!("bad --tiles-y: {e}"))?;
                i += 1;
            }
            "--warm" => {
                i += 1;
                let v = args.get(i).ok_or("--warm requires integer")?;
                cli.warm = v.parse::<usize>().map_err(|e| format!("bad --warm: {e}"))?;
                i += 1;
            }
            "--blocks" => {
                i += 1;
                let v = args.get(i).ok_or("--blocks requires integer")?;
                cli.blocks = v.parse::<usize>().map_err(|e| format!("bad --blocks: {e}"))?;
                i += 1;
            }
            "--ctrl-reps" => {
                i += 1;
                let v = args.get(i).ok_or("--ctrl-reps requires integer")?;
                cli.ctrl_reps = v.parse::<usize>().map_err(|e| format!("bad --ctrl-reps: {e}"))?;
                i += 1;
            }
            "--queue-cap" => {
                i += 1;
                let v = args.get(i).ok_or("--queue-cap requires u32")?;
                cli.queue_cap_override = Some(v.parse::<u32>().map_err(|e| format!("bad --queue-cap: {e}"))?);
                i += 1;
            }
            "--dump-full-raw" => {
                cli.dump_full_raw = true;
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

#[allow(unexpected_cfgs)]
fn cmd_gpu_times_sec(cmd: &CommandBufferRef) -> (f64, f64) {
    unsafe {
        let start: f64 = msg_send![cmd, GPUStartTime];
        let end: f64 = msg_send![cmd, GPUEndTime];
        (start, end)
    }
}

// Pure-std SHA-256 (FIPS 180-4)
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

fn tile_2d_bytes(tile: &[u8], bpp: usize, tx: usize, ty: usize) -> Vec<u8> {
    let out_w = TILE_W * tx;
    let out_h = TILE_H * ty;
    let row_tile = TILE_W * bpp;
    let mut out = vec![0u8; out_w * out_h * bpp];
    for y in 0..out_h {
        let sy = y % TILE_H;
        let src_row = &tile[sy * row_tile..(sy + 1) * row_tile];
        let dst_row_off = y * out_w * bpp;
        for bx in 0..tx {
            let dst_off = dst_row_off + bx * row_tile;
            out[dst_off..dst_off + row_tile].copy_from_slice(src_row);
        }
    }
    out
}

fn extract_tile0_rgba(full_rgba: &[u8], full_w: usize) -> Vec<u8> {
    let mut out = vec![0u8; TILE_PIXELS * 4];
    for y in 0..TILE_H {
        let src = y * full_w * 4;
        let dst = y * TILE_W * 4;
        out[dst..dst + TILE_W * 4].copy_from_slice(&full_rgba[src..src + TILE_W * 4]);
    }
    out
}

fn make_tex_2d(
    d: &DeviceRef,
    w: usize,
    h: usize,
    fmt: MTLPixelFormat,
    usage: MTLTextureUsage,
    init_bytes: Option<&[u8]>,
    bpp: usize,
) -> Texture {
    let td = TextureDescriptor::new();
    td.set_texture_type(MTLTextureType::D2);
    td.set_pixel_format(fmt);
    td.set_width(w as u64);
    td.set_height(h as u64);
    td.set_storage_mode(MTLStorageMode::Shared);
    td.set_usage(usage);
    let tex = d.new_texture(&td);
    if let Some(bytes) = init_bytes {
        tex.replace_region(
            MTLRegion::new_2d(0, 0, w as u64, h as u64),
            0,
            bytes.as_ptr().cast(),
            (w * bpp) as u64,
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
    clear_dst_time: ComputePipelineState,
    clear_dst_read: ComputePipelineState,
    clear_all_time: ComputePipelineState,
    clear_all_read: ComputePipelineState,
    direct_time: ComputePipelineState,
    direct_read: ComputePipelineState,
    classify: ComputePipelineState,
    prefix: ComputePipelineState,
    compact: ComputePipelineState,
    noop_time: Vec<ComputePipelineState>,
    noop_read: Vec<ComputePipelineState>,
}

struct Resources {
    w: usize,
    h: usize,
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

fn encode_direct_arm(
    cmd: &CommandBufferRef,
    p: &Pipelines,
    r: &Resources,
    g: &X3R3Globals,
    raw_tex: &TextureRef,
    audit: bool,
) {
    let g_ptr: *const c_void = (g as *const X3R3Globals).cast();
    let g_len = size_of::<X3R3Globals>() as u64;
    let grid_2d = MTLSize::new(((r.w as u64) + 7) / 8, ((r.h as u64) + 7) / 8, 1);
    let tg_2d = MTLSize::new(8, 8, 1);

    {
        let enc = cmd.new_compute_command_encoder();
        enc.set_compute_pipeline_state(if audit { &p.clear_dst_read } else { &p.clear_dst_time });
        enc.set_texture(0, Some(&r.poison_rgba_tex));
        enc.set_texture(1, Some(&r.dst_rgba_tex));
        enc.set_bytes(0, g_len, g_ptr);
        enc.set_buffer(1, Some(&r.write_count_buf), 0);
        enc.dispatch_thread_groups(grid_2d, tg_2d);
        enc.end_encoding();
    }
    {
        let enc = cmd.new_compute_command_encoder();
        enc.set_compute_pipeline_state(if audit { &p.direct_read } else { &p.direct_time });
        enc.set_texture(0, Some(&r.vis_id_tex));
        enc.set_texture(1, Some(raw_tex));
        enc.set_texture(2, Some(&r.src_rgba_tex));
        enc.set_texture(3, Some(&r.dst_rgba_tex));
        enc.set_bytes(0, g_len, g_ptr);
        enc.set_buffer(1, Some(&r.write_count_buf), 0);
        enc.dispatch_thread_groups(grid_2d, tg_2d);
        enc.end_encoding();
    }
}

fn encode_x3_arm(
    cmd: &CommandBufferRef,
    p: &Pipelines,
    r: &Resources,
    g: &X3R3Globals,
    raw_tex: &TextureRef,
    audit: bool,
) {
    let g_ptr: *const c_void = (g as *const X3R3Globals).cast();
    let g_len = size_of::<X3R3Globals>() as u64;
    let grid_2d = MTLSize::new(((r.w as u64) + 7) / 8, ((r.h as u64) + 7) / 8, 1);
    let tg_2d = MTLSize::new(8, 8, 1);

    // Clear dst_rgba + queue header + indirect args (INCLUDED in X3 timed command buffer!)
    {
        let enc = cmd.new_compute_command_encoder();
        enc.set_compute_pipeline_state(if audit { &p.clear_all_read } else { &p.clear_all_time });
        enc.set_texture(0, Some(&r.poison_rgba_tex));
        enc.set_texture(1, Some(&r.dst_rgba_tex));
        enc.set_bytes(0, g_len, g_ptr);
        enc.set_buffer(1, Some(&r.hdr_buf), 0);
        enc.set_buffer(2, Some(&r.indirect_buf), 0);
        enc.set_buffer(3, Some(&r.write_count_buf), 0);
        enc.set_buffer(4, Some(&r.audit_total_buf), 0);
        enc.dispatch_thread_groups(grid_2d, tg_2d);
        enc.end_encoding();
    }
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
    // Stage 3: Indirect Per-Bucket Noop Passthrough Writeback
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
            let off = (b * size_of::<X3R3IndirectArgs>()) as u64;
            enc.dispatch_thread_groups_indirect(
                &r.indirect_buf,
                off,
                MTLSize::new(SHADE_TG_SIZE, 1, 1),
            );
        }
        enc.end_encoding();
    }
}

struct CmdSample {
    gpu_start_s: f64,
    gpu_end_s: f64,
    gpu_ms: f64,
    host_ms: f64,
}

fn submit_and_measure(
    q: &CommandQueueRef,
    encode_fn: impl FnOnce(&CommandBufferRef),
) -> Result<CmdSample, String> {
    autoreleasepool(|| {
        let cmd = q.new_command_buffer();
        encode_fn(cmd);
        let t0 = Instant::now();
        cmd.commit();
        cmd.wait_until_completed();
        let host_ms = t0.elapsed().as_secs_f64() * 1000.0;
        if cmd.status() != MTLCommandBufferStatus::Completed {
            return Err(format!("command buffer failed with status {:?}", cmd.status()));
        }
        let (gpu_start_s, gpu_end_s) = cmd_gpu_times_sec(cmd);
        if !(gpu_start_s > 0.0 && gpu_end_s > gpu_start_s && gpu_start_s.is_finite() && gpu_end_s.is_finite()) {
            return Err(format!(
                "invalid Metal GPU timestamps: GPUStartTime={gpu_start_s}, GPUEndTime={gpu_end_s}"
            ));
        }
        Ok(CmdSample {
            gpu_start_s,
            gpu_end_s,
            gpu_ms: (gpu_end_s - gpu_start_s) * 1000.0,
            host_ms,
        })
    })
}

fn readback_rgba(tex: &TextureRef, w: usize, h: usize) -> Vec<u8> {
    let mut out = vec![0u8; w * h * 4];
    tex.get_bytes(
        out.as_mut_ptr().cast(),
        (w * 4) as u64,
        MTLRegion::new_2d(0, 0, w as u64, h as u64),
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

struct ReadbackVerdict {
    x3_eq_direct: bool,
    live_mismatches: usize,
    bg_mismatches: usize,
    wcnt_mismatches: usize,
    wl_bad_items: usize,
    hdr: X3R3QueueHeader,
    ind_tgs: Vec<u32>,
    audit_total: u32,
    direct_sha: String,
    x3_sha: String,
    direct_rgba: Vec<u8>,
    x3_rgba: Vec<u8>,
}

fn verify_readback_pair(
    queue: &CommandQueueRef,
    pipes: &Pipelines,
    res: &Resources,
    g: &X3R3Globals,
    tiled_vis: &[u8],
    tiled_proxy: &[u8],
    tiled_poison: &[u8],
    tiled_bucket: &[u8],
) -> Result<(ReadbackVerdict, CmdSample, CmdSample), String> {
    let pixels = res.w * res.h;

    let s_dir = submit_and_measure(queue, |cmd| {
        encode_direct_arm(cmd, pipes, res, g, &res.raw_w_tex, true);
    })?;
    let direct_rgba = readback_rgba(&res.dst_rgba_tex, res.w, res.h);

    let s_x3 = submit_and_measure(queue, |cmd| {
        encode_x3_arm(cmd, pipes, res, g, &res.raw_w_tex, true);
    })?;
    let x3_rgba = readback_rgba(&res.dst_rgba_tex, res.w, res.h);
    let hdr: X3R3QueueHeader = readback_struct(&res.hdr_buf);
    let ind: Vec<X3R3IndirectArgs> = readback_slice(&res.indirect_buf, NUM_BUCKETS);
    let wcnt: Vec<u32> = readback_slice(&res.write_count_buf, pixels);
    let audit_total: u32 = readback_struct(&res.audit_total_buf);
    let wl_len = if hdr.fallback_to_f == 0 {
        (hdr.total_enqueued as usize).min(pixels)
    } else {
        0
    };
    let worklist: Vec<X3R3WorkItem> = readback_slice(&res.worklist_buf, wl_len);

    let mut wl_bad_items = 0usize;
    let mut wl_seen = vec![0u8; pixels];
    for b in 0..OPAQUE_BUCKETS {
        let off = hdr.bucket_offsets[b] as usize;
        let cnt = hdr.bucket_final_counts[b] as usize;
        if off + cnt > worklist.len() {
            wl_bad_items += cnt;
            continue;
        }
        for item in &worklist[off..off + cnt] {
            let x = (item.packed_xy & 0xFFFF) as usize;
            let y = (item.packed_xy >> 16) as usize;
            if x >= res.w || y >= res.h {
                wl_bad_items += 1;
                continue;
            }
            let px = y * res.w + x;
            let exp_vis = u32::from_le_bytes([
                tiled_vis[px * 4],
                tiled_vis[px * 4 + 1],
                tiled_vis[px * 4 + 2],
                tiled_vis[px * 4 + 3],
            ]);
            if tiled_bucket[px] != b as u8 || item.vis_id != exp_vis || wl_seen[px] != 0 {
                wl_bad_items += 1;
            }
            wl_seen[px] = 1;
        }
    }

    let mut live_mismatches = 0usize;
    let mut bg_mismatches = 0usize;
    let mut wcnt_mismatches = 0usize;
    for px in 0..pixels {
        let b = tiled_bucket[px];
        let o = px * 4;
        if b < OPAQUE_BUCKETS as u8 {
            if x3_rgba[o..o + 4] != tiled_proxy[o..o + 4] {
                live_mismatches += 1;
            }
            if wcnt[px] != 1 {
                wcnt_mismatches += 1;
            }
        } else {
            if x3_rgba[o..o + 4] != tiled_poison[o..o + 4] {
                bg_mismatches += 1;
            }
            if wcnt[px] != 0 {
                wcnt_mismatches += 1;
            }
        }
    }

    let direct_sha = sha256_hex(&direct_rgba);
    let x3_sha = sha256_hex(&x3_rgba);
    let verdict = ReadbackVerdict {
        x3_eq_direct: x3_rgba == direct_rgba,
        live_mismatches,
        bg_mismatches,
        wcnt_mismatches,
        wl_bad_items,
        hdr,
        ind_tgs: ind.iter().map(|a| a.threadgroups_per_grid[0]).collect(),
        audit_total,
        direct_sha,
        x3_sha,
        direct_rgba,
        x3_rgba,
    };
    Ok((verdict, s_dir, s_x3))
}

fn main() -> Result<(), String> {
    let cli = parse_cli()?;
    if !cli.enabled {
        println!(
            "X3_R3_DEFAULT_OFF: pass --enable-x3-r3 --out <ABSOLUTE_NEW_DIR> [--tiles-x 12] [--tiles-y 11] [--warm 4] [--blocks 8] [--ctrl-reps 4] [--queue-cap N] [--dump-full-raw]"
        );
        return Ok(());
    }
    if cli.tiles_x == 0 || cli.tiles_y == 0 || cli.tiles_x * cli.tiles_y > MAX_TILES_TOTAL {
        return Err(format!(
            "invalid tiling {}x{} (must be >=1 and product <= {})",
            cli.tiles_x, cli.tiles_y, MAX_TILES_TOTAL
        ));
    }
    let out_dir = cli
        .out_dir
        .ok_or("--enable-x3-r3 requires --out <ABSOLUTE_NEW_DIR>")?;
    if !out_dir.is_absolute() {
        return Err("--out must be an absolute path".to_string());
    }
    if out_dir.exists() {
        return Err("--out directory already exists (refusing to overwrite)".to_string());
    }
    fs::create_dir(&out_dir).map_err(|e| format!("failed creating --out dir: {e}"))?;

    let w = TILE_W * cli.tiles_x;
    let h = TILE_H * cli.tiles_y;
    let pixels = w * h;
    let ntiles = cli.tiles_x * cli.tiles_y;

    // Load base 128x96 fixtures and tile deterministically to w x h
    let base_vis = read_exact_bytes(&cli.fixture_dir.join("vis_id.u32"), TILE_PIXELS * 4)?;
    let base_raw = read_exact_bytes(&cli.fixture_dir.join("raw_paint_w.f32"), TILE_PIXELS * 4)?;
    let base_neg_raw = read_exact_bytes(&cli.fixture_dir.join("neg_excluded_raw.f32"), TILE_PIXELS * 4)?;
    let base_proxy = read_exact_bytes(&cli.fixture_dir.join("proxy_rgba.u8"), TILE_PIXELS * 4)?;
    let base_poison = read_exact_bytes(&cli.fixture_dir.join("poison_rgba.u8"), TILE_PIXELS * 4)?;
    let base_bucket = read_exact_bytes(&cli.fixture_dir.join("expected_bucket.u8"), TILE_PIXELS)?;
    let base_neg_bucket = read_exact_bytes(&cli.fixture_dir.join("neg_expected_bucket.u8"), TILE_PIXELS)?;

    let tiled_vis = tile_2d_bytes(&base_vis, 4, cli.tiles_x, cli.tiles_y);
    let tiled_raw = tile_2d_bytes(&base_raw, 4, cli.tiles_x, cli.tiles_y);
    let tiled_neg_raw = tile_2d_bytes(&base_neg_raw, 4, cli.tiles_x, cli.tiles_y);
    let tiled_proxy = tile_2d_bytes(&base_proxy, 4, cli.tiles_x, cli.tiles_y);
    let tiled_poison = tile_2d_bytes(&base_poison, 4, cli.tiles_x, cli.tiles_y);
    let tiled_bucket = tile_2d_bytes(&base_bucket, 1, cli.tiles_x, cli.tiles_y);
    let tiled_neg_bucket = tile_2d_bytes(&base_neg_bucket, 1, cli.tiles_x, cli.tiles_y);

    let metal_src = fs::read_to_string(&cli.metal_path)
        .map_err(|e| format!("failed reading metal source: {e}"))?;
    let metal_sha = sha256_hex(metal_src.as_bytes());

    let device = Device::system_default().ok_or("no Metal system default device")?;
    let queue = device.new_command_queue();

    // Compile MSL with fast-math DISABLED for strict IEEE float32 rint & equality predicates
    let opt = CompileOptions::new();
    opt.set_fast_math_enabled(false);
    let lib = device.new_library_with_source(&metal_src, &opt)?;

    let mut noop_time = Vec::with_capacity(OPAQUE_BUCKETS);
    let mut noop_read = Vec::with_capacity(OPAQUE_BUCKETS);
    for b in 0..OPAQUE_BUCKETS {
        noop_time.push(build_pso(&device, &lib, "x3_r3_noop_writeback", Some(make_fc(true, b as u32, false)))?);
        noop_read.push(build_pso(&device, &lib, "x3_r3_noop_writeback", Some(make_fc(true, b as u32, true)))?);
    }
    let pipes = Pipelines {
        clear_dst_time: build_pso(&device, &lib, "x3_r3_clear_dst", Some(make_fc(true, 0, false)))?,
        clear_dst_read: build_pso(&device, &lib, "x3_r3_clear_dst", Some(make_fc(true, 0, true)))?,
        clear_all_time: build_pso(&device, &lib, "x3_r3_clear_all", Some(make_fc(true, 0, false)))?,
        clear_all_read: build_pso(&device, &lib, "x3_r3_clear_all", Some(make_fc(true, 0, true)))?,
        direct_time: build_pso(&device, &lib, "x3_r3_direct_copy", Some(make_fc(true, 0, false)))?,
        direct_read: build_pso(&device, &lib, "x3_r3_direct_copy", Some(make_fc(true, 0, true)))?,
        classify: build_pso(&device, &lib, "x3_r3_classify_and_count", Some(make_fc(true, 0, false)))?,
        prefix: build_pso(&device, &lib, "x3_r3_prefix_sum_and_indirect", Some(make_fc(true, 0, false)))?,
        compact: build_pso(&device, &lib, "x3_r3_compact_worklist", None)?,
        noop_time,
        noop_read,
    };

    let res = Resources {
        w,
        h,
        vis_id_tex: make_tex_2d(&device, w, h, MTLPixelFormat::R32Uint, MTLTextureUsage::ShaderRead, Some(&tiled_vis), 4),
        raw_w_tex: make_tex_2d(&device, w, h, MTLPixelFormat::R32Float, MTLTextureUsage::ShaderRead, Some(&tiled_raw), 4),
        neg_raw_w_tex: make_tex_2d(&device, w, h, MTLPixelFormat::R32Float, MTLTextureUsage::ShaderRead, Some(&tiled_neg_raw), 4),
        src_rgba_tex: make_tex_2d(&device, w, h, MTLPixelFormat::RGBA8Unorm, MTLTextureUsage::ShaderRead, Some(&tiled_proxy), 4),
        poison_rgba_tex: make_tex_2d(&device, w, h, MTLPixelFormat::RGBA8Unorm, MTLTextureUsage::ShaderRead, Some(&tiled_poison), 4),
        bucket_tex: make_tex_2d(&device, w, h, MTLPixelFormat::R8Uint, MTLTextureUsage::ShaderRead | MTLTextureUsage::ShaderWrite, None, 1),
        dst_rgba_tex: make_tex_2d(&device, w, h, MTLPixelFormat::RGBA8Unorm, MTLTextureUsage::ShaderRead | MTLTextureUsage::ShaderWrite, Some(&tiled_poison), 4),
        hdr_buf: device.new_buffer(size_of::<X3R3QueueHeader>() as u64, MTLResourceOptions::StorageModeShared),
        indirect_buf: device.new_buffer((NUM_BUCKETS * size_of::<X3R3IndirectArgs>()) as u64, MTLResourceOptions::StorageModeShared),
        worklist_buf: device.new_buffer((pixels * size_of::<X3R3WorkItem>()) as u64, MTLResourceOptions::StorageModeShared),
        write_count_buf: device.new_buffer((pixels * size_of::<u32>()) as u64, MTLResourceOptions::StorageModeShared),
        audit_total_buf: device.new_buffer(size_of::<u32>() as u64, MTLResourceOptions::StorageModeShared),
    };

    let queue_cap = cli.queue_cap_override.unwrap_or(pixels as u32);
    let g_ok = X3R3Globals {
        width: w as u32,
        height: h as u32,
        scene_gen: 1,
        stamped_scene_gen: 1,
        queue_capacity: queue_cap,
        flags: 0xF,
        _pad0: 0,
        _pad1: 0,
    };

    let mut csv = fs::File::create(out_dir.join("observed.csv"))
        .map_err(|e| format!("failed creating observed.csv: {e}"))?;
    writeln!(csv, "phase,block,slot,arm,role,gpu_start_s,gpu_end_s,gpu_ms,host_ms").map_err(|e| e.to_string())?;

    // ------------------------------------------------------------------------
    // Step 1: Pre-Timing Identity Gate (Must be byte-identical to allow timing!)
    // ------------------------------------------------------------------------
    let (pre_rb, s_pre_d, s_pre_x) = verify_readback_pair(
        &queue,
        &pipes,
        &res,
        &g_ok,
        &tiled_vis,
        &tiled_proxy,
        &tiled_poison,
        &tiled_bucket,
    )?;
    writeln!(
        csv,
        "read_pre,0,direct_pre_rb,direct,read,{:.9},{:.9},{:.6},{:.6}",
        s_pre_d.gpu_start_s, s_pre_d.gpu_end_s, s_pre_d.gpu_ms, s_pre_d.host_ms
    )
    .map_err(|e| e.to_string())?;
    writeln!(
        csv,
        "read_pre,0,x3_pre_rb,x3_noop,read,{:.9},{:.9},{:.6},{:.6}",
        s_pre_x.gpu_start_s, s_pre_x.gpu_end_s, s_pre_x.gpu_ms, s_pre_x.host_ms
    )
    .map_err(|e| e.to_string())?;

    // Dump tile (0,0) raw outputs always (49 KiB each); full raw only if --dump-full-raw
    fs::write(out_dir.join("direct_tile0_rgba.raw"), extract_tile0_rgba(&pre_rb.direct_rgba, w))
        .map_err(|e| e.to_string())?;
    fs::write(out_dir.join("x3_noop_tile0_rgba.raw"), extract_tile0_rgba(&pre_rb.x3_rgba, w))
        .map_err(|e| e.to_string())?;
    if cli.dump_full_raw {
        fs::write(out_dir.join("direct_full_rgba.raw"), &pre_rb.direct_rgba).map_err(|e| e.to_string())?;
        fs::write(out_dir.join("x3_noop_full_rgba.raw"), &pre_rb.x3_rgba).map_err(|e| e.to_string())?;
    }

    let pre_identity_ok = pre_rb.hdr.fallback_to_f == 0
        && pre_rb.x3_eq_direct
        && pre_rb.live_mismatches == 0
        && pre_rb.bg_mismatches == 0
        && pre_rb.wcnt_mismatches == 0
        && pre_rb.wl_bad_items == 0;

    if !pre_identity_ok {
        let abort_json = format!(
            "{{\n\
             \x20 \"aborted_before_timing\": true,\n\
             \x20 \"reason\": \"pre_timing_identity_or_capacity_gate_failed\",\n\
             \x20 \"resolution\": [{}, {}],\n\
             \x20 \"queue_capacity\": {},\n\
             \x20 \"fallback_to_f\": {},\n\
             \x20 \"overflow_flag\": {},\n\
             \x20 \"x3_eq_direct\": {},\n\
             \x20 \"live_mismatches\": {},\n\
             \x20 \"bg_mismatches\": {},\n\
             \x20 \"wcnt_mismatches\": {},\n\
             \x20 \"wl_bad_items\": {}\n\
             }}\n",
            w,
            h,
            queue_cap,
            pre_rb.hdr.fallback_to_f,
            pre_rb.hdr.overflow_flag,
            pre_rb.x3_eq_direct,
            pre_rb.live_mismatches,
            pre_rb.bg_mismatches,
            pre_rb.wcnt_mismatches,
            pre_rb.wl_bad_items,
        );
        fs::write(out_dir.join("summary.json"), &abort_json).map_err(|e| e.to_string())?;
        return Err("aborted before timing: identity or queue-capacity gate failed (see summary.json)".to_string());
    }

    // ------------------------------------------------------------------------
    // Step 2: Warmup (ZERO readback, ZERO audit writes)
    // ------------------------------------------------------------------------
    for rep in 0..cli.warm {
        let sd = submit_and_measure(&queue, |cmd| {
            encode_direct_arm(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        writeln!(csv, "warm,{rep},warm_d,direct,warm,{:.9},{:.9},{:.6},{:.6}", sd.gpu_start_s, sd.gpu_end_s, sd.gpu_ms, sd.host_ms).map_err(|e| e.to_string())?;
        let sx = submit_and_measure(&queue, |cmd| {
            encode_x3_arm(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        writeln!(csv, "warm,{rep},warm_x,x3_noop,warm,{:.9},{:.9},{:.6},{:.6}", sx.gpu_start_s, sx.gpu_end_s, sx.gpu_ms, sx.host_ms).map_err(|e| e.to_string())?;
    }

    // ------------------------------------------------------------------------
    // Step 3: Pre-Control (direct_pre, ZERO readback)
    // ------------------------------------------------------------------------
    let mut ctrl_pre_gpu = Vec::with_capacity(cli.ctrl_reps);
    for rep in 0..cli.ctrl_reps {
        let s = submit_and_measure(&queue, |cmd| {
            encode_direct_arm(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        ctrl_pre_gpu.push(s.gpu_ms);
        writeln!(csv, "ctrl_pre,{rep},direct_pre,direct,time,{:.9},{:.9},{:.6},{:.6}", s.gpu_start_s, s.gpu_end_s, s.gpu_ms, s.host_ms).map_err(|e| e.to_string())?;
    }

    // ------------------------------------------------------------------------
    // Step 4: Balanced ABBA Forward/Reverse Timing Blocks (ZERO readback)
    //   Each block executes: D_fwd -> X_fwd -> X_rev -> D_rev
    // ------------------------------------------------------------------------
    let mut d_all_gpu = Vec::with_capacity(cli.blocks * 2);
    let mut x_all_gpu = Vec::with_capacity(cli.blocks * 2);
    let mut d_all_host = Vec::with_capacity(cli.blocks * 2);
    let mut x_all_host = Vec::with_capacity(cli.blocks * 2);
    let mut delta_fwd_gpu = Vec::with_capacity(cli.blocks);
    let mut delta_rev_gpu = Vec::with_capacity(cli.blocks);
    let mut delta_pair_gpu = Vec::with_capacity(cli.blocks);
    let mut same_code_d_diff_gpu = Vec::with_capacity(cli.blocks);

    for blk in 0..cli.blocks {
        let d_fwd = submit_and_measure(&queue, |cmd| {
            encode_direct_arm(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        writeln!(csv, "abba,{blk},D_fwd,direct,time,{:.9},{:.9},{:.6},{:.6}", d_fwd.gpu_start_s, d_fwd.gpu_end_s, d_fwd.gpu_ms, d_fwd.host_ms).map_err(|e| e.to_string())?;

        let x_fwd = submit_and_measure(&queue, |cmd| {
            encode_x3_arm(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        writeln!(csv, "abba,{blk},X_fwd,x3_noop,time,{:.9},{:.9},{:.6},{:.6}", x_fwd.gpu_start_s, x_fwd.gpu_end_s, x_fwd.gpu_ms, x_fwd.host_ms).map_err(|e| e.to_string())?;

        let x_rev = submit_and_measure(&queue, |cmd| {
            encode_x3_arm(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        writeln!(csv, "abba,{blk},X_rev,x3_noop,time,{:.9},{:.9},{:.6},{:.6}", x_rev.gpu_start_s, x_rev.gpu_end_s, x_rev.gpu_ms, x_rev.host_ms).map_err(|e| e.to_string())?;

        let d_rev = submit_and_measure(&queue, |cmd| {
            encode_direct_arm(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        writeln!(csv, "abba,{blk},D_rev,direct,time,{:.9},{:.9},{:.6},{:.6}", d_rev.gpu_start_s, d_rev.gpu_end_s, d_rev.gpu_ms, d_rev.host_ms).map_err(|e| e.to_string())?;

        d_all_gpu.push(d_fwd.gpu_ms);
        d_all_gpu.push(d_rev.gpu_ms);
        x_all_gpu.push(x_fwd.gpu_ms);
        x_all_gpu.push(x_rev.gpu_ms);
        d_all_host.push(d_fwd.host_ms);
        d_all_host.push(d_rev.host_ms);
        x_all_host.push(x_fwd.host_ms);
        x_all_host.push(x_rev.host_ms);

        let df = x_fwd.gpu_ms - d_fwd.gpu_ms;
        let dr = x_rev.gpu_ms - d_rev.gpu_ms;
        delta_fwd_gpu.push(df);
        delta_rev_gpu.push(dr);
        delta_pair_gpu.push(0.5 * (df + dr));
        same_code_d_diff_gpu.push((d_rev.gpu_ms - d_fwd.gpu_ms).abs());
    }

    // ------------------------------------------------------------------------
    // Step 5: Post-Control (direct_post, ZERO readback)
    // ------------------------------------------------------------------------
    let mut ctrl_post_gpu = Vec::with_capacity(cli.ctrl_reps);
    for rep in 0..cli.ctrl_reps {
        let s = submit_and_measure(&queue, |cmd| {
            encode_direct_arm(cmd, &pipes, &res, &g_ok, &res.raw_w_tex, false);
        })?;
        ctrl_post_gpu.push(s.gpu_ms);
        writeln!(csv, "ctrl_post,{rep},direct_post,direct,time,{:.9},{:.9},{:.6},{:.6}", s.gpu_start_s, s.gpu_end_s, s.gpu_ms, s.host_ms).map_err(|e| e.to_string())?;
    }

    // ------------------------------------------------------------------------
    // Step 6: Post-Timing Readback Re-Check + 3 Negative Controls
    // ------------------------------------------------------------------------
    let (post_rb, s_post_d, s_post_x) = verify_readback_pair(
        &queue,
        &pipes,
        &res,
        &g_ok,
        &tiled_vis,
        &tiled_proxy,
        &tiled_poison,
        &tiled_bucket,
    )?;
    writeln!(csv, "read_post,0,direct_post_rb,direct,read,{:.9},{:.9},{:.6},{:.6}", s_post_d.gpu_start_s, s_post_d.gpu_end_s, s_post_d.gpu_ms, s_post_d.host_ms).map_err(|e| e.to_string())?;
    writeln!(csv, "read_post,0,x3_post_rb,x3_noop,read,{:.9},{:.9},{:.6},{:.6}", s_post_x.gpu_start_s, s_post_x.gpu_end_s, s_post_x.gpu_ms, s_post_x.host_ms).map_err(|e| e.to_string())?;
    let post_identity_ok = post_rb.x3_eq_direct
        && post_rb.x3_sha == pre_rb.x3_sha
        && post_rb.live_mismatches == 0
        && post_rb.bg_mismatches == 0
        && post_rb.wcnt_mismatches == 0
        && post_rb.wl_bad_items == 0;

    // Neg 1: Stale scene_gen
    let g_stale = X3R3Globals { scene_gen: 2, stamped_scene_gen: 1, ..g_ok };
    let s_stale = submit_and_measure(&queue, |cmd| {
        encode_x3_arm(cmd, &pipes, &res, &g_stale, &res.raw_w_tex, true);
    })?;
    let stale_rgba = readback_rgba(&res.dst_rgba_tex, w, h);
    let stale_hdr: X3R3QueueHeader = readback_struct(&res.hdr_buf);
    let stale_ind: Vec<X3R3IndirectArgs> = readback_slice(&res.indirect_buf, NUM_BUCKETS);
    let stale_audit: u32 = readback_struct(&res.audit_total_buf);
    let stale_tgs_sum: u32 = stale_ind.iter().map(|a| a.threadgroups_per_grid[0]).sum();
    let stale_ok = stale_hdr.fallback_to_f == 1 && stale_tgs_sum == 0 && stale_audit == 0 && stale_rgba == tiled_poison;
    writeln!(csv, "neg,0,neg_stale_gen,x3_noop,read,{:.9},{:.9},{:.6},{:.6}", s_stale.gpu_start_s, s_stale.gpu_end_s, s_stale.gpu_ms, s_stale.host_ms).map_err(|e| e.to_string())?;

    // Neg 2: Queue capacity overflow (cap = total_enqueued / 2)
    let ovf_cap = (pre_rb.hdr.total_enqueued / 2).max(1);
    let g_ovf = X3R3Globals { queue_capacity: ovf_cap, ..g_ok };
    let s_ovf = submit_and_measure(&queue, |cmd| {
        encode_x3_arm(cmd, &pipes, &res, &g_ovf, &res.raw_w_tex, true);
    })?;
    let ovf_rgba = readback_rgba(&res.dst_rgba_tex, w, h);
    let ovf_hdr: X3R3QueueHeader = readback_struct(&res.hdr_buf);
    let ovf_ind: Vec<X3R3IndirectArgs> = readback_slice(&res.indirect_buf, NUM_BUCKETS);
    let ovf_audit: u32 = readback_struct(&res.audit_total_buf);
    let ovf_tgs_sum: u32 = ovf_ind.iter().map(|a| a.threadgroups_per_grid[0]).sum();
    let ovf_ok = ovf_hdr.fallback_to_f == 1 && ovf_hdr.overflow_flag == 1 && ovf_tgs_sum == 0 && ovf_audit == 0 && ovf_rgba == tiled_poison;
    fs::write(out_dir.join("neg_overflow_tile0_rgba.raw"), extract_tile0_rgba(&ovf_rgba, w))
        .map_err(|e| e.to_string())?;
    writeln!(csv, "neg,0,neg_overflow,x3_noop,read,{:.9},{:.9},{:.6},{:.6}", s_ovf.gpu_start_s, s_ovf.gpu_end_s, s_ovf.gpu_ms, s_ovf.host_ms).map_err(|e| e.to_string())?;

    // Neg 3: Excluded HW-RT materials (256 * ntiles injected in B5)
    let s_excl = submit_and_measure(&queue, |cmd| {
        encode_x3_arm(cmd, &pipes, &res, &g_ok, &res.neg_raw_w_tex, true);
    })?;
    let excl_rgba = readback_rgba(&res.dst_rgba_tex, w, h);
    let excl_hdr: X3R3QueueHeader = readback_struct(&res.hdr_buf);
    let excl_wcnt: Vec<u32> = readback_slice(&res.write_count_buf, pixels);
    let mut excl_overwrites = 0usize;
    for px in 0..pixels {
        if tiled_neg_bucket[px] == OPAQUE_BUCKETS as u8 {
            let o = px * 4;
            if excl_rgba[o..o + 4] != tiled_poison[o..o + 4] || excl_wcnt[px] != 0 {
                excl_overwrites += 1;
            }
        }
    }
    let exp_b5 = (256 * ntiles) as u32;
    let excl_ok = excl_hdr.fallback_to_f == 0 && excl_hdr.bucket_final_counts[5] == exp_b5 && excl_overwrites == 0;
    fs::write(out_dir.join("neg_excluded_tile0_rgba.raw"), extract_tile0_rgba(&excl_rgba, w))
        .map_err(|e| e.to_string())?;
    writeln!(csv, "neg,0,neg_excluded_rt,x3_noop,read,{:.9},{:.9},{:.6},{:.6}", s_excl.gpu_start_s, s_excl.gpu_end_s, s_excl.gpu_ms, s_excl.host_ms).map_err(|e| e.to_string())?;

    let ctrl_pre_med = median_f64(&ctrl_pre_gpu);
    let ctrl_post_med = median_f64(&ctrl_post_gpu);
    let d_med_gpu = median_f64(&d_all_gpu);
    let x_med_gpu = median_f64(&x_all_gpu);
    let df_med = median_f64(&delta_fwd_gpu);
    let dr_med = median_f64(&delta_rev_gpu);
    let dp_med = median_f64(&delta_pair_gpu);
    let noise_d = median_f64(&same_code_d_diff_gpu);
    let same_direction = (df_med > 0.0 && dr_med > 0.0) || (df_med < 0.0 && dr_med < 0.0);

    let summary_json = format!(
        "{{\n\
         \x20 \"scope\": \"X3_R3_TILED_PHASE1_GPU_TIMING_NOT_FULL_F_OR_IPHONE\",\n\
         \x20 \"metal_source_sha256\": \"{metal_sha}\",\n\
         \x20 \"fast_math_enabled\": false,\n\
         \x20 \"shape\": {{\n\
         \x20   \"base_tile\": [{}, {}],\n\
         \x20   \"tiles\": [{}, {}],\n\
         \x20   \"resolution\": [{}, {}],\n\
         \x20   \"pixels\": {},\n\
         \x20   \"queue_capacity\": {}\n\
         \x20 }},\n\
         \x20 \"gpu_timing_no_readback_ms\": {{\n\
         \x20   \"warm_pairs\": {},\n\
         \x20   \"ctrl_reps\": {},\n\
         \x20   \"abba_blocks\": {},\n\
         \x20   \"ctrl_direct_pre_median_gpu_ms\": {:.6},\n\
         \x20   \"ctrl_direct_post_median_gpu_ms\": {:.6},\n\
         \x20   \"ctrl_drift_abs_gpu_ms\": {:.6},\n\
         \x20   \"direct_median_gpu_ms\": {:.6},\n\
         \x20   \"x3_noop_median_gpu_ms\": {:.6},\n\
         \x20   \"delta_fwd_x3_minus_direct_gpu_ms\": {:.6},\n\
         \x20   \"delta_rev_x3_minus_direct_gpu_ms\": {:.6},\n\
         \x20   \"delta_balanced_x3_minus_direct_gpu_ms\": {:.6},\n\
         \x20   \"fwd_rev_same_sign\": {},\n\
         \x20   \"same_code_direct_intra_block_noise_gpu_ms\": {:.6},\n\
         \x20   \"direct_median_host_ms\": {:.6},\n\
         \x20   \"x3_noop_median_host_ms\": {:.6}\n\
         \x20 }},\n\
         \x20 \"readback_verification\": {{\n\
         \x20   \"pre_identity_ok\": {},\n\
         \x20   \"post_identity_ok\": {},\n\
         \x20   \"bucket_final_counts\": {:?},\n\
         \x20   \"bucket_offsets\": {:?},\n\
         \x20   \"indirect_tgs_64\": {:?},\n\
         \x20   \"total_enqueued\": {},\n\
         \x20   \"audit_written_pixels\": {},\n\
         \x20   \"direct_full_rgba_sha256\": \"{}\",\n\
         \x20   \"x3_noop_full_rgba_sha256\": \"{}\",\n\
         \x20   \"post_x3_noop_full_rgba_sha256\": \"{}\"\n\
         \x20 }},\n\
         \x20 \"negative_controls\": {{\n\
         \x20   \"stale_scene_gen_pass\": {},\n\
         \x20   \"overflow_cap_tested\": {},\n\
         \x20   \"queue_overflow_pass\": {},\n\
         \x20   \"excluded_rt_b5_expected\": {},\n\
         \x20   \"excluded_rt_b5_observed\": {},\n\
         \x20   \"excluded_rt_overwrites\": {},\n\
         \x20   \"excluded_rt_pass\": {}\n\
         \x20 }}\n\
         }}\n",
        TILE_W,
        TILE_H,
        cli.tiles_x,
        cli.tiles_y,
        w,
        h,
        pixels,
        queue_cap,
        cli.warm,
        cli.ctrl_reps,
        cli.blocks,
        ctrl_pre_med,
        ctrl_post_med,
        (ctrl_post_med - ctrl_pre_med).abs(),
        d_med_gpu,
        x_med_gpu,
        df_med,
        dr_med,
        dp_med,
        same_direction,
        noise_d,
        median_f64(&d_all_host),
        median_f64(&x_all_host),
        pre_identity_ok,
        post_identity_ok,
        pre_rb.hdr.bucket_final_counts,
        pre_rb.hdr.bucket_offsets,
        pre_rb.ind_tgs,
        pre_rb.hdr.total_enqueued,
        pre_rb.audit_total,
        pre_rb.direct_sha,
        pre_rb.x3_sha,
        post_rb.x3_sha,
        stale_ok,
        ovf_cap,
        ovf_ok,
        exp_b5,
        excl_hdr.bucket_final_counts[5],
        excl_overwrites,
        excl_ok,
    );
    fs::write(out_dir.join("summary.json"), &summary_json).map_err(|e| e.to_string())?;

    println!(
        "[X3_R3 DONE] {}x{} ({}x{} tiles) gpu_ms: direct={:.4} x3_noop={:.4} delta={:+.4} (fwd={:+.4} rev={:+.4} noise={:.4}) id(pre={},post={}) neg(stale={},ovf={},excl={})",
        w,
        h,
        cli.tiles_x,
        cli.tiles_y,
        d_med_gpu,
        x_med_gpu,
        dp_med,
        df_med,
        dr_med,
        noise_d,
        pre_identity_ok,
        post_identity_ok,
        stale_ok,
        ovf_ok,
        excl_ok,
    );

    if !(pre_identity_ok && post_identity_ok && stale_ok && ovf_ok && excl_ok) {
        return Err("X3 Round-3 post-check or negative control failed; see summary.json".to_string());
    }
    Ok(())
}
