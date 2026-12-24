"""CPU check of the whole private chain against the real F text, bit for bit.
  python3 -B semantics.py H daylight        (class H|O|G|P|W, library daylight|clear_dusk)
  python3 -B semantics.py --static          text checks of all ten fixtures, no compiler

Fixture fix of jobs/A/r2/semantics.py. Reads the r2 generator, shim and libraries,
writes only here. Cases, faults and pass conditions are those of r2.

Real text on both sides: f1_landscape, f1_forward, district_paving, district_road,
wall_finish, kovik_surface, district_normal and small helpers. Every other callee
is generated from its F signature and returns a hash of all its arguments, so a
changed argument, a missing call or a changed call order changes the result.
Not covered: Metal code generation, real textures, rays and derivatives."""
import json, os, re, signal, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent; R2 = HERE.parent / "r2"; TMP = HERE / "tmp"; OUT = HERE / "out"
sys.dont_write_bytecode = True; sys.path.insert(0, str(R2))
import gen
assert Path(gen.__file__).resolve() == R2 / "gen.py"

LIMIT = 900                                          # seconds for one build or one run
SHARED = ("sat", "curb_line", "architectural_surface", "at_night", "no_direct_sun", "district_normal", "kovik_pane")


def head(t, name):
    m = re.findall(rf"(?m)^(?:inline )?[\w:]+ {name}\($", t)
    assert len(m) == 1, (name, m); return m[0] + "\n"


def port(t):
    t = t.replace("metal::raytracing::primitive_acceleration_structure", "int").replace("[[position]]", "")
    t = re.sub(r"(?<![\w.])(\d+\.\d*(?:[eE][-+]?\d+)?)(?![\w.])", r"\1f", t)
    return re.sub(r"metal::((?:float|int|uint)[234])\(", r"metal::mk_\1(", t)


def constants(s, text):
    """Every file-scope constant of F that the fixture text reads, in F order. r2
    copied only PERIOD_*, so f1_landscape failed to compile on SNOW_START."""
    every = re.findall(r"(?m)^constant [\w:]+ (\w+) = [^\n]*;$", s)
    assert len(every) == len(re.findall(r"(?m)^constant ", s)), "a file constant has an unknown form"
    used = {n for n in every if re.search(rf"(?<![\w.]){n}(?!\w)", text)}
    return "".join(re.search(rf"(?m)^constant [\w:]+ {n} = [^\n]*;$", s)[0] + "\n" for n in every if n in used)


WORDS = set("""if else return const constant device thread inline struct true false for while break continue void
    float bool int uint metal as_type Surface F1Surface Globals type_15 _mslBufferSizes""".split())


def resolved(text, consts, functions, private):
    """Static stand-in for the first compiler error: each free identifier of each
    function must be a local, a parameter, a copied constant or a known function."""
    text = re.sub(r"//.*", "", text); const = set(re.findall(r"(?m)^constant [\w:]+ (\w+)", consts)); n = 0
    for b in re.findall(r"(?ms)^(?:inline )?[\w:]+ \w+\(\n.*?^\}\n", text):
        name = re.match(r"(?:inline )?[\w:]+ (\w+)\(", b)[1]; n += 1
        body = re.sub(r"(?<![\w.])(?:0x[\da-fA-F]+u?|\d+\.?\d*(?:[eE][-+]?\d+)?[uf]?)", "0", b)
        body = re.sub(r"metal::[\w:]+(?:<[^<>]*>)?", "metal", body); body = re.sub(r"\.\s*[A-Za-z_]\w*", "", body)
        local = set(re.findall(r"(?:metal|float|bool|uint|int|auto|Surface|F1Surface|Globals|type_15|_mslBufferSizes)(?: const)?\s*&?\s+([A-Za-z_]\w*)\s*(?=[=;,)\n{])", body))
        free = set(re.findall(r"[A-Za-z_]\w*", body)) - local - const - functions - private - WORDS - {name}
        assert not free, f"{name}: no declaration in the fixture for {sorted(free)}"
    assert n == len(re.findall(r"(?m)^(?:inline )?[\w:]+ \w+\($", text)), "a function was not checked"


