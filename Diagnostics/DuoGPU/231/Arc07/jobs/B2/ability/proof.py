"""Independent N01 checks: source reachability, the real F branch text run on
the CPU with traced callees, and the interpolation margin. No Metal, no GPU."""
import difflib, hashlib, json, re, subprocess
from pathlib import Path
import numpy as np
import n01
from caps import paths, ORDER

HERE = Path(__file__).resolve().parent; TMP = HERE / "tmp"
F = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F")
out = {}
FN = re.compile(r"(?m)^(?:[A-Za-z_][\w:<>, ]*?[ &*])(\w+)\(\n")


def funcs(s): return {m[1]: s[m.start():s.index("\n}\n", m.start()) + 3] for m in FN.finditer(s)}
def calls(b): return re.findall(r"(?<![:.\w])(\w+)\(", b.split("{", 1)[1])


def reach(fs, root, cut=()):
    seen, todo = set(), [root]
    while todo:
        f = todo.pop()
        if f in seen: continue
        seen.add(f); todo += [c for c in calls(fs[f]) if c in fs and (f, c) not in cut]
    return seen


# ---------------------------------------------------------------- source facts
def source(lib):
    s = (F / f"{lib}.metal").read_text(); fs = funcs(s); r = reach(fs, "facade_fs")
    who = lambda name: sorted((f, calls(fs[f]).count(name)) for f in r if name in calls(fs[f]))
    assert who("district_paving") == [("f1_forward", 1)] and who("f1_forward") == [("f1_landscape", 1)]
    assert who("water_radiance") == [("district_paving", 1), ("f1_landscape", 1)]
    # every test of the number 31 on the facade route
    t31 = [(f, l.strip()) for f in sorted(r) for l in fs[f].split("\n") if re.search(r"[=!<>]=? 31\.0(?!\d)", l)]
    pav, fwd, land, plc, ent = (fs[k] for k in ("district_paving", "f1_forward", "f1_landscape", "place", "facade_fs"))
    # raw id travels vertex -> varying -> f1_forward -> district_paving unmodified
    assert "static_cast<float>(a_2.normal_material.w)" in fs["facade_vs"] and "metal::float4 payload = v_16.c;" in plc
    assert not re.search(r"payload(?:\.\w+)?\s*=[^=]", plc.replace("payload = v_16.c;", ""))
    assert "f_2 = s_16;\n    f_2.part = 3.5;" in ent and "district_paving(s_22.paint," in fwd
    for b in (land, fwd): assert not re.search(r"s_22(?:\.\w+)*\s*=[^=]", b)
    assert not re.search(r"a_8(?:\.\w+)*\s*=[^=]", pav) and pav.count("k_6 = ") == 1 and "k_6 = metal::rint(a_8.w);" in pav
    assert "paint [[user(loc2), center_perspective]]" in s.split("struct facade_fsInput {")[1].split("};")[0]
    # the other water call sits in the part == 7 lake arm, part is the constant 3.5
    i = land.index("water_radiance("); lake = land.rindex("\n    if (s_22.part == 7.0) {\n", 0, i)
    arm = land.index("\n    }", lake)
    assert lake < i < arm and land.count("s_22.part == 7.0) {") == 1
    p = n01.transform(s, lib); a, b = s.splitlines(True), p.splitlines(True)
    assert p.replace(n01.DECL, "").replace("N01_KEEP31 && (k_6 == 31.0)", "k_6 == 31.0").replace("(N01_KEEP31 && (s_22.paint.w == 31.0))", "(s_22.paint.w == 31.0)") == s
    gs = funcs(p); assert [k for k in fs if gs[k] != fs[k]] == ["district_paving", "f1_forward"]
    d = "".join(difflib.unified_diff(a, b, f"F/{lib}.metal", f"N01/{lib}.metal")); (HERE / f"n01-{lib}.diff").write_text(d)
    try: n01.transform(p, lib)
    except ValueError: pass
    else: raise AssertionError("second pass accepted")
    left = reach(fs, "facade_fs", {("district_paving", "water_radiance"), ("f1_landscape", "water_radiance")})
    return s, dict(tests_of_31=t31, helpers=len(r), only_through_water=sorted(r - left), lake_call_in_part7_arm=True,
                   users_of_edited_helper=sorted(f for f in fs if "district_paving" in calls(fs[f])),
                   output=hashlib.sha256(p.encode()).hexdigest())


