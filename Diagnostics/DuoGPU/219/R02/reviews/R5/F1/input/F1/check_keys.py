"""Small CPU source and f32 checks. No MSL compiler, benchmark or GPU."""
from pathlib import Path
from collections import Counter
import itertools
import math
import re
import struct
from assemble import ROOT, BASE, KEYS, LIBS, packages
from flow_check import Flow, parts, member
from patch import _function
from verify import around


def fp(x):
    return struct.unpack("<f",struct.pack("<f",x))[0]


def smooth(lo,hi,x):
    lo,hi,x=map(fp,(lo,hi,x))
    q=fp(fp(x-lo)/fp(hi-lo))
    t=min(max(q,0.),1.)
    return fp(fp(t*t)*fp(3.-fp(2.*t)))


def simplify(x):
    if not isinstance(x,tuple):
        return x
    op,*a=x
    args=tuple(map(simplify,a))
    # Only reduce zero products and an endpoint mix over finite UNorm.
    if op=="*" and 0. in args:
        return 0.
    if op=="metal::mix" and args[1:]==(0.5,1.):
        return 0.5
    return (op,*args)


class Detail(Flow):
    """Use real MSL control flow, symbolic texture values and FP32 weights."""
    def __init__(self,text,name):
        self.parameters,self.body=parts(text,"metal::float3 "+name)
        self.functions={}
        self.calls=[]
        self.wall="wall_finish" in name

    def value(self,expr,env):
        a=super().value(expr,env)
        if isinstance(a,float):
            return fp(a)
        if isinstance(a,tuple):
            op,*v=a
            if op in (".x",".y") and isinstance(v[0],tuple) and v[0][0]=="metal::float2" and len(v[0])==3:
                return v[0][1 if op==".x" else 2]
            if op=="metal::abs" and v[0] in self.constants:
                return abs(self.constants[v[0]])
            if all(isinstance(x,float) for x in v):
                if op=="metal::smoothstep":
                    return smooth(*v)
                if op=="-":
                    return fp(v[0]-v[1])
                if op=="/":
                    return fp(v[0]/v[1])
            if op=="curb_line":
                self.samples.append(a)
        return a

    def evaluate(self,k,n,footprint):
        self.samples=[]
        self.constants={member("a_8","w"):float(k)}
        for field,val in zip("xyz",n):
            self.constants[member("n_13" if self.wall else "n_12",field)]=fp(val)
        values={arg:arg for arg in self.parameters}
        values.update(k_2=float(k),fp_7=fp(footprint),fp_6=fp(footprint))
        return self.run(self.body,values),self.samples


def details():
    for key,name,clone,tags in (
        ("wall","wall_finish","f1_wall_finish",range(38,46)),
        ("paving","district_paving","f1_paving",(0,46,48,61,65,66,67))):
        src=(ROOT/"jf1"/key/"on/hardware.metal").read_text()
        a,b=Detail(src,name),Detail(src,clone)
        points=[.01,.08,.12,.3,1.75,100.]
        for x in (.026,.15,.25,.1,.65,1.,1.6,.04,.275,.87*.169,.87*.208,.98*.68,.98*1.65,.98*.132,.98*1.21):
            points.extend(around(x))
        count=Counter()
        for k,n,x in itertools.product(tags,[(0.,1.,0.),(0.,-1.,0.),(.6,.1,-.6),(.58,.71,.41),(.41,.85,.58),(.01,around(1.)[2],.1)],points):
            full,t=a.evaluate(k,n,x)
            candidate,u=b.evaluate(k,n,x)
            assert simplify(full)==simplify(candidate),(key,k,n,x,full,candidate)
            if t==u and k!=45:
                assert full==candidate,(key,k,x,"active tree")
            it=iter(t)
            assert all(any(e==f for e in it) for f in u),"sample order"
            count["cases"]+=1
            count["reduced"]+=int(t!=u)
            for call in (Counter(t)-Counter(u)).elements():
                count[call[0]]+=1
            if k==48:
                assert len(u)==(1 if smooth(.026,.15,x)==1. else 2)
        assert count["noise"] and count["curb_line"]
        bad=src.replace("!(clarity == 0.0)","!(clarity > 0.0)") if key=="wall" else src.replace("!(f1_weight_e116 == 1.0)","!(f1_weight_e116 < 1.0)")
        tag=40 if key=="wall" else 48
        ref=a.evaluate(tag,(.6,.1,-.6),.01)
        assert simplify(Detail(bad,clone).evaluate(tag,(.6,.1,-.6),.01)[0])!=simplify(ref[0])
        print("PASS",key,dict(count),"active and reduced FP trees, negative control")