PRE = r'''#include "shim.h"
#include <random>
#include <vector>
using metal::operator*;
namespace metal{float3 ddx,ddy;}Tally tally;float g_salt;
struct Lane{metal::float4 inner[2];};struct type_15{int x;};struct _mslBufferSizes{int x;};
struct Globals{metal::float4 GLOBALS;Lane pavement;};
STRUCTS
struct Acc{unsigned long long h=1469598103934665603ull;float s=0;int n=0;};unsigned long long trace;
inline void put(Acc&a,float v){unsigned b;memcpy(&b,&v,4);a.h=(a.h^b)*1099511628211ull;a.h^=a.h>>29;a.s+=v*(.37f+.11f*(a.n%7));a.n++;}
inline void put(Acc&a,int v){put(a,(float)v);}inline void put(Acc&a,unsigned v){put(a,(float)v);}inline void put(Acc&a,bool v){put(a,v?1.f:0.f);}
inline void put(Acc&a,const metal::float2&v){for(int i=0;i<2;i++)put(a,(float)v[i]);}
inline void put(Acc&a,const metal::float3&v){for(int i=0;i<3;i++)put(a,(float)v[i]);}
inline void put(Acc&a,const metal::float4&v){for(int i=0;i<4;i++)put(a,(float)v[i]);}
template<class T,metal::access A>void put(Acc&a,const metal::texture2d<T,A>&t){put(a,(int)t.id);}
template<class T,metal::access A>void put(Acc&a,const metal::depth2d<T,A>&t){put(a,(int)t.id+50);}
inline void put(Acc&a,const metal::sampler&){put(a,7);}inline void put(Acc&a,const Globals&){put(a,9);}
inline void put(Acc&a,const type_15&t){put(a,t.x);}inline void put(Acc&a,const _mslBufferSizes&t){put(a,t.x);}
inline void put(Acc&a,const Surface&s){put(a,s.p);put(a,s.n);put(a,s.paint);put(a,s.local);put(a,s.part);put(a,s.occlusion);}
#ifdef SMOOTH
inline float unit(const Acc&a,int i){return .5f+.5f*sinf(a.s+i);}
#else
inline float unit(const Acc&a,int i){return ((a.h>>(i*12+8))&4095)/4096.f;}
#endif
template<class R>struct Out;
template<>struct Out<bool>{static bool of(const Acc&a){return unit(a,0)>.5f;}};
template<>struct Out<float>{static float of(const Acc&a){return unit(a,0);}};
template<>struct Out<metal::float2>{static metal::float2 of(const Acc&a){return metal::mk_float2(unit(a,0),unit(a,1));}};
template<>struct Out<metal::float3>{static metal::float3 of(const Acc&a){return metal::mk_float3(unit(a,0),unit(a,1),unit(a,2));}};
template<>struct Out<metal::float4>{static metal::float4 of(const Acc&a){return metal::mk_float4(unit(a,0),unit(a,1),unit(a,2),unit(a,3));}};
template<class R,class...A>R call(int id,const A&...v){Acc a;put(a,id);(put(a,v),...);trace=(trace^a.h)*1099511628211ull;return Out<R>::of(a);}
struct Res{metal::float4 c;unsigned long long t;};
static metal::texture2d<float> T0,T1,T2,T3,T4;static metal::depth2d<float> D0,D1,D2;static metal::sampler S0;static type_15 X0,X1,X2;static _mslBufferSizes BS;
'''
GO = "static Res go(const Surface&s,const Globals&g){trace=0;metal::float4 c=%s(s,g,T0,S0,T1,T2,D0,S0,T3,D1,X0,1,2,X1,3,T4,X2,D2,BS);return {c,trace};}\n"
MAIN = r'''
typedef Res(*Fn)(const Surface&,const Globals&);struct Arm{const char*n;Fn f;long bad,trace_bad,all_bad;};
static bool same(const Res&a,const Res&b){return !memcmp(&a.c,&b.c,16);}
struct In{Surface s;Globals g;metal::float3 x,y;};
int main(){T0.id=1;T1.id=2;T2.id=3;T3.id=4;T4.id=5;D0.id=1;D1.id=2;D2.id=3;X0.x=11;X1.x=12;X2.x=13;BS.x=14;
 const int set[]={SET};bool in[256]={};for(int k:set)in[k]=1;
 std::vector<Arm> arms={ARMS};std::mt19937 r(231);auto U=[&](float a,float b){return a+(b-a)*(r()/4294967296.f);};
 std::vector<In> cs;for(int i=0;i<240;i++){In q={};float up=(i%5==0)?1.f:(i%5==1)?-.3f:U(-1,1),a=U(0,6.2831f),h=sqrtf(fmaxf(0.f,1-up*up));
  q.g.eye=metal::mk_float4(U(-200,5000),U(2,400),U(-7000,800),7.5f);q.g.origin=metal::mk_float4(U(-3,3),0.f,U(-3,3),(float)(i/2%2));
  q.g.sun=metal::mk_float4(.45f,.72f,-.52f,U(.3f,1));q.g.optics.x=(float)(i%2);
  q.s.local=metal::mk_float3(U(-900,900),U(-60,200),U(-900,900));q.s.p=q.s.local+q.g.eye.xyz;
  q.s.n=(i%11==0)?metal::mk_float3(.6f,-.8f,0.f):metal::mk_float3(h*cosf(a),up,h*sinf(a));q.s.part=3.5f;q.s.occlusion=metal::mk_float2(U(0,1),U(0,1));
  float wd[]={2.f,2.5f,4.5f,6.f,8.5f,11.f,12.f,13.5f,14.f,15.f,19.f,20.f,24.f};metal::float3 c=i%2?metal::mk_float3(U(-90,90),U(-12,12),wd[(i/2)%13]):metal::mk_float3(U(0,1),U(0,1),U(0,1));
  q.s.paint=metal::mk_float4(c,0.f);float f[]={.005f,.02f,.06f,.2f,.5f,.9f,2.f,5.f};float z=f[i%8];q.x=metal::mk_float3(z,U(-z,z),U(-z,z));q.y=metal::mk_float3(U(-z,z),z,U(-z,z));cs.push_back(q);}
 float gap=0;long n=0;
 auto at=[&](float w,bool inside,bool count){long d=0;for(In&q:cs){metal::ddx=q.x;metal::ddy=q.y;Surface s=q.s;s.paint.w=w;Res a=REF::go(s,q.g);if(inside)n++;
   for(size_t i=0;i<arms.size();i++){Res b=arms[i].f(s,q.g);bool e=same(a,b);if(inside){arms[i].bad+=!e;arms[i].trace_bad+=a.t!=b.t;if(i==0)for(int j=0;j<4;j++)gap=fmaxf(gap,fabsf(a.c[j]-b.c[j]));}
    if(count)arms[i].all_bad+=!e;if(i==0)d+=!e;}}return d;};
 for(int k:set){std::vector<float>ws={(float)k};float a=k,b=k;for(int i=0;i<6;i++){a=nextafterf(a,1e9f);b=nextafterf(b,-1e9f);ws.push_back(a);ws.push_back(b);}
  for(int i=0;i<24;i++)ws.push_back(k+U(-.499f,.499f));for(float e:{k-.5f,k+.5f,k+.3125f,k+.1f,k+.11f}){float m=rintf(e);if(m>=0&&m<128&&in[(int)m])ws.push_back(e);}
  for(float w:ws)at(w,true,false);}
 printf("{\"in_set_cases\":%ld,\"max_gap\":%.9g,\"outside_changed_keys\":[",n,gap);bool first=true;int quiet=0;
 for(int k=-128;k<128;k++){bool i=k>=0&&in[k];long d=at(k,false,true);if(i)continue;if(d){printf("%s%d",first?"":",",k);first=false;}else quiet++;}
 printf("],\"outside_same_keys\":%d,\"nonfinite_changed\":[%ld,%ld,%ld],\"arms\":{",quiet,at(NAN,false,true),at(INFINITY,false,true),at(-INFINITY,false,true));
 for(size_t i=0;i<arms.size();i++)printf("%s\"%s\":{\"color\":%ld,\"calls\":%ld,\"every_i8\":%ld}",i?",":"",arms[i].n,arms[i].bad,arms[i].trace_bad,arms[i].all_bad);printf("}}\n");}
'''


