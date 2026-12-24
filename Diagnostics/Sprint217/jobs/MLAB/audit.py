"""Lightweight independent source audit for Sprint217 MLAB. Read-only inputs."""
from pathlib import Path
import csv, hashlib, inspect, re, runpy
from itertools import combinations

HERE = Path(__file__).resolve().parent
D = HERE.parents[1]
B = D / "proof/M03stable"
NAMES = "hardware daylight clear_dusk nocturnal night".split()
ORIG = {k:(B / (k + ".metal")).read_text() for k in NAMES}
SIG = re.compile(r'^(?:(?:inline|static|vertex|fragment|kernel|__attribute__\(\(noinline\)\)) )*\w+(?:::\w+)? (\w+)\([^;{}]*?\) \{', re.M)
STRUCT = re.compile(r'^(?:struct \w+ \{.*?^\};|typedef .*?;)', re.S | re.M)
PLUMBING = ("at_night", "period_has", "no_direct_sun", "nativeAny", "nativeHit", "reflectedHit", "reliefHit", "reliefAny")
READS = ("g.sun.w", "g.climate.x", "g.atmosphere.x")
OPS = ("metal::fwidth(", "metal::dfdx(", "metal::dfdy(", ".sample_compare(", ".sample(", ".read(", "metal::pow(", "nativeAny(", "nativeHit(", "reflectedHit(", "reliefHit(")
def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()
def split_functions(src):
    parts = {}
    for m in SIG.finditer(src):
        name = m[1]
        end = src.index("\n}", m.end()) + 2
        assert name not in parts, name
        parts[name] = (m.group(), src[m.end():end])
    return parts
def counts(src, tokens):
    return tuple(src.count(t) for t in tokens)
def require(value, message):
    if not value:
        raise ValueError(message)
def rejected(func, src):
    try:
        func(src)
    except (AssertionError, ValueError, RuntimeError, KeyError):
        return True
    return False
def source_contract(src):
    for word, number in {
        "tracer.intersect(":5, "opaque.intersect(":1, "intersection_query<triangle_data>":1,
        "commit_triangle_intersection(":0, "accept_any_intersection(true)":2,
        "flight_hit(":0, "relief_hit(":0
    }.items():
        require(src.count(word)==number, word)
    for word in ["forced_opacity::non_opaque", "distance == closest && candidate < index",
                 *["primitive_acceleration_structure "+n for n in ("nativeScene", "nativeRelief", "nativeVehicle")]]:
        require(word in src, word)
def base_contract(src, name):
    source_contract(src)
    fn = split_functions(src)
    require(len(fn) > 130, str(len(fn)))
    require(sum(1 for h,b in fn.values() if h.startswith(("vertex ", "fragment ", "kernel ")))>=45, "missing entries")
    for k in PLUMBING:
        require(k in fn,k)
    require((fn["no_direct_sun"][1].strip() == "return false;\n}") == (name in ("clear_dusk","daylight")), "no_direct_sun")
    for k in ("at_night","period_has"):
        if name in ("nocturnal", "daylight"):
            expected = "true" if name=="nocturnal" and k=="at_night" else "false"
            require(fn[k][1].strip() == "return "+expected+";\n}", k)
    return fn, STRUCT.findall(src), counts(src, READS), counts(src, OPS)
