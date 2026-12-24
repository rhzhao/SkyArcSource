"""CPU check: run the real F text and the real A text of the edited functions
(district_road, district_paving, f1_forward) bit for bit. Untouched callees are
traced stand-ins, so this proves branch and expression equality, not GPU colour."""
import json, re, subprocess, sys
from pathlib import Path
import gen

HERE = Path(__file__).resolve().parent; TMP = HERE / "tmp"
sys.path.insert(0, "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability")
src = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/proof.py").read_text()
STUBS = src[src.index("STUBS = r'''") + 12:]; STUBS = STUBS[:STUBS.index("'''")]
STUBS = re.sub(r"(?m)^template<class\.\.\.A>v3 district_road\(.*\n", "", STUBS)      # real text instead
assert "district_road" not in STUBS


def port(t, names):
    def st(h): x = t[t.index(h):]; return x[:x.index("};") + 3]
    out = st("struct Surface {") + st("struct F1Surface {")
    for old, head, new, _ in gen.CHAIN[:3]:
        out += gen.block(t, head if names == "F" else head.replace(old + "(", new + "("))
    if names != "F":
        for old, _, new, _ in gen.CHAIN[:3]: out = out.replace(new + "(", old + "(")
    out = out.replace("metal::raytracing::primitive_acceleration_structure", "int").replace("[[position]]", "")
    out = re.sub(r"(?<![\w.])(\d+\.\d*(?:[eE][-+]?\d+)?)(?![\w.])", r"\1f", out)
    return re.sub(r"metal::((?:float|int|uint)[234])\(", r"metal::mk_\1(", out)


MAIN = r'''
unsigned long hit;namespace metal{float3 ddx,ddy;}Tally tally;float g_salt;
#include <vector>
#include <random>
struct In{v3 p,n,c;float fp,d,l,v;};
#define RUN(NS) template<> R run<NS::Surface>(float w,const In&i,const Globals&g){metal::texture2d<float>t;metal::sampler s;type_15 b[1];_mslBufferSizes z;hit=0;\
 NS::Surface q={};q.p=i.p;q.n=i.n;q.paint=metal::float4{i.c.x,i.c.y,i.c.z,w};q.local=i.p;q.part=3.5f;q.occlusion=v2{.1f,.4f};\
 auto r=NS::f1_forward(q,i.p,i.n,i.d,i.fp,i.l,i.v,i.c,g,t,s,t,t,t,*b,0,0,*b,0,t,*b,z);return {r.color,r.complete,hit};}
struct R{metal::float4 c;bool done;unsigned long h;};
template<class S>R run(float,const In&,const Globals&);
RUN(REF) RUN(CUT) RUN(COPY) RUN(BAD48) RUN(BAD26)
static bool same(const R&a,const R&b){return !memcmp(&a.c,&b.c,16)&&a.done==b.done&&a.h==b.h;}
int main(){const int keep[]={KEEPS};bool in[256]={};for(int k:keep)in[k]=1;std::mt19937 r(7);auto U=[&](float a,float b){return a+(b-a)*(r()/4294967296.f);};
 std::vector<In> cs;for(int i=0;i<160;i++){In x;float up=(i%5==0)?1.f:(i%5==1)?-.3f:U(-1,1),a=U(0,6.2831f),h=sqrtf(fmaxf(0.f,1-up*up));
  x.n=v3{h*cosf(a),up,h*sinf(a)};x.p=v3{U(-200,5000),U(-1,260),U(-7000,800)};
  float wd[]={2.f,2.5f,4.5f,6.f,8.5f,11.f,12.f,13.5f,14.f,15.f,19.f,20.f,24.f};
  x.c=i%2?v3{U(-90,90),U(-12,12),wd[(i/2)%13]}:v3{U(0,1),U(0,1),U(0,1)};
  float f[]={.01f,.04f,.12f,.4f,.9f,1.7f,4.f,9.f};x.fp=f[i%8];x.d=U(20,6000);x.l=U(0,1);x.v=(i%7)?U(0,1):0.f;cs.push_back(x);}
 long n=0,bad=0,cbad=0,m48=0,m26=0,h48=0;int ulp=0;
 auto each=[&](float w,auto f){for(auto&x:cs){Globals g={};g.sun=metal::float4{.45f,.72f,-.52f,LIGHT};g.optics.x=1;g.eye=metal::float4{3,40,5,7.5f};f(run<REF::Surface>(w,x,g),x,g);}};
 for(int k:keep){std::vector<float>ws={(float)k};float a=k,b=k;for(int i=0;i<6;i++){a=nextafterf(a,1e9f);b=nextafterf(b,-1e9f);ws.push_back(a);ws.push_back(b);}
  for(int i=0;i<24;i++)ws.push_back(k+U(-.499f,.499f));for(float e:{k-.5f,k+.5f,k+.3125f})if(rintf(e)>=0&&in[(int)rintf(e)])ws.push_back(e);
  for(float w:ws)each(w,[&](const R&x,const In&i,const Globals&g){n++;bad+=!same(x,run<CUT::Surface>(w,i,g));cbad+=!same(x,run<COPY::Surface>(w,i,g));
   m48+=!same(x,run<BAD48::Surface>(w,i,g));m26+=!same(x,run<BAD26::Surface>(w,i,g));});}
 printf("{\"in_set_cases\":%ld,\"cut_diff\":%ld,\"copy_diff\":%ld,\"mutant48_caught\":%ld,\"mutant26_caught\":%ld,\"outside_changed_keys\":[",n,bad,cbad,m48,m26);
 bool first=1;long same_out=0;for(int k=-4;k<72;k++){if(k>=0&&in[k])continue;long d=0;each(k,[&](const R&x,const In&i,const Globals&g){d+=!same(x,run<CUT::Surface>(k,i,g));});
  if(d){printf("%s%d",first?"":",",k);first=0;}else same_out++;}
 printf("],\"outside_same_keys\":%ld}\n",same_out);}
'''