def source(cls, lib):
    s = gen.load(lib); real = {n for n, _, _ in gen.CHAIN} | set(SHARED)
    base = gen.chain(s, "NULL", "z_"); file = (gen.R1 if cls == "W" else R2 / cls) / f"{lib}.metal"; text = file.read_text()
    if cls == "W": i = text.index("// Arc07-Q2 A r1 CUT"); cut, entry = text[i:text.index(gen.ENTRY)], "qa_landscape"
    else: cut, entry = gen.chain(s, cls, f"q{cls.lower()}_"), f"q{cls.lower()}_landscape"; assert cut in text, "stale library"
    ref = "\n".join(gen.block(s, h) for _, h, _ in gen.CHAIN)
    arms = [("CUT", cut, entry), ("COPY", base, "z_landscape")]
    if cls in gen.KEYS: arms += [(n, t, entry) for n, t in gen.mutants(s, cls).items()]
    if cls == "W": arms.append(("drop_47", gen.one(cut, "if (s_22.paint.w == 47.0) {", "if (s_22.paint.w == 147.0) {"), entry))
    if cls == "P": arms.append(("eclipse", gen.one(cut, "architectural_surface(3.5)", "architectural_surface(2.0)"), entry))
    shared = "\n".join(gen.block(s, head(s, n)) for n in SHARED)
    every = ref + shared + "".join(t for _, t, _ in arms)
    private = {x for _, t, _ in arms for x in re.findall(r"(?m)^(?:inline )?[\w:]+ (\w+)\($", t)}
    called = {x for x in re.findall(r"(?<![\w.:])([A-Za-z_]\w*)\(", every) if re.search(rf"(?m)^(?:inline )?[\w:]+ {x}\($", s)} - real - private
    stubs = "".join(f"template<class...A>{head(s, x).split()[0]} {x}(A...a){{return call<{head(s, x).split()[0]}>({i + 100},a...);}}\n" for i, x in enumerate(sorted(called)))
    fields = sorted(set(re.findall(r"(?<!\w)g\.(\w+)", every)) - {"pavement"})
    consts = constants(s, every)
    st = "".join(s[s.index(h):s.index("};", s.index(h)) + 3] for h in ("struct Surface {", "struct F1Surface {"))
    out = PRE.replace("GLOBALS", ",".join(fields)).replace("STRUCTS", port(st)) + port(consts) + stubs + port(shared)
    # W and P still call some F functions. They go into the same namespace: a global
    # copy would be ambiguous, because Globals also pulls in the global namespace.
    def whole(t):
        have = set(re.findall(r"(?m)^(?:inline )?[\w:]+ (\w+)\($", t)); need, more = [], True
        while more:
            more = [n for n, _, _ in gen.CHAIN if n not in have and re.search(rf"(?<!\w){n}\(", t + "".join(need))]
            for n in more: have.add(n); need.append(gen.block(s, head(s, n)))
        return "\n".join(sorted(need, key=lambda b: s.index(b))) + "\n" + t
    for n, t, e in [("REF", ref, "f1_landscape")] + [(n, whole(t), e) for n, t, e in arms]: out += f"namespace {n}{{\n{port(t)}\n{GO % e}}}\n"
    keys = gen.KEYS.get(cls, gen.KEEP if cls == "W" else tuple(range(128)))
    m = MAIN.replace("{SET}", "{" + ",".join(map(str, keys)) + "}").replace("{ARMS}", "{" + ",".join(f'{{"{n}",{n}::go,0,0,0}}' for n, _, _ in arms) + "}")
    resolved(every, consts, called | real, private)
    used = set(re.findall(r"metal::(\w+)\(", port(every + consts))); shim = (R2 / "shim.h").read_text()
    miss = [x for x in used if not re.search(rf"\b{x}\(", shim) and not x.startswith("mk_") and f"M2({x}," not in shim and f"F1V({x}," not in shim]
    assert not miss, miss
    return out + m, called, keys, [n for n, _, _ in arms]


