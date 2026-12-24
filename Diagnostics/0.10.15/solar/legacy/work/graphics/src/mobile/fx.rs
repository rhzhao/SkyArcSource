//! Balanced mode renders into a single color texture for spatial upscaling.
use super::*;
use crate::gpu::attachment;
use foreign_types::ForeignType;
use wgpu::{hal::api::Metal, Texture, TextureUsages};

#[repr(C)]
pub(super) struct Frame {
    queue: *mut c_void,
    color: *mut c_void,
}

pub(super) struct Targets {
    color: Texture,
}

impl Game {
    pub(super) fn draw_fx(&mut self, i: ArcInput, f: &mut Frame) -> ArcInfo {
        let dim = [i.width, i.height];
        if dim != self.size {
            self.fx = None;
            self.renderer.resize(&self.gpu, dim);
            self.size = dim;
        }
        if super::survey::active(){
            if !super::survey::begin(&mut self.session,self.opt.time_of_day){
                return ArcInfo{status:3,..Default::default()};
            }
            self.opt.camera=0; self.opt.fx=true; self.opt.economy=false; self.first=false;
        } else { self.advance(i, false); }
        let gpu = &self.gpu;
        let targets = self.fx.get_or_insert_with(|| Targets {
            color: attachment(
                &gpu.device,
                dim,
                gpu.format,
                1,
                TextureUsages::TEXTURE_BINDING,
            ),
        });
        let mut enc = gpu.device.create_command_encoder(&Default::default());
        let color = targets.color.create_view(&Default::default());
        self.renderer
            .draw(gpu, &mut enc, &color, &self.session, self.opt, None);
        // SAFETY: Swift borrows these objects on the same serial display
        // callback and commits before the next call can replace the targets.
        unsafe {
            let raw =
                |t: &Texture| t.as_hal::<Metal, _, _>(|v| v.unwrap().raw_handle().as_ptr().cast());
            f.color = raw(&targets.color);
            f.queue = enc.as_hal_mut::<Metal, _, _>(|v| v.unwrap().skyarc_queue());
        }
        self.timer.start(i.flags & (1 << 28) != 0);
        if super::survey::active(){
            let tracked=wgpu::hal::metal::flight_time::track_submission(||{gpu.queue.submit(Some(enc.finish()));});
            super::survey::submitted(tracked,self.session.sample(),self.session.rays,self.renderer.map_pending(),dim);
        } else {gpu.queue.submit(Some(enc.finish()));}
        self.timer.finish();
        self.info()
    }
}
