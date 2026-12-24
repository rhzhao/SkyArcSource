#!/usr/bin/env python3
"""MA-P CPU self-test. usage: python3 -B run_selftest.py BASELINE_DIR OUT_DIR
For each A1 library: apply patch, check confinement / re-injection refusal,
then compile original vs patched kovik_pane+kovik_rooms with a C++ MSL shim
and compare on random + edge inputs (strict FP, and -ffast-math)."""
import difflib, hashlib, importlib.util, json, os, pathlib, re, subprocess, sys
HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ma_patch", HERE.parent / "patch.py")
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)
base, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
LIBS = ["clear_dusk", "daylight", "nocturnal", "night", "hardware", "apple"]

def extract(src):
    s = src.index("metal::float4 kovik_pane(")
    e = src.index("metal::float3 kovik_surface(")
    return src[s:e]

def to_cpp(fn, ns):
    fn = re.sub(r"\.(xy|zw)\b", r".\1()", fn)
    fn = re.sub(r"(\w+)\.xz\b", r"metal::xz(\1)", fn)
    return f"namespace {ns} {{\n{fn}\n}}\n"

def tail_fn(fn, marker, ns):
    rooms = fn[fn.index("metal::float3 kovik_rooms("):]
    head = re.match(r"metal::float3 kovik_rooms\(\n    float (\w+),", rooms).group(1)
    body = rooms[rooms.index(marker):]
    m = re.search(r"\(0\.71 \* (\w+)\) \+ \(0\.29 \* (\w+)\)|fma\((\w+), 3\.0869565f?, metal::fma\((\w+),", body)
    a, b = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    cov = re.search(r"metal::mix\((\w+)\.x \* \1\.y, (\w+), (\w+)\)", body)
    sig = (f"metal::float3 tail(float {a}, float {b}, float {head}, metal::float2 {cov.group(1)}, "
           f"float {cov.group(2)}, float {cov.group(3)}) {{\n")
    return f"namespace {ns} {{\n" + sig + body + "\n}\n"

