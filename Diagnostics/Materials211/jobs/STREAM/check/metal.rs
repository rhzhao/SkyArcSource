use std::ffi::c_void;
pub struct Buffer { data: std::cell::UnsafeCell<Box<[u64]>>, len: u64 }
impl Buffer {
    pub fn new(len: u64) -> Self { Buffer { data: std::cell::UnsafeCell::new(vec![0u64; ((len + 7) / 8) as usize].into_boxed_slice()), len } }
    pub fn length(&self) -> u64 { self.len }
    pub fn contents(&self) -> *mut c_void { unsafe { (*self.data.get()).as_mut_ptr().cast() } }
}
pub struct DeviceRef;
pub struct RenderCommandEncoderRef;
impl RenderCommandEncoderRef {
    pub fn set_vertex_buffer(&self, _: u64, _: Option<&Buffer>, _: u64) {}
    pub fn draw_indexed_primitives(&self, _: MTLPrimitiveType, _: u64, _: MTLIndexType, _: &Buffer, _: u64) {}
    pub fn draw_primitives_instanced(&self, _: MTLPrimitiveType, _: u64, _: u64, _: u64) {}
}
#[derive(Clone, Copy, Debug, PartialEq)] pub enum MTLIndexType { UInt16, UInt32 }
#[derive(Clone, Copy)] pub enum MTLPrimitiveType { Triangle }