def group_contract(out):
    require(out["clear_dusk"] == out["daylight"].replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f"), "clear specialization")
    require(len(set(out.values()))==5, "program collision")
def check(orig, src, name):
    fn0, structs, reads, ops = BASE[name]
    source_contract(src)
    f = split_functions(src)
    require(STRUCT.findall(src)==structs, "struct ABI")
    require(all(k in f and f[k][0] == h for k,(h,body) in fn0.items()), "original signature mismatch")
    require(all(not f[k][0].startswith(("vertex ", "fragment ", "kernel ")) for k in set(f)-set(fn0)), "added entry")
    require(all(fn0[k] == f[k] for k in PLUMBING), "time or RT helper changed")
    require(counts(src,READS)==reads, "clear read count mismatch")
    require(len(re.findall(r'\bhalf[234]?\b',src)) == len(re.findall(r'\bhalf[234]?\b',orig)), "precision")
    require(counts(src,OPS[:3]) == ops[:3], "derivatives")
    require(all(src.count(c) == src.count(e) for c,e in ("{}","()","[]")), "unbalanced")
    binding = r"\[\[(?:buffer|texture|sampler)\(\d+\)\]\]"
    require(re.findall(binding, src) == re.findall(binding, orig), "binding mismatch")
    require(counts(src, (".read(", ".sample_compare(")) == counts(orig, (".read(", ".sample_compare(")), "read or compare")
    require(sum(counts(src, (".sample(", "noise("))) == sum(counts(orig, (".sample(", "noise("))), "sample or noise")
    delta = ",".join(k.rstrip("(")+f"{v0-v1:+d}" for k,v0,v1 in zip(OPS, counts(src,OPS),ops) if v0!=v1)
    changed = " ".join(k for k in f if k not in fn0 or f[k]!=fn0[k])
    return changed, delta
def run():
    global BASE
    group_contract(ORIG)
    BASE = {k:base_contract(v,k) for k,v in ORIG.items()}
    print("B source contract PASS", [(k, len(v[0]), v[2]) for k,v in BASE.items()])
    sums = {x.split()[1]:x.split()[0] for x in (B / "SHA256SUMS").read_text().splitlines()}
    require(set(sums)=={n+".metal" for n in [*NAMES,"apple","post"]},"seven B libraries")
    for name,h in sums.items():
        require(hashlib.sha256((B / name).read_bytes()).hexdigest()==h, name+" base hash")
    print("B SHA256SUMS PASS, seven libraries. Hardware entries", sum(h.startswith(("vertex ","fragment ","kernel ")) for h,b in BASE["hardware"][0].values()))
    lines = []
    for n in range(1,13):
        seat = f'H{n:02d}'
        patch = D / 'jobs' / seat / 'patch.py'
        if not patch.exists():
            print(seat,"missing")
            continue
        dct = runpy.run_path(str(patch))
        fn = dct["apply"]
        variants = {"default":fn}
        if "keys" in inspect.signature(fn).parameters:
            for name,src in ORIG.items():
                require(fn(src,keys=[]) == src, "disabled "+seat)
            for size in range(1, len(dct["KEYS"])+1):
                for keys in combinations(dct["KEYS"], size):
                    variants["+".join(keys)] = lambda src,k=keys:fn(src, keys=list(k))
        for mode, apply in variants.items():
            out = {}
            for name,src in ORIG.items():
                result, changes, delta, h = "PASS", "", "", ""
                try:
                    dst = apply(src)
                    require(isinstance(dst,str) and dst!=src, "no output")
                    require(dst == apply(src), "inconsistent output")
                    h = digest(dst)
                    require(rejected(apply, dst), "accepted twice")
                    require(rejected(apply, src+"\n"), "accepted unknown source")
                    changes,delta = check(src, dst, name)
                    out[name] = dst
                except Exception as e:
                    result = "FAIL " + repr(e)
                lines.append([seat, mode, name, result, changes, delta, digest(patch.read_text()),digest(src),h])
            if len(out)==len(NAMES):
                try:
                    group_contract(out)
                except Exception as e:
                    for row in lines[-5:]: row[3]="FAIL "+repr(e)
            print(seat,mode,lines[-5][4],lines[-5][5],"; ".join(sorted({x[3] for x in lines[-5:]})))
    with (HERE/"priority.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["seat","file","operation","patch","patch_sha256","input_sha256","output_sha256"])
        for seat in ("H08","H01","H03"):
            for name,h in sorted(sums.items()):
                if name in ("apple.metal","post.metal"):
                    writer.writerow([seat,name,"keep B","","",h,h])
                    continue
                row, = [r for r in lines if r[0]==seat and r[1]=="default" and r[2]+".metal"==name and r[3]=="PASS"]
                writer.writerow([seat,name,"apply(src)",D / "jobs" / seat / "patch.py",*row[-3:]])
    with (HERE/"audit.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["seat","request","program","status","changed_functions","static_count_delta","patch_sha256","input_sha256","output_sha256"])
        writer.writerows(lines)
    print("tested",len(lines),"unique outputs",len({x[-1] for x in lines}),"failed",sum(x[3]!="PASS" for x in lines))
    require(len(lines)==140 and not any(x[3]!="PASS" for x in lines), "incomplete matrix")
if __name__ == "__main__":
    run()
