#!/usr/bin/env python3
"""T5 / T6 negatives: runs real.py and images.py with one deliberate mistake in memory. Each must exit non-zero. Files are not touched."""
import contextlib, io, sys
from pathlib import Path
J = Path(__file__).resolve().parent; ok = True
def run(name, script, a, b, expect):
    global ok
    t = (J / script).read_text(); assert t.count(a) == 1, (name, t.count(a))
    t = t.replace(a, b).replace('open(J / "', 'open(J / "tmp/neg-'); out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out): exec(compile(t, script, "exec"), {"__name__": "__main__", "__file__": str(J / script)})
        code = 0
    except SystemExit as e: code = e.code
    text = out.getvalue() + str(code); good = code not in (0, None, False) and expect in text; ok &= good
    print("OK  " if good else "BAD ", f"{script}: {name} ->", next((l.strip()[:170] for l in text.split("\n") if expect in l), text[-150:]))
which = sys.argv[1]
if which == "real":
    run("CE-A4, DUMMY function misspelt n01_dummy", "real.py", '["n01_dummy_fs"], ["n01_dummy_fs"]', '["n01_dummy"], ["n01_dummy_fs"]', "UNEXPECTED")
    run("DUMMY declared equal to F", "real.py", '{"changed": c[0], "module_differs": 4}, {"changed": k, "module_differs": 4}', '{}, {}', "UNEXPECTED")
else:
    run("COPY run filed as F", "images.py", '"F plain": names("r2b-f ', '"F plain": names("gl3a-copy r2b-f ', "UNRECOGNISED")
    run("COPY run filed as F, duplicate test off", "images.py", 'or len(named) != len(set(named)): sys.exit', 'or GROUPS["F plain"].append("gl3a-copy"): sys.exit', "gl3a-copy: another library linked")
    run("a directory left unnamed", "images.py", 'names("xscene-01 xscene-02 xscene-03")', 'names("xscene-01 xscene-02")', "UNRECOGNISED")
    run("cut-off forty minutes earlier", "images.py", 'plat = sha(', 'CUT -= 2400; plat = sha(', "later than the cut-off")
    run("an earlier hash list disagrees", "images.py", 'plat = sha(', 'locks["r2b-f/565-0001.bgra"] = [("0" * 64, "x")]; plat = sha(', "differs from an earlier hash list")
print("ALL REFUSED" if ok else "NEGATIVE FAILED"); sys.exit(not ok)
