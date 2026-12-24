from pathlib import Path
p=Path("audit.py")
s=p.read_text().replace("unclassified R3","unclassified R4").replace("reviews/R2","reviews/R3").replace("jobs/F4/R2","jobs/F4/R3")
s=s.replace("==129","==155").replace("==102","==155").replace("len(findings)==18","len(findings)==22").replace("PASS 90","PASS 110")
for orig,new in [
("680ad60a3cf9f3941e357e92d83e556f8e8da5d5c9d9f2767203a841a2cdfc61","66206b9cad50e65f44d0a0796524e3046fce145832b0e77486b742d21f844e6a"),
("2379e09636218ca13e7810186fc3d421d124ea0b45d5599d7de147f0a7289a3b","3d6feab39289ce1b58da58290b2e4b91b3990fa91749bb4772f959e157b2ee73"),
("fd1adc0b42bf15c0bf38fe63a42e27e7cb1f89e58e17ba162c13e760ad26ec85","c24d109de7e59d6d861b93c8117e9c3707ef48c762efeff622f8f799e5bb2da9"),
("7df79c1cfb550c0c6df89b11497e2cb574dd9cfd3c4ad8cec2c64deab8775c92","e9b057e483d4032b522c7a1b5bb3a1f3816a55426ce5b28e477266e56835d174")]:
    assert orig in s
    s=s.replace(orig,new)
s=s.replace('    with (J/"impact.csv")','''    old=(review/"input/F4/terrain.log").read_text().splitlines()
    assert [stats(l)["reduced"] for l in old if l.startswith("F4 ")]==[4578,4591,4568]*5
    assert sum(stats(l)["onErr"] for l in old if l.startswith("blend "))==118
    assert sum(sum(stats(l)[k] for k in ("slope","hills","night")) for l in old if l.startswith("Fine "))==2548
    assert all(stats(l)["reduced"]==0 for l in old if l.startswith("Life "))
    print("Frozen R3 evidence: F4 drift 4578/4591/4568, Fine 2548, Blend 118, Life zero reductions")
    with (J/"impact.csv")''')
s=s.replace('    for path,digest in lock','    assert lock["state"].startswith("quarantined")\n    for path,digest in lock')
s=s.replace('with override.multiple(cpu.patch,**{k:getattr(negative,k) for k in ("_zero","_life","_shore","_city")}):','with override.multiple(cpu.patch,**negative.overrides()):')
s=s.replace('code=cpu.source(lib,kind=="glass").encode()','code=cpu.source(lib,kind in ("glass","volatile"),kind=="volatile").encode()')
a=s.index('            if kind=="glass":');b=s.index('            row=next(lines)',a)
s=s[:a]+'''            if kind in ("glass","volatile"):
                line=next(lines)
                assert "cells 512/511" in line
                drift=int(flags[0]!="-O0")
                assert stats(line)==dict(base511=drift,candidate511=0,reads=14)
                counts=stats(next(lines))
                assert counts["cases"]==counts["threeD"]==38362
                assert counts["steep"]==4536 and counts["rectangularOr2"]==130 and counts["waterBypass"]==5914
                delta=stats(next(lines))
                assert delta["addresses"]==delta["total"]==drift
                assert sum(delta.values())==2*drift
                failures["address"]+=drift
                continue
'''+s[b:]
s=s.replace('            assert stats(row)["cases"]==7593','''            assert stats(row)==dict(masks=1926,hit=821,miss=1105,edge=486,steps=1440,overlap=320,
                                    steep=720,high=441,doubleLookup=0,realAirport=162,cityNorth=27)
            assert stats(next(lines))["cases"]==9708''')
s=s.replace('("Split","F4","Shore","Life","Sand","City","Runway","Fine")','("Split","F4","Shore","Pave","Sand","City","Life" if kind=="negative" else "Runway","Fine")')
s=s.replace('                if kind=="terrain" and tag!="Fine":\n                    assert count==0,(tag,lib,flags)','''                if kind=="terrain":
                    assert result["increased"]==result["UV"]==0
                    if tag=="Shore":
                        assert result["maxOmit"]==1 and count==(12 if flags[0]=="-O2" else 0)
                    elif tag=="Fine":
                        assert bool(count)==(flags[0]=="-O1")
                    else:
                        assert count==0,(tag,lib,flags)
                    if tag=="Pave":
                        assert result["reduced"]==412 and result["maxOmit"]==49''')
s=s.replace('            tail=stats(next(lines))','''            far=stats(next(lines))
            assert far["UV"]==far["hills"]==far["night"]==0 and far["nightReduced"]==564
            assert far["hillReduced"]==dict(hardware=733,daylight=821,clear_dusk=821,nocturnal=468,night=468)[lib]
            tail=stats(next(lines))''').replace('==7593','==9708').replace('tail["splitErr"]==tail["sandDirect"]','tail["splitErr"]==tail["onErr"]==tail["sandDirect"]')
s=s.replace('    logs("negative.log","negative")','''    logs("volatile.log","volatile")
    logs("negative.log","negative")
    for glass in (False,True):
        data={lib:check.sha(cpu.source(lib,glass).encode()) for lib in core.HASHES}
        assert (data["daylight"]==data["clear_dusk"])== (not glass)
        print("host independent source count", "glass" if glass else "terrain",len(set(data.values())),data)''')
p.write_text(s)
