P='/Volumes/SkyArcStorage/Diagnostics/TreeShadows/Arc07-235/work/graphics/src/apple/ui.rs'
s=open(P).read()
for a,b in [('fn with_a(c: Rgba, a: f32) -> Rgba {','const fn with_a(c: Rgba, a: f32) -> Rgba {'),
 ('''const fn with_alpha(c: Rgba, a: f32) -> Rgba {
    [c[0], c[1], c[2], a]
}

''',''),('with_alpha(DARK, 0.58)','with_a(DARK, 0.58)'),
 ("/// Resting centre to the bottom of the throttle track's panel.","/// Yaw centre up to the bottom of the throttle panel.")]:
    assert s.count(a)==1,a
    s=s.replace(a,b)
open(P,'w').write(s)