# ------------------------------------------------- execute the real branch text
STUBS = r'''
struct Globals{metal::float4 eye,sun,origin,optics,climate;};struct type_15{int x;};struct _mslBufferSizes{int x;};
extern unsigned long hit;
enum{WATER=1,GLASS=2,KOVIK=4,WALL=8,STREET=16,ROAD=32,TURF=64,WSKY=128,SITE1=256,SITE2=512,LAND=1024};
const unsigned PERIOD_LIT_WATER=1;
typedef metal::float3 v3;typedef metal::float2 v2;
inline float sat(float a){return metal::clamp(a,0.f,1.f);}
template<class...A>float noise(v2 p,A...){return .5f+.5f*sinf(p.x*1.7f+p.y*3.1f);}
template<class...A>float noise3_(v3 p,A...){return .5f+.5f*sinf(p.x+p.y+p.z);}
inline v2 rotate(v2 p,float a){v2 r={p.x*cosf(a)-p.y*sinf(a),p.x*sinf(a)+p.y*cosf(a)};return r;}
inline float curb_line(float d,float w,float f){return 1.f-metal::smoothstep(w,w+f,fabsf(d));}
template<class...A>v3 fog(v3 c,A...){return c;}
inline metal::float4 tonemap(v3 c){return metal::mk_float4(c,1.f);}
template<class...A>v3 sky_from(v3 p,v3 d,A...){return d*.3f+.4f;}
template<class...A>v3 land_radiance(v3 c,A...){hit|=LAND;return c*.7f;}
template<class...A>v3 wall_finish(float k,v3 c,A...){hit|=WALL;return c*(k*.01f);}
template<class...A>v3 kovik_surface(float k,v3 c,A...){hit|=KOVIK;return c*(k*.02f);}
template<class...A>v3 facade_glass(v3 p,v3 n,v3 c,float l,float f,bool b,A...){hit|=GLASS;return c+(b?.1f:.2f);}
template<class...A>v3 water_radiance(v3 p,v3 d,A...){hit|=WATER;return d*.5f+.5f;}
template<class...A>v3 street_contact(v3 p,A...){hit|=STREET;return metal::mk_float3(.8f);}
template<class...A>v3 district_road(float k,v3 c,A...){hit|=ROAD;return c*(k*.03f);}
template<class...A>v3 park_turf(v2 p,A...){hit|=TURF;return metal::mk_float3(.2f);}
template<class...A>v3 window_sky(v3 p,v3 d,A...){hit|=WSKY;return d*.2f+.3f;}
inline v3 sunColor(const Globals&){return metal::mk_float3(1.f);}inline bool no_direct_sun(const Globals&){return false;}
inline bool period_has(unsigned,const Globals&){return false;}inline float water_light(float e){return e;}
'''


def port(s):
    fs = funcs(s)
    body = s[s.index("struct Surface {"):]; body = body[:body.index("};") + 3]
    f1 = s[s.index("struct F1Surface {"):]; f1 = f1[:f1.index("};") + 3]
    t = body + f1 + fs["district_paving"] + fs["f1_forward"]
    t = t.replace("if (k_6 == 31.0) {", "if (k_6 == 31.0) { hit|=SITE1;").replace("(s_22.paint.w == 31.0)", "((s_22.paint.w == 31.0) && (hit|=SITE2))")
    t = t.replace("if (N01_KEEP31 && (k_6 == 31.0)) {", "if (N01_KEEP31 && (k_6 == 31.0)) { hit|=SITE1;")
    t = t.replace("metal::raytracing::primitive_acceleration_structure", "int").replace("[[position]]", "")
    t = re.sub(r"(?<![\w.])(\d+\.\d*(?:[eE][-+]?\d+)?)(?![\w.])", r"\1f", t)
    t = re.sub(r"metal::((?:float|int|uint)[234])\(", r"metal::mk_\1(", t)
    return t


