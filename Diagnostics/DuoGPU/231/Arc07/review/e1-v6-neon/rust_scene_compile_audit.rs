// Realistic borrow-checker & type-signature audit of E1 v6's scene.rs / render.rs / trial.rs patches
// against real f230 types (Uniforms = 192 u32s, metal 0.31, bytemuck, serde, serde_json).
// Never builds the full app or touches GPU.
#![allow(unused, dead_code)]

mod apple {
    pub mod frame {
        #[repr(C)]
        #[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable)]
        pub(super) struct Uniforms {
            pub vp: [f32; 16],
            pub inv: [f32; 16],
            pub body: [f32; 16],
            pub light: [f32; 16],
            pub district: [f32; 16],
            pub eye: [f32; 4],
            pub origin: [f32; 4],
            pub sun: [f32; 4],
            pub controls: [f32; 4],
            pub tail: [f32; 4],
            pub flap: [f32; 4],
            pub power: [f32; 4],
            pub gear: [f32; 4],
            pub size: [f32; 4],
            pub direction: [f32; 4],
            pub pavement: [[f32; 4]; 3],
            pub flight: [f32; 4],
            pub panel: [f32; 4],
            pub engine: [f32; 4],
            pub seat: [f32; 4],
            pub page: [f32; 4],
            pub system: [f32; 4],
            pub tanks: [f32; 4],
            pub pulse: [f32; 4],
            pub aero: [f32; 4],
            pub climate: [f32; 4],
            pub optics: [f32; 4],
            pub atmosphere: [f32; 4],
            pub canopy_origin: [f32; 4],
            pub parallel_field: [f32; 4],
            pub leaf_center: [f32; 4],
        }
        const _: () = assert!(std::mem::size_of::<Uniforms>() == 192 * 4);
    }
    pub mod geometry {
        use metal::{Buffer, MTLIndexType, RenderCommandEncoderRef};
        use std::ops::Range;
        pub(super) struct Tile {
            pub id: usize,
            pub far: Range<u32>,
        }
        pub(super) struct Geometry {
            pub len: u32,
            pub facade: bool,
            pub v: Buffer,
            i: Buffer,
            pub scenery: Vec<Tile>,
        }
        impl Geometry {
            pub fn main_index_bytes219(&self) -> u32 { 4 }
            pub fn index_bytes219(&self) -> u32 { 4 }
            pub fn generation219(&self) -> u64 { 0 }
            pub fn witness_indices219(&self) -> (MTLIndexType, &Buffer) { (MTLIndexType::UInt32, &self.i) }
            pub fn draw(&self, _e: &RenderCommandEncoderRef, _ix: Range<u32>) {}
        }
    }
    pub mod gp219 {
        pub(super) fn crc<T: bytemuck::Pod>(_b: &[T]) -> u32 { 0 }
        pub(super) fn generation() -> u64 { 1 }
    }
    pub mod lab218 {
        #[derive(Default, Clone, Copy)]
        pub(super) struct Stats { pub library: u8 }
        pub(super) fn lib_origin(_i: u8) -> &'static str { "" }
        pub(super) fn lib_sha(_i: u8) -> &'static str { "" }
        pub(super) fn actual() -> String { String::new() }
        pub(super) fn actual_for(_i: u8) -> &'static str { "" }
        pub(super) fn requested() -> &'static str { "F" }
        pub(super) fn partial() -> &'static str { "" }
        pub(super) fn seal() -> String { String::new() }
        pub(super) fn resources() -> &'static str { "" }
        pub(super) fn content() -> &'static str { "" }
    }
    pub mod render {
        pub struct Sample { pub arc49: bool }
        pub(super) struct View {
            pub pose: Sample,
            pub camera: u8,
            pub period: u8,
            pub quality: u8,
            pub preview: bool,
            pub map: bool,
            pub rays: bool,
        }
    }
    pub mod trial {
        use super::render::View;
        use std::{fs, io::{self, Write}};
        use metal::*;
        pub mod nora {
            pub const PHOTOS: [usize; 5] = [150, 264, 429, 504, 549];
            pub fn marker(_: f32) -> usize { 1 }
            pub fn frame_time(_: usize) -> f32 { 0. }
        }
        struct Row { sample218: (super::lab218::Stats, (u32, u64, bool)) }
        pub(super) struct Trial {
            capture232: Option<Box<Run232>>,
            interrupted: bool,
            pub photos: bool,
            frames: Vec<Row>,
            path: std::path::PathBuf,
            local: f32,
            id: usize,
        }
        impl Trial {
            fn capture(&self) -> bool { false }
            fn motion_index219(&self, _k: usize) -> Option<usize> { None }
        }
        include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1/samples/v6/guard_generated.rs");
        include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1/observe232.rs");
    }
    pub mod scene {
        use super::{frame::Uniforms, geometry::{Geometry, Tile}, render::View, trial::Bindings232};
        use metal::*;
        use std::ops::Range;
        pub(super) struct Programs {
            pub facade: RenderPipelineState,
            pub facade_mirror: RenderPipelineState,
            pub town: RenderPipelineState,
            pub mirror_land: RenderPipelineState,
        }
        pub(super) struct Scene {
            pub(super) capture232: Option<Box<Bindings232>>,
            epoch232: u64,
            raster: Programs,
            daylight: Option<Programs>,
            night_town: Option<RenderPipelineState>,
            city: Vec<Geometry>,
            experiment218: super::lab218::Stats,
            poses: Vec<[f32; 11]>,
        }
        fn subset_ranges232<'a>(
            tiles: &'a [Tile],
            mut visible: impl FnMut(&'a Tile) -> bool,
            mut emit: impl FnMut(Range<u32>),
        ) {
            let mut ix: Range<u32> = 0..0;
            for t in tiles.iter().filter(|t| visible(t)) {
                if ix.end != t.far.start {
                    emit(ix);
                    ix = t.far.clone();
                } else {
                    ix.end = t.far.end;
                }
            }
            emit(ix);
        }
        fn reflected_runs(
            m: &Geometry,
            e: &RenderCommandEncoderRef,
            tiles: &[Tile],
            opaque: &RenderPipelineStateRef,
            clipped: &RenderPipelineStateRef,
            mut visible: impl FnMut(&Tile) -> bool,
            mut watch: Option<(usize, &mut Bindings232)>,
        ) {
            for t in tiles.iter().filter(|t| visible(t)) {
                let (a, b) = (t.far.start, t.far.end);
                m.draw(e, a..b);
                if let Some((page, proof)) = watch.as_mut() {
                    proof.draw(true, *page, opaque, m, a, b);
                }
            }
        }
        impl Scene {
            fn bind(&self, _e: &RenderCommandEncoderRef, _u: &Uniforms) -> [u32; 3] { [16, 16, 16] }
            pub(super) fn encode_snapshot(
                &mut self,
                e: &RenderCommandEncoderRef,
                u: &Uniforms,
                v: &View,
                measured: bool,
                eligible_night: bool,
                fine: &[(Tile, &Geometry)],
                traffic: Option<((), u64)>,
            ) {
                let pipes = self.daylight.as_ref().unwrap_or(&self.raster);
                if measured && self.capture232.is_some() && self.epoch232 == 0 {
                    self.epoch232 = super::gp219::generation();
                }
                let bound232 = self.bind(e, u);
                if let Some(proof) = self.capture232.as_deref_mut().filter(|_| measured) {
                    proof.bind(true, self.epoch232, u, v, [768, 541],
                        self.experiment218.library, bound232, true, &self.city);
                }
                for (page232, m) in self.city.iter().enumerate() {
                    let (opaque, clipped) = if m.facade {
                        (&pipes.facade, &pipes.facade_mirror)
                    } else {
                        (&pipes.town, &pipes.mirror_land)
                    };
                    reflected_runs(
                        m, e, &m.scenery, opaque, clipped, |_| true,
                        self.capture232.as_deref_mut().filter(|_| measured).map(|p| (page232, p)),
                    );
                }
                let bound232 = self.bind(e, u);
                if let Some(proof) = self.capture232.as_deref_mut().filter(|_| measured) {
                    proof.bind(false, self.epoch232, u, v, [1536, 1081],
                        self.experiment218.library, bound232, true, &self.city);
                }
                let town = if eligible_night { self.night_town.as_ref().unwrap_or(&pipes.town) } else { &pipes.town };
                for (page, m) in self.city.iter().enumerate() {
                    let pipe = if m.facade { &pipes.facade } else { town };
                    e.set_render_pipeline_state(pipe);
                    subset_ranges232(&m.scenery, |_| true, |ix| {
                        let (a, b) = (ix.start, ix.end);
                        m.draw(e, ix);
                        if let Some(proof) = self.capture232.as_deref_mut().filter(|_| measured) {
                            proof.draw(false, page, pipe, m, a, b);
                        }
                    });
                }
                if let Some(proof) = self.capture232.as_deref_mut().filter(|_| measured) {
                    proof.fine = fine.iter().map(|(tile, _)| tile.id).collect();
                    if traffic.as_ref().map_or(0, |(_, n)| *n) == self.poses.len() as u64 {
                        proof.vehicles = Some(self.poses.iter().map(|p| p.map(f32::to_bits)).collect());
                    }
                }
            }
        }
    }
}
