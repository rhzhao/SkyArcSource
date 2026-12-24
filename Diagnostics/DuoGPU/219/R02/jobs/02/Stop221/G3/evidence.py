"""Trace the already archived stop evidence to its sources. No new captures."""
from io_archive import D,LOCK,LIBS,archived,csv_text,need,put,registry,sha
import csv
import io
import json
from pathlib import Path
import sys
import zlib
from PIL import Image

SOURCES={219:("splitGlass","GS219"),220:("gs01","GIS220"),221:("splitG","GCS221")}
SHOTS=(211,325,490,565,610)


def table(raw):
    return list(csv.DictReader(io.StringIO(raw.decode())))


def select(archive,build,root,expected):
    need(root.resolve()==root and D/("frames/b%d/images"%build) in root.parents,
         "unexpected archive path")
    def load(file):
        p=root/file
        need(p.resolve(strict=True)==p,"redirected data")
        raw=p.read_bytes()
        archive[str(p.relative_to(D))]=sha(raw)
        return raw
    m=json.loads(load("nora219.json"))
    need(str(m["build"])==str(build) and m["lab"]["actual"]=="GS","build or arm")
    def rows(file):
        data=load(file)
        need("%08x"%zlib.crc32(data)==m["files_crc32"][file],"bad original CRC")
        r=table(data)
        need(len(r)==690,"incomplete flight")
        return r
    f,n,q=rows("flight.csv"),rows("nora.csv"),rows("route218.csv")
    lib=q[0]["library"]
    key=LIBS[int(lib)-1]
    loaded=m["lab"]["libs"][key]
    need(loaded["loaded"] and loaded["origin"]=="GS" and loaded["sha256"]==expected[lib],"fallback")
    for index,r in enumerate(q,1):
        need(r["arm"]==r["actual"]==r["requested"]==r["library_origin"]=="GS"
             and int(r["serial"])==index and r["library"]==lib and r["library_sha256"]==expected[lib]
             and r["resources"]==q[0]["resources"],"route discontinuity")
    need(tuple(int(r["serial"]) for r in n if r["shot"]=="1")==SHOTS,"shot order")
    return m,f,n,q


def read_png(r,build,xy=None):
    p=Path(r["path"])
    need(p.name==r["image"] and D/("frames/b%d/images"%build) in p.parents,"PNG path")
    raw=archived(p.relative_to(D),r["sha256"])
    if xy is not None:
        with Image.open(io.BytesIO(raw)) as img:
            need(img.size==(2853,2007) and img.mode=="RGBA","PNG format")
            return img.getpixel(xy)[:3]


