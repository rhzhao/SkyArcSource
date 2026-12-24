def east_fixture():
    root = D/"east"
    root.mkdir()
    plan = dict(series="nora-east",shots=v.NORA,plane="gp",action="cross",A=[],B=[])
    sha = HASHES["3"]["M5-ID"]
    for label in ("A01","A02","A03","A04","A05","B01"):
        d = root/label
        (d/"GP-East").mkdir(parents=True)
        tags = np.zeros((2,3,2),"<u4")
        tags[...,0] = 0xe0000000
        def sidecar(shot, tick, sid):
            serial = tick+61
            a = tags.copy()
            if label=="B01" and serial==579:
                a[1,1,0]=0xe5000001
                a[1,1,1]=0x40c00001
            h = f"GP219v1 3 2 {serial} {sid} 1 {tick/30:.5f} 3 {sha} 1111111111111111 1 0 {label}\n"
            (d/(shot+".gp219")).write_bytes(h.encode()+a.tobytes())
        for i,shot in enumerate(v.NORA):
            Image.fromarray(np.full((4,6,4),255,np.uint8)).save(d/(shot+".png"))
            sidecar(shot,gp.TICKS[i],i+1)
        for name in v.EAST:
            sidecar(name,int(name[-4:])-61,4)
        plan[label[0]].append(dict(dir=label))
    v.save(root/"plan.json",plan)
    require(v.main([str(root/"plan.json"),str(root/"out")])==1, "missed east window")
    report = v.read_json(root/"out/report.json")
    require(report["reject"]==["GP-East/frame-0579 hit/visibility changed"]
            and len(report["east_raw_only"])==29, "east wrong frame")
    # All six runs missing the *same* optional directory must fail when explicitly requested.
    missing = D/"east-bothmissing"
    missing.mkdir()
    for label in ("A01","A02","A03","A04","A05","B01"):
        (missing/label).mkdir()
    v.save(missing/"plan.json",plan)
    require(v.main([str(missing/"plan.json"),str(missing/"out")])==2 and
            "missing GP-East" in v.read_json(missing/"out/report.json")["error"],
            "missing east window accepted")


