from pathlib import Path
p=Path('guard.py')
s=p.read_text().replace('    need(set(MODES)==set(group)', '    need(set(MODES)==set(group)')
s=s.replace('    def reserve(self, label, hashes):','''        self.sources = {}

    def reserve(self, label, hashes):''')
s=s.replace('    comparisons, observed = {}, {}','    comparisons = {}').replace('                observed.update(identity)','                batch.sources.update(identity)')
s=s.replace('    need(observed==identities({k:k for k in observed}), "evidence changed during comparison")\n    for tag,pin in pins.items():\n        need(manifest(tagdir(tag),i2,cert,p)[3]==pin,"changed tag "+tag)\n','')
s=s.replace('    need(cert==i2.release(D),"222 release changed during intake")','''    need(cert==i2.release(D),"222 release changed during intake")
    for key,period in periods.items():
        for tag,pin in period["tags"].items():
            need(manifest(tagdir(tag),i2,cert,period["period"])[3]==pin,"changed tag "+tag)
    need(batch.sources==identities({k:k for k in batch.sources}), "evidence changed during comparison")''')
s=s.replace('    p','    p')
s=s.replace('    if args.parent:\n            result=dict(status="PARENT_ONLY",parent=fingerprint(proof),proof=proof,**LIMITS)','''    if args.parent:
            result=dict(status="PARENT_ONLY",parent=fingerprint(proof),proof=proof,
                        readers=dict(i2=I2,c01=C01,frame=FRAME,dyn_take=TAKE),**LIMITS)''')
s=s.replace('    return dict(run=r["run"],scene=scene,publication=pub,raw_pub=rows[-1]["pub"],uploads=uploads,', '''    return dict(run=r["run"],scene=scene,publication=pub,raw_pub=rows[-1]["pub"],uploads=uploads,
                views=[dict(id=f["file"][:-4],label=f["label"],pose_sha256=f["pose_sha256"],
                            file=f["file"],sha256=f["sha256"],crc32=f["crc32"]) for f in r["frames"]],''')
s=s.replace('        self.seen = set()\n\n        self.sources', '        self.seen = set()\n        self.sources')
s=s.replace('def inspect_batch(batch, requests, proof, i2, c01, frame, deny=()):\n', '''def inspect_batch(batch, requests, proof, i2, c01, frame, deny=()):
    need(all(type(p) is int and p in (0,1) and tags for p,tags in requests.items()),"invalid period")
''')
s=s.replace('    paths = {key:run/key for key in cover["hashes"]}', '''    need({p.name for p in (run/"data").iterdir()}==datafiles, "incomplete raw set")
    paths = {key:run/key for key in cover["hashes"]}''')
s=s.replace('    need({p.name for p in (run/"data").iterdir()}==datafiles', '    need(not (run/"data").is_symlink() and {p.name for p in (run/"data").iterdir()}==datafiles')
p.write_text(s)
