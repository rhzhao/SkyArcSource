//! MetalFX ObjC ABI as declared by the MacOSX27.3 MTLFXTemporalScaler.h.
//! Resolve independently of the Spatial scaler, once per process.
use super::super::pipeline::DEPTH;
use super::{COLOR16, MASK, MOTION};
use foreign_types::ForeignTypeRef;
use metal::{CommandBufferRef, DeviceRef, MTLTextureUsage, TextureRef};
use objc::runtime::{Class, Object, BOOL, NO, YES};
use objc::{msg_send, sel, sel_impl};

use std::{
    ffi::{c_char, c_int, c_void},
    sync::OnceLock,
};
fn framework() -> bool {
    extern "C" {
        fn dlopen(path: *const c_char, mode: c_int) -> *mut c_void;
    }
    static LOADED: OnceLock<bool> = OnceLock::new();
    *LOADED.get_or_init(|| unsafe {
        // RTLD_LOCAL | RTLD_LAZY. Keep the class registered for the process.
        !dlopen(
            b"/System/Library/Frameworks/MetalFX.framework/MetalFX\0"
                .as_ptr()
                .cast(),
            5,
        )
        .is_null()
    })
}

struct Owned(*mut Object);
impl Drop for Owned {
    fn drop(&mut self) {
        unsafe {
            let _: () = msg_send![self.0, release];
        }
    }
}
pub(super) struct Native {
    scaler: Owned,
    pub(super) color: MTLTextureUsage,
    pub(super) depth: MTLTextureUsage,
    pub(super) motion: MTLTextureUsage,
    pub(super) reactive: MTLTextureUsage,
    pub(super) output: MTLTextureUsage,
}

fn supports_extent(min: f32, max: f32, [w, h]: [u32; 2], [ow, oh]: [u32; 2]) -> bool {
    if w == 0
        || h == 0
        || ow < w
        || oh < h
        || !min.is_finite()
        || !max.is_finite()
        || min <= 0.
        || min > max
    {
        return false;
    }
    [ow as f32 / w as f32, oh as f32 / h as f32]
        .into_iter()
        .all(|ratio| ratio >= min - 1e-5 && ratio <= max + 1e-5)
}

