//! Native Metal hardware ray tracing: one primitive acceleration structure
//! built from a packed triangle soup, bound to the fragment stage at
//! `[[buffer(2)]]` as `primitive_acceleration_structure`.
//!
//! No software fallback: anything short of hardware ray tracing usable from
//! render pipelines (Apple9+ GPU, OS support, real device) is an `Err`.

use foreign_types::ForeignType;
use metal::{
    AccelerationStructure, AccelerationStructureGeometryDescriptor,
    AccelerationStructureTriangleGeometryDescriptor, Array, Buffer, CommandQueueRef, DeviceRef,
    MTLAttributeFormat, MTLCommandBufferStatus, MTLGPUFamily, MTLResourceOptions,
    PrimitiveAccelerationStructureDescriptor, RenderCommandEncoderRef,
};
use objc::runtime::{Object, BOOL, NO};
use objc::{msg_send, sel, sel_impl};

/// Fragment buffer index of `primitive_acceleration_structure`.
const BIND_INDEX: u64 = 2;

/// Owns the compacted acceleration structure. `metal::AccelerationStructure`
/// is a retained `id<MTLAccelerationStructure>` and is `Send + Sync`, so a
/// background worker can build `Rays` and hand it to the render thread.
pub(super) struct Rays {
    structure: AccelerationStructure,
    triangles: usize,
}

// Compile-time proof that the build result can cross threads.
const _: fn() = || {
    fn send<T: Send>() {}
    send::<Rays>();
};

impl Rays {
    /// Builds synchronously (blocks until the GPU finishes); call from a
    /// background worker. `points` is a triangle soup: every 3 points form
    /// one triangle, no indices.
    pub(super) fn build(
        d: &DeviceRef,
        q: &CommandQueueRef,
        points: &[[f32; 3]],
    ) -> Result<Self, String> {
        support(d)?;
        if points.is_empty() || points.len() % 3 != 0 {
            return Err(format!(
                "ray: triangle soup needs a non-zero multiple of 3 points, got {}",
                points.len()
            ));
        }
        if points.iter().flatten().any(|v| !v.is_finite()) {
            return Err("ray: triangle soup contains non-finite coordinates".into());
        }
        let triangles = points.len() / 3;
        if triangles > u32::MAX as usize {
            return Err(format!("ray: {triangles} triangles exceed Metal limits"));
        }
        // Descriptors, NSArray and command buffers are autoreleased; a worker
        // thread has no ambient pool, so drain one around the whole build.
        objc::rc::autoreleasepool(|| {
            let vertices = super::render::buffer(d, bytemuck::cast_slice(points))
                .ok_or("ray: vertex buffer allocation failed")?;
            build_inner(d, q, vertices, triangles)
        })
    }

    /// Same as `build`, but takes an already filled shared buffer of packed
    /// `float3` triangle-soup vertices (`triangles * 3` of them), so callers
    /// can stream geometry straight into Metal memory without a CPU copy.
    /// Coordinates must already be finite.
    pub(super) fn build_buffer(
        d: &DeviceRef,
        q: &CommandQueueRef,
        vertices: Buffer,
        triangles: usize,
    ) -> Result<Self, String> {
        support(d)?;
        if triangles == 0 || triangles > u32::MAX as usize {
            return Err(format!("ray: unusable triangle count {triangles}"));
        }
        if vertices.length() < (triangles * 36) as u64 {
            return Err("ray: vertex buffer shorter than triangle count".into());
        }
        objc::rc::autoreleasepool(|| build_inner(d, q, vertices, triangles))
    }

    pub(super) fn bind(&self, encoder: &RenderCommandEncoderRef) {
        // setFragmentAccelerationStructure also makes it resident for the pass.
        encoder.set_fragment_acceleration_structure(BIND_INDEX, Some(&self.structure));
    }

    #[allow(dead_code)]
    pub(super) fn triangles(&self) -> usize {
        self.triangles
    }
}

/// True when hardware ray tracing from render pipelines is usable.
#[allow(dead_code)]
pub(super) fn supported(d: &DeviceRef) -> bool {
    support(d).is_ok()
}

/// Hardware + OS + non-simulator gate.
pub(super) fn support(d: &DeviceRef) -> Result<(), String> {
    if cfg!(all(
        target_os = "ios",
        any(target_abi = "sim", target_arch = "x86_64")
    )) {
        return Err("ray: iOS Simulator has no hardware ray tracing".into());
    }
    let name = d.name().to_owned();
    if name.contains("Simulator") {
        return Err(format!("ray: simulated device {name:?} unsupported"));
    }
    // OS: render-stage ray tracing needs macOS 12 / iOS 15; probing the
    // selectors avoids an unrecognized-selector abort on older systems.
    let obj = d as *const DeviceRef as *mut Object;
    if !responds(obj, sel!(supportsRaytracing))
        || !responds(obj, sel!(supportsRaytracingFromRender))
        || !responds(obj, sel!(accelerationStructureSizesWithDescriptor:))
    {
        return Err(
            "ray: OS lacks Metal render-stage ray tracing (needs macOS 12 / iOS 15+)".into(),
        );
    }
    // Hardware: Apple9 (A17 Pro / M3 and later) is the first family with
    // dedicated ray-tracing units; earlier GPUs only emulate.
    if !d.supports_family(MTLGPUFamily::Apple9) {
        return Err(format!(
            "ray: {name} is below Apple9, no hardware ray tracing"
        ));
    }
    if !d.supports_raytracing() {
        return Err(format!("ray: {name} reports no ray tracing support"));
    }
    let from_render: BOOL = unsafe { msg_send![obj, supportsRaytracingFromRender] };
    if from_render == NO {
        return Err(format!(
            "ray: {name} cannot ray trace from render pipelines"
        ));
    }
    Ok(())
}

