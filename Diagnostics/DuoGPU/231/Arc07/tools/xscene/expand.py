from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'v1/pilot.rs').read_text()
a=s.index('        let (x,y,w,h)=')
b=s.index('            let geom=',a)
s=s[:a]+'''        let large=std::env::var("SKYARC_X2_FULL").as_deref()==Ok("1");
        let reverse=std::env::var("SKYARC_X2_REVERSE").as_deref()==Ok("1");
        for selected_only in [false,true] {
            let (x,y,w,h)=if large && !selected_only{(0,0,1536,1081)}else{(704,640,128,96)};
            let bytes=w*h*4;
            let read=d.new_buffer(bytes,MTLResourceOptions::StorageModeShared);
'''+s[b:]
s=s.replace('for (key,pipe,aux,light,mask) in [','let mut plan=[').replace('true,0)] {','true,0)];\n            if reverse{plan.swap(1,3);}\n            for (key,pipe,aux,light,mask) in plan {')
assert s.count('in plan {')==1
s=s.rstrip()
assert s.endswith('    }\n}')
s=s[:-7]+(p/'id.rs').read_text()+'    }\n}\n'
(p/'pilot.rs').write_text(s)
