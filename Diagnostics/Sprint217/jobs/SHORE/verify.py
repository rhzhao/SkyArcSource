"""Validate interfaces.csv against the two unmodified manifests, then run three in-memory negative controls."""
import contextlib, csv, io, pathlib, runpy, sys
from unittest.mock import patch
root = pathlib.Path(__file__).resolve().parent
D = root.parents[1]
rows = list(csv.DictReader((root/"interfaces.csv").open()))
assert len(rows) == len({(r["dir"],r["library"],r["check"]) for r in rows}) == 210
for arm, manifest in [(D/"baseline",D/"A1.sha256"),(D/"proof/M03stable",D/"proof/M03stable/SHA256SUMS")]:
    files={lib:digest for digest,lib in [line.split() for line in manifest.read_text().splitlines()]}
    actual=[r for r in rows if r["dir"]==str(arm)]
    assert len(files)==7 and len(actual)==105 and all(r["status"]=="match" and files[r["library"]]==r["sha256"] for r in actual)
    assert files=={r["library"]:r["sha256"] for r in actual}
    print(arm,": 7/7 SHA-256 match",manifest,"and 105/105 marker counts match")
orig=pathlib.Path.read_bytes
def inject(p):
    data=orig(p)
    if p.name!="hardware.metal":return data
    for a,b in [(b"lookup - smudge",b"lookup + smudge"), (b"0.14 + (0.6 * rapid)",b"0.14"), (b" < 0.415)",b" <= 0.415)")]:
        assert a in data
        data=data.replace(a,b,1)
    return data
out=io.StringIO()
with patch.object(pathlib.Path,"read_bytes",inject), patch.object(sys,"argv",["check_interfaces.py",str(D/"proof/M03stable")]),contextlib.redirect_stdout(out),contextlib.redirect_stderr(io.StringIO()):
    try: runpy.run_path(str(root/"check_interfaces.py"),run_name="__main__")
    except SystemExit as s: assert s.code==1
    else: raise AssertionError("negative controls were not rejected")
miss={r["check"] for r in csv.DictReader(io.StringIO(out.getvalue())) if r["status"]=="review"}
assert miss=={"S07.plus_blur_tap","S07.minus_blur_tap","S08.native_shore","S09.alpha_tests"},miss
print("3/3 in-memory textual mutations flagged",sorted(miss))
