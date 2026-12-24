"""Review-side isolated CPU replay. Reuses the frozen E2 C++ arithmetic shim and its 32 fault definitions.
Adds varying normals, a stagger-sensitive location and a nondegenerate almost-horizontal metal roof,
then loads the actual C1-v2 emitted snippets for both libraries/arms. No Metal compiler or engine build.
"""
from pathlib import Path
import os,hashlib,sys,tempfile,subprocess,struct,collections,csv,json,math
assert __debug__
R=Path(__file__).resolve().parent
D=R.parents[1]
C=R/'frozen/C1'
A=R/'frozen/A3'
E=D/'jobs/E2/routes'
work=Path(tempfile.mkdtemp(prefix='wall-cpu-',dir=R/'tmp'))
os.environ.update(TMPDIR=str(work),CLANG_MODULE_CACHE_PATH=str(work/'modules'))
sys.path.insert(0,str(C))
import test_n02 as c1
e2src=E/'wall.py'
pinned={Path(p):h for h,p in (r.split('  ',1) for r in (R/'input-lock.sha256').read_text().splitlines())}
assert hashlib.sha256(e2src.read_bytes()).hexdigest()==pinned[e2src]
text=e2src.read_text()
# Extract only reviewed constants, original helpers, and mutations. All original I/O and build code is discarded.
header=text[:text.index('code = SHIM+base')]+text[text.index('gm = {'):text.index("code += ''.join")]
dct={'__file__':str(R/'wall_witness.py')}
exec(compile(header, str(e2src), 'exec'),dct)
build=dct['build']; fn=dct['func']; src=dct['src']; gate=dct['gate']
units={'base':dct['base'],'clear_dusk':build(src['clear_dusk'],'clear_dusk')[0]}
units['day']=units.pop('base')
for k,v in dct['muts'].items():
    units['m_'+k]=build(src['daylight'],'m_'+k,wall=v,gate=gate)[0]
for k,v in dct['gm'].items():
    units['g_'+k]=build(src['daylight'],'g_'+k,wall=dct['W'],gate=v)[0]
arms=[]
for tag in ('n02_null','n02'):
    for lib in ('daylight','clear_dusk'):
        name=tag+'_'+lib
        emitted=(C/'tmp'/f'{tag}-{lib}.metal').read_text()
        clone=fn(emitted,'wall_finish_n02','metal::float3').replace('wall_finish_n02(','wall_finish(')
        # Parse the actual forwarded callsite, normalizing only the helper's name.
        unit,actual_gate=build(emitted.replace('wall_finish_n02(','wall_finish('),name,wall=clone)
        assert actual_gate==gate
        units[name]=unit
        arms.append(name)
names=list(units)
body=dct['SHIM']+''.join(units.values())+r"""
namespace metal { std::vector<float> tex; int reads; std::vector<float2> at; }
using metal::float3; using Fn=int(*)(float,float3,float3,float3,float,float3&);
uint32_t B(float f){uint32_t u; memcpy(&u,&f,4); return u;}
int main(){
    Fn fs[]={"""+','.join(n+'::run' for n in names)+r"""};
    const char*names[]={"""+','.join('"'+n+'"' for n in names)+r"""};
    float3 a={137.8f,18.366f,-84.19f}, x={1,0,0}, z={0,0,1}, y={0,1,0}, c={1412.37f,19.74f,-3318.42f};
    struct Set {const char*name; float3 p,n; float fp; bool c1;};
    Set sets[]={
        {"A3",a,z,.04f,false},
        {"x_face",a,x,.04f,false},
        {"flat",a,y,.04f,false},
        {"far",a,z,.12f,false},
        {"farther",a,z,.5f,false},
        {"stagger",{.31328f,.1848f,-84.19f},z,.04f,false},
        {"roof",{.1f,18.366f,.2575f},{.005f,sqrtf(1.f-.005f*.005f-.02f*.02f),.02f},.04f,false},
        {"C1near",c,z,.04f,true},{"C1mid",c,z,.18f,true},{"C1far",c,z,2.f,true}
    };
    for(auto &s:sets){
        uint32_t state=0x20261221U;
        metal::tex.clear();
        for(uint32_t yy=0;yy<256;yy++)for(uint32_t xx=0;xx<256;xx++){
            if(s.c1){state=1664525U*state+1013904223U;metal::tex.push_back((state>>24)/255.f);}
            else {uint32_t z0=(xx*0x9E3779B1u)^(yy*0x85EBCA77u)^0xA3231F07u;
            z0=(z0^(z0>>16))*0x7FEB352Du; z0=(z0^(z0>>15))*0x846CA68Bu; z0^=z0>>16; metal::tex.push_back((z0&0xFFFFFF)/16777216.f);}
        }
        float3 colour=s.c1?float3(.58f,.41f,.32f):float3(.62f,.54f,.46f);
        float ids[]={38,39,40,41,42,43,44,45,64};
        for(size_t i=0;i<sizeof fs/sizeof *fs;i++)for(float id:ids)for(int o=-1;o<=1;o++){
            uint32_t u=B(id)+o; float w; memcpy(&w,&u,4); float3 rgb; metal::reads=0;metal::at.clear();
            int in=fs[i](w,colour,s.p,s.n,s.fp,rgb);
            printf("%s %s %g %d %08x %d %d %08x,%08x,%08x",s.name,names[i],id,o,u,in,metal::reads,B(rgb.x),B(rgb.y),B(rgb.z));
            for(auto &p:metal::at) printf(" %08x:%08x",B(p.x),B(p.y));puts("");
        }
    }
}
"""
cpp=work/'witness.cpp'
exe=work/'witness'
cpp.write_text(body)
cmd=['/usr/bin/clang++','-std=c++17','-O1','-ffp-contract=off','-fno-fast-math','-fno-modules','-w',str(cpp),'-o',str(exe)]
subprocess.run(cmd,check=True,cwd=work)
log=subprocess.check_output([str(exe)],text=True,cwd=work)
rows=collections.defaultdict(dict)
for line in log.splitlines():
    scene,name,mat,off,bits,entered,reads,rgb,*uv=line.split()
    rows[scene,name][int(mat),int(off)]=(bits,int(entered),int(reads),rgb,uv)