fn responds(obj: *mut Object, s: objc::runtime::Sel) -> bool {
    let r: BOOL = unsafe { msg_send![obj, respondsToSelector: s] };
    r != NO
}

fn build_inner(
    d: &DeviceRef,
    q: &CommandQueueRef,
    vertices: Buffer,
    triangles: usize,
) -> Result<Rays, String> {
    let stride = std::mem::size_of::<[f32; 3]>() as u64; // packed_float3
    let geometry = AccelerationStructureTriangleGeometryDescriptor::descriptor();
    geometry.set_vertex_buffer(Some(&vertices));
    geometry.set_vertex_buffer_offset(0);
    geometry.set_vertex_stride(stride);
    geometry.set_triangle_count(triangles as u64);
    geometry.set_opaque(true);
    let gobj = geometry.as_ptr() as *mut Object;
    if responds(gobj, sel!(setVertexFormat:)) {
        // macOS 13 / iOS 16; Float3 (packed) is also the default before that.
        geometry.set_vertex_format(MTLAttributeFormat::Float3);
    }
    let geometry: AccelerationStructureGeometryDescriptor = geometry.into();
    let primitive = PrimitiveAccelerationStructureDescriptor::descriptor();
    primitive.set_geometry_descriptors(Array::from_slice(&[&*geometry]));

    let sizes = d.acceleration_structure_sizes_with_descriptor(&primitive);
    if sizes.acceleration_structure_size == 0 {
        return Err("ray: Metal reported a zero-sized acceleration structure".into());
    }
    let full = new_structure(d, sizes.acceleration_structure_size)?;
    let allocate = |size: u64, options: MTLResourceOptions| unsafe {
        let raw: *mut Object = msg_send![d, newBufferWithLength:size options:options.bits()];
        if raw.is_null() {
            Err("ray: scratch allocation failed")
        } else {
            Ok(Buffer::from_ptr(raw.cast()))
        }
    };
    let scratch = allocate(
        sizes.build_scratch_buffer_size.max(1),
        MTLResourceOptions::StorageModePrivate,
    )?;
    let compacted = allocate(4, MTLResourceOptions::StorageModeShared)?;
    // Pass 1: build + query compacted size.
    let cb = q.new_command_buffer();
    cb.set_label("SkyArc ray build");
    let enc = cb.new_acceleration_structure_command_encoder();
    enc.build_acceleration_structure(&full, &primitive, &scratch, 0);
    enc.write_compacted_acceleration_structure_size(&full, &compacted, 0);
    enc.end_encoding();
    cb.commit();
    cb.wait_until_completed();
    finished(cb, "build")?;
    // The structure owns its copy now; release inputs before compaction so
    // they never coexist with the compacted allocation.
    drop(primitive);
    drop(geometry);
    drop(vertices);
    drop(scratch);

    let size = unsafe { *(compacted.contents() as *const u32) } as u64;
    if size == 0 || size >= sizes.acceleration_structure_size {
        // Compaction would not help; keep the full structure.
        return Ok(Rays {
            structure: full,
            triangles,
        });
    }

    // Pass 2: compact into a tight allocation; `full`/`scratch` drop after.
    let structure = new_structure(d, size)?;
    let cb = q.new_command_buffer();
    cb.set_label("SkyArc ray compact");
    let enc = cb.new_acceleration_structure_command_encoder();
    enc.copy_and_compact_acceleration_structure(&full, &structure);
    enc.end_encoding();
    cb.commit();
    cb.wait_until_completed();
    finished(cb, "compact")?;
    Ok(Rays {
        structure,
        triangles,
    })
}

fn new_structure(d: &DeviceRef, size: u64) -> Result<AccelerationStructure, String> {
    let raw: *mut Object = unsafe { msg_send![d, newAccelerationStructureWithSize:size] };
    if raw.is_null() {
        return Err(format!(
            "ray: acceleration structure allocation of {size} bytes failed"
        ));
    }
    Ok(unsafe { AccelerationStructure::from_ptr(raw.cast()) })
}

fn finished(cb: &metal::CommandBufferRef, stage: &str) -> Result<(), String> {
    match cb.status() {
        MTLCommandBufferStatus::Completed => Ok(()),
        status => {
            let err: *mut Object = unsafe { msg_send![cb, error] };
            let detail = if err.is_null() {
                String::new()
            } else {
                unsafe {
                    let desc: *mut Object = msg_send![err, localizedDescription];
                    let utf8: *const std::os::raw::c_char = msg_send![desc, UTF8String];
                    if utf8.is_null() {
                        String::new()
                    } else {
                        std::ffi::CStr::from_ptr(utf8)
                            .to_string_lossy()
                            .into_owned()
                    }
                }
            };
            Err(format!("ray: GPU {stage} failed ({status:?}) {detail}"))
        }
    }
}
