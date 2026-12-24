// Host-only replay. Same f32x3 stream and library-facing binding as the device.
// No drawable, GPU submission, shader execution, or timing claim.
#[cfg(all(test,target_os="macos"))]
#[test]
#[ignore]
fn phone_s07_smoke() {
    objc::rc::autoreleasepool(|| {
        let args = std::env::var("S07_ARGS").unwrap().split_whitespace().map(str::to_owned).collect::<Vec<_>>();
        let expected = std::env::var("S07_WANT").unwrap().parse::<u32>().unwrap();
        init(&args,true);
        let d = metal::Device::system_default().unwrap();
        let bytes = std::fs::read(std::env::var_os("S07_POINTS").unwrap()).unwrap();
        assert_eq!(bytes.len(), 3720158 * 36);
        let points = super::super::render::buffer(&d, &bytes).unwrap();
        let slot = Slot::build(&d, &points, bytes.len()/36);
        assert_eq!(slot.mask(), expected);
        if expected == 0 { return; }
        use crate::period::TimeOfDay;
        let time = if expected == DAY {TimeOfDay::Day} else {TimeOfDay::Dusk};
        let (gain, period) = preset(expected);
        let [x,y,z]=time.sun().to_array();
        let sun=[x,y,z,gain];
        let q=d.new_command_queue();
        let one=|s:&[f32;4], optics:f32, p:u32| {
            let cmd = q.new_command_buffer();
            slot.begin(s,optics,p,cmd);
            let flags = slot.lock().current.as_ref().map_or(0,|f|f.control.flags);
            slot.abandon(cmd);
            flags
        };
        let _=one(&sun,1.0,period);
        assert_ne!(one(&sun,1.0,period),0);
        assert_eq!(one(&sun,0.0,period),0);
        assert_eq!(one(&sun,1.0,1-period),0);
        assert_eq!(one(&[-x,y,z,gain],1.0,period),0);
        let _=one(&sun,1.0,period);
        assert_ne!(one(&sun,1.0,period),0);
        slot.cancel("smoke-test");
        assert_eq!(one(&sun,1.0,period),0);
        slot.resume();
        assert_eq!(one(&sun,1.0,period),0);
        drop(slot);
        settle_held();
        assert_eq!(LIVE_BYTES.load(Ordering::Acquire),0);
    })
}
