"""Duo219 R1 · C01 · 只读静态合并检查。

用法（不写入被检查的目录，不运行 cargo、GPU 或设备）：
    python3 -I -B audit219.py <root> [--base <src218>] [--owners owners.json]
    python3 -I -B audit219.py --self-test <空目录>

检查项：
  libs      bench219 目录只含约定的 arm 和五个库名，嵌入体积不超过 owners.json 的 package_cap_bytes
  owner     相对母本新增的 GPU 分配点必须落在 owners.json 登记的文件内
  startup   登记为按需（OnDemand）的负责人之外，库编译点数量与母本一致，否则列为 REVIEW
  resident  新增的进程级静态量不得持有 Metal 对象
  abort     新增分配点所在行不得直接 unwrap/expect（分配失败必须能回退），列为 REVIEW
退出码 0 表示没有 FAIL。REVIEW 需要人工确认，不代表通过。
"""
import json
import pathlib
import re
import sys

ARMS = ("G", "GS", "FS", "F", "F2", "GP")
LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
ALLOC = (
    "new_library_with_source(",
    "new_render_pipeline_state(",
    "new_compute_pipeline_state",
    "new_buffer(",
    "new_buffer_with_data(",
    "new_buffer_with_bytes_no_copy(",
    "new_texture(",
    "new_heap(",
    "new_acceleration_structure",
    "new_depth_stencil_state(",
    "new_sampler(",
)
COMPILE = ("new_library_with_source(", "new_render_pipeline_state(", "new_compute_pipeline_state")
METAL = re.compile(
    r"\b(Buffer|Texture|Library|RenderPipelineState|ComputePipelineState|AccelerationStructure|Heap|CommandQueue|Device)\b"
)
# 母本自带的分配包装函数（render.rs 的 shared、buffer、texture）。
HELPER = re.compile(r"(?<![A-Za-z0-9_.])(shared|buffer|texture)\(")
STATIC = re.compile(r"^\s*(pub(\([a-z]+\))?\s+)?static\s|thread_local!")
APPLE = "graphics/src/apple"


def sources(root):
    base = root / APPLE
    if not base.is_dir():
        raise SystemExit(f"缺少 {base}")
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in sorted(base.rglob("*.rs"))}


def count(text, needles):
    extra = len(HELPER.findall(text)) if needles is ALLOC else 0
    return extra + sum(text.count(n) for n in needles)


def owner_of(rel, owners):
    for name, spec in owners.items():
        for f in spec.get("files", ()):
            if rel == f or (f.endswith("/") and rel.startswith(f)):
                return name
    return None


def new_lines(text, old):
    seen = set(old.splitlines())
    return [(n, line) for n, line in enumerate(text.splitlines(), 1) if line not in seen]


def audit(root, base, table):
    out = []
    owners = table.get("owners", {})

    def add(level, check, detail):
        out.append((level, check, detail))

    # libs
    bench = root / APPLE / "bench219"
    total = 0
    if bench.is_dir():
        for entry in sorted(bench.iterdir()):
            if entry.name.startswith("."):
                continue
            if not entry.is_dir() or entry.name not in ARMS:
                add("FAIL", "libs", f"约定外的条目 {entry.name}")
                continue
            for lib in sorted(entry.iterdir()):
                if lib.name.startswith("."):
                    continue
                if lib.suffix != ".metal" or lib.stem not in LIBS:
                    add("FAIL", "libs", f"约定外的库 {entry.name}/{lib.name}")
                    continue
                size = lib.stat().st_size
                total += size
                add("PASS" if size else "FAIL", "libs", f"{entry.name}/{lib.name} {size} B")
    cap = table.get("package_cap_bytes")
    if cap is None:
        add("REVIEW", "libs", f"变体库嵌入 {total} B，owners.json 未填 package_cap_bytes")
    else:
        add("PASS" if total <= cap else "FAIL", "libs", f"变体库嵌入 {total} B，上限 {cap} B")

    new, old = sources(root), sources(base)
    compile_delta = 0
    for rel, text in new.items():
        before = old.get(rel, "")
        who = owner_of(rel, owners)
        grew = count(text, ALLOC) - count(before, ALLOC)
        if grew > 0:
            if who is None:
                add("FAIL", "owner", f"{rel} 新增 {grew} 个分配点，没有登记负责人")
            else:
                add("PASS", "owner", f"{rel} 新增 {grew} 个分配点，负责人 {who}")
        if not (who and owners[who].get("class") == "OnDemand"):
            compile_delta += count(text, COMPILE) - count(before, COMPILE)
        for n, line in new_lines(text, before):
            code = line.split("//")[0]
            if STATIC.search(code) and METAL.search(code):
                add("FAIL", "resident", f"{rel}:{n} 进程级静态量持有 Metal 对象")
            if (any(a in code for a in ALLOC) or HELPER.search(code)) and (".unwrap()" in code or ".expect(" in code):
                add("REVIEW", "abort", f"{rel}:{n} 分配失败会直接中止，确认是否只在测试内")
    for rel in old:
        if rel not in new:
            add("REVIEW", "owner", f"{rel} 被删除")
    add(
        "PASS" if compile_delta == 0 else "REVIEW",
        "startup",
        f"按需负责人之外的库与管线编译点相对母本 {compile_delta:+d}",
    )
    return out


