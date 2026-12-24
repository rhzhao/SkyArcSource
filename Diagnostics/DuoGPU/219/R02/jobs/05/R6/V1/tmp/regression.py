from pathlib import Path
p=Path('check_registry.py')
s=p.read_text().replace('from check_cpu import RUST,part','from check_cpu import RUST,part\nfrom assemble import PREV')
s=s.replace('    fn standalone(&mut self) {', '''    fn archived(&mut self) {
        // ARCHIVED
    }
    fn standalone(&mut self) {''').replace('if arg(2)=="joint"{h.joint()}else{h.standalone()}','if yes("unregistered"){h.archived()}else if arg(2)=="joint"{h.joint()}else{h.standalone()}')
s=s.replace("                STANDALONE=body", """                ARCHIVED=body(j.load(PREV).finish_hook(source['mod.rs'])),
                STANDALONE=body""")
s=s.replace("        ('VS',False,False,'duplicate')","        ('VS',False,False,'unregistered'),('VS',False,False,'duplicate')")
s=s.replace("        if case=='extra':","""        if case=='unregistered':
            assert state['missing']==['V1'] and not state['valid'] and state['registered']==0
            assert raw.startswith((START+DONE+CLOSE).encode())
            old=runpy.run_path(str(PREV/'collector.py'))['barrier']
            assert old(raw.decode(),MODE,RUN,4,8,True)==(True,8)
            print(key,'frozen R5 V1 hook + R5 host wrongly allow this CPU receipt:',r.stderr.decode().strip())
        if case=='extra':""").replace('assert count==16','assert count==17').replace('x 18 CPU','x 19 CPU')
p.write_text(s)
p=Path('frames.py')
s=p.read_text().replace('    result.update(v3_required=proof,build_scope=',"""    result.update(deadline_proven_by_archived_log=False,v_allowed=False,image_equivalence_proven=False,
                  v3_required=proof,build_scope=""")
p.write_text(s)
p=Path('check_collect.py')
s=p.read_text().replace('def host_stub(text,steps,pulls,good,proof=True):','def host_stub(text,steps,pulls,good,proof=True,statuses=()):').replace('    events=[]','    events=[]\n    polls=iter(statuses)').replace("        def poll(self): return None","        def poll(self): return next(polls,None)")
s=s.replace("    print('2 injected hosts x 8 transitions.", """        host_stub(program,[],0,False,statuses=(1,1))
        host_stub(program,[LOG,LOG],1,False,statuses=(None,4,4))
        host_stub(program,[LOG,LOG,LOG],1,False,statuses=(None,None,7))
    for rev,public in ((5,receipt('VO',False)),(6,receipt('VO',False,unexpected=[]))):
        whole=PREFIX+public
        plain=collector.after_flush(source,c03=rev)
        host_stub(plain,[START+DONE,PREFIX,whole,whole,whole],1,True,proof=False)
    print('Standalone without V3 forwarding validates both revision fixtures.')
    print('2 injected hosts x 11 transitions.""")
s=s.replace("    corrupt(console,original[console]+b'extra", """    def item(name):
        raw=original[data/name]
        return dict(file=name,bytes=len(raw),crc32=f'{zlib.crc32(raw):08x}')
    part=dict(name='V1',ok=True,artifacts=[item('v1.frames.csv')])
    extras=[dict(name='V3',ok=True,artifacts=[item(f.name) for f in sorted(data.glob('v3.*'))])] if v3 else []
    def annotated(p):
        return (PREFIX.replace(MODE,mode)+receipt(arm,v3,unexpected=[],parts=[p]+extras)).encode()
    console.write_bytes(annotated(part))
    sign()
    assert preflight(run)==clean
    console.write_bytes(original[console])
    sign()
    for edit in ({'bytes':1},{'crc32':'notcrc32'},{'crc32':'00000000'},{'file':'v3.seal'}):
        entry=part['artifacts'][0]
        assert any(entry[k]!=v for k,v in edit.items())
        corrupt(console,annotated(dict(part,artifacts=[entry|edit])))
    corrupt(console,original[console]+b'extra""")
p.write_text(s)
