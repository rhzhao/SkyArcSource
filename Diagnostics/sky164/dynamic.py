from pathlib import Path
base=Path("graphics/src/apple")
p=base/'render.rs';s=p.read_text()
s=s.replace('const HUD_SLOTS: usize = 4;', '''const IN_FLIGHT:usize=3;
const HUD_SLOTS: usize = IN_FLIGHT+1;''').replace('self.submitted.len() >= 3','self.submitted.len() >= IN_FLIGHT')
s=s.replace('pub(super) struct View {','''/// One stream writes once per encoded frame. A slot belongs to the exact
/// command reading it. Keep at most three buffers, including during resize.
#[derive(Default)]
pub(super) struct Uploads(Vec<(Buffer,CommandBuffer)>);
impl Uploads {
    pub fn write(&mut self, d:&DeviceRef,cmd:&CommandBufferRef,bytes:&[u8])->Option<Buffer>{
        if bytes.is_empty(){return None;}
        let idle=self.0.iter().position(|(_,user)|matches!(user.status(),
            MTLCommandBufferStatus::Completed|MTLCommandBufferStatus::Error));
        let size=bytes.len() as u64;
        if let Some(i)=idle {
            let (dst,user)=&mut self.0[i];
            if dst.length() < size {*dst=shared(d,size.next_multiple_of(4096)).ok()?;}
            // SAFETY: the sole previous reader retired, and the new buffer
            // owns at least bytes.len() bytes. The CPU source is separate.
            unsafe{std::ptr::copy_nonoverlapping(bytes.as_ptr(),dst.contents().cast(),bytes.len());}
            *user=cmd.to_owned();
            Some(dst.clone())
        }else if self.0.len()<IN_FLIGHT {
            let dst=shared(d,size.next_multiple_of(4096)).ok()?;
            unsafe{std::ptr::copy_nonoverlapping(bytes.as_ptr(),dst.contents().cast(),bytes.len());}
            self.0.push((dst.clone(),cmd.to_owned()));
            Some(dst)
        }else {
            // A nonstandard caller with more frames in flight remains safe.
            buffer(d,bytes)
        }
    }
    pub fn cancel(&mut self,cmd:&CommandBufferRef){
        self.0.retain(|(_,user)|!std::ptr::eq(&**user,cmd));
    }
}

pub(super) struct View {''')
s=s.replace('let Some(drawable) = self.layer.next_drawable() else {\n            if let Some(scene) = &mut self.scene {','let Some(drawable) = self.layer.next_drawable() else {\n            if let Some(scene) = &mut self.scene {\n                scene.cancel_uploads(cmd);')
p.write_text(s)
p=base/'effects.rs';s=p.read_text().replace('use crate::period', 'use super::render::Uploads;\nuse crate::period')
s=s.replace('    coast: surf::Coast,','''    coast: surf::Coast,
    history:Vec<Instance>,
    spray_upload:Uploads,
    trail_upload:Uploads,''')
s=s.replace('impl Effects {','''impl Effects {
    pub fn cancel_uploads(&mut self,cmd:&metal::CommandBufferRef) {
        self.spray_upload.cancel(cmd);
        self.trail_upload.cancel(cmd);
    }
''')
s=s.replace('        d: &DeviceRef,','        d: &DeviceRef,\n        cmd:&metal::CommandBufferRef,')
s=s.replace('super::render::buffer(d, bytemuck::cast_slice(&trails[..n]))','self.trail_upload.write(d,cmd,bytemuck::cast_slice(&trails[..n]))')
s=s.replace('let mut history: Vec<Instance> = Vec::with_capacity(WAKE + surf::LIMIT);','let history=&mut self.history; history.clear();')
s=s.replace('super::render::buffer(d, bytemuck::cast_slice(&history))','self.spray_upload.write(d,cmd,bytemuck::cast_slice(history))')
p.write_text(s)
p=base/'scene.rs';s=p.read_text().replace('    cars: Vec<Cars>,','''    cars: Vec<Cars>,
    car_upload:super::render::Uploads,
    poses: Vec<[f32;11]>,''')
s=s.replace('            cars,','            cars,car_upload:Default::default(),poses:Vec::new(),')
s=s.replace('    pub fn invalidate_shadows','''    pub fn cancel_uploads(&mut self,cmd:&CommandBufferRef){
        self.car_upload.cancel(cmd);
        self.effects.cancel_uploads(cmd);
    }
    pub fn invalidate_shadows''')
s=s.replace('    fn traffic(\n        &self,','''    #[allow(clippy::too_many_arguments)]
    fn traffic(
        cars:&[Cars],
        poses:&mut Vec<[f32;11]>,
        upload:&mut super::render::Uploads,
        cmd:&CommandBufferRef,''')
s=s.replace('    ) -> Option<Buffer> {\n        let f', '    ) -> Option<(Buffer,u64)> {\n        let f').replace('let mut poses = Vec::with_capacity(f.count);','poses.clear();poses.reserve(f.count);').replace('zip(&self.cars)','zip(cars)')
s=s.replace('let batch = buffer(d, bytemuck::cast_slice(&poses))?;','let batch = upload.write(d,cmd,bytemuck::cast_slice(poses))?;').replace('Some(batch)\n    }\n    pub fn encode','Some((batch,poses.len() as u64))\n    }\n    pub fn encode')
s=s.replace('.prepare(d, session, s, eye, time, cabin, !v.preview);','.prepare(d,cmd, session, s, eye, time, cabin, !v.preview);')
s=s.replace('self.traffic(d, e, pipes, absolute, s.time, &clip, cutoff)','Self::traffic(&self.cars,&mut self.poses,&mut self.car_upload,cmd,d,e,pipes,absolute,s.time,&clip,cutoff)').replace('Some(batch) = traffic.filter','Some((batch,n)) = traffic.filter').replace('30, batch.length() / 44','30,n')
p.write_text(s)
