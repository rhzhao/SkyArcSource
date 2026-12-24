"""Independent static validation of single-module transformations on the fleet control."""
from port import B,C,D,HERE,KEEP,SHADERS,VARIANTS,load,bundle,need,sha
import re
import csv
import sys

signature = re.compile(r'^(?:(?:inline|static|vertex|fragment|kernel|__attribute__\(\(noinline\)\)) )*\w+(?:::\w+)? (\w+)\([^;{}]*?\) \{',re.M)
structs = re.compile(r'^(?:struct \w+ \{.*?^\};|typedef .*?;)',re.S|re.M)
entries = re.compile(r'^(?:vertex|fragment|kernel)\s+\S+\s+\w+\(',re.M)
binds = re.compile(r'\[\[(?:texture|sampler|buffer)\(\d+\)\]\]')
fleet = set("air_intersection flying articulate air_fs plume_vs plume_fs skin_fs".split())
allowed = {"H01":{"town_sun"},"H03":{"scene_ray"},"H08":{"sky_from","window_sky","h08_direct_sky","h08_indirect_sky"},
           "MA":set("sky_from sky_from_fgcore window_sky_fg bed_fg facade_glass landscape district_paving".split()),
           "MB":{"swell","packet","mb_swell_waves"}}
ops = "g.sun.w g.climate.x g.atmosphere.x g.seat.z metal::dfdx( metal::dfdy( metal::fwidth( .sample( .read( .sample_compare(".split()

def parse(s):
    f = {}
    for m in signature.finditer(s):
        need(m[1] not in f, "ambiguous: "+m[1])
        f[m[1]] = m[0],s[m.end():s.index("\n}",m.end())+2]
    return f

def rejected(cb):
    try: cb()
    except ValueError: return 1
    raise AssertionError("unexpectedly accepted")

def read(directory):
    return {k:(directory/(k+".metal")).read_text() for k in (*SHADERS,*KEEP)}

def check(c, old, out, seat):
    f = parse(out)
    need(all(fn in f and f[fn][0]==value[0] for fn,value in old.items()), "changed signature")
    changes = {fn for fn in f if f[fn]!=old.get(fn)}
    need(changes and changes <= allowed[seat],str(changes))
    need(all(old[x]==f[x] for x in fleet), "fleet changed")
    for rx in (structs, entries, binds):
        need(rx.findall(c)==rx.findall(out), "ABI")
    need(out.count("g.seat.z")==16, "seat dispatch")
    need("144.0 : 128.0" in f["flying"][1],"wrong reflection bound")
    extra_reads = 0
    if "bed_fg" in f:
        # Four new source sites in a private copy of the height lookup.
        # Check all texels and combiners, plus the old loop and unrolled distances.
        base = f["bed"][1]
        private = f["bed_fg"][1]
        need(base.split("metal::float2 uv_5 = ")[1]==private.split("metal::float2 uv_5 = ")[1],"bed read or mix drift")
        need(base.count(".read(")==private.count(".read(")==4,"bed tap count")
        before, after = old["facade_glass"][1], f["facade_glass"][1]
        need("if (_e109 < 3)" in before and before.count("bed(")==1,"bad old loop")
        need("metal::float3(420.0, 2250.0, 6380.0)[_e116]" in before,"input radii")
        need(after.count("bed_fg(")==3 and "bed(" not in after,"bad unroll")
        for radius in ("420.0","2250.0","6380.0"):
            need(after.count("bed_fg(p_41.xz + (fg_dir * "+radius+"), height_tex, fg_edge)")==1,"radius drift")
        extra_reads=4
    need(all(c.count(t)+(extra_reads if t==".read(" else 0)==out.count(t) for t in ops), "sample, derivative, period drift")
    for token,n in [("tracer.intersect(",5),("opaque.intersect(",1),("intersection_query<triangle_data>",1),
                    ("accept_any_intersection(true)",2),("commit_triangle_intersection(",0)]:
        need(out.count(token)==n, token)
    need("distance == closest && candidate < index" in out and "forced_opacity::non_opaque" in out,"hit order")
    return " ".join(sorted(changes))

def main():
    c = read(C)
    a = read(D/"baseline")
    b = read(B)
    need(bundle("off",c)==c,"control recovery")
    wrong = dict(c,hardware=c["daylight"],daylight=c["hardware"])
    bad = rejected(lambda:bundle("H01",wrong)) + rejected(lambda:bundle("H01",a)) + rejected(lambda:bundle("H01",b))
    need(read(D/"stock/proof/AA")==c,"stock AA drift")
    need(read(D/"target/release/build/sky-arc/43fc1ceebe20abd7/out")==c,"217 development build changed")
    print("217 fleet control verified: stock/baseline, stock/proof/AA, target 43fc1ceebe20abd7")
    native = sorted((D/"phone217/target").glob("**/build/sky-arc/*/out/hardware.metal"))
    for path in native:
        print("217 build", path.parent, "seven matched",read(path.parent)==c)
    need(any(read(p.parent)==c for p in native),"217 native build comparison")
    parsed = {k:parse(c[k]) for k in SHADERS}
    for k,p in parsed.items():
        aa = parse(a[k])
        need(p.keys()==aa.keys() and {x for x in p if aa[x]!=p[x]}==fleet,"unexpected 216→217 delta")
        print(k,len(p),"matched functions",len(entries.findall(c[k])),"entries",c[k].count("g.seat.z"),"seat reads")
    rows = []
    for variant in VARIANTS:
        out = bundle(variant,c)
        apply = load(variant)
        for k,v in out.items():
            changes = "unchanged"
            if k in SHADERS:
                changes=check(c[k],parsed[k],v,variant.partition(":")[0])
                need(apply(c[k])==v,"unstable transform")
                for bad_src in (v,c[k]+" ",a[k],b[k]):
                    bad += rejected(lambda:apply(bad_src))
            else:
                need(v==c[k],"apple/post changed")
            rows.append([variant,k,sha(c[k]),sha(v),changes])
    need(len({r[3] for r in rows if r[1] in SHADERS})==60,"unexpected collision")
    with (HERE/"migration.csv").open("w") as f:
        w=csv.writer(f)
        w.writerow(["variant","program","input_sha256","output_sha256","changed_or_added_functions"])
        w.writerows(rows)
    print("variants",len(VARIANTS),"targeted",len(VARIANTS)*len(SHADERS),"kept",len(VARIANTS)*len(KEEP),"negative tests",bad)
    print("PASS text only; no compiler or runtime")
if __name__=="__main__":
    main()
