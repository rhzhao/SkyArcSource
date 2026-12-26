use super::*;
use metal::{Device, MTLCommandBufferStatus};
#[test]
fn duo_rounding_and_invalid_camera() {
    let base = Mat4::perspective_infinite_reverse_rh(1.1, 2853. / 2007., 0.55);
    let valid =
        |vp, dim| make_cut(vp, dim, [Vec4::X; 4], Vec3::ZERO, Vec3::Y, f32::INFINITY).is_some();
    assert!(valid(base, [1536, 1081]));
    assert!(valid(base, [2853, 2007]));
    assert!(!valid(base, [1536, 960]));
    assert!(!valid(base, [0, 0]));
    assert!(!valid(Mat4::IDENTITY, [1536, 1081]));
}
#[test]
#[ignore = "Mac native selection contract with pre-encoded A1 generation"]
fn indirect_extremes() {
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let engine = compute::Engine::new(&d, &mut Reader::open().unwrap()).unwrap();
        for pass in 0..4 {
            let empty = pass % 2 == 1;
            let cut = Cut {
                side: [[0., 0., 0., if empty { -1.0e10 } else { 0. }]; 4],
                eye: [0., 0., 0., SENTINEL],
                origin: [0., 0., 0., 0.55],
                extra: [SENTINEL, 0., 0., 0.],
            };
            let cmd = q.new_command_buffer();
            engine.encode(cmd, &cut);
            cmd.commit();
            cmd.wait_until_completed();
            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
            let counts = engine.checked_counts(cmd).unwrap();
            assert_eq!(
                counts,
                if empty {
                    [0; 2]
                } else {
                    [10_889_109, 14_209_611]
                }
            );
            eprintln!("selector pass {pass} {counts:?}");
        }
    })
}
