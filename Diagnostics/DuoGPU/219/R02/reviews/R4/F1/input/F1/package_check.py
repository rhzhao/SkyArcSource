"""Static M1 R3 package gate. Preserve all failures. Never load Metal."""
import csv
import json
import subprocess
import sys
from assemble import ROOT, BASE, LIBS, write, table, digest

def main():
    dest = ROOT/'evidence/m1'
    index = list(csv.DictReader(open(ROOT/'selection.csv')))
    seen,rows = {},[]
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
        rows.append((label,mode,*seen[key]))
    write(dest/'gates.csv',table('family mode identical_group failures warnings reasons',rows))

if __name__=='__main__':
    assert __debug__
    main()
