"""Read only actual R6 files. Positions are source lines, never GPU sample counts."""
import csv
import sys
from pathlib import Path
from hashlib import sha256
import patch
from verify import fn, check_entry, require_order

def lines(src, body, token):
    offset=src.index(body)
    return "|".join(str(src.count("\n",0,offset)+i) for i,line in enumerate(body.splitlines(),1) if token in line)

def main():
    home=Path(__file__).resolve().parent
    base=patch.baseline(None)/"A1"
    out=csv.writer(sys.stdout,lineterminator="\n")
    out.writerow("mode library entry_point sha256 input direct flight crown district town eclipse sun_visibility paint51 flight_compare leaf_compare district_compare".split())
    for mode in ("split","on"):
        for lib in patch._LIBS:
            name=lib+".metal"
            a=(base/name).read_text()
            z=(home/"generated"/"entry"/mode/name).read_text()
            digest=sha256(z.encode()).hexdigest()
            assert digest==patch.reference("entry",mode)[name]
            if lib=="night":
                assert z==a
            else:
                check_entry(a,z,mode)
            helpers=[]
            for helper,texture,count in (("flight_sun","shadow_tex",2),("canopy_visibility","leafDepth",1),("district_shadow","district_depth",1)):
                body=fn(z,helper)
                token=texture+".sample_compare(shadow_sampler,"
                assert body==fn(a,helper) and body.count(".sample_compare(")==body.count(token)==count
                helpers.append(lines(z,body,token))
            assert fn(z,"crown_sun")==fn(a,"crown_sun") and fn(z,"crown_sun").count("canopy_visibility(")==1
            body=fn(z,"f2_facade_landscape" if mode=="on" and lib!="night" else "landscape")
            tokens=("bool _e90 = no_direct_sun(g);","flight_sun(","crown_sun(","district_shadow(","town_sun(","building_eclipse(","sun_visibility(","if (s_22.paint.w == 51.0)")
            require_order(body,*tokens)
            for entry in ("facade_fs","facade_clip_fs"):
                start=z.index("struct "+entry+"Input {")
                interface=z[start:z.index(") {",z.index("fragment "+entry+"Output "+entry+"(",start))]
                for term in ("paint [[user(loc2), center_perspective]]","shadow_tex [[texture(5)]]","shadow_sampler [[sampler(1)]]","district_depth [[texture(7)]]","leafDepth [[texture(9)]]"):
                    assert interface.count(term)==1
                out.writerow([mode,lib,entry,digest,z.count("\n",0,start)+1,*[lines(z,body,t) for t in tokens],*helpers])

if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
