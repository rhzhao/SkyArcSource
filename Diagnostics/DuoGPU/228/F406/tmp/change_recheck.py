from pathlib import Path
def sub(path,old,new):
 p=Path(path);s=p.read_text();assert s.count(old)==1,(path,old)
 p.write_text(s.replace(old,new))
sub('coolshots.py',"    return max([group.last_stamp()]+[group.when(p) for p in P.glob('R*/rejected/*/after.json')])","    from audit_gaps import latest_end\n    return latest_end()")
sub('gallery.py','dest.parent.mkdir(exist_ok=True)','dest.parent.mkdir(parents=True,exist_ok=True)')
sub('bundle_data.py','    allgaps=audit_gaps.history(keys)',"""    d=OUT if final else P/'tmp'/f'preview-{stage}'
    d.mkdir(parents=True,exist_ok=True)
    if final:audit_gaps.closed_events()
    allgaps=audit_gaps.history(keys)""")
sub('bundle_data.py',"""    d=OUT if final else P/'tmp'/f'preview-{stage}'
    d.mkdir(exist_ok=True)
""",'')
sub('bundle_data.py','            pics.append(q)',"""            if not final:
                import subprocess
                copy=d/'originals'/q['file']
                copy.parent.mkdir(parents=True,exist_ok=True)
                if not copy.exists():subprocess.run(['cp','-c',q['original'],str(copy)],check=True)
                require(sha(copy)==q['sha256'],'preview originals')
            pics.append(q)""")
sub('image_review.py','import numpy as np','import numpy as np, re')
sub('image_review.py',"require(str(len(keys)) in text,'missing file count '+reviewer)",'''require(sha(manifest) in text and re.search(r"(?<![0-9])"+str(len(keys))+r"\\s*(?:张|份|幅|个|件|/)",text),'review count or fingerprint '+reviewer)''')
sub('image_review.py','    if not dest.exists():output(dest,records)',"""    if not dest.exists():output(dest,records)
    require(rows(dest)==[{k:str(v) for k,v in h.items()}for h in records],'blind-total changed')""")
sub('report.py',"""link(v['file'],OUT/'originals'/v['file'])""","""link(v['file'],folder/'originals'/v['file'])""")
sub('report.py','未触发额外标尺告警','未触发额外告警')
sub('report.py',"cause or '可配对'","cause or ('可配对' if t['valid'] else '缺少配对条件')")
sub('review-ui.html','未见额外标尺告警','未见额外告警')
sub('review-ui.html',"""(repeats[i]>1?j.tag:j.kind==='calibration'?'A→F 校准':j.kind==='same_code'?'同码':j.new)""","""(repeats[i]>1?j.tag+' · ':'')+(j.kind==='calibration'?'A→F 校准':j.kind==='same_code'?'同码':j.new)""")
sub('review-ui.html',"""const index=D.blocks.findIndex(b=>b.stage===o.k),b=D.blocks[index],m=b.metrics['1000.fps'];""","""const index=D.blocks.findIndex(b=>b.stage===o.k),b=D.blocks[index],m=b.metrics['1000.fps'];
    const count=D.blocks.filter(k=>k.stage===o.k).length;""")
sub('review-ui.html',"""o.k+'　/　BUILD '+b.build+'</div>""","""o.k+'　/　BUILD '+b.build+(count>1?'　首组 / 共 '+count+' 组':'')+'</div>""")
sub('archive_invalid.py',"""    files={q.name:sha(q) for q in (P/'results').glob(tag+'-*') if q.is_file()}""","""    filenames=[tag+'-intent.json',tag+'-intent.pin',tag+'-summary.json']+[n+tail for n in plan['names'] for tail in ('.json','-e2.json')]
    files={name:sha(P/'results'/name) for name in filenames if (P/'results'/name).is_file()}""")
sub('disposition.py',"""            for name,row in obj['observed'].items():""","""            if not obj['observed']:
                record.append(dict(build=k+224,at=obj['rejected_at'],type='group-only',arm='',period=obj['plan']['period'],collector=obj['group'],frames=0,thermal='',reason=obj['why'],source=str(meta)))
            for name,row in obj['observed'].items():""")
sub('corroborate.py',"""f=OUT/'originals'/t['file']""","""f=folder/'originals'/t['file']""")
sub('corroborate.py',"""                pts=[int(r['present_s'].replace('.','').ljust(len(r['present_s'].split('.')[0])+8,'0')) for r in group]""","""                from decimal import Decimal
                times=[Decimal(r['present_s'])*10**8 for r in group]
                require(all(t.is_finite() and int(t)==t for t in times),'timestamp precision')
                pts=[int(t)for t in times]""")
