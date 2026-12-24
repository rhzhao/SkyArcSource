from pathlib import Path
p=Path('selftest.py')
s=p.read_text().replace('import runpy','import patch').replace('import static\n','')
s=s.replace('        if "gp" in mode and not','''        if change in ("candidate","candidate_alias"):
            source,row=next((k,r) for k,r in patch.frozen("sources.json")["variants"].items()
                            if r["arm"]=="G" and r["library"]==3)
            plan["gp_registry"]=dict(library=3,target_arm="G",payload="M5-ID",source_sha=source,
                baseline_gp_sha=HASHES["3"]["M5-ID"],candidate_gp_sha=row["M5-ID"],m1_sha="a"*64,
                baseline_package="1"*64,candidate_package="2"*64)
        if "gp" in mode and not''')
s=s.replace('            sha = HASHES["3"][kind]','            sha = plan["gp_registry"]["candidate_gp_sha"] if b and "gp_registry" in plan else HASHES["3"][kind]')
s=s.replace('if b and change == "alias":','if b and change in ("alias","candidate_alias"):')
s=s.replace('            if b and change == "blank":','''            if b and change=="candidate_alias":
                a[1,2,3]+=1
            if b and change=="dirty":
                a[1,2,1]=0
            if b and change=="zero":
                a[1,2,7]=0
            if b and change == "blank":''')
s=s.replace('        if b and change in v.EFFECTS:', '''        if "gp" in mode:
            frame.update(library=3,serial=1,library_sha256=sha,resources=common["resources"],
                         camera=dict(x=1,y=2,z=3,yaw=1,pitch=2,bank=3,t=16.8))
            if b and "gp_registry" in plan:
                common["package"]="2"*64
        if b and change=="extra":
            frame["published"]["indirect"]="rev5"
        if b and change=="partial":
            del frame["published"]
        if b and change in v.EFFECTS:''')
s=s.replace('        if not raw:', '        if not raw and not (b and change=="missing_record"):')
s=s.replace('("noise","classic","raw","id_only","color_only")','("noise","classic","raw","id_only","color_only","combined")')
s=s.replace('if change=="alias":','if change in ("alias","candidate_alias"):')
s=s.replace('        def sidecar(shot, tick, sid):','''        frames = {}
        def sidecar(shot, tick, sid):
            frames[shot]=dict(frame=tick,serial=tick+61,library=3,library_sha256=sha,resources="1"*16,
                camera=dict(t=tick/30,x=1,y=2,z=3,yaw=4,pitch=5,bank=6,cx=7,cy=8,cz=9,gear=0,planar=1),
                snapshot="rev"+str(tick),published=dict.fromkeys(v.EFFECTS,"rev"+str(tick)))''')
s=s.replace('        plan[label[0]].append(dict(dir=label))','''        common = dict(build=219,package="1"*64,device="CPU",os="fixture",quality=1,scene="Nora",
            weather=0,rt=1,fx=1,aircraft="Arc07",replay="fixture",resources="1"*16,input=[3,2],output=[6,4],period=1)
        record = dict(run=label,arm="GP",requested="GP",library_sha256=sha,common=common,
            frames=frames,files={str(p.relative_to(d)):v.digest(p) for p in d.rglob("*") if p.is_file()})
        plan[label[0]].append(dict(dir=label,record=record))''')
i=s.index('    require(HASHES==static.')
j=s.index('    with mock.object(gp,',i)
s=s[:i]+'''    require(len(v.EAST)==29 and "GP-East/frame-0565" not in v.EAST,"wrong east count")
''' +s[j:]
s=s.replace('        case("combined","gp+full","",0)','''        case("combined","gp+full","",2)
        case("candidate","gp+full","candidate",0)
        case("candidate_alias","gp+full","candidate_alias",1)
        for key in ("dirty","zero","extra","partial","missing_record"):
            case(key,"full",key,2)''')
i=s.index('        with (D/"classic/A01')
j=s.index('        case("id_only"',i)
s=s[:i]+s[j:]
p.write_text(s)