def render(results):
    for level, check, detail in results:
        print(f"{level} {check} {detail}")
    fail = sum(r[0] == "FAIL" for r in results)
    review = sum(r[0] == "REVIEW" for r in results)
    print(f"audit219 fail={fail} review={review}")
    return fail


def self_test(scratch):
    """最小复现：合成两棵目录树，确认每条 FAIL 都会触发。scratch 必须是空目录。"""
    scratch = pathlib.Path(scratch)
    if not scratch.is_dir() or any(scratch.iterdir()):
        raise SystemExit("self-test 需要一个空目录")
    base, root = scratch / "base", scratch / "root"
    for tree in (base, root):
        (tree / APPLE).mkdir(parents=True)
        (tree / APPLE / "pipeline.rs").write_text("let l = d.new_library_with_source(a, &o)?;\n")
    table = {"package_cap_bytes": 8, "owners": {"meter": {"class": "OnDemand", "files": [APPLE + "/meter/"]}}}
    assert render(audit(root, base, table)) == 0
    (root / APPLE / "bench219" / "G").mkdir(parents=True)
    (root / APPLE / "bench219" / "G" / "daylight.metal").write_text("12345678")
    (root / APPLE / "meter").mkdir()
    (root / APPLE / "meter" / "core.rs").write_text("let b = d.new_buffer(n, o);\nlet l = d.new_library_with_source(a, &o)?;\n")
    ok = audit(root, base, table)
    assert not [r for r in ok if r[0] != "PASS"], ok
    (root / APPLE / "bench219" / "G" / "daylight.metal").write_text("123456789")
    (root / APPLE / "bench219" / "ZZ").mkdir()
    (root / APPLE / "bench219" / "G" / "apple.metal").write_text("x")
    (root / APPLE / "hiz.rs").write_text(
        "static KEEP: OnceLock<Buffer> = OnceLock::new();\nlet t = d.new_texture(&desc);\nlet b = shared(d, n).unwrap();\ne.set_vertex_buffer(0, Some(&b), 0);\n"
    )
    (root / APPLE / "pipeline.rs").write_text(
        "let l = d.new_library_with_source(a, &o)?;\nlet m = d.new_library_with_source(b, &o)?;\n"
    )
    bad = audit(root, base, table)
    fails = sorted({r[1] for r in bad if r[0] == "FAIL"})
    reviews = sorted({r[1] for r in bad if r[0] == "REVIEW"})
    assert fails == ["libs", "owner", "resident"], fails
    assert sum(r[0] == "FAIL" and r[1] == "libs" for r in bad) == 3, bad
    assert sum(r[0] == "FAIL" and r[1] == "owner" for r in bad) == 2, bad
    assert reviews == ["abort", "startup"], reviews
    render(bad)
    print("self-test ok")


def main(argv):
    if len(argv) == 3 and argv[1] == "--self-test":
        return self_test(argv[2])
    if len(argv) < 2:
        raise SystemExit(__doc__)
    here = pathlib.Path(__file__).resolve().parent
    root = pathlib.Path(argv[1])
    base = here.parents[3] / "baseline" / "src218"
    owners = here / "owners.json"
    rest = argv[2:]
    while rest:
        key, value, rest = rest[0], rest[1], rest[2:]
        if key == "--base":
            base = pathlib.Path(value)
        elif key == "--owners":
            owners = pathlib.Path(value)
        else:
            raise SystemExit(f"未知参数 {key}")
    table = json.loads(owners.read_text(encoding="utf-8"))
    sys.exit(1 if render(audit(root, base, table)) else 0)


if __name__ == "__main__":
    main(sys.argv)