def bed_checks(src,corner,base):
    for sig in ("float building_eclipse", "metal::float3 ground_radiance","metal::float3 land_radiance"):
        original=_function(base,sig)
        msl=_function(src,sig.replace(" "," f1_"))
        pair=", f1_height, f1_ready"
        undo=re.sub(r",\n    (?:thread float& f1_height, thread bool&|float f1_height, bool) f1_ready\n\)", "\n)",msl)
        undo=undo.replace("    f1_height = _e14;\n    f1_ready = true;\n","")
        undo=undo.replace("f1_ready ? f1_height : ","").replace(pair,"").replace("f1_","")
        assert undo==original,sig
        assert _function(corner,sig.replace(" "," f1_")).replace("f1_","")==original
    eclipse=_function(src,"float f1_building_eclipse")
    assert eclipse.index("bed(p_33.xz, height_tex)")<eclipse.index("f1_height = _e14;")<eclipse.index("f1_ready = true;")<eclipse.index("if (rise_1")
    assert "f1_ready ? f1_height : bed(p_14.xz, height_tex)" in _function(src,"metal::float3 f1_ground_radiance")
    assert src.count("f1_ready = false;")==src.count("f1_ready = true;")==1
    for label in ("inline F1Surface f1_forward","inline metal::float4 f1_landscape"):
        undo=_function(src,label)
        undo=undo.replace("    float f1_height = 0.0;\n    bool f1_ready = false;\n","")
        undo=undo.replace(",\n    float f1_height, bool f1_ready\n)", "\n)").replace(pair,"")
        for key in ("building_eclipse","ground_radiance","land_radiance"):
            undo=undo.replace("f1_"+key+"(",key+"(")
        assert undo==_function(base,label)
    t=_function(corner,"float f1_bed")
    original=_function(base,"float bed")
    assert t.count(".read(")==3 and original.count(".read(")==4
    assert "bool f1_upper = ((d_6.x + d_6.y) > 1.0);" in t
    assert "f1_upper ? (m + metal::int2(1)) : m;" in t
    assert t.split("return f1_upper ? ")[1]==original.split("return ((d_6.x + d_6.y) > 1.0) ? ")[1]
    assert "float a_11 = _e25.x;" in t and "float e = _e25.x;" in t
    for row in original.splitlines():
        if "_e33" in row or "_e41" in row:
            assert row in t
    assert t.split("    bool f1_upper")[0].replace("f1_bed(","bed(")==original.split("    metal::float4 _e25")[0]


def f32_boundary():
    # No assumptions on screen derivatives, threadgroup agreement or tile IDs.
    count=0
    for idx in range(65537):
        sample=fp(idx/65536.)
        assert fp(sample+fp(0.5-sample))==.5
    for f in (.01,.25,.49,.5,.735,.999):
        for x,y in itertools.product(around(f),around(1.-f)):
            for a,b,c,e in ((-200.,.125,120.,8000.),(.33,-1.,1.,-1.),(1e-6,1.,-1.,1e-5)):
                a,b,c,e=map(fp,(a,b,c,e))
                def interpolate(a,e):
                    if fp(x+y)>1.:
                        return fp(fp(e+fp(fp(c-e)*fp(1.-x)))+fp(fp(b-e)*fp(1.-y)))
                    return fp(fp(a+fp(fp(b-a)*x))+fp(fp(c-a)*y))
                third=e if fp(x+y)>1. else a
                assert struct.pack("<f",interpolate(a,e))==struct.pack("<f",interpolate(third,third))
                count+=1
    print("PASS",count,"triangle diagonal cases, 65537 finite mix endpoints")
    rows=skipped=0
    for reach in (1.65,2.,3.41,4.99):
        for dist,above,below,screen,prior in itertools.product(
             around(reach)+[0.,.01,9.],around(1.2)+[0.,-.5,.6],around(4.)+[0.,1.1,2.],(-1.,0.,1.),(.39,.79,1.)):
            w=fp(fp(1.-smooth(0.,1.2,above))*fp(1.-smooth(1.,4.,below)))
            norm=max(0.,min(1.,fp(dist/fp(reach))))
            q=fp(1.-norm)
            value=min(fp(prior),fp(1.-fp(fp(fp(.61)*w)*fp(q*q))))
            original=fp(prior) if screen<0. else value
            no_read=w==0. or norm==1.
            actual=fp(prior) if no_read or screen<0. else value
            assert actual==original
            skipped+=no_read
            rows+=1
    print("PASS",rows,"finite contact combinations;",skipped,"dead contributions (synthetic)")


def main():
    details()
    f32_boundary()
    for lib in LIBS:
        base=(ROOT/"split"/(lib+".metal")).read_text()
        cases={k:(ROOT/"jf1"/k/"on"/(lib+".metal")).read_text() for k in KEYS}
        bed_checks(cases["bed"],cases["corner"],base)
        t=_function(cases["contact"],"metal::float3 f1_street_contact_vis")
        original=_function(base,"metal::float3 street_contact")
        assert not any(s in t for s in ("paved","planted","apron","garden","width_1","path_1"))
        assert t.index("weight == 0.0")<t.index("sat(metal::length(gap) / reach_8)")<t.index("_e174 == 1.0")<t.index("blocks[index_3 + 2u].w")<t.index("visibility = metal::min")
        for stmt in ("float weight =", "float _e174 =", "float _e177 =", "visibility = metal::min", "float reach_8 =", "float above_1 =", "float below ="):
            line=next(s for s in original.splitlines() if stmt in s)
            assert t.count(line)==1
        for key,text in cases.items():
            assert text.count("tracer.intersect(")==base.count("tracer.intersect(")
            for sig in ("metal::float3 district_normal","metal::float3 night_scene","float sun_visibility","float town_sun","float crown_sun","float noise","float bed","metal::float4 landscape","metal::float3 wall_finish","metal::float3 district_paving"):
                assert _function(text,sig)==_function(base,sig)
            if key in ("wall","paving","contact"):
                assert _function(text,"inline metal::float4 f1_landscape")==_function(base,"inline metal::float4 f1_landscape")
    print("PASS 5 keys x 5 libraries, contact projection, scalar reuse, corner source, untouched A functions")


if __name__=="__main__":
    main()
