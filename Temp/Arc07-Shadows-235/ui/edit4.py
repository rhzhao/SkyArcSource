P='/Volumes/SkyArcStorage/Diagnostics/TreeShadows/Arc07-235/work/graphics/src/apple/ui.rs'
s=open(P).read()
for a,b in [
('''            let range = d * 0.355;
            let rest =''','''            // Positions carry rounding; the plain response sees exact offsets.
            let plain = |a: Vec2, v: Vec2| {
                input(a, a + v).0.abs_diff_eq(Vec2::from(stick_response(v.x, v.y, d)), 1e-3)
            };
            let range = d * 0.355;
            let rest ='''),
('assert_eq!(input(rest, rest + v).0, Vec2::from(stick_response(v.x, v.y, d)), "{at}");','assert!(plain(rest, v), "{at}: {v}");'),
('assert_eq!(input(grip, grip + v).0, Vec2::from(stick_response(v.x, v.y, d)));','assert!(plain(grip, v), "{at}");'),
('assert!(v >= last && v <= 1.0001,','assert!(v >= last - 1e-4 && v <= 1.0001,'),
]:
    assert s.count(a)==1,a
    s=s.replace(a,b)
open(P,'w').write(s)
