"""CPU-only Page tests plus text composition against the owner's hook anchors."""
from pathlib import Path
from hashlib import sha256
import difflib
import importlib.util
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
    # Preserve the independent assembly order without installing any changes.
    v1 = D / "jobs/05/R2/V1/patch.py"
    read(v1)
    spec = importlib.util.spec_from_file_location("v1_r2", v1)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    targets = ("geometry.rs", "scene.rs", "pipeline.rs")
    geom, scene, pipeline = [read(APP / n) for n in targets]
    c03 = D / "jobs/01/R2/C03/src/edits"
    before = read(c03 / "20_pipe_libs.old")
    after = read(c03 / "20_pipe_libs.new")
    pipeline = host._once(pipeline, before, after)
    for rev, raw in (("218+C03", (geom, scene, pipeline)),
                     ("218+V1+C03", (*module.transform(geom, scene), pipeline))):
        result = host.transform(*raw)
        if "mod v219;" in raw[0]:
            assert result[0].count("fn invalidate219(&mut self) {\n        self.jf1 = None;") == 1
        else:
            assert "invalidate219" not in result[0]
        assert result[1].count('if let Some(core) = pipes.jf1.as_ref()') == 1
        assert result[1].split('let town = &pipes.town;')[0] == raw[1].split('let town = &pipes.town;')[0]
        assert result[2].count('programs.jf1 = Some(') == 1
        for bad in (result, (raw[0], raw[1].replace('subset(m, e, &m.scenery, |t|', 'drift('), raw[2])):
            try:
                host.transform(*bad)
            except ValueError:
                continue
            raise AssertionError("duplicate or drift accepted")
        for text in (*result, caps):
            subprocess.run([RUST / 'rustfmt', '--edition', '2021', '--config', 'skip_children=true',
                            '--emit', 'stdout'], input=text, cwd=build, text=True, check=True,
                           stdout=subprocess.DEVNULL)
        print("PASS", rev, "JF1 proposal anchors, rustfmt syntax, duplicate and drift refusal")
    changes = []
    for n, old, new in zip(targets + ("jf1_caps.rs",), raw + ("",), result + (caps,)):
        name = 'graphics/src/apple/' + n
        changes += difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        'a/' + name if old else '/dev/null', 'b/' + name)
    output = HERE / 'host.diff'
    data = ''.join(changes)
    if output.is_file():
        assert output.read_text() == data, "owner anchors changed, review before publishing"
    else:
        output.write_text(data)


if __name__ == "__main__":
    main()