MAIN = r'''
unsigned long hit;namespace metal{float3 ddx,ddy;}Tally tally;float g_salt;
#include <vector>
template<class F>auto run(F f,float w,int c){Globals g={};g.sun=metal::float4{.45f,.72f,-.52f,LIGHT};g.optics.x=1;g.eye=metal::float4{3,40,5,7.5f};
 float up=(c&1)?.9f:.1f,h=sqrtf(1-up*up);v3 n={h,up,0};v3 p={2030.f+c*.37f,22.68f+(c>>1)*3.3f,-2050.f-c*.91f};
 metal::texture2d<float>t;metal::sampler s;type_15 b[1];_mslBufferSizes z;hit=0;
 auto r=f(w,metal::float4{.2f,.3f,.4f,w},p,n,g,t,s,b,z);return r;}
#define CALL(NS) [](float w,metal::float4 paint,v3 p,v3 n,const Globals&g,metal::texture2d<float>t,metal::sampler s,const type_15*b,const _mslBufferSizes&z){\
 NS::Surface q={};q.p=p;q.n=n;q.paint=paint;q.local=p;q.part=3.5f;v3 c={paint.x,paint.y,paint.z};\
 return NS::f1_forward(q,p,n,55.f,.04f,.9f,.8f,c,g,t,s,t,t,t,*b,0,0,*b,0,t,*b,z);}
int main(){long n=0,bad=0,site=0,site2=0,wrong=0,p1=0;std::vector<float>ws;
 for(int m=-128;m<128;m++){float v[3]={m-.5f,(float)m,m+.5f};for(float x:v){float a=x,b=x;for(int i=0;i<4;i++){ws.push_back(a);ws.push_back(b);a=nextafterf(a,1e9f);b=nextafterf(b,-1e9f);}}}
 size_t edge=ws.size();for(float x=30.f;x<=32.f;x=nextafterf(x,1e9f))ws.push_back(x);
 for(size_t i=0;i<ws.size();i++){float w=ws[i];bool is=rintf(w)==31.f;for(int c=0;c<(i<edge?16:2);c++){
  auto a=run(CALL(REF),w,c);unsigned long h=hit;auto k=run(CALL(KEEP),w,c);unsigned long hk=hit;auto b=run(CALL(DROP),w,c);unsigned long hb=hit;n++;
  bool same=!memcmp(&a.color,&b.color,16)&&a.complete==b.complete;p1+=memcmp(&a.color,&k.color,16)||a.complete!=k.complete||h!=hk;
  site+=!!(h&SITE1);site2+=!!(h&SITE2);wrong+=(!!(h&SITE1)!=is)||(!!(h&SITE2)!=(w==31.f))||(!!(h&WATER)!=is)||(hb&(SITE1|SITE2|WATER));
  if(!is)bad+=!same||h!=hb;
  if(i<edge)printf("%.9g %d %lu %d %d\n",w,c&1,h&~(SITE1|SITE2),a.complete,same);}}
 fprintf(stderr,"{\"cases\":%ld,\"site1\":%ld,\"site2\":%ld,\"predicate_errors\":%ld,\"p1_diff\":%ld,\"p2_diff_outside31\":%ld}\n",n,site,site2,wrong,p1,bad);}
'''


