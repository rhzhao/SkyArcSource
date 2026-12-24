//! Build159 gpu.rs 1498..1536 and 1839..1889 on native Metal: airframe
//! wake history, wave crests, spray (aircraft and coastline) and the
//! historical wing-trail eddies. Data and draw dispatch only. The main
//! thread owns the library, pipelines, depth/blend state and the uniform
//! buffer (vertex index 1). Plume, mist, beacon, aircraft and traffic
//! stay with the main renderer.
#[path = "../gpu/surf.rs"]
mod surf;

use super::render::Uploads;
use crate::period::TimeOfDay;
use crate::session::{point, velocity, Sample, Session};
use glam::Vec3;
use metal::{Buffer, DeviceRef, MTLPrimitiveType, RenderCommandEncoderRef, RenderPipelineStateRef};

/// One 12-float instance record, 48 bytes.
type Instance = [f32; 12];
const STRIDE: u64 = std::mem::size_of::<Instance>() as u64;
/// Aircraft wake records, as the wgpu history array (302 + surf::LIMIT).
const WAKE: usize = 302;

#[derive(Default)]
pub(super) struct Effects {
    coast: surf::Coast,
    history: Vec<Instance>,
    spray_upload: Uploads,
    trail_upload: Uploads,
    /// Aircraft wake history followed by coastline anchors.
    instances: Option<Buffer>,
    /// Crest instance range (the last sample only feeds interpolation).
    crest: std::ops::Range<u32>,
    spray: u32,
    eddies: Option<Buffer>,
    trails: u32,
}

impl Effects {
    pub fn cancel_uploads(&mut self, cmd: &metal::CommandBufferRef) {
        self.spray_upload.cancel(cmd);
        self.trail_upload.cancel(cmd);
    }

    /// `eye` is relative to `s.p`. `enabled` is the settings fx switch.
    #[allow(clippy::too_many_arguments)]
    pub fn prepare(
        &mut self,
        d: &DeviceRef,
        cmd: &metal::CommandBufferRef,
        session: Option<&Session>,
        s: Sample,
        eye: Vec3,
        time: TimeOfDay,
        cabin: bool,
        enabled: bool,
    ) {
        self.crest = 0..0;
        self.spray = 0;
        self.trails = 0;
        self.instances = None;
        self.eddies = None;
        if !enabled {
            return;
        }
        let quad = session.is_some_and(Session::is_quad);

        // Historical wing trails.
        if let Some(session) = session.filter(|_| !cabin && !quad) {
            let trails = crate::vapour::segments(session, s);
            let n = trails.len().min(crate::vapour::CAP);
            if n > 0 {
                self.eddies = self
                    .trail_upload
                    .write(d, cmd, bytemuck::cast_slice(&trails[..n]));
                if self.eddies.is_some() {
                    self.trails = n as u32;
                }
            }
        }

        // Wake history: wave crests and aircraft spray.
        let history = &mut self.history;
        history.clear();
        for f in session.into_iter().flat_map(|v| &v.frames) {
            if history.len() == WAKE {
                break;
            }
            if f.extra[14] <= 0. || f.tick as f32 > s.time * 120. + 0.001 {
                continue;
            }
            let p = point(f) - s.p;
            let v = velocity(f) * Vec3::new(1., 0., 1.);
            let dir = v.normalize_or_zero();
            history.push([
                p.x,
                -s.p.y,
                p.z,
                f.tick as f32,
                dir.x,
                dir.z,
                v.length(),
                f.tick as f32 / 120.,
                f.extra[15] as f32,
                f.extra[16] as f32,
                f.extra[17] as f32,
                f.extra[18] as f32,
            ]);
        }
        let count = history.len();
        if time.look().coast_spray {
            let mut anchors = [[0f32; 12]; surf::LIMIT];
            let n = self.coast.gather(s.p + eye, s.p, time.sun(), &mut anchors);
            history.extend_from_slice(&anchors[..n]);
        }
        if history.is_empty() {
            return;
        }
        self.instances = self
            .spray_upload
            .write(d, cmd, bytemuck::cast_slice(history));
        if self.instances.is_none() {
            return;
        }
        self.spray = history.len() as u32;
        // The crest is transparent after 0.63 s, but the mist lasts over
        // two seconds. Leave one preceding sample for interpolation.
        let first = history[..count]
            .partition_point(|v| s.time - v[7] > 0.64)
            .saturating_sub(1);
        if first + 1 < count {
            self.crest = first as u32..count as u32 - 1;
        }
    }

    /// Wave crests (instance i at buffer 0, i + 1 at buffer 8), then spray.
    pub fn waves(
        &self,
        enc: &RenderCommandEncoderRef,
        crest: &RenderPipelineStateRef,
        spray: &RenderPipelineStateRef,
    ) {
        let Some(instances) = self.instances.as_deref() else {
            return;
        };
        if !self.crest.is_empty() {
            enc.set_render_pipeline_state(crest);
            enc.set_vertex_buffer(0, Some(instances), 0);
            enc.set_vertex_buffer(8, Some(instances), STRIDE);
            enc.draw_primitives_instanced_base_instance(
                MTLPrimitiveType::Triangle,
                0,
                144,
                (self.crest.end - self.crest.start) as u64,
                self.crest.start as u64,
            );
        }
        if self.spray > 0 {
            enc.set_render_pipeline_state(spray);
            enc.set_vertex_buffer(0, Some(instances), 0);
            enc.draw_primitives_instanced(
                MTLPrimitiveType::Triangle,
                0,
                6 * 2 * 37,
                self.spray as u64,
            );
        }
    }

    /// Historical wing-trail eddies only.
    pub fn eddies(&self, enc: &RenderCommandEncoderRef, eddy: &RenderPipelineStateRef) {
        let Some(eddies) = self.eddies.as_deref().filter(|_| self.trails > 0) else {
            return;
        };
        enc.set_render_pipeline_state(eddy);
        enc.set_vertex_buffer(0, Some(eddies), 0);
        enc.draw_primitives_instanced(MTLPrimitiveType::Triangle, 0, 6, self.trails as u64);
    }
}
