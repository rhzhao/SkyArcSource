//! Signature stub of metal-rs used only for a static type check of m2.rs.
use std::ops::Deref;
pub struct BufferRef(u8);
pub struct Buffer(Box<BufferRef>);
unsafe impl Send for Buffer {}
unsafe impl Sync for Buffer {}
impl Clone for Buffer { fn clone(&self) -> Self { Buffer(Box::new(BufferRef(0))) } }
impl Deref for Buffer { type Target = BufferRef; fn deref(&self) -> &BufferRef { &self.0 } }
impl BufferRef { pub fn length(&self) -> u64 { 0 } pub fn contents(&self) -> *mut std::ffi::c_void { std::ptr::null_mut() } }
pub struct DeviceRef(u8);
pub struct Device(Box<DeviceRef>);
unsafe impl Send for Device {}
unsafe impl Sync for Device {}
impl Deref for Device { type Target = DeviceRef; fn deref(&self) -> &DeviceRef { &self.0 } }
impl std::borrow::Borrow<DeviceRef> for Device { fn borrow(&self) -> &DeviceRef { &self.0 } }
impl ToOwned for DeviceRef { type Owned = Device; fn to_owned(&self) -> Device { Device(Box::new(DeviceRef(0))) } }
pub struct RenderCommandEncoderRef(u8);
impl RenderCommandEncoderRef {
    pub fn set_fragment_buffer(&self, _i: u64, _b: Option<&BufferRef>, _o: u64) {}
    pub fn set_fragment_bytes(&self, _i: u64, _l: u64, _p: *const std::ffi::c_void) {}
}