assert len(rows)==10*len(units) and all(len(v)==27 for v in rows.values())
ek=json.loads((E/'wall.json').read_text())
detected={}
witness={}
for name in names:
    if not name.startswith(('m_','g_')): continue
    detected[name]={}
    for scene in 'A3 x_face flat far farther stagger roof C1near C1mid C1far'.split():
        reference=rows[scene,'day']
        delta=[k for k,v in reference.items() if v!=rows[scene,name][k]]
        detected[name][scene]=len(delta)
        if name in ek['blind'] and delta and name not in witness:
            key=delta[0]
            witness[name]=dict(scene=scene,nominal=key[0],offset=key[1],ref=reference[key],mutant=rows[scene,name][key])
        if scene in ek['detected_rows'][name]:
            assert len(delta)==ek['detected_rows'][name][scene]
assert set(witness)==set(ek['blind']) and len(witness)==6
# Verify A3 public trace fields against the independent CPU transfer of frozen source.
def bit(x): return struct.pack('>f',x).hex()
a3_match=0
for a in csv.DictReader((A/'wall27_counterexamples.csv').open()):
    k=int(a['nominal']),int(a['ulp_offset'])
    expected=(a['raw_w_hex'],int(a['enters_wall_f1_forward']=='True'),int(a['sample_count']),a['result_hex'],[bit(x)+':'+bit(y) for x,y in json.loads(a['sample_uvs_json'])])
    assert rows['A3','day'][k]==expected,(k,rows['A3','day'][k],expected)
    a3_match+=1
# All 81 pairs plus six witnesses against actual emitted C1-v2 source, not Python flags.
checks=collections.Counter()
differences=[]
values=[]
for scene in 'A3 x_face flat far farther stagger roof C1near C1mid C1far'.split():
    reference=rows[scene,'day']
    for k,v in reference.items():
        idx,off=k
        isbrick=v[1] and not (off==0 and idx in (42,43,44,45))
        expected_uv=(v[4][-1:]+v[4][:-1]) if isbrick else v[4]
        for arm in ['clear_dusk']+arms:
            got=rows[scene,arm][k]
            perm=arm.startswith('n02_day') or arm.startswith('n02_clear')
            assert got[:4]==v[:4] and got[4]==(expected_uv if perm else v[4]),(scene,k,arm,got,v)
            checks['paired_'+arm]+=1
        if scene.startswith('C1'):
            fp={'C1near':.04,'C1mid':.18,'C1far':2.}[scene]
            w=struct.unpack('>f',bytes.fromhex(v[0]))[0]
            rgb=[]
            for variant in ('F','N02'):
                val=c1.eval_wall_path(w,(.58,.41,.32),(1412.37,19.74,-3318.42),(0,0,1),fp,variant=variant)
                rgb.append(c1.fmt_rgb_hex(val['rgb']))
            assert rgb[0]==rgb[1]
            checks['c1_wall' if v[1] else 'c1_paving']+=1
            if rgb[0]!=v[3]: differences.append((scene,k,v[3],rgb))
            values.append([scene,idx,off,v[0],v[1],v[2],v[3],rows[scene,'n02_daylight'][k][3],*rgb])
with (work/'all81.csv').open('w',newline='') as f:
    writer=csv.writer(f);writer.writerow('regime nominal ulp bits in_wall sample_count cpu_F cpu_N02 python_F python_N02'.split()); writer.writerows(values)
print(json.dumps(dict(cpp=str(cpp.relative_to(R)),table=str((work/'all81.csv').relative_to(R)),origin='E2 frozen arithmetic shim and mutations, Astra extended samples and emitted files',a3_match=a3_match,mutations=len(detected),blind_at_a3=[k for k,v in detected.items() if not v['A3']],detected=detected,witness=witness,checks=checks,c1_different_from_cpu=differences),indent=2))
