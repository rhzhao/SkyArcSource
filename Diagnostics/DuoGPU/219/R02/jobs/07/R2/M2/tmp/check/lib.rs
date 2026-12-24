#![allow(dead_code)]
mod period {
    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    pub enum TimeOfDay { Day, Dusk }
    pub struct Vec3([f32; 3]);
    impl Vec3 { pub fn to_array(&self) -> [f32; 3] { self.0 } }
    impl TimeOfDay { pub(crate) fn sun(self) -> Vec3 { Vec3([0.3, 0.8, 0.52]) } }
}
mod apple {
    mod render {
        pub(super) fn shared(_d: &metal::DeviceRef, _b: u64) -> Result<metal::Buffer, String> { Err(String::new()) }
    }
    mod solar219;
    fn wiring(e: &metal::RenderCommandEncoderRef, s: &solar219::Slot, d: &metal::DeviceRef, p: &metal::BufferRef) {
        solar219::init(&[], true);
        let _g = solar219::LoaderMask::set(s.mask());
        let _ = solar219::pick(solar219::Lib::Daylight, "a", "s", "b");
        solar219::compile_failed(solar219::Lib::Hardware, "x");
        s.bind(e, &[0.0; 4]);
        let _ = solar219::Slot::build(d, p, 1);
    }
}
