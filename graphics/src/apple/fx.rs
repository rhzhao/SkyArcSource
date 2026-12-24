//! Native MetalFX spatial upscaling (macOS 13+, iOS 17+), driven through the
//! Objective-C runtime: no Swift, no link-time dependency on MetalFX.
//!
//! The framework is `dlopen`ed at runtime, so a binary built here still loads
//! on systems without it. Every gate (iOS Simulator, OS version, missing
//! class, unsupported device, failed scaler creation) yields `None`; the
//! caller keeps its own fallback.
//!
//! Source and output are both 2D `BGRA8Unorm_sRGB`. The source is the
//! caller's private render target with shader-read usage; the output is a
//! private, shader-readable texture owned here.

use std::ffi::{c_char, c_int, c_void};

use foreign_types::ForeignTypeRef;
use metal::{
    CommandBufferRef, DeviceRef, MTLPixelFormat, MTLStorageMode, MTLTextureType, MTLTextureUsage,
    Texture, TextureDescriptor, TextureRef,
};
use objc::runtime::{Class, Object, BOOL, NO};
use objc::{msg_send, sel, sel_impl};

const FORMAT: MTLPixelFormat = MTLPixelFormat::BGRA8Unorm_sRGB;
/// `MTLFXSpatialScalerColorProcessingModePerceptual`: the stored values are
/// sRGB-encoded, i.e. perceptual.
const PERCEPTUAL: u64 = 0;
const METALFX_PATH: &[u8] = b"/System/Library/Frameworks/MetalFX.framework/MetalFX\0";
const RTLD_LAZY: c_int = 0x1;
const RTLD_LOCAL: c_int = 0x4;

extern "C" {
    fn dlopen(path: *const c_char, mode: c_int) -> *mut c_void;
}

#[repr(C)]
#[derive(Clone, Copy)]
struct OsVersion {
    major: isize,
    minor: isize,
    patch: isize,
}

/// A +1 retained Objective-C object, released on drop.
struct Retained(*mut Object);

impl Drop for Retained {
    fn drop(&mut self) {
        unsafe {
            let _: () = msg_send![self.0, release];
        }
    }
}

/// Owns a retained `id<MTLFXSpatialScaler>` and its output texture.
pub(super) struct Scaler {
    scaler: Retained,
    output: Texture,
    input: [u32; 2],
}

impl Scaler {
    /// `input` is the source render size, `output` the presented size.
    /// `None` whenever MetalFX spatial scaling is unavailable.
    pub(super) fn new(d: &DeviceRef, input: [u32; 2], output: [u32; 2]) -> Option<Self> {
        if cfg!(all(
            target_os = "ios",
            any(target_abi = "sim", target_arch = "x86_64")
        )) {
            return None;
        }
        if input.iter().chain(&output).any(|&v| v == 0) {
            return None;
        }
        objc::rc::autoreleasepool(|| unsafe { create(d, input, output) })
    }

    /// Encodes the upscale of `source` (at least `input` in size, top-left
    /// region used) into `cmd` and returns the owned output texture.
    pub(super) fn encode(&self, cmd: &CommandBufferRef, source: &TextureRef) -> &TextureRef {
        debug_assert_eq!(source.pixel_format(), FORMAT);
        debug_assert!(source.width() >= self.input[0] as u64);
        debug_assert!(source.height() >= self.input[1] as u64);
        let s = self.scaler.0;
        let src = source.as_ptr() as *mut Object;
        let out = self.output.as_ptr() as *mut Object;
        let cb = cmd.as_ptr() as *mut Object;
        unsafe {
            let _: () = msg_send![s, setColorTexture: src];
            let _: () = msg_send![s, setOutputTexture: out];
            let _: () = msg_send![s, setInputContentWidth: self.input[0] as usize];
            let _: () = msg_send![s, setInputContentHeight: self.input[1] as usize];
            let _: () = msg_send![s, encodeToCommandBuffer: cb];
            // Drop the scaler's references so the caller's source texture is
            // not kept alive past this frame.
            let nil: *mut Object = std::ptr::null_mut();
            let _: () = msg_send![s, setColorTexture: nil];
            let _: () = msg_send![s, setOutputTexture: nil];
        }
        &self.output
    }
}

unsafe fn os_supported() -> bool {
    unsafe {
        let Some(info) = Class::get("NSProcessInfo") else {
            return false;
        };
        let info: *mut Object = msg_send![info, processInfo];
        if info.is_null() {
            return false;
        }
        let v: OsVersion = msg_send![info, operatingSystemVersion];
        let need = if cfg!(target_os = "ios") { 17 } else { 13 };
        v.major >= need
    }
}

unsafe fn create(d: &DeviceRef, input: [u32; 2], output: [u32; 2]) -> Option<Scaler> {
    unsafe {
        if !os_supported() {
            return None;
        }
        static LOADED: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
        if !*LOADED
            .get_or_init(|| !dlopen(METALFX_PATH.as_ptr().cast(), RTLD_LAZY | RTLD_LOCAL).is_null())
        {
            return None;
        }
        let class = Class::get("MTLFXSpatialScalerDescriptor")?;
        let device = d.as_ptr() as *mut Object;

        let probe: BOOL = msg_send![class, respondsToSelector: sel!(supportsDevice:)];
        if probe != NO {
            let ok: BOOL = msg_send![class, supportsDevice: device];
            if ok == NO {
                return None;
            }
        }

        let desc: *mut Object = msg_send![class, alloc];
        let desc: *mut Object = msg_send![desc, init];
        if desc.is_null() {
            return None;
        }
        let _desc = Retained(desc);
        let _: () = msg_send![desc, setInputWidth: input[0] as usize];
        let _: () = msg_send![desc, setInputHeight: input[1] as usize];
        let _: () = msg_send![desc, setOutputWidth: output[0] as usize];
        let _: () = msg_send![desc, setOutputHeight: output[1] as usize];
        let _: () = msg_send![desc, setColorTextureFormat: FORMAT as u64];
        let _: () = msg_send![desc, setOutputTextureFormat: FORMAT as u64];
        let _: () = msg_send![desc, setColorProcessingMode: PERCEPTUAL];
        let raw: *mut Object = msg_send![desc, newSpatialScalerWithDevice: device];
        if raw.is_null() {
            return None;
        }
        // Released on every early return below.
        let scaler = Retained(raw);

        // The source is a render target + shader read; MetalFX must not need more.
        let color_usage: u64 = msg_send![raw, colorTextureUsage];
        let color_usage = MTLTextureUsage::from_bits_truncate(color_usage);
        let source_usage = MTLTextureUsage::RenderTarget | MTLTextureUsage::ShaderRead;
        if !source_usage.contains(color_usage) {
            return None;
        }
        let out_usage: u64 = msg_send![raw, outputTextureUsage];
        let out_usage = MTLTextureUsage::from_bits_truncate(out_usage);

        let td = TextureDescriptor::new();
        td.set_texture_type(MTLTextureType::D2);
        td.set_pixel_format(FORMAT);
        td.set_width(output[0] as u64);
        td.set_height(output[1] as u64);
        td.set_mipmap_level_count(1);
        td.set_storage_mode(MTLStorageMode::Private);
        td.set_usage(out_usage | MTLTextureUsage::ShaderRead);
        if out_usage.contains(MTLTextureUsage::ShaderWrite) {
            return None;
        }
        let texture = super::render::allocate_texture(d, &td)?;
        texture.set_label("MetalFX spatial output");
        Some(Scaler {
            scaler,
            output: texture,
            input,
        })
    }
}