def execute(lib):
    f = gen.load(lib); cut = (HERE / f"{lib}.metal").read_text(); copy = gen.build(f, "COPY")
    assert cut == gen.build(f)
    b48 = cut.replace("_e122 * ((0.79", "_e122 * ((0.78")
    q = cut.index("qa_road(\n"); b26 = cut[:q] + cut[q:].replace("bool minor = tag == 26.0;", "bool minor = tag == 25.0;", 1)
    s = '#include "shim.h"\nusing metal::operator*;\n' + STUBS
    for ns, t, nm in (("REF", f, "F"), ("CUT", cut, "Q"), ("COPY", copy, "Q"), ("BAD48", b48, "Q"), ("BAD26", b26, "Q")):
        s += f"namespace {ns}{{\n{port(t, nm)}\n}}\n"
    m = MAIN.replace("KEEPS", ",".join(map(str, gen.KEEP))).replace("LIGHT", "1.f" if lib == "daylight" else ".24f")
    c = TMP / f"sem_{lib}.cpp"; c.write_text(s + m); exe = c.with_suffix("")
    subprocess.run(["clang++", "-std=c++17", "-O1", "-ffp-contract=off", "-w", "-I", str(HERE), str(c), "-o", str(exe)], check=True)
    j = json.loads(subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout)
    assert j["cut_diff"] == j["copy_diff"] == 0 < min(j["mutant48_caught"], j["mutant26_caught"])
    assert {1, 2, 3, 4, 5, 31} <= set(j["outside_changed_keys"])
    return j


if __name__ == "__main__":                            # one library per process, run.sh starts both
    lib = sys.argv[1]; r = execute(lib)
    (HERE / f"out/semantics-{lib}.json").write_text(json.dumps(r, indent=1) + "\n"); print(lib, json.dumps(r))
