from pathlib import Path
p=Path('test_joint.py')
s=p.read_text().replace("    b=sc.before(False,c03_path=NEXT)\n    _,e=patch.prepare(b.__getitem__)\n    order(e['mod.rs'],e['render.rs'])\n    print('C03 R6 with G1: ordered')",'''    # G1 still pins the final post initializer. Reproduce the conflict as a
    # negative control, then move just the two literal zeros in memory to
    # identify the anchor. No proposed public edit is installed or exported.
    try:
        b=sc.before(False,c03_path=NEXT)
    except ValueError as exc:
        post='            post: make(d, &post, "vs", "fs", false)?,\\n'
        zeros='            seq219: 0,\\n            gen219: 0,\\n'
        if str(exc)!=f"GP219 anchor count 0 for {(post+'        })')!r}":raise
        print('BLOCKED exact R6 with G1:',exc)
        b=sc.before(False,c03_path=NEXT,gp=False)
        b['pipeline.rs']=patch.one(b['pipeline.rs'],post+zeros,zeros+post)
        b=sc.module(sc.D/'jobs/02/R3/G1').host_sources(b,g3=True,gc3=True)
        _,e=patch.prepare(b.__getitem__)
        order(e['mod.rs'],e['render.rs'])
        print('Counterfactual only: moving two zero initializers before post in RAM restores G1 -> V3 anchors')
    else:
        _,e=patch.prepare(b.__getitem__)
        order(e['mod.rs'],e['render.rs'])
        print('C03 R6 with G1: ordered')''')
p.write_text(s)
p=Path('check.sh')
s=p.read_text().replace('for name in test_host test_shaders','for name in test_host test_joint callbacks test_shaders')
p.write_text(s)
