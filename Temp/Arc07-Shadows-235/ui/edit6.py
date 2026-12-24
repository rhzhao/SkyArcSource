P='/Volumes/SkyArcStorage/Diagnostics/TreeShadows/Arc07-235/work/graphics/src/apple/mod.rs'
m=open(P).read()
a='assert!(run(&mut s, 120 * 30, true, |s| s.parked()), "never stopped");'
assert m.count(a)==1
m=m.replace(a,'''let stopped = |s: &Session| s.parked() && s.cur().extra[0] < 0.01;
        assert!(run(&mut s, 120 * 30, true, stopped), "never stopped");''')
open(P,'w').write(m)