def execute(lib, s):
    p = n01.transform(s, lib).replace(n01.DECL, "")
    src = '#include "shim.h"\nusing metal::operator*;\n' + STUBS
    for ns, t, flag in (("REF", s, ""), ("KEEP", p, "const bool N01_KEEP31=true;"), ("DROP", p, "const bool N01_KEEP31=false;")):
        src += f"namespace {ns}{{{flag}\n{port(t)}\n}}\n"
    f = TMP / f"branch_{lib}.cpp"; f.write_text(src + MAIN.replace("LIGHT", "1.f" if lib == "daylight" else ".24f"))
    exe = f.with_suffix("")
    subprocess.run(["clang++", "-std=c++17", "-O1", "-ffp-contract=off", "-w", "-I", str(HERE), str(f), "-o", str(exe)], check=True)
    r = subprocess.run([str(exe)], check=True, capture_output=True, text=True)
    j = json.loads(r.stderr); assert j["predicate_errors"] == j["p1_diff"] == j["p2_diff_outside31"] == 0 < j["site2"] < j["site1"]
    # caps.py is a hand model of the same branches: compare it with the real text
    bit = dict(water31=1, kovik54_60=4, wall38_45_64=8, street_contact=16, road24_28=32, turf50=64, window1_5=128); n = 0
    for l in r.stdout.splitlines():
        w, up, h, done, _ = l.split(); c, d = paths(np.float32(w), bool(int(up))); h = int(h)
        want = sum(v for k, v in bit.items() if k in c)
        glass = "glass32_37_63" in c or ("window1_5" in c and bool(h & 2))
        assert (h & 253) == want and bool(h & 2) == glass and d == bool(int(done)), (l, c, d); n += 1
    j["caps_model_rows"] = n
    return j


# -------------------------------------------------------- interpolation margin
def margin():
    rng = np.random.default_rng(231); f = np.float32; worst = {}
    ids = [0, 6, 14, 16, 23, 24, 25, 26, 30, 32, 33, 35, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 50, 52, 57, 59, 60, 61, 62, 63, 64, 65, 66, 67]
    # plane form cancels when one 1/w dwarfs the others, so the depth ratio is swept
    for name, span in (("sum_over_sum", 5.26), ("normalised", 5.26), ("plane_w_ratio_10", 1), ("plane_w_ratio_100", 2), ("plane_w_ratio_1000", 3), ("plane_w_ratio_10000", 4), ("plane_w_ratio_180000", 5.26)):
        e = 0.
        for _ in range(8):
            n = 1 << 18
            lam = rng.dirichlet((.3, .3, .3), n).astype(f); w = f(10) ** rng.uniform(-.26, -.26 + span, (n, 3)).astype(f)
            m = f(rng.choice([k for k in ids if k], n)); q = lam / w
            if name == "sum_over_sum": v = (q[:, 0] * m + q[:, 1] * m + q[:, 2] * m) / (q[:, 0] + q[:, 1] + q[:, 2])
            elif name == "normalised":
                d = f(1) / (q[:, 0] + q[:, 1] + q[:, 2]); v = (q[:, 0] * d) * m + (q[:, 1] * d) * m + (q[:, 2] * d) * m
            else:  # value/w and 1/w as v0 + b1*(v1-v0) + b2*(v2-v0), then divide
                iw = f(1) / w; a = iw * m[:, None]
                g = lambda z: z[:, 0] + lam[:, 1] * (z[:, 1] - z[:, 0]) + lam[:, 2] * (z[:, 2] - z[:, 0]); v = g(a) / g(iw)
            e = max(e, float(np.nanmax(np.abs(v.astype(np.float64) / m - 1))))
        worst[name] = e
    need = min(.5 / k for k in (30, 32)); near = {k: abs(k - 31) - .5 for k in ids if abs(k - 31) < 3}
    u = 2. ** -24; bound = (1 + u) ** 5 / (1 - u) ** 3 - 1        # products, sums, division on positive terms
    assert max(worst["sum_over_sum"], worst["normalised"]) <= 1e-6 < need / 1000
    return dict(needed_relative_error=need, nearest_ids=near, analytic_positive_weight_bound=bound, cpu_worst=worst,
                violates_margin=[k for k, e in worst.items() if e >= need], metal_guarantee="no bound found in the project files, kept unproved")


for lib in ("daylight", "clear_dusk"):
    s, facts = source(lib); facts["execute"] = execute(lib, s); out[lib] = facts
for lib in ("nocturnal", "hardware", "night"):
    s = (F / f"{lib}.metal").read_text(); assert n01.transform(s, lib) == s
out["interpolation"] = margin()
(HERE / "proof.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