def run(emit):
    sources=registry()
    versions={}
    runs={}
    slices=[]
    archive=dict(LOCK)
    archived("reviews/measure/glass-stop-221.md")
    sig=json.loads(archived("images/b221/splitDiff1/verify.json"))
    originals=archived("images/b221/splitDiff1/maps.csv")
    need(sha(originals)==sig["files"]["maps.csv"],"wrong stop map")
    maps=table(originals)
    order=[(p,"Nora-%02d.png"%i) for p in (0,1) for i in range(1,6)]
    need([(int(r["period"]),r["shot"]) for r in maps]==order,"map numbering")
    for build,(csvname,tag) in SOURCES.items():
        src=table(archived(f"images/b{build}/{csvname}.csv"))
        for p in (0,1):
            group=[r for r in src if r["arm"]=="GS" and int(r["period"])==p]
            need(len(group)==5 and len({Path(r['path']).parent for r in group})==1,"mixed GS")
            root=Path(group[0]["path"]).parent
            m,f,n,q=select(archive,build,root,sources[tag])
            lib=str(p+2)
            runs[(build,p)]=dict(build=build,period=p,run=m["run"],slot="GS",source=tag,rows=len(q),
                                library=LIBS[p+1],source_sha256=sources[tag][lib],resources=q[0]["resources"])
            for r in group:
                k=(p,r["image"])
                refs=[x for x in src if x["arm"]=="A" and x["period"]==str(p) and x["image"]==r["image"]]
                need(len(refs)==5 and len({x["run"] for x in refs})==5 and r["a_samples"]=="5"
                     and all(x["q"]=="1" for x in refs) and r["base_sha"] in {x["sha256"] for x in refs},"A repeats")
                shot=int(r["image"][5:7])
                serial=SHOTS[shot-1]
                flight,pose,route=f[serial-1],n[serial-1],q[serial-1]
                need(route["library"]==lib and r["q"]=="1" and r["run"]==m["run"] and
                     flight["quality"]==flight["rt"]==flight["fx"]=="1" and flight["interrupted"]=="0"
                     and int(pose["id"])==shot and pose["t"]==flight["t"] and int(flight["period"])==p,"wrong pose")
                details=[[d[x] for x in fields.split()] for d,fields in (
                    (pose,"serial cx cy cz gear shot throttle aircraft"),
                    (flight,"period scene t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather"),
                    (route,"library resources planar"))]
                versions[(build,k)]=r,refs,details
    for key,row in zip(order,maps):
        p,shot=key
        records=[versions[(b,key)] for b in SOURCES]
        left,mid,right=[x[0] for x in records]
        need(records[0][2]==records[1][2]==records[2][2],"capture identity differs "+str(key))
        need(row["signed_map219"]==row["signed_map221"] and row["difference"]=="0","different map")
        need(left["path"]==row["file219"] and right["path"]==row["file221"] and
             left["beyond"]==right["beyond"]==row["beyond219"]==row["beyond221"] and
             left["excess"]==right["excess"]==row["peak221"] and left["position"]==right["position"]
             and (left["sha256"]==right["sha256"])==(row["identical_image"]=="True"),"map linkage")
        xy=None
        if row["peak221"]!="0":
            x,y,channel=right["position"].split(",")
            xy=(int(x),int(y))
        points=[]
        for b,(r,refs,details) in zip(SOURCES,records):
            point=read_png(r,b,xy)
            if xy:
                base={read_png(x,b,xy) for x in refs}
                need(len(base)==1,"unstable reference at chosen peak")
                points.append((base.pop(),point))
        delta=()
        if xy:
            need(points[0]==points[2] and points[0][0]==points[1][0],"peak mismatch")
            a,g=points[0]
            delta=tuple(y-x for x,y in zip(a,g))
            need(abs(delta["RGB".index(channel)])==int(row["peak221"]),"wrong signed maximum")
        def rgb(x):
            return "/".join(map(str,x))
        slices.append(dict(period=p,shot=shot,serial=details[0][0],beyond219=left["beyond"],
           beyond220=mid["beyond"],beyond221=right["beyond"],over8_221=right["over8"],
           peak_abs=row["peak221"],xy_channel=right["position"],A_at_peak=rgb(a) if xy else "",
           GS219=rgb(g) if xy else "",GIS220=rgb(points[1][1]) if xy else "",GCS221=rgb(g) if xy else "",
           signed_RGB=rgb(delta),same_png=row["identical_image"],map_sha256=row["signed_map221"],
           png_sha219=left["sha256"],png_sha221=right["sha256"]))
    put("shots.csv",csv_text(slices),emit)
    put("routes.csv",csv_text(list(runs.values())),emit)
    put("inputs.sha256","".join(f"{v}  {k}\n" for k,v in sorted(archive.items())),emit)
    print("archived maps 10/10; image SHA matches",sum(r["same_png"]=="True" for r in slices))
    print("by period",[[int(r["beyond221"]) for r in slices if r["period"]==p] for p in (0,1)])
    print("peak",max(slices,key=lambda r:int(r["peak_abs"]))["signed_RGB"])


if __name__=="__main__":
    run(sys.argv[1:]==["--archive"])
