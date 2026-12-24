"""Read archived 220 VO receipts. Work counts only, no rendering or timing."""
from pathlib import Path
import json
import verify

ROOT=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b220/images/voProof')


def replay(path):
    log=[]
    def observe(serial,n,rejected,spans):
        assert sum(s[1]-s[0] for s in spans)==rejected
        assert all(s[2]!=3 and s[5]%3==s[6]%3==0 and s[6]>s[5] for s in spans)
        log.append((serial,n,rejected,len(spans)))
    proof=verify.verify(path,plan=observe)
    assert proof==json.loads((path/'vo-verdict.json').read_text())
    assert len(log)==690
    meta=json.loads((path/'run.json').read_text())
    assert meta['build']==220
    return dict(run=meta['run'],period=meta['period'],receipt=verify.digest(path/'complete.json'),
                old_proof=proof,merged_draw_plan_only=sum(r[3] for r in log),
                no_proposal_frames=sum(not r[2] for r in log),peak_merged=max(r[3] for r in log),
                peak_slots=max(r[1] for r in log),port_merged=sum(r[3] for r in log[246:276]),
                bytes_by_file={f.name:f.stat().st_size for f in sorted((path/'data').glob('v3.*'))})


if __name__=='__main__':
    for folder in ('01-VO-d1q1','02-VO-d0q1'):
        print(json.dumps(replay(ROOT/folder),sort_keys=True),flush=True)