LIVE = set()


def reap():
    """Kill and collect every child with its process group, compilers' helpers too."""
    for p in list(LIVE):
        try: os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError): pass
        p.wait(); LIVE.discard(p)


def start(cmd, **k):
    hold = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP}; signal.pthread_sigmask(signal.SIG_BLOCK, hold)
    try: p = subprocess.Popen(list(map(str, cmd)), start_new_session=True, **k); LIVE.add(p); return p
    finally: signal.pthread_sigmask(signal.SIG_UNBLOCK, hold)                          # no gap between start and record


def execute(cls, lib):
    TMP.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True); text, called, keys, arms = source(cls, lib)
    c = TMP / f"sem_{cls}_{lib}.cpp"; c.write_text(text); got = {}
    result = OUT / f"semantics-{cls}-{lib}.json"; result.unlink(missing_ok=True)      # no stale pass after a failure
    jobs = {"strict": ("-O1", "-ffp-contract=off"), "fast": ("-O2", "-ffast-math", "-DSMOOTH")}
    exe = {n: c.with_suffix("." + n) for n in jobs}
    for e in exe.values(): e.unlink(missing_ok=True)
    run = {n: start(["clang++", "-std=c++17", *f, "-w", "-I", R2, c, "-o", exe[n]]) for n, f in jobs.items()}
    code = {n: p.wait(LIMIT) for n, p in run.items()}                                # wait for both before judging either
    assert not any(code.values()), f"build failed: {code}"
    run = {n: start([exe[n]], stdout=subprocess.PIPE, text=True) for n in jobs}
    for n, p in run.items():
        said = p.communicate(timeout=LIMIT)[0]; assert p.returncode == 0, f"{n} exited with {p.returncode}"
        got[n] = json.loads(re.sub(r"(?<=:)-?(?:nan|inf)", "null", said))
    r = dict(cls=cls, library=lib, passed=False, keys=keys, hashed_callees=len(called), strict=got["strict"], fast_math_probe=dict(max_gap=got["fast"]["max_gap"], cut_cases_changed=got["fast"]["arms"]["CUT"]["color"], note="informational: clang on the CPU, not the Metal compiler"))
    result.write_text(json.dumps(r, indent=1) + "\n")                                # numbers survive a failed check
    a = got["strict"]["arms"]; assert got["strict"]["in_set_cases"] > 0
    assert a["CUT"]["color"] == a["CUT"]["calls"] == 0, "cut differs from F inside its set"
    assert a["COPY"]["color"] == a["COPY"]["calls"] == a["COPY"]["every_i8"] == 0, "copy differs from F"
    if cls == "P": assert a["CUT"]["every_i8"] == 0
    dead = [n for n in arms[2:] if a[n]["color"] == 0]; assert not dead, f"faults not noticed: {dead}"
    r["passed"] = True; result.write_text(json.dumps(r, indent=1) + "\n"); return r


def stop(sig, _): raise SystemExit(128 + sig)


if __name__ == "__main__":
    for x in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP): signal.signal(x, stop)
    if sys.argv[1:] == ["--static"]:
        for cls in "HOGPW":
            for lib in gen.SHA:
                t, called, _, arms = source(cls, lib); assert all(t.count(a) == t.count(b) for a, b in ("{}", "()"))
                print(cls, lib, "constants", *re.findall(r"(?m)^constant [\w:]+ (\w+)", t), "arms", len(arms), "hashed callees", len(called))
        sys.exit()
    try: print(json.dumps(execute(*sys.argv[1:3])))
    finally: reap()
