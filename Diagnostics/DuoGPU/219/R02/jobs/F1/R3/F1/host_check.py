"""CPU-only Page tests plus text composition against the owner's hook anchors."""
from pathlib import Path
from hashlib import sha256
import difflib
import re
from assemble import write, module
import os
import subprocess
import tempfile
import host

HERE = Path(__file__).resolve().parent
D = HERE.parents[3]
B = D / "baseline/src218"
APP = B / "graphics/src/apple"
RUST = Path("/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin")


def read(path):
    data = path.read_bytes()
    print(sha256(data).hexdigest(), path)
    return data.decode()


def main():
    build = Path(tempfile.mkdtemp(prefix="caps-", dir=HERE / "tmp"))
    os.environ.update(TMPDIR=str(build), CLANG_MODULE_CACHE_PATH=str(build / "clang"))
    survey = read(B / "graphics/src/world/survey.rs")
    run = survey[survey.index("pub(crate) fn mirror_runs("):survey.index("#[cfg(test)]")]
    caps = read(HERE / "jf1_caps.rs")
    (build / "jf1_caps.rs").write_text(caps)
    (build / "cpu.rs").write_text(read(HERE / "caps_check.rs").replace("// ORIGINAL_MIRROR_RUNS", run))
    subprocess.run([RUST / "rustc", "--edition=2021", "cpu.rs", "-o", "cpu"], cwd=build, check=True)
    subprocess.run([build / "cpu"], cwd=build, check=True)
    cpu_fixture = read(HERE / "selection_check.rs")
    geom, scene, pipeline = [read(APP / n) for n in host.TARGETS]
    selections = ((0,None),(1,"hardware"),(1,"daylight"),(1,"clear_dusk"),(2,"hardware"))
    for bad in ((0,"hardware"),(1,"night"),(1,"nocturnal"),(2,"daylight"),(2,"clear_dusk"),(3,"hardware")):
        try:
            host._selection(*bad)
        except ValueError:
            continue
        raise AssertionError("invalid selection admitted")
    for revision in ("R2","R3"):
        base = D/"jobs/05"/revision/"V1/patch.py"
        read(base)
        v1 = module(base)
        c03 = D/"jobs/01"/revision/"C03/src/edits"
        before = read(c03 / "20_pipe_libs.old")
        after = read(c03 / "20_pipe_libs.new")
        p = host._once(pipeline,before,after)
        for rev, raw in (("218+C03", (geom,scene,p)), ("218+V1+C03", (*v1.transform(geom,scene),p))):
            result = host.transform(*raw)
            if "mod v219;" in raw[0]:
                assert result[0].count("fn invalidate219(&mut self) {\n        self.invalidate_jf1();") == 1
            assert result[0].count("fn invalidate_jf1(&mut self)") == 1
            assert result[0].count("contents()") == raw[0].count("contents()")
            assert result[1].count('jf1_daylight(time, v,') == 1
            assert result[1].count("if measured { self.jf1_receipt = jf1_counts; }")==1
            first = result[1].index("let jf1_core = pipes.jf1")
            assert result[1].index("jf1_daylight(time, v,") < result[1].index("for m in &self.city",first)
            assert result[1].index("let town = &pipes.town;") < first
            assert result[2].count("programs.jf1 = extra;")==1
            assert result[2].index('make(d, &companion') < result[2].index("let mut programs = Self::compile(d, rt, a)?;")
            for bad in (result,(raw[0],raw[1].replace('subset(m, e, &m.scenery, |t|','drift('),raw[2]),
                        (raw[0],raw[1],raw[2].replace('build(p.src)','build(unknown)'))):
                try:
                    host.transform(*bad)
                except ValueError:
                    continue
                raise AssertionError("duplicate or drift accepted")
            for text in (*result,caps):
                subprocess.run([RUST/"rustfmt","--edition","2021","--config","skip_children=true",
                                "--emit","stdout"], input=text,cwd=build,text=True,check=True,stdout=subprocess.DEVNULL)
            print("PASS",revision,rev,"anchors, rustfmt syntax, no JF1 contents key, duplicate/drift refusal")
    for quality, target in selections:
        _, s, p = host.transform(*raw, quality, target)
        constants, files = host._selection(quality,target)
        for f,body in files.items():
            (build / f).write_text(body)
        gate = re.findall(r"(?ms)^fn jf1_daylight\([^\n]+\n.*?^}",s)
        assert len(gate)==1
        methods = p[p.index("    fn picked<T>("):p.index("    #[cfg(all(test",p.index("    fn picked<T>("))]
        test = cpu_fixture.replace("// SELECTED_CONSTANTS",constants.replace("const JF1_", "pub(super) const JF1_").replace("pub(super) pub(super)", "pub(super)"))
        test = test.replace("// ACTUAL_METHODS",methods).replace("// DAY_GATE",gate[0])
        (build/"select.rs").write_text(test)
        subprocess.run([RUST/"rustc","--edition=2021","select.rs","-o","select_cpu"],cwd=build,check=True)
        print("CPU-only",quality,target,flush=True)
        cp=subprocess.run([build/"select_cpu"],cwd=build,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        print(cp.stdout.strip())
    changes = []
    for n,old,new in zip(host.TARGETS+("jf1_caps.rs",),raw+("",),result+(caps,)):
        name="graphics/src/apple/"+n
        changes+=difflib.unified_diff(old.splitlines(True),new.splitlines(True),
                                      "a/"+name if old else "/dev/null","b/"+name)
        write(HERE/"page/host-off"/n,new)
    write(HERE/"host.diff","".join(changes))
    print("PASS dormant R3 V1+C03 proposal, 300 model routes, no Metal framework")


if __name__ == "__main__":
    main()
