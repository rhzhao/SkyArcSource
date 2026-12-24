"""C01 R7 · 用 R6 和 R7 两版 compare222.py 跑前几轮的全部样例，核对 R7 没有变宽松。只读，不写文件。
    python3 -I -B evidence/legacy_check.py > evidence/legacy-samples.log
"""
import collections
import importlib.util
import json
import pathlib

D = pathlib.Path(__file__).resolve().parents[3]          # .../jobs/CORE


def mod(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


r6, r7 = mod(D / "R6/C01/diagnostic/compare222.py", "c6"), mod(D / "R7/C01/diagnostic/compare222.py", "c7")
rank = {"PASS": 0, "INCOMPLETE": 1, "FAIL": 2}
print("# R7 compare222.py 对比 R6 compare222.py，同一份输入、同样的参数、都不给图片。")
print("# 要求：R7 的完整结论不比 R6 宽松，不是 PASS，退出码不是 0。")
worse = total = 0
tally = collections.Counter()
for label, folder in (("R4", D / "R4/C01/diagnostic/samples"), ("R4dyn", D / "R4dyn/C01/samples"),
                      ("R5", D / "R5/C01/diagnostic/samples")):
    if not folder.is_dir():
        found = [p.parent for p in (D / label / "C01").rglob("base.log")]
        folder = found[0] if found else folder
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}
    faces = (set(manifest.get("blas_faces", [])) or None) if isinstance(manifest, dict) else None
    for log in sorted(folder.glob("*.log")):
        if log.name == "base.log":
            continue
        out = []
        for m in (r6, r7):
            try:
                like = m.read(folder / "move.log") if log.name == "redo.log" else None
                rep = m.compare(m.read(folder / "base.log"), m.read(log), like, None, None, faces)
                out.append((rep.verdict(), rep.log_only()))
            except (ValueError, KeyError, TypeError):
                out.append(("FAIL", "FAIL"))
        total += 1
        code = r7.exit_code(*out[1])
        bad = rank[out[1][0]] < rank[out[0][0]] or out[1][0] == "PASS" or code == 0
        worse += bad
        tally[(out[0][0], out[1][0], code)] += 1
        print(("WORSE" if bad else "ok   ") + f" {label}/{log.name}: R6 {out[0][0]} → R7 {out[1][0]}（证据阶段 {out[1][1]}，退出码 {code}）")
for key, count in sorted(tally.items()):
    print(f"# {count} 份：R6 {key[0]} → R7 {key[1]}，退出码 {key[2]}")
print(f"legacy check: {total} 份，{worse} 份变宽松")