HARNESS = r'''
#include <cstdio>
#include <random>
#include <limits>
int main(){
  std::mt19937 rng(2111219);
  std::uniform_real_distribution<float> U(0.f,1.f);
  const float ks[]={53.f,54.f,55.f,56.f,57.f,58.f,59.f,60.f,56.5f,-0.0f,1e9f,std::numeric_limits<float>::quiet_NaN()};
  long n=0, pane_bad=0; double maxabs=0, maxrel=0;
  metal::texture2d<float, metal::access::sample> t; metal::sampler s;
  for(float k: ks){
#ifdef __FAST_MATH__
    if(k!=k) continue;
#endif
    metal::float4 a=orig::kovik_pane(k), b=mod::kovik_pane(k);
    if(memcmp(&a,&b,sizeof a)) pane_bad++;
  }
#ifdef __FAST_MATH__
  const int NK=11; // fast-math: NaN inputs are undefined behaviour, skip NaN k
#else
  const int NK=12;
#endif
  // tail-only: identical inputs into both tails (isolates the rewritten region)
  double tabs=0, trel=0; long tn=0;
  for(int i=0;i<2000000;i++){
    float k=ks[i%NK]; float ea=U(rng), eb=U(rng);
    if(i%7==0) ea=0.46f+0.23f*U(rng)*0.02f; if(i%11==0) eb=(i&1)?0.48f:0.86f;
    metal::float2 cv(U(rng),U(rng)); if(i%5==0) cv=metal::float2(1.f);
    float mean=4.f*0.226f*0.283f+U(rng)*0.4f, bl=(i%3==0)?0.f:(i%3==1?1.f:U(rng));
    metal::float3 a=otail::tail(ea,eb,k,cv,mean,bl), b=mtail::tail(ea,eb,k,cv,mean,bl);
    float av[3]={a.x,a.y,a.z}, bv[3]={b.x,b.y,b.z};
    for(int c=0;c<3;c++){ double d=std::fabs((double)av[c]-bv[c]); if(!(d<=tabs)) tabs=(d==d)?d:1e30;
      double r=d/std::fmax(1e-4,std::fabs((double)av[c])); if(r>trel) trel=r; }
    tn++;
  }
#ifdef __FAST_MATH__
  int full=0; // fast-math reorders the shared prefix per copy -> floor()/cell flips; full compare is strict-only
#else
  int full=1;
#endif
  for(int i=0;full && i<400000;i++){
    float k=ks[i%NK];
    metal::float3 p((U(rng)-.5f)*4000.f, U(rng)*160.f, (U(rng)-.5f)*4000.f);
    float th=U(rng)*6.2831853f; metal::float3 nn(std::cos(th),0.f,std::sin(th));
    float fp = (i&3)==0 ? U(rng)*0.8f : (i&3)==1 ? 0.49f+U(rng)*2.8f : (i&3)==2 ? U(rng)*U(rng)*6.f : 3.2f*U(rng)+0.6f;
    metal::float3 a=orig::kovik_rooms(k,p,nn,fp,t,s), b=mod::kovik_rooms(k,p,nn,fp,t,s);
    float av[3]={a.x,a.y,a.z}, bv[3]={b.x,b.y,b.z};
    for(int c=0;c<3;c++){ double d=std::fabs((double)av[c]-bv[c]);
      if(!(d<=maxabs)) maxabs = (d==d)? d : 1e30;
      double r=d/std::fmax(1e-4,std::fabs((double)av[c])); if(r>maxrel) maxrel=r; }
    n++;
  }
  printf("{\"tail_samples\":%ld,\"tail_max_abs\":%.3e,\"tail_max_rel\":%.3e,\"full_samples\":%ld,\"pane_bitexact_fail\":%ld,\"rooms_max_abs\":%.3e,\"rooms_max_rel\":%.3e}\n",tn,tabs,trel,n,pane_bad,maxabs,maxrel);
  return pane_bad!=0 || maxabs>2e-5 || tabs>2e-5;
}
'''
report = {}
ok = True
for lib in LIBS:
    src = (base / f"{lib}.metal").read_text()
    new = P.apply(src)
    r = {"in_sha256": hashlib.sha256(src.encode()).hexdigest(),
         "out_sha256": hashlib.sha256(new.encode()).hexdigest()}
    try: P.apply(new); r["reinject_refused"] = False; ok = False
    except ValueError: r["reinject_refused"] = True
    # confinement: everything outside kovik_pane..kovik_surface byte-identical
    so, sn = src.index("metal::float4 kovik_pane("), new.index("metal::float4 kovik_pane(")
    eo, en = src.index("metal::float3 kovik_surface("), new.index("metal::float3 kovik_surface(")
    r["outside_identical"] = src[:so] == new[:sn] and src[eo:] == new[en:]
    fo, fn = extract(src), extract(new)
    ro, rn = fo[fo.index("metal::float3 kovik_rooms("):], fn[fn.index("metal::float3 kovik_rooms("):]
    r["rooms_prefix_identical"] = ro[:ro.index("    float level")] == rn[:rn.index("    // MA-P2")]
    (out / f"{lib}.metal").write_text(new)
    (out / f"{lib}.diff").write_text("".join(difflib.unified_diff(
        src.splitlines(True), new.splitlines(True), f"a/{lib}.metal", f"b/{lib}.metal")))
    cpp = out / f"t_{lib}.cpp"
    cpp.write_text(f'#include "{HERE}/metal_shim.h"\n' + to_cpp(fo, "orig") + to_cpp(fn, "mod")
                   + tail_fn(fo, "    float level", "otail") + tail_fn(fn, "    // MA-P2", "mtail") + HARNESS)
    for mode, flags in [("strict", ["-ffp-contract=off"]), ("fast", ["-ffast-math"])]:
        exe = out / f"t_{lib}_{mode}"
        subprocess.run(["clang++", "-std=c++17", "-O2", *flags, "-o", str(exe), str(cpp)], check=True)
        p = subprocess.run([str(exe)], capture_output=True, text=True)
        r[mode] = json.loads(p.stdout); r[mode]["pass"] = p.returncode == 0
        ok &= r[mode]["pass"]
    ok &= r["reinject_refused"] and r["outside_identical"] and r["rooms_prefix_identical"]
    report[lib] = r
    print(lib, json.dumps(r))
# negative tests: missing / duplicated anchor
src = (base / "daylight.metal").read_text()
neg = {}
for name, bad in [("missing_pane", src.replace("metal::float4 kovik_pane(", "metal::float4 kovik_paneX(", 1)),
                  ("dup_pane", src + "\n" + extract(src)),
                  ("tail_edited", src.replace("(0.29 * _e76)", "(0.3 * _e76)", 1))]:
    try: P.apply(bad); neg[name] = "ACCEPTED"; ok = False
    except ValueError as e: neg[name] = "refused: " + str(e)
report["negative"] = neg; print(json.dumps(neg, ensure_ascii=False))
report["patch_sha256"] = hashlib.sha256((HERE.parent / "patch.py").read_bytes()).hexdigest()
report["pass"] = bool(ok)
(out / "selftest.json").write_text(json.dumps(report, indent=1))
print("PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
