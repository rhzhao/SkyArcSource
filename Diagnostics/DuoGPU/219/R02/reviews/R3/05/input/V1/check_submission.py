"""Run a synthetic submission harness using the real ownership and log code."""
import csv
import os
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent

def check(unit,render,rust):
    def part(start,end):
        one=render.index(start)
        return render[one:render.index(end,one)]
    chunks={
        "HANDOFF":part("        // V1-219: ownership","        let fx ="),
        "DRAWABLE":part("        let Some(drawable) = self.layer.next_drawable()", "        if let Some(t) = trial.as_mut()"),
        "POSTCOMMIT":part("        if let Some(t) = trial.as_mut().filter(|t| t.diagnostic) {\n            t.diagnostic_finished(cmd);","        if verify {"),
    }
    src=(HERE/'submission.rs').read_text()
    for name,body in chunks.items():
        src=src.replace("        // "+name,body)
    (unit/"submission.rs").write_text(src)
    subprocess.run([rust/"rustc","--edition=2021","submission.rs","-o","submit_test"],cwd=unit,check=True)
    trial=unit/"Documents/SkyTrials"
    def run(args,invalid=False):
        env=dict(os.environ,HOME=str(unit))
        if invalid: env["INVALID"]="1"
        return subprocess.run([unit/"submit_test",*args.split()],cwd=unit,env=env,check=True,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    for mode in ("nora-stages","nora-photos"):
        label=mode+"-retry"
        out=trial/label
        out.mkdir(parents=True)
        args="--duo "+mode+" --run "+label
        run(args)
        path=out/'v1.frames.csv'
        with path.open() as f: rows=list(csv.DictReader(f))
        assert [r['serial'] for r in rows]==['1','2','3']
        assert [r['valid'] for r in rows]==['1','1','0']
        assert rows[-1]['candidates']==str(2**32-1)
        before=path.read_bytes()
        run(args,True)
        assert path.read_bytes()==before
        print(mode,'lost drawable x2, paused, retries, postcommit, readback/command errors, invalid sentinel, exclusive run PASS')
    fresh=trial/"Fresh"
    fresh.mkdir()
    for vals in ["--run Fresh --run Fresh","--run Fresh --duo nora-photos","--run","--run ../unsafe","--run "+"a"*49,"--run --run Fresh",""]:
        run("--duo nora-stages "+vals,True)
    assert not list(fresh.iterdir())
    print("duplicate, missing, malformed, overlong and unsafe selectors rejected PASS")
