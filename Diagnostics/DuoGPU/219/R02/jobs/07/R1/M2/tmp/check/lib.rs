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
        pub(super) fn buffer(_d: &metal::DeviceRef, _b: &[u8]) -> Option<metal::Buffer> { None }
    }
    mod solar219;
    fn wiring(e: &metal::RenderCommandEncoderRef, s: &solar219::Slot) {
        solar219::init(&[], true);
        solar219::loader_mask(s.mask());
        let _ = solar219::pick(solar219::Lib::Daylight, "a", "b");
        solar219::compile_failed(solar219::Lib::Hardware, "x");
        s.bind(e, &[0.0; 4]);
    }
}
