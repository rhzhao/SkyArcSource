from pathlib import Path
p=Path("audit.py")
s=p.read_text().replace("unclassified R4","unclassified R5").replace("reviews/R3","reviews/R4").replace("jobs/F4/R3","jobs/F4/R4").replace("from unittest.mock import patch as override\n","")
s=s.replace("len(artifacts)==155","len(artifacts)==143").replace('input.sha256"))==155','input.sha256"))==185').replace("len(findings)==22","len(findings)==20").replace("PASS 110","PASS 100")
for orig,new in [
("66206b9cad50e65f44d0a0796524e3046fce145832b0e77486b742d21f844e6a","e25db57b7e98ee5693e21d8ebc9880312bc8dc03c00e4b0cab51c5579d12121d"),
("3d6feab39289ce1b58da58290b2e4b91b3990fa91749bb4772f959e157b2ee73","e4153b898d6bf735f09c23f5c3b2a4481fb8d7ae479f0151d9614bfbef620720"),
("c24d109de7e59d6d861b93c8117e9c3707ef48c762efeff622f8f799e5bb2da9","98a4585741f2a206413bf2eca0e25fffb06972fa50ea0ecccb982a8751fb780e"),
("e9b057e483d4032b522c7a1b5bb3a1f3816a55426ce5b28e477266e56835d174","61039776b785507bfa3102cca5a7069c7dcbec18785f217b319504157511fcfd")]:
    assert orig in s
    s=s.replace(orig,new)
a=s.index('    assert [stats');b=s.index('    with (J/"impact.csv")',a)
s=s[:a]+'''    assert sum(stats(l)["slope"] for l in old if l.startswith("Shore "))==60
    assert sum(sum(stats(l)[k] for k in ("slope","hills","night")) for l in old if l.startswith("Fine "))==3257
    assert "Blend 118" in cpu.frozen("audit.log")
    print("R4 parent: Shore 60, Fine 3257, R3 Blend 118 all quarantined")
    status=json.loads((E/"status.json").read_text())
    assert status["default"]=="A" and not status["eligible_for_pack"] and status["exclusive"]
    assert set(status["quarantined"])=={"RockPair","Glass","GlassVolatile"}
    assert set(status["offline_only"]+status["quarantined"])==set(check.ARMS)
    assert status["mask_proof_sha256"]==check.sha((J/"mask_edges.log").read_bytes())
'''+s[b:]
a=s.index('        if kind=="negative":');b=s.index('        for flags in cpu.FLAGS:',a)
s=s[:a]+'''        code=cpu.source(lib,kind in ("glass","volatile"),kind=="volatile").encode()
'''+s[b:]
s=s[:s.index('            total=0')]
p.write_text(s)
