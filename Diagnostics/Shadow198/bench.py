from pathlib import Path
p=Path('graphics/src/apple/review.rs');s=p.read_text()
a='    let daylight = env::var_os("SKYARC_D_BASE").is_some();'
s=s.replace(a,a+'''
    // Compare the former opaque lookup to the current resolver, using the
    // shipping specialization for this period on both sides of every pair.
    let paired = env::var_os("SKYARC_REFLECTION_PAIR").is_some();
    if paired {
        assert!(!daylight && mode == "time");
        assert!(variants.chars().all(|c| "NT".contains(c)));
    }''')
a='        for period in 0..4 {\n            let selected = ids'
assert s.count(a)==1
s=s.replace(a,'''        let mut previous = None;
        for period in 0..4 {
            let selected = ids''')
a='            for candidate in variants.chars() {'
assert s.count(a)==1
s=s.replace(a,'''            if paired {
                let src = fs::read_to_string(root.join(format!("T{period}.metal"))).unwrap();
                assert!(!src.contains("intersection_query<"));
                let actual = fs::read_to_string(root.join(format!("N{period}.metal"))).unwrap();
                let expected = match period {
                    0 | 1 => include_str!(concat!(env!("OUT_DIR"), "/daylight.metal")),
                    2 => include_str!(concat!(env!("OUT_DIR"), "/hardware.metal")),
                    _ => include_str!(concat!(env!("OUT_DIR"), "/nocturnal.metal")),
                };
                assert_eq!(actual, expected);
                if let Some(mut original) = previous.take() {
                    scene.swap_experiment(&mut original);
                }
                let mut old = Programs::experiment(&d, &src).unwrap();
                scene.swap_experiment(&mut old);
                previous = Some(old);
            }
            for candidate in variants.chars() {''')
p.write_text(s)
