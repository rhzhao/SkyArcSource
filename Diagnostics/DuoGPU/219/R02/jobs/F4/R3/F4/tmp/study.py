import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import cpu,patch,check
c=patch._core()
raw=(check.B/'hardware.metal').read_text()
old=patch._zero
def choose(near,tree,row):
    def fn(c,src,body):
        # Measure the four candidate gates separately in the original context.
        guard=patch._guard
        def select(c,s,ident,*args):
            if {"_e1315":near,"_e1254":tree,"_e1612":row,"_e86":True}[ident]:
                return guard(c,s,ident,*args)
            return s
        patch._guard=select
        try:
            src,result=old(c,src,body)
        finally:
            patch._guard=guard
        return src,result if near else body
    return fn
def coast(c,body):
    old=c._part(body,"    float _e1395 = noise(","    float _e1589 = n_27.y;")
    n121=patch._line(c,old,"float _e1399")
    first=patch._line(c,old,"float _e1395")
    test="""((p_72.y > -2.5) && (p_72.y < 2.48)) || ((p_72.y < 5.9) && (dist_16 < 740.0)) ||
        ((p_72.y > 690.0) && (p_72.y < 1292.0) &&
         ((((p_72.y - 738.0) > -1.0) && ((p_72.y - 738.0) < 6.8)) ||
          (((p_72.y - 1264.0) > -1.0) && ((p_72.y - 1264.0) < 6.8))))"""
    return patch._guard(c,patch._guard(c,body,"_e1395",test),"_e1536","(1.0 - metal::smoothstep(0.08, 0.41, footprint_1)) != 0.0")
def shift(c,body):
    street=patch._line(c,body,"metal::float3 _e1685")
    mask=patch._line(c,body,"float _e1692")
    return c._edit(c._edit(body,street+"\n",""),mask,street+"\n"+mask)
def city(c,src):
    v=c._func(src,"neighbourhood")
    head="    metal::float2 edge_4 ="
    s=c._edit(v,head,"""    if (((p_38.y <= 7.0) || (p_38.y >= 78.0)) &&
        ((metal::abs(p_38.x - 2390.0) > 246.0) || (metal::abs(p_38.z + 3220.0) > 174.0))) {
        return c_18;
    }
"""+head)
    return c._edit(src,v,s)
if __name__=='__main__':
    patch._shore=coast;patch._life=shift;patch._city=city
    patch._zero=choose(True,False,False)
    cpu.FLAGS=cpu.FLAGS[1:]
    cpu.main()
