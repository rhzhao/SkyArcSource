from common import *
import shutil
roster={"07":"C02 P1 P2 S1 S2 S3 S4 S5 S6 M2","05":"C04 V1 V2 V3","02":"G1 G2 G3 M3","F1":"F1","F2":"F2","F3":"F3","F4":"F4","F5":"F5","F6":"F6","MSL":"M1 M5","01":"I1 I2 C03","03":"X1","CORE":"C01 C05","Q":"Q1 Q2 Q3"}
ids={'CORE':('C06','JC'),'MSL':('M4','JM')}
def snapshot(track,rev):
 src=D/'jobs'/track/rev
 out=D/'reviews'/rev/track
 dest=out/'input'
 if dest.exists():raise ValueError('frozen '+str(out))
 team=roster[track].split()
 folders={who:('R20b' if (track,rev)==('07','R20') and who in ('S6','M2','C02') else rev)for who in team}
 def incoming(who):return src.parent/folders[who]/who
 a,b=ids.get(track,('N'+track,'J'+track))
 if not all((incoming(who)/'report.md').is_file() for who in team):print(track,'incomplete',[who for who in team if not (incoming(who)/'report.md').is_file()]);return
 dest.mkdir(parents=True)
 for who in team:
  root=incoming(who)
  for p in sorted(root.rglob('*')):
   rel=p.relative_to(root)
   if p.is_symlink() or not p.is_file() or set(rel.parts)&{'tmp','__pycache__','target','.git','out','generated','libs','root','clone','selfcheck'}:continue
   if p.stat().st_size>5*1024**2 or p.suffix in ['.png','.bin','.z','.mesh','.so','.rlib','.a']:continue
   cp=dest/who/rel;cp.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,cp)
 if len(set(folders.values()))>1:
  put(dest/'owner-sources.json',dict(selected=folders,reason='R7 priority fixes during R20; one immutable input per owner. R20 C02/M2 predecessors retained separately. S6 authored R20b directly.'))
 for p in [D/'baseline/hypotheses.md',K/'CONTRACT.md',D/'jobs'/track/'binding.md',src/'feedback.md']:
  if p.exists():shutil.copyfile(p,dest/p.name)
 for who in (a,b):(src/who/'tmp').mkdir(exist_ok=True,parents=True)
 rec=out/'input.sha256';rec.write_text(manifest(dest))
 prior=out.parent.parent/('R'+str(int(rev[1:])-1))/track/'decision.md'
 desc=dict(id=track,revision=rev,at=now(),source=sha(D/'baseline/218.sha256'),A1=sha(D/'baseline/A1.sha256'),manifest=sha(rec),code=str(dest),previous=str(prior)if prior.is_file()else None,authors=team,N=a,J=b)
 put(out/'intake.json',desc)
 print(rev,track,desc['manifest'][:15],len(rec.read_text().splitlines()))
if __name__=='__main__':
 for tr in sys.argv[2:]:snapshot(tr,sys.argv[1])