impl Native {
    // Probe before building the extra primary pipelines on the scene loader.
    // The full texture usages are still validated on the constructed scaler.
    fn capabilities(d: &DeviceRef) -> Result<(&'static Class, f32, f32), String> {
        if !framework() {
            return Err("MetalFX framework unavailable".into());
        }
        objc::rc::autoreleasepool(|| unsafe {
            let class = Class::get("MTLFXTemporalScalerDescriptor")
                .ok_or("no temporal scaler descriptor")?;
            let dev = d.as_ptr() as *mut Object;
            let probe: BOOL = msg_send![class,respondsToSelector:sel!(supportsDevice:)];
            if probe == NO {
                return Err("missing temporal capability query".into());
            }
            let ok: BOOL = msg_send![class,supportsDevice:dev];
            if ok == NO {
                return Err("temporal scaling unsupported by Metal device".into());
            }
            let has_min: BOOL =
                msg_send![class,respondsToSelector:sel!(supportedInputContentMinScaleForDevice:)];
            let has_max: BOOL =
                msg_send![class,respondsToSelector:sel!(supportedInputContentMaxScaleForDevice:)];
            if has_min != NO && has_max != NO {
                let min: f32 = msg_send![class,supportedInputContentMinScaleForDevice:dev];
                let max: f32 = msg_send![class,supportedInputContentMaxScaleForDevice:dev];
                for selector in [
                    sel!(setReactiveMaskTextureEnabled:),
                    sel!(setReactiveMaskTextureFormat:),
                    sel!(setRequiresSynchronousInitialization:),
                    sel!(newTemporalScalerWithDevice:),
                ] {
                    if class.instance_method(selector).is_none() {
                        return Err("required MetalFX selector unavailable".into());
                    }
                }
                if !min.is_finite() || !max.is_finite() || min <= 0. || max <= 1. || max < min {
                    return Err("invalid MetalFX temporal scaling limits".into());
                }
                Ok((class, min, max))
            } else {
                Err("MetalFX scale query unavailable".into())
            }
        })
    }
    pub(super) fn available(d: &DeviceRef) -> bool {
        Self::capabilities(d)
            .map_err(|why| eprintln!("Skipping temporal primary pipelines ({why})"))
            .is_ok()
    }
    pub(super) fn new(d: &DeviceRef, [w, h]: [u32; 2], [ow, oh]: [u32; 2]) -> Result<Self, String> {
        let (class, min, max) = Self::capabilities(d)?;
        if !supports_extent(min, max, [w, h], [ow, oh]) {
            return Err("requested ratio outside MetalFX temporal range".into());
        }
        eprintln!(
            "Arc07 T2 MetalFX device scale range [{min},{max}], requested {} × {}",
            ow as f32 / w as f32,
            oh as f32 / h as f32
        );
        objc::rc::autoreleasepool(|| unsafe {
            let dev = d.as_ptr() as *mut Object;
            let desc: *mut Object = msg_send![class, alloc];
            if desc.is_null() {
                return Err("temporal descriptor allocation failed".into());
            }
            let desc: *mut Object = msg_send![desc, init];
            if desc.is_null() {
                return Err("temporal descriptor initialization failed".into());
            }
            let _desc = Owned(desc);
            let _: () = msg_send![desc,setInputWidth:w as usize];
            let _: () = msg_send![desc,setInputHeight:h as usize];
            let _: () = msg_send![desc,setOutputWidth:ow as usize];
            let _: () = msg_send![desc,setOutputHeight:oh as usize];
            let _: () = msg_send![desc,setColorTextureFormat:COLOR16 as u64];
            let _: () = msg_send![desc,setDepthTextureFormat:DEPTH as u64];
            let _: () = msg_send![desc,setMotionTextureFormat:MOTION as u64];
            let _: () = msg_send![desc,setOutputTextureFormat:COLOR16 as u64];
            let _: () = msg_send![desc,setReactiveMaskTextureFormat:MASK as u64];
            let _: () = msg_send![desc,setReactiveMaskTextureEnabled:YES];
            let _: () = msg_send![desc,setAutoExposureEnabled:NO];
            // Do not block a live drawable on first use or a resize.
            // The offline measurement harness must start in steady state.
            let sync = if cfg!(test) { YES } else { NO };
            let _: () = msg_send![desc,setRequiresSynchronousInitialization:sync];
            // Motion is in input pixels with no sample jitter. These are the
            // pre-27 defaults. Probe both optional setters independently.
            let jitter: BOOL =
                msg_send![desc,respondsToSelector:sel!(setJitteredMotionVectorsEnabled:)];
            if jitter != NO {
                let _: () = msg_send![desc,setJitteredMotionVectorsEnabled:NO];
            }
            let high: BOOL =
                msg_send![desc,respondsToSelector:sel!(setOutputResolutionMotionVectorsEnabled:)];
            if high != NO {
                let _: () = msg_send![desc,setOutputResolutionMotionVectorsEnabled:NO];
            }
            let raw: *mut Object = msg_send![desc,newTemporalScalerWithDevice:dev];
            if raw.is_null() {
                return Err("newTemporalScalerWithDevice returned nil".into());
            }
            let scaler = Owned(raw);
            for selector in [
                sel!(setReactiveMaskTexture:),
                sel!(setReset:),
                sel!(setDepthReversed:),
                sel!(encodeToCommandBuffer:),
            ] {
                let available: BOOL = msg_send![raw,respondsToSelector:selector];
                if available == NO {
                    return Err("incomplete temporal scaler interface".into());
                }
            }
            let usage = |bits: u64| {
                MTLTextureUsage::from_bits(bits).ok_or("unrecognized MetalFX texture usage")
            };
            let color = usage(msg_send![raw, colorTextureUsage])?;
            let depth = usage(msg_send![raw, depthTextureUsage])?;
            let motion = usage(msg_send![raw, motionTextureUsage])?;
            let output = usage(msg_send![raw, outputTextureUsage])?;
            let modern: BOOL = msg_send![raw,respondsToSelector:sel!(reactiveMaskTextureUsage)];
            let reactive = if modern != NO {
                usage(msg_send![raw, reactiveMaskTextureUsage])?
            } else {
                let legacy: BOOL = msg_send![raw,respondsToSelector:sel!(reactiveTextureUsage)];
                if legacy == NO {
                    return Err("no reactive usage selector".into());
                }
                usage(msg_send![raw, reactiveTextureUsage])?
            };
            let _: () = msg_send![raw,setInputContentWidth:w as usize];
            let _: () = msg_send![raw,setInputContentHeight:h as usize];
            let _: () = msg_send![raw,setPreExposure:1.0f32];
            let _: () = msg_send![raw,setDepthReversed:YES];
            let _: () = msg_send![raw,setMotionVectorScaleX:1.0f32];
            let _: () = msg_send![raw,setMotionVectorScaleY:1.0f32];
            eprintln!("Arc07 T2 native Temporal {w}×{h} -> {ow}×{oh} reactiveUsage27={} depth=reverse motion=input-pixels",modern!=NO);
            Ok(Self {
                scaler,
                color,
                depth,
                motion,
                reactive,
                output,
            })
        })
    }
    pub(super) fn encode(
        &self,
        cmd: &CommandBufferRef,
        textures: [&TextureRef; 5],
        jitter: [f32; 2],
        reset: bool,
    ) {
        let [color, depth, motion, mask, out] = textures.map(|t| t.as_ptr() as *mut Object);
        let s = self.scaler.0;
        let cb = cmd.as_ptr() as *mut Object;
        let forget = if reset { YES } else { NO };
        unsafe {
            let _: () = msg_send![s,setColorTexture:color];
            let _: () = msg_send![s,setDepthTexture:depth];
            let _: () = msg_send![s,setMotionTexture:motion];
            let _: () = msg_send![s,setReactiveMaskTexture:mask];
            let _: () = msg_send![s,setOutputTexture:out];
            let _: () = msg_send![s,setJitterOffsetX:jitter[0]];
            let _: () = msg_send![s,setJitterOffsetY:jitter[1]];
            let _: () = msg_send![s,setReset:forget];
            let _: () = msg_send![s,encodeToCommandBuffer:cb];
            let nil: *mut Object = std::ptr::null_mut();
            let _: () = msg_send![s,setColorTexture:nil];
            let _: () = msg_send![s,setDepthTexture:nil];
            let _: () = msg_send![s,setMotionTexture:nil];
            let _: () = msg_send![s,setReactiveMaskTexture:nil];
            let _: () = msg_send![s,setOutputTexture:nil];
        }
    }
}

#[cfg(test)]
mod extent_tests {
    use super::supports_extent;

    #[test]
    fn scaler_extent_uses_both_axes_and_rejects_bad_capabilities() {
        let input = [1536, 1081];
        let output = [2853, 2007];
        assert!(supports_extent(1., 2., input, output));
        assert!(supports_extent(1., 1., input, input));
        assert!(!supports_extent(1.1, 2., input, input));
        assert!(!supports_extent(1., 2., input, [3073, 2007]));
        assert!(!supports_extent(1., 2., input, [2853, 2163]));
        assert!(!supports_extent(0.5, 3., input, [1535, 1081]));
        assert!(!supports_extent(1., 2., [0, 1081], output));
        for (a, b) in [(0., 2.), (2., 1.), (f32::NAN, 2.), (1., f32::INFINITY)] {
            assert!(!supports_extent(a, b, input, output));
        }
    }
}
