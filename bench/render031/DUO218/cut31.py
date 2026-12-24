"""Force safe returns from SEA to full drawing on one Metal scene.
Select only when to WITHDRAW the optimisation. Never make the proof true here."""
from pathlib import Path
import hashlib,json,os,sys,subprocess
D=Path(os.environ['D'])
def build():
 src=D/'level3';out=D/'levelSwitch'
 assert not out.exists()
 rel='bench/render025/nora.rs'
 a=(src/rel).read_text()
 key='        for frame in -(nora::LEAD*30.) as i32..(nora::DURATION*30.) as i32{'
 assert a.count(key)==1
 fix="""        let restore31=match env::var("DIAG_RESTORE").as_deref() {
            Ok("pulse") => true,
            Err(_) => false,
            _ => panic!("Invalid restore mode"),
        };
        let original31=scene.sea_proof;
        eprintln!("Nora/31 pulse_restore={restore31} allow_proof={original31}");
"""+key+"""
            // Deliberately turn the optimisation OFF, not the draw.
            // Covers a single refresh, a longer run, then a late forced refresh.
            scene.sea_proof=original31 && !(restore31 &&
                (frame==565 || (589..=591).contains(&frame) || (602..=606).contains(&frame) || frame>=626));
"""
 b=a.replace(key,fix)
 subprocess.run(['cp','-cR',src,out],check=True)
 assert (out/rel).read_text()==a and (out/rel).stat().st_ino!=(src/rel).stat().st_ino
 (out/rel).write_text(b)
 assert a==(src/rel).read_text() and b.replace(fix,key)==a
 print('Nora/31 restore active only when requested',hashlib.sha256(b.encode()).hexdigest(),flush=True)
if __name__=='__main__':build()
