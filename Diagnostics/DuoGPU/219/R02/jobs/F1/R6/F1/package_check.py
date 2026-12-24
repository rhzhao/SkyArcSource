"""Static M1 R3 package gate. Preserve all failures. Never load Metal."""
import csv
import json
import subprocess
import sys
import tempfile
from assemble import NEW, ROOT, BASE, LIBS, write, table, digest

def main():
    dest = ROOT/'evidence/m1'
    index = list(csv.DictReader(open(ROOT/'selection.csv')))
    seen,rows,dual,extra = {},[],[],[]
    output=ROOT/'tmp'
    output.mkdir(exist_ok=True)
    work = tempfile.mkdtemp(dir=output,prefix='gate-')
    from pathlib import Path
    work = Path(work)
    for label, mode in dict.fromkeys((r['family'],r['mode']) for r in index):
        group = [r for r in index if r['family']==label and r['mode']==mode]
        stamps = {r['library']:r['source_sha'] for r in group}
        assert tuple(stamps)==LIBS
        paths = [ROOT/r['path'] for r in group]
        assert all(digest(p.read_bytes())==stamps[p.stem] for p in paths)
        assert set(paths[0].parent.iterdir())==set(paths)
        key = (mode,tuple(stamps.values()))
        if key not in seen:
            tag = label+'-'+mode
            sha = dest/(tag+'.sha256')
            write(sha,''.join(s+'  '+n+'.metal\n' for n,s in stamps.items()))
            results = dest/(tag+'.json')
            proc = subprocess.run([sys.executable,'-B','evidence/tools/msl219.py','check',
                                  BASE,paths[0].parent,mode,'--package','--frozen',sha,'--json',results],
                                  cwd=ROOT,text=True,capture_output=True)
            if proc.returncode not in (0,1) or not results.is_file():
                raise RuntimeError(proc.stderr)
            data=json.loads(results.read_text())
            assert data['package'] and data['frozen']==data['cand_sha256']==stamps
            bad=[x for x in data['findings'] if x['level']=='FAIL']
            warn=[x for x in data['findings'] if x['level']=='WARN']
            assert bool(bad)==bool(proc.returncode)
            seen[key]=(tag,len(bad),len(warn),' / '.join(x['lib']+' '+x['msg'] for x in bad))
            print(*seen[key],flush=True)
        if mode!='off':
            out=work/(label+'-'+mode)
            report=dest/(label+'-'+mode+'-apply.json')
            selector=ROOT/group[0]['selector']
            assert digest(selector.read_bytes())==group[0]['selector_sha']
            proc=subprocess.run([sys.executable,'-B','evidence/tools/apply219.py',
                                selector,mode,BASE,out,'--package','--json',report],
                                cwd=ROOT,text=True,capture_output=True)
            if proc.returncode not in (0,1) or not report.is_file():
                raise RuntimeError(proc.stderr)
            apply=json.loads(report.read_text())
            assert apply['package'] and apply['cand_sha256']==stamps and apply['patch_sha256']==group[0]['selector_sha']
            result=json.loads((dest/(seen[key][0]+'.json')).read_text())
            def findings(data):
                return sorted((x['level'],x['cat'],x['lib'],x['where'],x['msg'])
                              for x in data['findings'] if x['level'] in ('FAIL','WARN'))
            notes=findings(apply)
            if label in NEW:
                # These keys explicitly refuse both night variants. The writer
                # has two additional contract failures for identity sources.
                # Retain them, then compare every common failure/warning.
                for lib in LIBS[3:]:
                    item=('FAIL','契约',lib,lib,mode+' 模式输出等于原文，没有变量可测')
                    assert notes.count(item)==1
                    extra.append((label,mode,*item))
                    notes.remove(item)
                assert seen[key][1]>0 and proc.returncode==1
            assert notes==findings(result),(label,mode,'different package findings')
            assert proc.returncode==int(seen[key][1]>0)==int(not apply['written'])
            assert not any(apply[k] for k in ('waive','allow_missing','allow_ray_kernel','allow_bind'))
            if proc.returncode:
                assert not out.exists()
            else:
                assert {p.stem:digest(p.read_bytes()) for p in out.iterdir()}==stamps
            dual.append((label,mode,seen[key][0],proc.returncode,int(seen[key][1]>0),apply['written'],seen[key][2]))
        rows.append((label,mode,*seen[key]))
    write(dest/'gates.csv',table('family mode identical_group failures warnings reasons',rows))
    write(dest/'dual.csv',table('family mode check_group local_apply_exit M1_check_exit wrote_offline warnings',dual))
    assert len(extra)==8 and len(dual)==20 and sum(r[3] for r in dual)==17
    write(dest/'identity_rejections.csv',table('family mode level category lib where msg',extra))
    print('Both tools agree on admission for',len(dual),'active groups,',sum(r[3] for r in dual),'blocked,',len(extra),'additional identity rejections in apply')
    return int(any(row[3] for row in rows))

if __name__=='__main__':
    assert __debug__
    raise SystemExit(main())
